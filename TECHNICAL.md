# technical stuff

how mintadulesteam actually works. if you just wanna copy games, read the [readme](README.md) instead.

## the big idea

steam decides if a game is installed by looking at one file: `steamapps/appmanifest_<appid>.acf`. not the game files. so if you copy the game folder **and** that manifest (saying "fully installed"), steam just picks it up. no redownload.

the built in steam backup goes through its own depot pipeline instead, which is why its so fragile.

so this app is basically: rsync over ssh + handling the manifest the right way + a nice ui so gamers dont need to know any of this.

## privacy: what we read, write and send

short version: **we dont touch your steam account.** no login, no passwords, no tokens, no telemetry, no internet. the app only talks to the two pcs you pick. this note is also shown under the banner every time the app starts.

**what we read from steam (local files only):**

- `steamapps/libraryfolders.vdf`: where your steam library folders are
- `steamapps/appmanifest_<appid>.acf`: per game name, install folder, size, version (`buildid`) and install state
- the folder names inside `steamapps/common/`, to check a game actually has files
- free disk space of the library folders (`df`)
- whether a process named `steam` is running (`pgrep`)

we never read steams login, config, cloud, userdata or anything with credentials (`config/`, `userdata/`, `loginusers.vdf`, `ssfn*` etc).

**what we write:**

- game files into `steamapps/common/<game>/` on the target pc
- the copied `appmanifest_<appid>.acf` on the target, with only these changed: `StateFlags` set to `4`, download counters zeroed, `LauncherPath` removed. everything else stays as steam wrote it. heads up: steam puts a `LastOwner` field (a steam account id number) in that file, so it goes along with the copy. we dont use it, we dont send it anywhere else
- our own stuff: `~/.config/mintadulesteam/`, `~/.local/state/mintadulesteam/`, `~/.cache/mintadulesteam/`, `~/.ssh/mintadulesteam_ed25519` (+ `.pub`), and that key added to the other pcs `~/.ssh/authorized_keys` by `ssh-copy-id`

**what goes over the network:**

- only ssh + rsync between your two pcs, encrypted by ssh
- the reachability check: one tcp connection to the port you gave, and maybe one `ping`
- nothing else. no update checks, no analytics, no servers of ours (we dont have any lol)

if youre paranoid, get this repo checked by an agent. im using claude. everything is in `src/mintadulesteam/`, start with `steam.py` (reading), `transfer.py` and `engine.py` (copying).

## stack

- **python 3.11+**, managed with **uv** (`pyproject.toml` + `uv.lock`). no manual venv, everything goes through `uv run`
- **rich** for colors, the progress bar and output
- **questionary** for the arrow key menus
- **rsync** over **ssh** for the actual copying, called with `subprocess`
- **tomli-w** to save config
- **pytest** for tests, **pyinstaller** for the release binary

the other pc only needs `sshd` and `rsync`. no agent, nothing to install from us.

## code layout

everything is in `src/mintadulesteam/`. the core doesnt know about the ui at all, so a windows gui later can reuse it.

| file | what it does |
|---|---|
| `vdf.py` | parser + writer for valves `.acf` / `.vdf` text format |
| `host.py` | "a pc we run commands on". `LocalHost` = this pc, `RemoteHost` = over ssh. same interface |
| `steam.py` | finds steam, lists library folders + games, compares versions, fixes manifests |
| `net.py` | network interfaces, subnet stuff, the reachability check |
| `transfer.py` | builds the rsync command, parses progress, sanity check, deep verify |
| `engine.py` | copies a batch of games: retries, job file, resume, discard |
| `health.py` | startup and remote checks |
| `sshsetup.py` | makes the ssh key, copies it over, "make this pc reachable" |
| `config.py` | saved pcs (`hosts.toml`) and custom steam paths |
| `job.py` | the job file for resuming |
| `distro.py` | detects the distro, gives the right install commands |
| `errors.py` | turns ssh/rsync errors into plain lowercase english |
| `ui.py` | theme, banner, phase tags, prompts |
| `cli.py` | the actual interactive flow |

## pull vs push is the same code

every pc goes through the `Host` interface. receiving = remote is source, local is target. sending = flipped. checks like disk space, steam running, already installed, writing the manifest all run on whichever side is the target. so pull and push share basically everything.

when sending, problems on the target are hard stops, not warnings, because nobody is sitting at the other pc to see them.

## finding steam

checked in this order (relative to `$HOME`):

- `.local/share/Steam` (native)
- `.steam/steam`, `.steam/root` (native symlinks)
- `.var/app/com.valvesoftware.Steam/.local/share/Steam` (flatpak)
- `snap/steam/common/.local/share/Steam` (snap)

paths get `realpath`d so symlinks dont show up twice. extra library folders come from `steamapps/libraryfolders.vdf`. if nothing is found, the user types the path, its validated (must contain `steamapps/`) and saved.

## listing games

two shell calls per pc, local or over ssh:

1. print every steam root and its `libraryfolders.vdf`
2. for every library: free space (`df`), every `appmanifest_*.acf`, and the list of folders in `common/`

output is marked with `@@MDS@@` lines and parsed in python. so the remote needs nothing but a shell.

a game is shown only if:

- `StateFlags` is `4` (fully installed)
- its `common/<installdir>` folder actually exists
- its not a tool (proton, steam linux runtime, steamworks redistributables). the receivers steam grabs those by itself

then its compared with the target by `buildid`:

| status | shown as |
|---|---|
| not on target | normal |
| older build on target | "older version · only changes are sent" |
| same build | greyed out, "nothing to copy" |
| newer build on target | greyed out, "copying would downgrade it" |

## the rsync command

hardcoded on purpose, users never tune it:

```
rsync -a -s --partial --info=progress2 --no-inc-recursive --no-human-readable -e "ssh ..."
```

- `-a` keeps permissions, timestamps etc
- `-s` protects paths with spaces on the remote
- `--partial` keeps half transferred files so a rerun continues
- `--info=progress2` gives one overall progress line we parse into the bar
- `--no-inc-recursive` scans everything first so the percentage is accurate
- no `-z`. game files are already compressed, compressing again just eats cpu

ssh options: `BatchMode=yes` (never hang on a password prompt), `StrictHostKeyChecking=accept-new`, keepalives, fast ciphers first (`aes128-gcm` etc), and `ControlMaster` so all the calls share one connection instead of doing a handshake every time. the socket goes in `~/.cache/mintadulesteam`, or a short `/tmp` folder if that path is too long for a unix socket.

## copying one game, in order

1. if the target has an older version: read its manifest, save it in the job file, delete it. now steam sees "not installed" during the update, so it wont launch a half updated game
2. `mkdir -p` the target folder
3. rsync the files, with retries
4. sanity check (see below)
5. if steam is running on the target, wait for it to close
6. write the manifest **last**, atomically (temp file + `mv`), with `StateFlags` set to `4`, download counters zeroed and `LauncherPath` removed

because the manifest comes last, a copy that dies midway is invisible to steam. nothing breaks.

## is it really the same copy?

- **rsync itself** checksums every file it transfers. if a file arrives wrong it resends it, then errors out if it still fails. so exit code 0 already means the transferred bytes are right
- **sanity check** after each game: a dry run rsync (size + timestamp only, no hashing, fast) confirms every source file is on the target. extra files on the target (leftovers from an old version, or saves some games keep there) are ignored, never deleted
- **deep check** (optional, the "recheck the integrity?" question): `rsync --checksum --dry-run` hashes everything on both sides. slow because it reads the whole game on both pcs. if something differs it lists the files and offers to recopy just those

## when it fails midway

- network errors (rsync exit codes 5, 10, 12, 30, 35, 255) get retried 3 times, waiting 5s, 15s, 30s
- disk full stops right away, no retry
- ctrl+c stops cleanly
- every game stands alone. finished ones stay registered

the job file is `~/.local/state/mintadulesteam/job.json`. it remembers the pc, the games, the target folder, progress, any stashed manifest, and which folders we created. on the next launch the app asks:

- **continue it**: rescans and picks up where it stopped (rsync skips whats already there)
- **start fresh**
- **discard it**: deletes only folders the job created itself and puts stashed manifests back. stuff that was there before is never touched

## the reachability check

after you type the other pc:

1. resolve the name. fail = "cant find a pc with that name"
2. tcp connect to the port (22 by default, 3s timeout)
   - connected + banner starts with `SSH-` = good
   - connected but no ssh banner = "something answered, but it isnt ssh"
   - refused = pc is on, ssh isnt running
   - timeout = ping it. reply means firewall, no reply means it looks offline
3. if it fails: try another port / show how to make that pc reachable / try again / cancel

a working custom port gets saved with the pc.

before that it shows your subnet (from the default route interface via `ip -j`) so you know youre on the right network, lets you pick if you have more than one interface, and gives a soft warning if the ip you typed is outside your subnet. no network scanning, ever.

## ssh setup

- our own key: `~/.ssh/mintadulesteam_ed25519`, no passphrase. your own keys are never touched
- copied with `ssh-copy-id`, so you type the other pcs password exactly once
- "make this pc reachable" installs/enables `sshd` and `rsync` with your distros commands, opens port 22 in ufw or firewalld, and shows hostname, ip and username

supported distro families for install hints: arch (incl cachyos, steamos), debian/ubuntu, fedora, opensuse.

## where stuff is saved

| what | where |
|---|---|
| saved pcs | `~/.config/mintadulesteam/hosts.toml` |
| custom local steam path | `~/.config/mintadulesteam/config.toml` |
| unfinished job | `~/.local/state/mintadulesteam/job.json` |
| ssh connection sockets | `~/.cache/mintadulesteam/` |
| ssh key | `~/.ssh/mintadulesteam_ed25519` |

xdg env vars are respected.

## ui rules

- all text is lowercase (the ascii logo is the only exception). real paths keep their case in code, only the display is lowercase
- every step starts with a `[phase]` tag: `[check] [resume] [mode] [network] [remote] [connect] [games] [target] [transfer] [verify] [done]`, plus `[setup]` and `[error]`
- only the basic 16 terminal colors, so it follows your terminal theme. `NO_COLOR` and piped output are respected. symbols (✓ ✗ !) always go with the colors so colorblind people get the same info
- the ascii banner falls back to a one line title if your terminal is too narrow

## dev

```sh
uv run mintadulesteam              # run it
uv run pytest                      # unit tests
uv run pytest -m integration       # real ssh + rsync tests
```

the integration tests start their own throwaway `sshd` on 127.0.0.1 as your user. no root, no docker. they never scan or touch your real steam.

hidden env vars, never shown in the ui:

- `MINTADULESTEAM_DEBUG=1` prints every command it runs
- `MINTADULESTEAM_SSH_EXTRA="..."` appends ssh options

## building the release

```sh
./scripts/build-release.sh               # binary for this machine
./scripts/build-release.sh --container   # binary that runs on older distros too
```

it runs the tests, then pyinstaller makes one file with python bundled: `dist/mintadulesteam-linux-x86_64` plus a `.sha256`.

the catch is glibc. a binary built on a rolling distro (like cachyos) only runs on equally new distros. `--container` builds inside debian bullseye (glibc 2.31) with podman or docker, so it runs on pretty much anything from ~2020 on. use that for real releases.

## later

windows gui. the core is already separate from the ui so it can sit on top. pyinstaller makes the `.exe` too.
