import json

import pytest

import bridge
import settings
from agent_deck_tray import cli, mode, paths


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(settings, "BACKEND", None)
    monkeypatch.setattr(mode.sys, "platform", "linux")


def test_default_is_automatic():
    assert mode.saved() == mode.AUTO
    assert mode.apply() == bridge.backend()


def test_saved_choice_sets_the_backend(tmp_path):
    mode.save("cmux-tui")
    assert json.loads((tmp_path / "mode.json").read_text()) == {"mode": "cmux-tui"}
    assert mode.apply() == "cmux-tui" and settings.BACKEND == "cmux-tui"
    assert mode.describe() == "cmux-tui"


def test_cmux_app_only_on_macos(monkeypatch):
    with pytest.raises(ValueError):
        mode.save("cmux-app")
    with pytest.raises(ValueError):
        mode.save("tmux")
    monkeypatch.setattr(mode.sys, "platform", "darwin")
    mode.save("cmux-app")
    assert mode.saved() == "cmux-app"


def test_bad_file_falls_back_to_automatic(tmp_path):
    (tmp_path / "mode.json").write_text("[1]")
    assert mode.saved() == mode.AUTO
    (tmp_path / "mode.json").write_text('{"mode": "rm -rf"}')
    assert mode.saved() == mode.AUTO


def test_cli_mode(capsys, monkeypatch):
    monkeypatch.setattr(cli.instance, "running_pid", lambda: None)
    assert cli.cmd_mode(type("A", (), {"mode": "herdr"})()) == 0
    assert "herdr" in capsys.readouterr().out and mode.saved() == "herdr"
    assert cli.cmd_mode(type("A", (), {"mode": "nope"})()) == 2
