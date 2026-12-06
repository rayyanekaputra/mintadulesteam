from mintadulesteam import transfer
from mintadulesteam.host import LocalHost, RemoteHost, SshTarget


def test_parse_progress():
    p = transfer.parse_progress("     52,828,094  45%   98.76MB/s    0:01:23 (xfr#12, to-chk=34/100)")
    assert p == transfer.Progress(52828094, 45, "98.76MB/s", "0:01:23")
    p = transfer.parse_progress("           5000B 100%    0B/s    0:00:00 (xfr#1, to-chk=0/2)")
    assert p and p.bytes_done == 5000 and p.percent == 100
    assert transfer.parse_progress("  1  1%  652173913B/s  0:00:01").speed_bps == 652173913
    assert transfer.parse_progress("  1  1%  98.76MB/s  0:00:01").speed_bps == 98.76 * 1024**2
    assert transfer.parse_progress("sending incremental file list") is None


def test_rsync_argv_pull(fake_home):
    remote = RemoteHost(SshTarget("192.168.1.20", "deck", 2222), "deck")
    argv = transfer.rsync_argv(remote, "/a/common/Game", LocalHost(), "/b/common/Game")
    assert argv[:2] == ["rsync", "-a"]
    assert "--partial" in argv and "-z" not in argv
    e = argv[argv.index("-e") + 1]
    assert "-p 2222" in e and "BatchMode=yes" in e and "ControlMaster=auto" in e
    assert argv[-2:] == ["deck@192.168.1.20:/a/common/Game/", "/b/common/Game/"]


def test_rsync_argv_push(fake_home):
    remote = RemoteHost(SshTarget("pc", "me"), "pc")
    argv = transfer.rsync_argv(LocalHost(), "/a/x/", remote, "/b/x")
    assert argv[-2:] == ["/a/x/", "me@pc:/b/x/"]


def test_local_copy_progress_stats_verify(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    (src / "sub").mkdir(parents=True)
    (src / "a.bin").write_bytes(b"a" * 5000)
    (src / "sub/b.bin").write_bytes(b"b" * 3000)
    host = LocalHost()
    seen = []
    r = transfer.run_rsync(transfer.rsync_argv(host, str(src), host, str(dst)), seen.append)
    assert r.ok, r.stderr
    assert seen and seen[-1].percent == 100
    assert transfer.dir_stats(host, str(dst)) == (2, 8000)
    assert transfer.same_stats(host, str(src), host, str(dst))

    ok, diff = transfer.verify(host, str(src), host, str(dst))
    assert ok and diff == []

    # corrupt a file with same size + mtime: only --checksum notices
    import os
    st = os.stat(dst / "sub/b.bin")
    (dst / "sub/b.bin").write_bytes(b"X" * 3000)
    os.utime(dst / "sub/b.bin", ns=(st.st_atime_ns, st.st_mtime_ns))
    ok, diff = transfer.verify(host, str(src), host, str(dst))
    assert ok and diff == ["sub/b.bin"]

    assert transfer.recopy_files(host, str(src), host, str(dst), diff).ok
    assert (dst / "sub/b.bin").read_bytes() == b"b" * 3000


def test_stats_missing_dir(tmp_path):
    assert transfer.dir_stats(LocalHost(), str(tmp_path / "nope")) == (0, 0)


def test_retryable_codes():
    assert transfer.RsyncResult(255, "").retryable
    assert transfer.RsyncResult(12, "").retryable
    assert not transfer.RsyncResult(11, "").retryable
    assert not transfer.RsyncResult(23, "").retryable
