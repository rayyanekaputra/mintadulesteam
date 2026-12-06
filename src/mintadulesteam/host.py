"""A PC we run commands on: this one (LocalHost) or another one over ssh (RemoteHost).

Pull and push are the same code with source and target swapped, so everything
that touches a PC goes through this interface.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

DEBUG = bool(os.environ.get("MINTADULESTEAM_DEBUG"))

# fast ciphers first; still falls back to common ones if the server lacks them
CIPHERS = "aes128-gcm@openssh.com,aes256-gcm@openssh.com,chacha20-poly1305@openssh.com,aes128-ctr,aes256-ctr"


def debug(cmd: list[str] | str) -> None:
    if DEBUG:
        text = cmd if isinstance(cmd, str) else shlex.join(cmd)
        print(f"\033[2m$ {text}\033[0m", file=sys.stderr)


def control_dir() -> str:
    """Folder for ssh's shared-connection sockets. Unix sockets max out around
    104 chars, so fall back to a short /tmp folder if the cache path is long."""
    d = paths.cache_dir()
    if len(str(d)) + 44 > 100:
        d = Path(tempfile.gettempdir()) / f"mds-{os.getuid()}"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return str(d)


@dataclass
class SshTarget:
    address: str
    user: str
    port: int = 22
    extra_opts: list[str] = field(default_factory=list)  # tests only

    @property
    def dest(self) -> str:
        return f"{self.user}@{self.address}" if self.user else self.address

    def ssh_options(self, batch: bool = True) -> list[str]:
        cm_dir = control_dir()
        opts = [
            "-p", str(self.port),
            "-o", "ConnectTimeout=8",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"Ciphers={CIPHERS}",
            "-o", "ControlMaster=auto",
            "-o", f"ControlPath={cm_dir}/cm-%C",
            "-o", "ControlPersist=120",
        ]
        if batch:
            opts += ["-o", "BatchMode=yes"]
        key = paths.ssh_key()
        if key.exists():
            opts += ["-i", str(key)]
        env_extra = shlex.split(os.environ.get("MINTADULESTEAM_SSH_EXTRA", ""))
        return opts + self.extra_opts + env_extra

    def rsync_shell(self) -> str:
        """Value for rsync's -e option."""
        return shlex.join(["ssh", *self.ssh_options()])


class Host:
    is_remote: bool = False
    label: str = "this pc"

    def run(self, argv: list[str], *, input: str | None = None, timeout: float | None = 60) -> subprocess.CompletedProcess:
        raise NotImplementedError

    def sh(self, script: str, *, input: str | None = None, timeout: float | None = 60) -> subprocess.CompletedProcess:
        """Run a POSIX shell script on the host."""
        return self.run(["sh", "-c", script], input=input, timeout=timeout)

    def rsync_path(self, path: str) -> str:
        """How rsync should address `path` on this host."""
        raise NotImplementedError

    def write_file_atomic(self, path: str, content: str) -> None:
        tmp = f"{path}.mintadulesteam.tmp"
        script = f"cat > {shlex.quote(tmp)} && mv -f {shlex.quote(tmp)} {shlex.quote(path)}"
        r = self.sh(script, input=content)
        if r.returncode != 0:
            raise OSError(r.stderr.strip() or f"couldn't write {path}")

    def read_file(self, path: str) -> str | None:
        r = self.run(["cat", path])
        return r.stdout if r.returncode == 0 else None

    def remove_file(self, path: str) -> None:
        self.run(["rm", "-f", path])


class LocalHost(Host):
    is_remote = False
    label = "this pc"

    def run(self, argv, *, input=None, timeout=60):
        debug(argv)
        return subprocess.run(argv, input=input, capture_output=True, text=True, timeout=timeout)

    def rsync_path(self, path: str) -> str:
        return path


@dataclass
class RemoteHost(Host):
    target: SshTarget
    name: str = ""
    is_remote: bool = field(default=True, init=False)

    @property
    def label(self) -> str:  # type: ignore[override]
        return self.name or self.target.address

    def ssh_argv(self, remote_cmd: str, batch: bool = True) -> list[str]:
        return ["ssh", *self.target.ssh_options(batch=batch), self.target.dest, remote_cmd]

    def run(self, argv, *, input=None, timeout=60):
        cmd = self.ssh_argv(shlex.join(argv))
        debug(cmd)
        return subprocess.run(cmd, input=input, capture_output=True, text=True, timeout=timeout)

    def rsync_path(self, path: str) -> str:
        return f"{self.target.dest}:{path}"

    def close(self) -> None:
        """Close the shared ssh connection (ControlMaster)."""
        subprocess.run(
            ["ssh", *self.target.ssh_options(), "-O", "exit", self.target.dest],
            capture_output=True, text=True,
        )
