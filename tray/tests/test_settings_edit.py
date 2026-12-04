import ast

import pytest

from agent_deck_tray import settings_edit as se


@pytest.fixture
def board():
    return {o.name: o for o in se.options("board")}


def test_every_option_of_both_files(board):
    bridge = {o.name: o for o in se.options("bridge")}
    assert {"THEME", "BIG_TEXT", "HOLD_MS", "PET_SKIN", "BACKLIGHT"} <= set(board)
    assert {"CONTEXT", "HIDE_WORKSPACES", "PORT", "VERBOSE"} <= set(bridge)
    assert "BACKEND" not in bridge and "SESSION" not in bridge  # the Mode menu's
    assert board["THEME"].section == "look" and board["MOUNT"].section == "hardware"
    assert bridge["VERBOSE"].section == "debugging"
    assert "Matrix rain" in board["THEME"].help
    assert board["PET_FPS"].help.startswith("Pet animation")  # a trailing comment
    assert board["BIG_TEXT"].kind == "bool" and board["FPS"].kind == "text"
    assert board["DIM_AFTER_S"].label == "Dim after (s)"


def test_choice_defaults_are_choices(board):
    picks = [o for o in board.values() if o.kind == "choice"]
    assert {o.name for o in picks} == {"THEME", "MOUNT", "PET_SKIN", "NAV_BUTTONS",
                                       "COLOR_DEPTH"}
    for o in picks:
        assert o.default in o.choices, o.name
    assert "deep_ocean" in board["THEME"].choices and "ember" in board["PET_SKIN"].choices


def test_parse_fields(board):
    bridge = {o.name: o for o in se.options("bridge")}
    assert se.parse(board["THEME"], "paper_desk") == "paper_desk"
    assert se.parse(board["COLOR_DEPTH"], "8") == 8
    assert se.parse(board["HOLD_MS"], " 800 ") == 800
    assert se.parse(board["BACKLIGHT"], "0.5") == 0.5
    assert se.parse(bridge["PORT"], "") is None
    assert se.parse(bridge["HIDE_WORKSPACES"], "scratch, old ,") == ["scratch", "old"]
    for opt, text in ((board["THEME"], "neon"), (board["HOLD_MS"], "1.5"),
                      (board["BACKLIGHT"], "bright"), (board["BACKLIGHT"], "2"),
                      (board["FPS"], "0"), (board["ARM_MS"], "-1")):
        with pytest.raises(ValueError):
            se.parse(opt, text)


def test_virtual_deck_keys_are_checked_before_saving():
    bridge = {o.name: o for o in se.options("bridge")}
    assert bridge["VIRTUAL_SHORTCUT"].section == "virtual deck"
    assert se.parse(bridge["VIRTUAL_SHORTCUT"], "Ctrl + Shift + K") == "ctrl+shift+k"
    assert se.parse(bridge["VIRTUAL_SHORTCUT"], "") == "", "empty = no shortcut"
    assert se.parse(bridge["VIRTUAL_KEYS"], "IJKL") == "ijkl"
    for opt, bad in (("VIRTUAL_SHORTCUT", "d"), ("VIRTUAL_SHORTCUT", "cmd+F13"),
                     ("VIRTUAL_SHORTCUT", "alt+cmd+d"),  # macOS: hides the Dock
                     ("VIRTUAL_KEYS", "qqas"), ("VIRTUAL_KEYS", "qw")):
        with pytest.raises(ValueError):
            se.parse(bridge[opt], bad)


def test_save_keeps_comments_and_other_lines(tmp_path):
    f = tmp_path / "config.py"
    f.write_text("# mine\nTHEME = 'deep_ocean'  # night\n\nHOLD_MS = 900\nFPS = 30\n")
    se.save("board", {"THEME": "paper_desk"}, path=f)
    assert f.read_text() == "# mine\nTHEME = 'paper_desk'  # night\n\nHOLD_MS = 900\nFPS = 30\n"


def test_save_uncomments_the_template_line(tmp_path):
    f = tmp_path / "config.py"
    f.write_text(se.template("board"))
    se.save("board", {"THEME": "deep_ocean", "BACKLIGHT": 0.5}, path=f)
    text = f.read_text()
    assert "\nTHEME = 'deep_ocean'\n" in text and "\n# THEME" not in text
    assert "\nBACKLIGHT = 0.5  # 0.0 - 1.0\n" in text
    assert se.current("board", f) == {"THEME": ("deep_ocean", True), "BACKLIGHT": (0.5, True)}


def test_save_appends_and_creates(tmp_path):
    f = tmp_path / "sub" / "settings.py"
    se.save("bridge", {"HIDE_WORKSPACES": ["scratch"]}, path=f)  # from the template
    assert se.current("bridge", f) == {"HIDE_WORKSPACES": (["scratch"], True)}
    g = tmp_path / "plain.py"
    g.write_text("VERBOSE = True")
    se.save("bridge", {"PROMPTS": 5}, path=g)
    assert g.read_text() == "VERBOSE = True\n\nPROMPTS = 5\n"


def test_back_to_default_comments_it_out(tmp_path):
    f = tmp_path / "config.py"
    f.write_text("THEME = 'deep_ocean'\nFPS = 30\n")
    se.save("board", {"THEME": "matrix_hacker"}, path=f)
    assert f.read_text() == "# THEME = 'deep_ocean'\nFPS = 30\n"
    assert se.current("board", f) == {"FPS": (30, True)}


def test_refuses_a_broken_file(tmp_path):
    f = tmp_path / "config.py"
    f.write_text("THEME = 'crt'\nFPS = (\n")
    with pytest.raises(se.SaveError, match="line 2"):
        se.save("board", {"THEME": "daemon"}, path=f)
    assert f.read_text() == "THEME = 'crt'\nFPS = (\n"


def test_code_is_read_only(tmp_path):
    f = tmp_path / "config.py"
    f.write_text("import os\nTHEME = os.environ.get('T', 'crt')\nif True:\n    FPS = 30\n"
                 "HOLD_MS = 1\nHOLD_MS = 2\nARM_MS = 500\n")
    cur = se.current("board", f)
    assert cur["THEME"] == cur["FPS"] == cur["HOLD_MS"] == (None, False)
    assert cur["ARM_MS"] == (500, True)
    for name, value in (("THEME", "daemon"), ("FPS", 20), ("HOLD_MS", 3)):
        with pytest.raises(se.SaveError, match="with code"):
            se.save("board", {name: value}, path=f)
    se.save("board", {"ARM_MS": 600}, path=f)
    assert "ARM_MS = 600\n" in f.read_text()


def test_multiline_value_is_replaced_whole(tmp_path):
    f = tmp_path / "settings.py"
    f.write_text("HIDE_WORKSPACES = [\n    'a',\n    'b',\n]\nVERBOSE = True\n")
    se.save("bridge", {"HIDE_WORKSPACES": ["c"]}, path=f)
    assert f.read_text() == "HIDE_WORKSPACES = ['c']\nVERBOSE = True\n"
    ast.parse(f.read_text())


def test_form_turns_fields_into_changes(tmp_path, monkeypatch):
    f = tmp_path / "config.py"
    f.write_text("THEME = 'deep_ocean'\n")
    monkeypatch.setattr(se, "user_file", lambda which: f)
    form = se.Form("board")
    by = {o.name: o for o in form.options}
    assert form.value(by["THEME"]) == "deep_ocean" and form.value(by["FPS"]) == 60
    assert form.changes({"THEME": "deep_ocean", "FPS": "60", "BIG_TEXT": True}) == ({}, [])
    ok, msg = form.save({"THEME": "deep_ocean", "FPS": "nope"})
    assert not ok and "FPS" in msg and f.read_text() == "THEME = 'deep_ocean'\n"
    ok, msg = form.save({"THEME": "glitch_ghost", "BIG_TEXT": False})
    assert ok and "BIG_TEXT, THEME" in msg
    assert se.current("board", f) == {"THEME": ("glitch_ghost", True),
                                      "BIG_TEXT": (False, True)}


def test_form_shows_an_old_theme_name_as_the_new_one(tmp_path, monkeypatch):
    f = tmp_path / "config.py"
    f.write_text("THEME = 'daemon'\n")
    monkeypatch.setattr(se, "user_file", lambda which: f)
    form = se.Form("board")
    theme = next(o for o in form.options if o.name == "THEME")
    assert form.value(theme) == "synthwave_daemon"
    assert form.changes({"THEME": "synthwave_daemon"}) == ({"THEME": "synthwave_daemon"}, [])
    form.save({"THEME": "synthwave_daemon"})
    assert f.read_text() == "THEME = 'synthwave_daemon'\n"


def test_form_with_a_broken_file(tmp_path, monkeypatch):
    f = tmp_path / "config.py"
    f.write_text("THEME = (\n")
    monkeypatch.setattr(se, "user_file", lambda which: f)
    form = se.Form("board")
    assert "line 1" in form.error
    assert not any(form.editable(o) for o in form.options)


def test_apply_asks_the_running_app(monkeypatch):
    from agent_deck_tray import instance, paths

    sent = []
    monkeypatch.setattr(paths, "send_request", sent.append)
    monkeypatch.setattr(instance, "running_pid", lambda: None)
    assert "isn't running" in se.apply("bridge") and sent == []
    monkeypatch.setattr(instance, "running_pid", lambda: 123)
    se.apply("bridge")
    se.apply("board")
    assert sent == ["restart", "install_board"]


def test_restart_is_a_request(tmp_path, monkeypatch):
    from agent_deck_tray import paths

    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path)
    paths.send_request("restart")
    assert paths.take_request() == "restart"
