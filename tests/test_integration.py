"""Real ssh + rsync against a throwaway, unprivileged sshd on 127.0.0.1.

Run with:  uv run pytest -m integration
Needs an `sshd` binary (no root, no docker). The remote "pc" is this machine as
the same user; remote steam roots are given explicitly so your real steam is
never scanned or touched.
"""

import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from mintadulesteam import engine, health, job as jobmod, net, paths, steam, transfer, vdf
from mintadulesteam.host import LocalHost, RemoteHost, SshTarget

from conftest import add_game

pytestmark = pytest.mark.integration

SSHD = next((p for p in ("/usr/sbin/sshd", "/usr/bin/sshd") if Path(p).exists()), shutil.which("sshd"))


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def sshd(tmp_path, fake_home):
    if not SSHD:
        pytest.skip("no sshd binary")
    d = tmp_path / "sshd"
    d.mkdir()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(d / "hostkey")], check=True)
    key = paths.ssh_key()
    key.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    (d / "authorized_keys").write_text(Path(f"{key}.pub").read_text())
    (d / "authorized_keys").chmod(0o600)
    port = _free_port()
    (d / "sshd_config").write_text(f"""Port {port}
ListenAddress 127.0.0.1
HostKey {d}/hostkey
AuthorizedKeysFile {d}/authorized_keys
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
PidFile {d}/sshd.pid
StrictModes no
""")
    proc = subprocess.Popen([SSHD, "-D", "-f", str(d / "sshd_config"), "-E", str(d / "log")])
    for _ in range(50):
        if net.check_reach("127.0.0.1", port, timeout=0.2).status is net.Reach.OK:
            break
        time.sleep(0.1)
    import getpass
    target = SshTarget("127.0.0.1", getpass.getuser(), port,
                       extra_opts=["-o", f"UserKnownHostsFile={d}/known_hosts"])
    remote = RemoteHost(target, "testpc")
    yield remote
    remote.close()
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture(autouse=True)
def no_steam_running(monkeypatch):
    monkeypatch.setattr(steam, "is_steam_running", lambda host: False)


def _setup(tmp_path):
    remote_root = tmp_path / "remote/Steam"
    local_root = tmp_path / "local/Steam"
    add_game(remote_root, "10", "Space Game", "Space Game", files={"bin/game": b"g" * 4096, "data/x.pak": b"p" * 9999}, buildid="7")
    (local_root / "steamapps").mkdir(parents=True)
    return remote_root, local_root


def _plans(src, dst):
    return [engine.Plan(g, *reversed(steam.compare(g, dst))) for g in src.copyable_games()]


def test_remote_checks(sshd, tmp_path):
    remote_root, _ = _setup(tmp_path)
    assert health.remote_login(sshd)[0]
    assert health.remote_has(sshd, "rsync")
    root = steam.check_custom_path(sshd, str(remote_root))
    assert root and root.path == str(remote_root)
    inst = steam.scan(sshd, [root])
    assert [g.name for g in inst.copyable_games()] == ["Space Game"]


@pytest.mark.parametrize("mode", ["receive", "send"])
def test_pull_and_push_with_verify(sshd, tmp_path, mode):
    remote_root, local_root = _setup(tmp_path)
    local = LocalHost()
    if mode == "send":  # game lives locally, goes to the remote
        remote_root, local_root = local_root, remote_root
    rinst = steam.scan(sshd, [steam.SteamRoot(str(remote_root), "custom")])
    linst = steam.scan(local, [steam.SteamRoot(str(local_root), "custom")])
    src_host, src, dst_host, dst = (sshd, rinst, local, linst) if mode == "receive" else (local, linst, sshd, rinst)

    plans = _plans(src, dst)
    lib = dst.libraries[0]
    job = engine.make_job(mode, "testpc", lib, plans)

    class Rec:
        def __init__(self): self.pct = []
        def game_start(self, *a): pass
        def progress(self, p): self.pct.append(p.percent)
        def retrying(self, *a): pass
        def reconnected(self): pass
        def game_done(self, *a): pass
        def game_failed(self, *a): pass
        def wait_for_steam_closed(self, h): return True

    rec = Rec()
    done = engine.run(src_host, dst_host, lib, plans, job, rec, "testpc")
    assert len(done) == 1 and rec.pct and rec.pct[-1] == 100
    dst_root = local_root if mode == "receive" else remote_root
    assert (dst_root / "steamapps/common/Space Game/data/x.pak").read_bytes() == b"p" * 9999
    app = vdf.loads((dst_root / "steamapps/appmanifest_10.acf").read_text())["AppState"]
    assert app["StateFlags"] == "4"
    assert jobmod.load() is None

    ok, diff = transfer.verify(src_host, plans[0].game.files_dir, dst_host, lib.common_dir("Space Game"))
    assert ok and diff == []
