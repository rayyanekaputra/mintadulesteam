"""Copying one game with rsync: command, progress, sanity check, deep verify.

rsync settings are hardcoded on purpose; users never tune them.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from dataclasses import dataclass
from typing import Callable

from .host import Host, RemoteHost, debug

BASE_FLAGS = ["-a", "-s", "--partial", "--info=progress2", "--no-inc-recursive", "--no-human-readable"]

# rsync exit codes worth retrying (connection trouble)
RETRYABLE = {5, 10, 12, 30, 35, 255}


@dataclass
class Progress:
    bytes_done: int
    percent: int
    speed: str  # as rsync prints it, e.g. "98.76MB/s"
    eta: str    # "0:01:23"

    @property
    def speed_bps(self) -> float:
        m = re.match(r"([\d.,]+)([kKMGT]?)B/s", self.speed)
        if not m:
            return 0.0
        return float(m.group(1).replace(",", "")) * _UNIT[m.group(2).upper()]


_PROG_RE = re.compile(r"^\s*([\d.,]+)([KMGTP]?)B?\s+(\d+)%\s+(\S+/s)\s+(\d+:\d{2}:\d{2})")
_UNIT = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4, "P": 1024**5}


def parse_progress(line: str) -> Progress | None:
    m = _PROG_RE.match(line)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    return Progress(int(num * _UNIT[m.group(2)]), int(m.group(3)), m.group(4), m.group(5))


def _remote_of(src: Host, dst: Host) -> RemoteHost | None:
    if isinstance(src, RemoteHost):
        return src
    if isinstance(dst, RemoteHost):
        return dst
    return None


def rsync_argv(src: Host, src_dir: str, dst: Host, dst_dir: str, extra: list[str] | None = None) -> list[str]:
    argv = ["rsync", *BASE_FLAGS, *(extra or [])]
    remote = _remote_of(src, dst)
    if remote:
        argv += ["-e", remote.target.rsync_shell()]
    argv += [src.rsync_path(src_dir.rstrip("/") + "/"), dst.rsync_path(dst_dir.rstrip("/") + "/")]
    return argv


@dataclass
class RsyncResult:
    code: int
    stderr: str

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def retryable(self) -> bool:
        return self.code in RETRYABLE


class Cancelled(Exception):
    pass


def run_rsync(argv: list[str], on_progress: Callable[[Progress], None] | None = None) -> RsyncResult:
    debug(argv)
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    buf = b""
    try:
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            parts = re.split(rb"[\r\n]", buf)
            buf = parts.pop()
            for raw in parts:
                p = parse_progress(raw.decode("utf-8", "replace"))
                if p and on_progress:
                    on_progress(p)
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        return RsyncResult(proc.wait(), err)
    except KeyboardInterrupt:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        raise Cancelled()


def mkdir(host: Host, path: str) -> None:
    r = host.run(["mkdir", "-p", path])
    if r.returncode != 0:
        raise OSError(r.stderr.strip() or f"couldn't create {path}")


# ---------- sanity check: same file count and total size ----------

STATS_SCRIPT = 'find "$1" -type f -printf "%s\\n" 2>/dev/null | awk \'{n++; s+=$1} END {printf "%d %d\\n", n, s}\''


def dir_stats(host: Host, path: str) -> tuple[int, int] | None:
    r = host.run(["sh", "-c", STATS_SCRIPT, "sh", path], timeout=600)
    try:
        n, s = r.stdout.split()
        return int(n), int(s)
    except ValueError:
        return None


def same_stats(src: Host, src_dir: str, dst: Host, dst_dir: str) -> bool:
    """Cheap check that every source file is on the target with the same size + mtime.

    A dry-run rsync without --checksum only stats files, so it's fast. Extra files
    on the target (left over from an older version, or saves) are ignored on purpose.
    """
    argv = rsync_argv(src, src_dir, dst, dst_dir, extra=["--dry-run", "--out-format=%n"])
    argv = [a for a in argv if a != "--info=progress2"]
    debug(argv)
    r = subprocess.run(argv, capture_output=True, text=True)
    return r.returncode == 0 and parse_verify_output(r.stdout) == []


# ---------- deep verify (optional, slow) ----------

def verify_argv(src: Host, src_dir: str, dst: Host, dst_dir: str) -> list[str]:
    argv = rsync_argv(src, src_dir, dst, dst_dir, extra=["--checksum", "--dry-run", "--out-format=%n"])
    return [a for a in argv if a != "--info=progress2"]


def parse_verify_output(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.strip() and not l.endswith("/")]


def verify(src: Host, src_dir: str, dst: Host, dst_dir: str) -> tuple[bool, list[str]]:
    """Returns (rsync_ok, files_that_differ)."""
    argv = verify_argv(src, src_dir, dst, dst_dir)
    debug(argv)
    r = subprocess.run(argv, capture_output=True, text=True)
    return r.returncode == 0, parse_verify_output(r.stdout)


def recopy_files(src: Host, src_dir: str, dst: Host, dst_dir: str, files: list[str]) -> RsyncResult:
    """Re-copy just these relative files (after a failed verify)."""
    listing = "\n".join(files) + "\n"
    argv = rsync_argv(src, src_dir, dst, dst_dir, extra=["--checksum", "--files-from=-"])
    debug(argv)
    r = subprocess.run(argv, input=listing, capture_output=True, text=True)
    return RsyncResult(r.returncode, r.stderr)


def shell_preview(argv: list[str]) -> str:
    return shlex.join(argv)
