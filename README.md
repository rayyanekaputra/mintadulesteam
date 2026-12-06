# mintadulesteam

![overview](docs/demo/overview.gif)

[baca dalam bahasa indonesia](README.id.md)

> [!IMPORTANT]
> **we dont touch your steam account.** no login, no passwords, no tokens, nothing goes to the internet. the app only reads steams local game list files (game name, size, version) so it knows what to copy, then copies your game files between your own two pcs over your network. thats all.
>
> if youre paranoid, get this repo checked by an agent. im using claude.

## whats this

copy your installed steam games from one linux pc to another over your network. no redownload. steam backup is ass, so this does it the rsync way with a simple interactive ui. works with native and flatpak steam.

the name comes from the makassar dialect **"minta dule"**, which is **"minta dulu"** in bahasa. basically "lemme have it first" lol.

## install

![install](docs/demo/install.gif)

### 1. recommended method

download `mintadulesteam-linux-x86_64` from the releases page, then:

```sh
chmod +x mintadulesteam-linux-x86_64
mkdir -p ~/.local/bin
mv mintadulesteam-linux-x86_64 ~/.local/bin/mintadulesteam
mintadulesteam
```

no python needed, everything is inside.

### 2. python method

needs [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+<repo-url>
mintadulesteam
```

both pcs also need `rsync` and `ssh`. dont worry, the app checks this every time it starts and gives you the exact install command (or installs it for you).

## usage

![usage](docs/demo/usage.gif)

you need two pcs on the same network. one has the game, one wants it.

```text
on the other pc (only once)
  1. run mintadulesteam
  2. pick "make this pc reachable"
  3. note the pc name, address and username it shows

on your pc
  1. run mintadulesteam
  2. pick "get games from another pc" (receive) or "send games to another pc" (send)
  3. type the other pc address + username (first time only, it gets saved)
  4. type that pcs password once (first time only)
  5. pick games: space to select, type to search, enter to go
  6. pick where they go (only asked if you have more than one steam folder)
  7. wait for the progress bar
  8. recheck the integrity? optional and slower, say no if you trust it
  9. open steam and play
```

### good to know

- close steam on the pc thats receiving games
- steam deck: switch to desktop mode, and run `passwd` once since the `deck` user has no password by default
- wifi dropped? it retries 3 times. still failed? just run it again and pick "continue it"
- older version already installed? only the changes get sent
- same version already installed? its greyed out, nothing to copy
- a half copied game never shows up in steam, so nothing breaks
- steam might do a quick check on first launch. thats normal

---

nerdy stuff: [TECHNICAL.md](TECHNICAL.md). created by rayyanekaputra and opus 5.5.
