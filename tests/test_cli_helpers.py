from mintadulesteam import cli, health, ui


def test_time_formatting():
    assert cli.fmt_eta("0:00:42") == "42s"
    assert cli.fmt_eta("0:03:05") == "3m 5s"
    assert cli.fmt_eta("1:20:00") == "1h 20m"
    assert cli.fmt_time(631) == "10m 31s"


def test_sizes_and_plural():
    assert health.human_size(49_200_000_000) == "49.2 gb"
    assert health.human_speed(98_000_000) == "98.0 mb/s"
    assert health.plural(1, "game") == "1 game" and health.plural(3, "game") == "3 games"


def test_banner_loads_without_ansi():
    art = ui.banner_text()
    assert "\x1b" not in art and art.count("\n") == 5


def test_reach_messages_are_lowercase():
    for msg in cli.REACH_TEXT.values():
        assert msg == msg.lower()


def test_privacy_note_is_lowercase_and_honest():
    note = ui.PRIVACY_NOTE
    assert note == note.lower() and "'" not in note
    assert "no internet" in note and "local game list" in note
