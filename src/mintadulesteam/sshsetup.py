"""Guided ssh setup: our own key on this pc, and 'make this pc reachable' on the other."""

from __future__ import annotations

import getpass
import shutil
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import distro, net, paths
from .host import SshTarget, debug


# ---------- this pc: key + copying it over ----------

def ensure_key() -> Path:
    key = paths.ssh_key()
    if not key.exists():
        key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        argv = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "mintadulesteam", "-f", str(key)]
        debug(argv)
        subprocess.run(argv, check=True, capture_output=True)
    return key


def copy_key(target: SshTarget) -> bool:
    """Interactive: the user types the other pc's password once."""
    key = ensure_key()
    argv = ["ssh-copy-id", "-i", f"{key}.pub", "-p", str(target.port),
            "-o", "StrictHostKeyChecking=accept-new", target.dest]
    debug(argv)
    return subprocess.run(argv).returncode == 0


# ---------- the other pc: make it reachable ----------

@dataclass
class ReachableStatus:
    sshd_installed: bool
    sshd_running: bool
    rsync_installed: bool
    firewall: str | None  # "ufw" | "firewalld" | None


def _active(unit: str) -> bool:
    r = subprocess.run(["systemctl", "is-active", "--quiet", unit], capture_output=True)
    return r.returncode == 0


def sshd_path() -> str | None:
    for p in ("/usr/sbin/sshd", "/usr/bin/sshd", "/sbin/sshd"):
        if Path(p).exists():
            return p
    return shutil.which("sshd")


def reachable_status(d: distro.Distro) -> ReachableStatus:
    fw = "ufw" if _active("ufw") else "firewalld" if _active("firewalld") else None
    return ReachableStatus(
        sshd_installed=sshd_path() is not None,
        sshd_running=_active(distro.sshd_service(d)) or _active("sshd") or _active("ssh"),
        rsync_installed=shutil.which("rsync") is not None,
        firewall=fw,
    )


def fix_commands(d: distro.Distro, st: ReachableStatus) -> list[str]:
    """Shell commands (with sudo) that make this pc reachable."""
    cmds = []
    missing = [p for p, ok in (("sshd", st.sshd_installed), ("rsync", st.rsync_installed)) if not ok]
    if missing:
        c = distro.install_command(d, *missing)
        if c:
            cmds.append(c)
    if not st.sshd_running:
        cmds.append(f"sudo systemctl enable --now {distro.sshd_service(d)}")
    if st.firewall == "ufw":
        cmds.append("sudo ufw allow 22/tcp")
    elif st.firewall == "firewalld":
        cmds.append("sudo firewall-cmd --permanent --add-service=ssh && sudo firewall-cmd --reload")
    return cmds


def run_interactive(cmd: str) -> bool:
    debug(cmd)
    return subprocess.run(["sh", "-c", cmd]).returncode == 0


def this_pc_info() -> tuple[str, str, list[net.Iface]]:
    return socket.gethostname(), getpass.getuser(), net.interfaces()
