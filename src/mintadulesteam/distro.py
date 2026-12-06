"""Which distro we're on, and the exact commands to install/enable things there."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Distro:
    id: str
    family: str  # arch | debian | fedora | suse | steamos | unknown
    pretty: str


def parse_os_release(text: str) -> Distro:
    kv = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip().strip('"')
    did = kv.get("ID", "").lower()
    like = kv.get("ID_LIKE", "").lower().split()
    ids = [did, *like]
    if did == "steamos":
        fam = "steamos"
    elif any(i in ("arch", "archlinux") for i in ids):
        fam = "arch"
    elif any(i in ("debian", "ubuntu") for i in ids):
        fam = "debian"
    elif any(i in ("fedora", "rhel", "centos") for i in ids):
        fam = "fedora"
    elif any(i.startswith(("suse", "opensuse")) for i in ids):
        fam = "suse"
    else:
        fam = "unknown"
    return Distro(did or "linux", fam, kv.get("PRETTY_NAME", did or "linux"))


def detect(os_release: str | None = None) -> Distro:
    if os_release is None:
        try:
            os_release = Path("/etc/os-release").read_text()
        except OSError:
            os_release = ""
    return parse_os_release(os_release)


# logical package -> name per family
PACKAGES = {
    "rsync": {"arch": "rsync", "debian": "rsync", "fedora": "rsync", "suse": "rsync", "steamos": "rsync"},
    "ssh": {"arch": "openssh", "debian": "openssh-client", "fedora": "openssh-clients", "suse": "openssh", "steamos": "openssh"},
    "sshd": {"arch": "openssh", "debian": "openssh-server", "fedora": "openssh-server", "suse": "openssh", "steamos": "openssh"},
}

INSTALL = {
    "arch": "sudo pacman -S --needed {pkgs}",
    "steamos": "sudo pacman -S --needed {pkgs}",
    "debian": "sudo apt install -y {pkgs}",
    "fedora": "sudo dnf install -y {pkgs}",
    "suse": "sudo zypper install -y {pkgs}",
}


def install_command(d: Distro, *logical: str) -> str | None:
    if d.family not in INSTALL:
        return None
    pkgs = sorted({PACKAGES[l][d.family] for l in logical})
    return INSTALL[d.family].format(pkgs=" ".join(pkgs))


def sshd_service(d: Distro) -> str:
    return "ssh" if d.family == "debian" else "sshd"
