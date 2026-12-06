# demo environment for the vhs tapes. source it, dont run it.
#   fake "this pc"       HOME=/tmp/gamer
#   fake "desktop-rumah" a throwaway sshd on 127.0.0.1:22444 whose HOME is /tmp/mds-remote
# your real steam and ~/.ssh are never touched.

DEMO_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
D=/tmp/mds-demo
LOCAL_HOME=/tmp/gamer
REMOTE_HOME=/tmp/mds-remote
REAL_RSYNC="$(command -v rsync)"
REAL_USER="$(id -un)"

[ -f "$D/sshd.pid" ] && kill "$(cat "$D/sshd.pid")" 2>/dev/null
rm -rf "$D" "$LOCAL_HOME" "$REMOTE_HOME"
mkdir -p "$D/bin" "$LOCAL_HOME/.ssh" "$LOCAL_HOME/.local/bin" "$LOCAL_HOME/Downloads" "$LOCAL_HOME/.config/mintadulesteam"

# rsync wrapper: same rsync, just slower so the progress bar is visible
cat > "$D/bin/rsync" <<W
#!/bin/sh
exec "$REAL_RSYNC" --bwlimit=180m "\$@"
W
chmod +x "$D/bin/rsync"

game() { # root appid name installdir buildid megabytes
    local sa="$1/steamapps"; mkdir -p "$sa/common/$4"
    head -c "$(( $6 * 1000000 ))" /dev/urandom > "$sa/common/$4/data.pak"
    printf '"AppState"\n{\n"appid" "%s"\n"name" "%s"\n"StateFlags" "4"\n"installdir" "%s"\n"SizeOnDisk" "%s"\n"buildid" "%s"\n}\n' \
        "$2" "$3" "$4" "$(( $6 * 1000000 ))" "$5" > "$sa/appmanifest_$2.acf"
}

R="$REMOTE_HOME/.local/share/Steam"
game "$R" 9001 "Hollow Drift"   "Hollow Drift"   300 520
game "$R" 9002 "Neon Kopi"      "Neon Kopi"      210 260
game "$R" 9003 "Pixel Ojek"     "Pixel Ojek"     55  90
game "$R" 9004 "Tiny Tani"      "Tiny Tani"      12  3
game "$R" 9005 "Rumah Hantu 2"  "Rumah Hantu 2"  80  180

L="$LOCAL_HOME/.local/share/Steam"
game "$L" 9004 "Tiny Tani" "Tiny Tani" 12 3          # same version -> greyed out
game "$L" 9002 "Neon Kopi" "Neon Kopi" 190 200       # older version -> only changes
cp "$R/steamapps/common/Tiny Tani/data.pak" "$L/steamapps/common/Tiny Tani/data.pak"

# throwaway sshd
ssh-keygen -q -t ed25519 -N "" -f "$D/hostkey"
ssh-keygen -q -t ed25519 -N "" -C mintadulesteam -f "$LOCAL_HOME/.ssh/mintadulesteam_ed25519"
cp "$LOCAL_HOME/.ssh/mintadulesteam_ed25519.pub" "$D/authorized_keys"; chmod 600 "$D/authorized_keys"
cat > "$D/sshd_config" <<C
Port 22444
ListenAddress 127.0.0.1
HostKey $D/hostkey
AuthorizedKeysFile $D/authorized_keys
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
StrictModes no
PidFile $D/sshd.pid
SetEnv PATH=$D/bin:/usr/local/bin:/usr/bin:/bin
ForceCommand env HOME=$REMOTE_HOME sh -c "\$SSH_ORIGINAL_COMMAND"
C
/usr/bin/sshd -f "$D/sshd_config" -E "$D/sshd.log"

cat > "$LOCAL_HOME/.config/mintadulesteam/hosts.toml" <<H
[hosts.desktop-rumah]
address = "127.0.0.1"
user = "$REAL_USER"
port = 22444
H

# install tape starts from a download; the others start already installed
if [ -n "${DEMO_FRESH_INSTALL:-}" ]; then
    cp "$DEMO_REPO/dist/mintadulesteam-linux-x86_64" "$LOCAL_HOME/Downloads/"
    chmod -x "$LOCAL_HOME/Downloads/mintadulesteam-linux-x86_64"
else
    cp "$DEMO_REPO/dist/mintadulesteam-linux-x86_64" "$LOCAL_HOME/.local/bin/mintadulesteam"
fi

export HOME="$LOCAL_HOME"
export XDG_CONFIG_HOME="$HOME/.config" XDG_STATE_HOME="$HOME/.local/state" XDG_CACHE_HOME="$HOME/.cache"
export PATH="$D/bin:$HOME/.local/bin:$PATH"
export MINTADULESTEAM_SSH_EXTRA="-o UserKnownHostsFile=$D/known_hosts"
export PS1='\[\e[1m\]gamer@pc\[\e[0m\] \w $ '
cd "$HOME"
