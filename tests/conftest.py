from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures"


def manifest(appid: str, name: str, installdir: str, buildid: str = "100", flags: int = 4, size: int = 1000) -> str:
    return f'''"AppState"
{{
\t"appid"\t\t"{appid}"
\t"name"\t\t"{name}"
\t"StateFlags"\t\t"{flags}"
\t"installdir"\t\t"{installdir}"
\t"SizeOnDisk"\t\t"{size}"
\t"buildid"\t\t"{buildid}"
\t"LauncherPath"\t\t"/x/steam"
\t"BytesToDownload"\t\t"5"
}}
'''


def add_game(lib: Path, appid: str, name: str, installdir: str, *, files: dict[str, bytes] | None = None, **kw) -> None:
    sa = lib / "steamapps"
    (sa / "common").mkdir(parents=True, exist_ok=True)
    (sa / f"appmanifest_{appid}.acf").write_text(manifest(appid, name, installdir, **kw))
    if files is not None:
        d = sa / "common" / installdir
        d.mkdir(parents=True, exist_ok=True)
        for rel, data in files.items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)


def library_vdf(paths: list[Path]) -> str:
    items = "".join(f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t}}\n' for i, p in enumerate(paths))
    return f'"libraryfolders"\n{{\n{items}}}\n'


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / ".local/state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))
    return home


@pytest.fixture
def native_steam(fake_home, tmp_path):
    """A native steam root with a second library folder and a few games."""
    root = fake_home / ".local/share/Steam"
    extra = tmp_path / "games/SteamLibrary"
    (root / "steamapps").mkdir(parents=True)
    (extra / "steamapps").mkdir(parents=True)
    (root / "steamapps/libraryfolders.vdf").write_text(library_vdf([root, extra]))
    add_game(root, "1245620", "ELDEN RING", "ELDEN RING", files={"eldenring.exe": b"x" * 10, "data/a.bdt": b"y" * 20}, buildid="200")
    add_game(extra, "1145350", "Hades II", "Hades II", files={"hades.exe": b"h"}, buildid="50")
    add_game(root, "1628350", "Steam Linux Runtime 3.0 (sniper)", "SteamLinuxRuntime_sniper", files={"x": b"1"})
    add_game(root, "999", "Half Downloaded", "Half", files={"x": b"1"}, flags=1026)
    add_game(root, "998", "Ghost Game", "Ghost")  # manifest without files
    return root, extra
