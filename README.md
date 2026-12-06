# mintadulesteam

**minta dong steam**: copy installed steam games between linux pcs over your network, so the other pc doesn't have to redownload them.

It runs on one pc. The other pc only needs `sshd` and `rsync`, and the app helps you set those up.

- receive games from another pc, or send yours to it
- works with native steam and flatpak steam, in any combination
- resumes after a dropped connection, and never leaves a half-installed game behind
- optional deep integrity check after copying

## use it

Download `mintadulesteam-linux-x86_64` from the releases, then:

```sh
chmod +x mintadulesteam-linux-x86_64
./mintadulesteam-linux-x86_64
```

On the **other** pc, run it once and pick **make this pc reachable**. It turns on ssh, opens the firewall and shows the address to type on the first pc.

With uv: `uv tool install git+<repo-url>`, then run `mintadulesteam`.

## develop

```sh
uv run mintadulesteam              # run
uv run pytest                      # unit tests
uv run pytest -m integration       # real ssh + rsync against a throwaway local sshd (no root)
./scripts/build-release.sh         # standalone binary in dist/
./scripts/build-release.sh --container   # same, built on old glibc (needs podman or docker)
```

Dev-only env vars: `MINTADULESTEAM_DEBUG=1` prints every command it runs; `MINTADULESTEAM_SSH_EXTRA` appends ssh options.

The design and rules live in [AGENTS.md](AGENTS.md).
