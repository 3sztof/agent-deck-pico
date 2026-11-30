import deviceset
import userconfig


def test_config_dir_follows_xdg_and_override(tmp_path):
    assert userconfig.config_dir({"XDG_CONFIG_HOME": "/x"}).as_posix() == "/x/agent-deck"
    assert userconfig.config_dir({"AGENT_DECK_CONFIG_DIR": "/y", "XDG_CONFIG_HOME": "/x"}) \
        .as_posix() == "/y"


def test_apply_takes_known_uppercase_names_only(tmp_path, capsys):
    f = tmp_path / "settings.py"
    f.write_text("HIDE_WORKSPACES = ['scratch']\nSESSION = 'work'\nNOPE = 1\nlower = 2\n")
    ns = {"HIDE_WORKSPACES": [], "SESSION": None, "lower": 0}
    assert sorted(userconfig.apply(ns, f)) == ["HIDE_WORKSPACES", "SESSION"]
    assert ns == {"HIDE_WORKSPACES": ["scratch"], "SESSION": "work", "lower": 0}
    assert "unknown setting NOPE" in capsys.readouterr().err


def test_apply_ignores_a_broken_or_missing_file(tmp_path, capsys):
    ns = {"VERBOSE": False}
    assert userconfig.apply(ns, tmp_path / "missing.py") == []
    f = tmp_path / "settings.py"
    f.write_text("VERBOSE = (\n")
    assert userconfig.apply(ns, f) == [] and ns == {"VERBOSE": False}
    assert "ignoring" in capsys.readouterr().err


def test_template_comments_out_every_setting(tmp_path):
    d = tmp_path / "defaults.py"
    d.write_text("# a comment\nTHEME = 'hoodie'\nFPS = 60  # note\n\nX = [\n    1,\n]\n")
    t = userconfig.template(d, "# header")
    assert t.startswith("# header\n")
    assert "# THEME = 'hoodie'\n" in t and "# FPS = 60  # note\n" in t and "# X = [\n" in t
    scope = {}
    exec(t, scope)  # a fresh file changes nothing
    assert not [k for k in scope if k.isupper()]


def _tree(tmp_path):
    lib, dev = tmp_path / "lib", tmp_path / "device"
    lib.mkdir()
    dev.mkdir()
    (lib / "hardware.py").write_text("x = 1\n")
    (dev / "main.py").write_text("import config\n")
    (dev / "config.py").write_text('THEME = "hoodie"\n')
    return lib, dev


def test_stage_appends_your_board_settings_and_keeps_the_version(tmp_path):
    lib, dev = _tree(tmp_path)
    mine = tmp_path / "config.py"
    mine.write_text('THEME = "crt"\n')
    plain = deviceset.stage(lib, dev, tmp_path / "a", overrides="")
    v = deviceset.stage(lib, dev, tmp_path / "b", overrides=mine)
    assert v == plain, "your settings are not a code change"
    scope = {}
    exec((tmp_path / "b" / "config.py").read_text(), scope)
    assert scope["THEME"] == "crt"
    assert (tmp_path / "a" / "config.py").read_text() == 'THEME = "hoodie"\n'


def test_stage_refuses_a_broken_board_file_before_copying(tmp_path):
    lib, dev = _tree(tmp_path)
    mine = tmp_path / "config.py"
    mine.write_text("THEME = (\n")
    try:
        deviceset.stage(lib, dev, tmp_path / "out", overrides=mine)
    except ValueError as e:
        assert "config.py line" in str(e)
    else:
        raise AssertionError("expected ValueError")
    assert not (tmp_path / "out").exists()
