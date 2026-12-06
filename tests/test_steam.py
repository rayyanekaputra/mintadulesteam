from mintadulesteam import steam, vdf
from mintadulesteam.host import LocalHost

from conftest import manifest


def test_find_roots_native(native_steam):
    root, _ = native_steam
    roots = steam.find_roots(LocalHost())
    assert roots == [steam.SteamRoot(str(root), "native")]


def test_find_roots_dedupes_symlink(native_steam, fake_home):
    root, _ = native_steam
    (fake_home / ".steam").mkdir()
    (fake_home / ".steam/steam").symlink_to(root)
    assert len(steam.find_roots(LocalHost())) == 1


def test_find_roots_flatpak(fake_home):
    p = fake_home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"
    p.mkdir(parents=True)
    roots = steam.find_roots(LocalHost())
    assert [r.kind for r in roots] == ["flatpak"]


def test_no_steam(fake_home):
    assert steam.find_roots(LocalHost()) == []


def test_custom_path(fake_home, tmp_path):
    (tmp_path / "opt/steam/steamapps").mkdir(parents=True)
    host = LocalHost()
    r = steam.check_custom_path(host, str(tmp_path / "opt/steam/steamapps"))
    assert r == steam.SteamRoot(str(tmp_path / "opt/steam"), "custom")
    assert steam.check_custom_path(host, str(tmp_path / "nope")) is None


def test_custom_path_tilde(fake_home):
    (fake_home / "mysteam/steamapps").mkdir(parents=True)
    r = steam.check_custom_path(LocalHost(), "~/mysteam")
    assert r and r.path == str(fake_home / "mysteam")


def test_scan_lists_libraries_and_filters_games(native_steam):
    root, extra = native_steam
    host = LocalHost()
    inst = steam.scan(host, steam.find_roots(host))
    assert sorted(l.path for l in inst.libraries) == sorted([str(root), str(extra)])
    assert all(l.free_bytes and l.free_bytes > 0 for l in inst.libraries)
    names = [g.name for g in inst.copyable_games()]
    assert names == ["ELDEN RING", "Hades II"]  # tool, half-downloaded and ghost hidden
    hades = inst.by_appid()["1145350"]
    assert hades.library.path == str(extra)
    assert hades.files_dir == f"{extra}/steamapps/common/Hades II"


def test_library_vdf_parsing(tmp_path):
    from conftest import FIX
    paths = steam.library_paths_from_vdf((FIX / "libraryfolders.vdf").read_text())
    assert paths == ["/home/user/.local/share/Steam", "/mnt/games/SteamLibrary"]


def _game(buildid, flags=4):
    lib = steam.Library("/l", steam.SteamRoot("/l", "native"))
    return steam.Game("1", "g", "g", 10, buildid, flags, lib)


def test_compare():
    src = _game("200")
    empty = steam.SteamInstall([], [], [])
    assert steam.compare(src, empty)[0] is steam.Status.NEW
    for there, expected in [("200", steam.Status.SAME), ("100", steam.Status.OLDER_THERE), ("300", steam.Status.NEWER_THERE)]:
        tgt = steam.SteamInstall([], [], [_game(there)])
        assert steam.compare(src, tgt)[0] is expected
    half = steam.SteamInstall([], [], [_game("200", flags=6)])
    assert steam.compare(src, half)[0] is steam.Status.OLDER_THERE


def test_prepare_manifest():
    text = manifest("1", "g", "g", flags=1026)
    app = vdf.loads(steam.prepare_manifest(text))["AppState"]
    assert app["StateFlags"] == "4"
    assert app["BytesToDownload"] == "0"
    assert "LauncherPath" not in app
    assert app["buildid"] == "100"
