"""Health checks: local on every launch, remote on every connection."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass

from . import distro, net, steam
from .host import Host

OK, WARN, FAIL = "ok", "warn", "fail"


@dataclass
class Check:
    level: str
    text: str            # lowercase, user-facing
    fix: str | None = None


def _version(argv: list[str], pattern: str) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(pattern, r.stdout + r.stderr)
    return m.group(1) if m else ""


def rsync_check(d: distro.Distro) -> Check:
    if not shutil.which("rsync"):
        return Check(FAIL, "rsync not installed", distro.install_command(d, "rsync"))
    v = _version(["rsync", "--version"], r"version\s+v?([\d.]+)")
    return Check(OK, f"rsync {v}".strip())


def ssh_check(d: distro.Distro) -> Check:
    if not shutil.which("ssh"):
        return Check(FAIL, "ssh not installed", distro.install_command(d, "ssh"))
    v = _version(["ssh", "-V"], r"OpenSSH_([\w.]+)")
    return Check(OK, f"ssh (openssh {v})" if v else "ssh")


def network_check() -> Check:
    return Check(OK, "connected to a network") if net.interfaces() else Check(FAIL, "you're not connected to any network")


def human_size(n: int | None) -> str:
    if n is None:
        return "?"
    for unit, div in (("tb", 1000**4), ("gb", 1000**3), ("mb", 1000**2), ("kb", 1000)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n} b"


def human_speed(bps: float) -> str:
    return f"{human_size(int(bps))}/s" if bps else ""


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def steam_summary(inst: steam.SteamInstall, root: steam.SteamRoot) -> str:
    libs = [l for l in inst.libraries if l.root == root]
    games = [g for g in inst.copyable_games() if g.library.root == root]
    nl, ng = len(libs), len(games)
    return f"{nl} librar{'y' if nl == 1 else 'ies'}, {ng} game{'' if ng == 1 else 's'}"


def remote_login(host: Host) -> tuple[bool, str]:
    """Can we log in without a password? Returns (ok, stderr)."""
    try:
        r = host.run(["true"], timeout=20)
    except subprocess.TimeoutExpired:
        return False, "connection timed out"
    return r.returncode == 0, r.stderr


def remote_has(host: Host, cmd: str) -> bool:
    r = host.run(["sh", "-c", f"command -v {cmd} >/dev/null 2>&1"])
    return r.returncode == 0


def remote_distro(host: Host) -> distro.Distro:
    text = host.read_file("/etc/os-release") or ""
    return distro.parse_os_release(text)
