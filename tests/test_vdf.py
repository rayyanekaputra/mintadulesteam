from pathlib import Path

import pytest

from mintadulesteam import vdf

FIX = Path(__file__).parent / "fixtures"


def test_parse_manifest():
    d = vdf.loads((FIX / "appmanifest_1245620.acf").read_text())
    app = d["AppState"]
    assert app["appid"] == "1245620"
    assert app["name"] == "ELDEN RING"
    assert app["InstalledDepots"]["1245621"]["size"] == "52828094464"


def test_roundtrip():
    text = (FIX / "appmanifest_1245620.acf").read_text()
    d = vdf.loads(text)
    assert vdf.loads(vdf.dumps(d)) == d


def test_escapes_and_comments():
    d = vdf.loads('// hi\n"a" { "b" "x\\"y\\\\z" }')
    assert d["a"]["b"] == 'x"y\\z'
    assert vdf.loads(vdf.dumps(d)) == d


def test_case_insensitive_helpers():
    d = {"AppState": {"StateFlags": "6"}}
    assert vdf.get_ci(d, "appstate") is d["AppState"]
    vdf.set_ci(d["AppState"], "stateflags", "4")
    assert d["AppState"] == {"StateFlags": "4"}


@pytest.mark.parametrize("bad", ['"a" {', '"a" "b" }', '{ }', '"a" "unterminated'])
def test_errors(bad):
    with pytest.raises(vdf.VdfError):
        vdf.loads(bad)
