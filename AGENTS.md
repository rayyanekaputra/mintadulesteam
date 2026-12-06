# mintadulesteam

Name: from the Makassar dialect "minta dule" = Bahasa "minta dulu" ("lemme have it first"). Transfers installed Steam games between PCs over the network, so the receiving PC does not have to redownload them.

## Why it exists
Steam's built-in backup/restore is unreliable and often triggers a full redownload. Copying the game files together with their `appmanifest` using rsync works reliably. This project wraps that process in a tool that gamers can use without knowing rsync.

## Status
v0.1.0: the Linux CLI works end to end (receive, send, resume, verify, make this pc reachable). Code layout and every technical detail: see `TECHNICAL.md`. Not yet hand-tested: the send flow through the real menus, "make this pc reachable" (needs sudo), first-time `ssh-copy-id` with a password, the multi-interface picker.

## Git
- Commit **every step**: small logical commits as work progresses, each ending with the Co-Authored-By line. Commit `uv.lock` and the demo gifs; `dist/`, `build/`, `.venv/` are ignored.
- The maintainer pushes to the remote repo themselves. Never push unless asked.
- TODO once the repo url is known: replace `<repo-url>` in README.md and README.id.md and point "releases page" at the real releases. Then upload `dist/mintadulesteam-linux-x86_64` (built with `--container`) as the first release.

## Working with the maintainer
- The maintainer is not into low-level programming. Make sensible technical calls yourself (packaging, internals) and explain choices in plain terms; ask only about product and UX decisions.
- Never require manual venv activation. Everything goes through `uv run …`.

## Scope
- **Now:** Linux only. Supports Steam native and Steam Flatpak, in any combination (native↔native, native↔flatpak, flatpak↔flatpak).
- **Later:** A Windows GUI. Keep the core logic separate from the UI so it can be reused.
- **Out of scope:** Game ownership/licensing. Copy files only and let Steam handle licenses. Do not add ownership checks or warnings.

## Core decisions
- **Language:** Python. Core logic (discovery, transfer, manifest handling) is a UI-agnostic package; the CLI (and the future Windows GUI) are thin layers on top.
- **Libraries:** `rich` (output/progress), `questionary` (menus), `tomli-w` (config), `subprocess` for ssh/rsync, our own VDF parser (`vdf.py`).
- **Transport:** rsync over SSH. The remote side needs only `sshd` and `rsync`, with no agent to install.
- **Discovery:** Also over SSH. Detect Steam roots, parse `libraryfolders.vdf`, and read `appmanifest_*.acf`.
- **No user tuning of rsync.** Hardcode the defaults and never expose flags in the UI. Hidden dev-only env vars: `MINTADULESTEAM_DEBUG=1` prints every real command; `MINTADULESTEAM_SSH_EXTRA` appends ssh options. Never show these in the UI.

## Steam paths
- Native: `~/.local/share/Steam` (also `~/.steam/steam` symlink)
- Flatpak: `~/.var/app/com.valvesoftware.Steam/.local/share/Steam`
- Extra libraries: `steamapps/libraryfolders.vdf`

## Two modes: receiver and sender
The app runs on one PC; the other PC needs only `sshd` + `rsync`. Start screen asks: "Get games from another PC" (receive/pull) or "Send games to another PC" (send/push).
- Model "Steam on a PC" as one interface with local and remote (over SSH) implementations. Pull and push are the same code with source and target swapped.
- Target-side checks (disk space, Steam running, already installed, atomic manifest write) run wherever the target is: local for pull, remote over SSH for push.
- When pushing, target-side problems are hard stops, not warnings, because nobody is at the remote PC to see them.
- Steam running on the remote when sending: hard stop with "try again / cancel" and the hint "on a steam deck: switch to desktop mode and quit steam". The app never closes Steam remotely.

## Listing games on the source
Required feature. Use one SSH call to find the Steam roots, read `libraryfolders.vdf` and print all `appmanifest_*.acf` files; parse locally.
- Fields: `appid`, `name`, `installdir`, `SizeOnDisk`, `buildid`, `StateFlags`, library path.
- Show only fully installed games (`StateFlags` = 4) whose `common/<installdir>` exists.
- Hide tools that aren't games: Proton, Steam Linux Runtime, Steamworks Common Redistributables.
- Compare with the local PC by `buildid`: mark "installed here, up to date": shown dimmed and **not selectable**, with the reason visible (e.g. "already installed here, same version, nothing to copy") or "installed here, older version" (rsync sends only the difference).
- Sort by name, show sizes in GB, support type-to-search and multi-select.

## Choosing where games go (`[target]`)
- If the target PC has more than one Steam library folder (across native and Flatpak), ask the user which one, showing which steam each belongs to and its free space. With only one folder, skip the question.

## Steam not found
- If no Steam root is found in the usual places (native, `~/.steam/steam`, Flatpak; snap optional), ask the user to type the path instead of failing. Applies to local (`[check]`) and remote (`[connect]`, validated over SSH).
- Valid if it contains `steamapps/` or is a `steamapps` folder; otherwise say so and ask again.
- Use a path prompt with `~` expansion and tab-completion. Save the answer (local: app config; remote: per host in `hosts.toml`) so it's asked only once.

## What to transfer per game
- `steamapps/common/<installdir>/` (required; `installdir` comes from the manifest)
- `steamapps/appmanifest_<appid>.acf` (required)
- Optional: `steamapps/workshop/content/<appid>/` + `appworkshop_<appid>.acf`
- Optional: `steamapps/shadercache/<appid>/` (specific to GPU/driver)
- Optional: `steamapps/compatdata/<appid>/` (Proton prefix; may contain local saves)

## Health check
Run at startup, before anything else. Show a checklist (✓/✗) in plain language; on failure, show the exact install command for the user's distro (from `/etc/os-release`).
- **Local:** `rsync`, `ssh` client, Steam root found (native and/or Flatpak), whether Steam is running (warning only; matters when receiving).
- **Remote (when connecting to a PC):** host reachable, key-based SSH login works non-interactively (`BatchMode=yes`), `rsync` present on the remote, Steam root found on the remote.
- Runs on **every launch** (local checks), and on every connection (remote checks).

## Reachability check (right after the user enters the remote PC)
Runs before the remote health check, in both modes.
1. Resolve the hostname. Failure → "Can't find a PC with that name."
2. TCP connect to the port (default 22, ~3 s timeout):
   - Connected → read the banner. `SSH-2.0…` = OK; otherwise warn "something answered, but it isn't SSH".
   - Refused → host is up, SSH not listening on that port.
   - Timeout → ping to tell apart: no reply = "looks offline (is it on, same network?)"; reply = "port is blocked (firewall?)". Say "looks offline", since some PCs block ping.
3. On failure, offer: try another port / show how to make that PC reachable / try again / cancel.
- A working non-default port is saved with the host in `hosts.toml`, and passed everywhere: `ssh -p`, `ssh-copy-id -p`, and rsync `-e "ssh -p <port> …"`.

## Guided SSH setup
The app sets up SSH for the user.
- **On this PC:** generate a dedicated key (`~/.ssh/mintadulesteam_ed25519`, no passphrase; never touch the user's own keys). The user enters the remote PC manually (IP or hostname, plus username). **No network scanning or mDNS discovery.** Saved PCs are offered as choices. Before the address prompt, show: "make sure you're on the same network or subnet. reminder: you're in network <cidr> (<iface>)". Get it from the default-route interface (`ip -j route get 1.1.1.1`, which sends nothing, then `ip -j addr show <iface>`, then `ipaddress` for the network address); ignore docker/virtual bridges. If several real interfaces are up with IPv4 (e.g. `wlan0` and `eno1`), ask the user to pick one under a `[network]` phase tag, with the default-route interface listed first and marked `(default)`. Hide `lo`, `docker*`, `br-*`, `veth*`, `virbr*`; keep VPNs like `tailscale0`/`wg0`. Skip the question when there's only one. The choice drives the reminder and subnet check only (routing is still up to the kernel) and can be saved per host. If the entered IP is outside that subnet, give a soft warning (continue anyway?), not a block, since VPNs and routed networks are valid. Copy the key with `ssh-copy-id` (user types the remote password once). Save hosts in the app's own config (`~/.config/mintadulesteam/hosts.toml`), not `~/.ssh/config`.
- **On the other PC:** sshd cannot be enabled remotely, so the start menu has a third option, "Make this PC reachable". It installs/enables `sshd` and `rsync` with the distro's commands (sudo), opens port 22 in ufw/firewalld if needed, and shows hostname, IP and username.
- Host key: show the fingerprint on the reachable PC for comparison, or use `StrictHostKeyChecking=accept-new` (acceptable on a home LAN).
- Steam Deck hint: sshd is off and the `deck` user has no password by default, so run `passwd` first.

## Transfer rules
1. Check free disk space first, using `SizeOnDisk` from the manifest.
2. rsync the game files first. Defaults: `-a -s --partial --info=progress2 --no-inc-recursive --no-human-readable`, no `-z`, fast SSH ciphers, `ControlMaster` connection reuse.
3. Write the manifest **last**, atomically (temp file + `mv`), with `StateFlags "4"`, so a partial transfer never looks installed.
4. Steam must be closed on the receiver (or restarted afterwards).
5. A `buildid` mismatch is fine: Steam patches only the difference.

## Failure protocol
Main rule: a game is never half-installed as far as Steam is concerned.
- **Manifest last**: a failed copy has no manifest, so Steam ignores it. `--partial` keeps progress; re-running continues.
- **Each game stands alone**: in a batch, finished games stay registered; only the failed and remaining ones are left.
- **Auto-retry** network drops 3 times (waits of 5s, 15s, 30s), showing "retrying… (n/3)", then give up with a per-game summary (done / stopped at x%, not registered (safe) / not started).
- **Job file** `~/.local/state/mintadulesteam/job.json` (pc, games, target, progress). On the next launch, automatically show `[resume]`: continue it / start fresh / discard and clean up. Cleanup deletes only folders the job itself created, never anything that existed before.
- **Updating an installed game**: before copying, move the old manifest aside into the job folder (Steam sees "not installed", which is safe). On success write the new one; on discard, restore the old one (Steam then repairs the mismatched files itself).
- Per failure: network drop → retry ×3 then resume offer; ctrl+c → stop cleanly, save job, show summary; disk full → stop, no retry; source changed mid-copy → the sanity check catches it, ask to retry; Steam started on receiver mid-copy → finish files, hold the manifest until Steam is closed; permission denied → plain error with the path, no retry.

## Verifying a transfer
- Success = rsync exit code 0 (rsync already checksums every transferred file) **and** a cheap sanity check: a dry-run rsync (size + mtime only, no hashing) confirms every source file is on the target. Extra files on the target (left over from an older version, or saves) are ignored, never deleted. Only then write the manifest.
- After a successful copy, offer an optional deep check under `[verify]`: "copy completed. looks good. but do you want to recheck the integrity?" with a note that it is slower (it reads the whole game on both PCs). Default answer: no.
- Deep check = `rsync -a --checksum --dry-run --itemize-changes` source vs target. If differences are found, list them in plain language and offer to re-copy just those files.

## UX principles (target users are gamers, not programmers)
- **All UI text is lowercase, strictly**: messages, menus, headings, proper nouns ("steam", "flatpak", "openssh"), and game names shown from manifests. Display only: real paths and identifiers in code keep their true case (e.g. `~/.local/share/Steam`), because Linux paths are case-sensitive.
- **Phase tags instead of `?`:** every prompt and step starts with a lowercase `[phase]` tag explaining where the user is: `[check]` `[resume]` `[mode]` `[network]` `[remote]` `[connect]` `[games]` `[transfer]` `[verify]` `[done]`, plus `[setup]` (make this pc reachable) and `[error]`. (questionary: use the `qmark` option.)
- **Colours and weights** (one rich `Theme`, basic 16 ANSI colours only, respect `NO_COLOR`/non-tty, never colour-only meaning; keep the ✓ ✗ ! symbols):
  - Phase tags bold: blue `[check] [network] [remote] [connect]`, magenta `[mode] [games] [target]`, cyan `[transfer] [verify]`, green `[done]`, yellow `[resume]`, red `[error]`.
  - Question text bold. ✓ green, ✗ bold red, ! yellow. Hints/paths/ips/secondary notes dim. Game names bold. Sizes/speeds/times cyan.
  - Cursor `›` and highlighted choice bold magenta. Disabled choices dim, reason dim italic.
  - Progress bar magenta filled / dim empty, green at 100%. Banner title bold magenta, tagline dim.
- **Banner:** use the ASCII art in `src/mintadulesteam/assets/ascii.txt` (the logo, exempt from the lowercase rule) at startup, followed by the dim tagline + version: `copy steam games between pcs. created by rayyanekaputra and opus 5.5  v0.1.0`. Strip its embedded ANSI codes and colour it through the theme. If the terminal is narrower than the art (~96 cols), fall back to a one-line title. Ship it as package data so the PyInstaller binary includes it.
- Linux interface: an **inline interactive CLI**, in the style of Claude Code (prompts, menus and a progress bar in the normal terminal flow, output stays in scrollback). **Not** a full-screen TUI like btop or opencode.
- Flow: pick a PC → pick a game → go.
- Turn rsync progress into a progress bar with percent, speed and time left.
- Show errors in plain language (e.g. "Can't log in to that PC", "Not enough disk space").
- Re-running an interrupted transfer resumes it automatically.

## Project management: uv
Managed with **uv**: `pyproject.toml` + committed `uv.lock`.
- Runtime deps: `uv add …`; dev deps (pytest, pyinstaller): `uv add --dev …`.
- Run: `uv run mintadulesteam`, test: `uv run pytest`, build: `uv build`, binary: `uv run pyinstaller …`.
- Never use pip or a hand-made venv directly.

## Tests
Every feature ships with tests (pytest).
- Unit: VDF/ACF parsing (sample manifests as fixtures), manifest rewrite (`StateFlags` → 4, atomic write), rsync `progress2` parsing, network/CIDR helpers, reachability outcome classification, error → plain-language message mapping.
- Unit tests need no ssh or real steam: they use fake steam folders in `tmp_path` and local-to-local rsync (see `tests/conftest.py`). Always monkeypatch `steam.is_steam_running`, because the developer's real steam may be running.
- Integration (`uv run pytest -m integration`): starts a throwaway unprivileged `sshd` on 127.0.0.1 (no root, no docker), runs real pull and push + verify against fake Steam libraries. Never scan or touch the developer's real Steam: give remote roots explicitly, and use `SshTarget.extra_opts` to keep known_hosts in the temp dir.

## Releases
- Primary: a standalone Linux binary built with **PyInstaller** (onefile, Python bundled, user needs nothing installed), like yt-dlp's `yt-dlp_linux`.
- Ship **one** main download (the binary). No zipapp unless asked for.
- Also installable for technical users via `uv tool install`.
- Build with `./scripts/build-release.sh` → `dist/mintadulesteam-linux-<arch>` + `.sha256`. For real releases use `--container` (python:3.12-slim-bullseye, glibc 2.31, via podman or docker) to avoid `GLIBC_x.xx not found` on older distros; a build on a rolling distro only runs on equally new distros.
- The same PyInstaller path will produce the Windows `.exe` later. Nuitka is the alternative if startup time or size becomes a problem.

## Docs
- `README.md` (english) and `README.id.md` (bahasa indonesia) are for gamers and mirror each other, linked at the top. Structure: brief "whats this" + name meaning, **install** (1. recommended method = release binary, 2. python method = `uv tool install`), **usage** with the steps in a code block, then "good to know". Keep both in sync. Both start with an `[!IMPORTANT]` privacy note: no account access, no login/passwords/tokens, no internet; it only reads steam's local manifest files and copies files between the user's own pcs. The same note is printed under the banner (`ui.PRIVACY_NOTE`) and detailed in the "privacy" section of `TECHNICAL.md` (exact files read/written, network use). Keep all three in sync and keep the claim true: never add telemetry, network calls beyond the two pcs, or reads of steam login/config data.
- `TECHNICAL.md` explains all of the tech (layout, rsync/ssh flags, copy order, integrity, failure protocol, file locations, ui rules, dev, releases).
- Both are written in the maintainer's tone: casual, **all lowercase**, and **no apostrophes** (write "thats", "dont", "youre"). Code, paths and commands keep their real case.
- When behaviour changes, update `TECHNICAL.md` (and `README.md` if users notice) in the same commit.

## Demos (vhs)
- Three gifs in `docs/demo/`, embedded in the README: `overview.gif` (header), `install.gif` (installation), `usage.gif` (usage). Tapes live in `demo/*.tape`; shared settings in `demo/common.tape`.
- Rules: theme **"Gruvbox Light"**, `PlaybackSpeed 2.0`, each gif **15s max** after the speed-up (check with `ffprobe`).
- `demo/env.sh` builds a fake gamer pc (`HOME=/tmp/gamer`) and a fake "desktop-rumah" (a throwaway sshd on 127.0.0.1:22444 with its own `HOME`), with made-up game names. It never touches the real steam or `~/.ssh`. A demo-only `rsync` wrapper adds `--bwlimit` so the progress bar is visible.
- Rebuild: `./scripts/build-release.sh` first (tapes run the dist binary), then `vhs demo/<name>.tape`.
- vhs gotchas: `Wait /regex/` matches the **cursor line**, and `Wait+Screen` is unreliable on tall screens, so wait for the prompt line (e.g. `/recheck\?/`, `/gamer@pc/`). Paths in `Output`/`Screenshot` must be quoted or relative.
