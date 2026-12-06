"""Engine tests: copy between two fake steam installs on this machine."""

import pytest

from mintadulesteam import engine, job as jobmod, steam, transfer, vdf
from mintadulesteam.host import LocalHost

from conftest import add_game


class Rec:
    def __init__(self, steam_closes=True):
        self.events = []
        self.steam_closes = steam_closes

    def game_start(self, i, n, game, updating): self.events.append(("start", game.appid, updating))
    def progress(self, p): pass
    def retrying(self, attempt, total, delay, reason): self.events.append(("retry", attempt))
    def reconnected(self): self.events.append(("reconnected",))
    def game_done(self, game, seconds, sent): self.events.append(("done", game.appid))
    def game_failed(self, game, message): self.events.append(("failed", game.appid, message))
    def wait_for_steam_closed(self, host): return self.steam_closes


@pytest.fixture(autouse=True)
def no_steam_running(monkeypatch):
    monkeypatch.setattr(steam, "is_steam_running", lambda host: False)
    monkeypatch.setattr(engine, "_sleep", lambda s: None)


@pytest.fixture
def two_pcs(fake_home, tmp_path):
    src_root = tmp_path / "src/Steam"
    dst_root = tmp_path / "dst/Steam"
    add_game(src_root, "10", "Alpha", "Alpha", files={"a.bin": b"a" * 100, "d/b.bin": b"b" * 50}, buildid="200")
    add_game(src_root, "20", "Beta", "Beta", files={"x": b"newer"}, buildid="300")
    add_game(dst_root, "20", "Beta", "Beta", files={"x": b"old", "stale": b"s"}, buildid="100")
    host = LocalHost()

    def scan(root):
        return steam.scan(host, [steam.SteamRoot(str(root), "native")])

    return host, scan, src_root, dst_root


def _plans(src_inst, dst_inst):
    out = []
    for g in src_inst.copyable_games():
        st, other = steam.compare(g, dst_inst)
        out.append(engine.Plan(g, other, st))
    return out


def test_copy_new_and_update(two_pcs):
    host, scan, src_root, dst_root = two_pcs
    src, dst = scan(src_root), scan(dst_root)
    plans = _plans(src, dst)
    assert [p.status for p in plans] == [steam.Status.NEW, steam.Status.OLDER_THERE]
    lib = dst.libraries[0]
    job = engine.make_job("receive", "pc", lib, plans)
    rec = Rec()
    done = engine.run(host, host, lib, plans, job, rec, "pc")
    assert len(done) == 2
    assert ("start", "20", True) in rec.events
    assert (dst_root / "steamapps/common/Alpha/d/b.bin").read_bytes() == b"b" * 50
    assert (dst_root / "steamapps/common/Beta/x").read_bytes() == b"newer"
    for appid, build in (("10", "200"), ("20", "300")):
        app = vdf.loads((dst_root / f"steamapps/appmanifest_{appid}.acf").read_text())["AppState"]
        assert app["StateFlags"] == "4" and app["buildid"] == build
    assert jobmod.load() is None  # finished jobs are cleared
    after = scan(dst_root)
    assert all(steam.compare(g, after)[0] is steam.Status.SAME for g in src.copyable_games())


def test_network_failure_retries_then_resumable(two_pcs, monkeypatch):
    host, scan, src_root, dst_root = two_pcs
    src, dst = scan(src_root), scan(dst_root)
    plans = _plans(src, dst)
    lib = dst.libraries[0]
    job = engine.make_job("receive", "pc", lib, plans)
    real = transfer.run_rsync
    calls = {"n": 0}

    def flaky(argv, cb=None):
        calls["n"] += 1
        if "Beta" in argv[-1]:
            return transfer.RsyncResult(255, "ssh: connect to host pc port 22: Connection timed out")
        return real(argv, cb)

    monkeypatch.setattr(transfer, "run_rsync", flaky)
    rec = Rec()
    with pytest.raises(engine.StopBatch) as ei:
        engine.run(host, host, lib, plans, job, rec, "pc")
    assert "after 3 tries" in ei.value.message
    assert [e for e in rec.events if e[0] == "retry"] == [("retry", 1), ("retry", 2), ("retry", 3)]

    # alpha registered, beta's old manifest stashed so steam won't launch a half-updated game
    assert (dst_root / "steamapps/appmanifest_10.acf").exists()
    assert not (dst_root / "steamapps/appmanifest_20.acf").exists()
    saved = jobmod.load()
    beta = next(g for g in saved.games if g.appid == "20")
    assert beta.status == jobmod.FAILED and beta.stashed_manifest

    # resume: rescan (beta now looks "new" on the target) and continue
    monkeypatch.setattr(transfer, "run_rsync", real)
    dst2 = scan(dst_root)
    plans2 = _plans(src, dst2)
    rec2 = Rec()
    engine.run(host, host, dst2.libraries[0], plans2, saved, rec2, "pc")
    assert ("start", "20", True) in rec2.events and ("start", "10", False) not in rec2.events
    app = vdf.loads((dst_root / "steamapps/appmanifest_20.acf").read_text())["AppState"]
    assert app["buildid"] == "300"


def test_discard_restores_and_cleans(two_pcs, monkeypatch):
    host, scan, src_root, dst_root = two_pcs
    src, dst = scan(src_root), scan(dst_root)
    plans = _plans(src, dst)
    lib = dst.libraries[0]
    job = engine.make_job("receive", "pc", lib, plans)
    monkeypatch.setattr(transfer, "run_rsync", lambda argv, cb=None: transfer.RsyncResult(11, "rsync: write failed: No space left on device (28)"))
    with pytest.raises(engine.StopBatch) as ei:
        engine.run(host, host, lib, plans, job, Rec(), "pc")
    assert "not enough disk space" in ei.value.message
    assert (dst_root / "steamapps/common/Alpha").exists()  # created, empty

    engine.discard(jobmod.load(), host, lib)
    assert not (dst_root / "steamapps/common/Alpha").exists()
    assert jobmod.load() is None


def test_discard_never_deletes_existing_game(two_pcs, monkeypatch):
    host, scan, src_root, dst_root = two_pcs
    src, dst = scan(src_root), scan(dst_root)
    plans = [p for p in _plans(src, dst) if p.game.appid == "20"]
    lib = dst.libraries[0]
    job = engine.make_job("receive", "pc", lib, plans)
    monkeypatch.setattr(transfer, "run_rsync", lambda argv, cb=None: transfer.RsyncResult(23, "some error"))
    with pytest.raises(engine.StopBatch):
        engine.run(host, host, lib, plans, job, Rec(), "pc")
    engine.discard(jobmod.load(), host, lib)
    assert (dst_root / "steamapps/common/Beta/x").exists()
    app = vdf.loads((dst_root / "steamapps/appmanifest_20.acf").read_text())["AppState"]
    assert app["buildid"] == "100"  # old manifest restored


def test_steam_running_holds_manifest(two_pcs, monkeypatch):
    host, scan, src_root, dst_root = two_pcs
    src, dst = scan(src_root), scan(dst_root)
    plans = [p for p in _plans(src, dst) if p.game.appid == "10"]
    lib = dst.libraries[0]
    monkeypatch.setattr(steam, "is_steam_running", lambda h: True)
    with pytest.raises(engine.StopBatch) as ei:
        engine.run(host, host, lib, plans, engine.make_job("receive", "pc", lib, plans), Rec(steam_closes=False), "pc")
    assert "wasn't registered" in ei.value.message
    assert (dst_root / "steamapps/common/Alpha/a.bin").exists()
    assert not (dst_root / "steamapps/appmanifest_10.acf").exists()
