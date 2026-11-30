import json

import pytest

from agent_deck_tray import integrations as ig
from agent_deck_tray import paths


@pytest.fixture(autouse=True)
def homes(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path / "state")
    (tmp_path / "state").mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path


def test_claude_hook_merges_and_keeps_other_hooks(tmp_path):
    f = tmp_path / "claude" / "settings.json"
    f.parent.mkdir()
    other = {"matcher": "Bash", "hooks": [{"type": "command", "command": "my-hook"}]}
    f.write_text(json.dumps({"model": "x", "hooks": {"PreToolUse": [other]}}))
    assert not ig.claude_installed()
    ig.install_claude()
    ig.install_claude()  # twice: still one entry per event
    data = json.loads(f.read_text())
    assert data["model"] == "x"
    assert data["hooks"]["PreToolUse"][0] == other
    for event, matcher, timeout in ig.HOOK_EVENTS:
        ours = [e for e in data["hooks"][event] if ig._is_ours(e)]
        assert len(ours) == 1 and ours[0]["hooks"][0]["timeout"] == timeout
        assert ours[0].get("matcher") == matcher
    assert ig.claude_installed() and ig.hook_script().is_file()
    assert (ig.hook_script().parent / "approvals.py").is_file()
    assert list(f.parent.glob("settings.json.agent-deck-*.bak")), "backup first"
    assert ig.remove_claude()
    assert json.loads(f.read_text()) == {"model": "x", "hooks": {"PreToolUse": [other]}}
    assert not ig.remove_claude()


def test_claude_hook_refuses_a_file_it_cannot_read(tmp_path):
    f = tmp_path / "claude" / "settings.json"
    f.parent.mkdir()
    f.write_text("{ not json")
    with pytest.raises(ValueError):
        ig.install_claude()
    assert f.read_text() == "{ not json"


def test_claude_hook_into_a_new_settings_file(tmp_path):
    ig.install_claude()
    assert ig.claude_installed()
    assert ig.remove_claude()
    assert json.loads((tmp_path / "claude" / "settings.json").read_text()) == {}


def test_opencode_plugin_copy_and_remove(tmp_path):
    d = ig.install_opencode()
    assert d == tmp_path / "config" / "opencode" / "plugins" / "agent-deck"
    names = sorted(p.name for p in d.iterdir())
    assert "index.js" in names and "deck.js" in names and "package.json" in names
    assert not [n for n in names if n.endswith(".test.js")]
    assert ig.opencode_installed()
    assert ig.remove_opencode() and not d.exists()


def test_opencode_remove_leaves_foreign_folders(tmp_path):
    d = ig.opencode_plugin_dir()
    d.mkdir(parents=True)
    (d / "package.json").write_text('{"name": "someone-else"}')
    assert not ig.remove_opencode() and d.exists()


def test_opencode_loaded_from_a_checkout_too(tmp_path):
    cfg = tmp_path / "config" / "opencode"
    cfg.mkdir(parents=True)
    (cfg / "opencode.json").write_text('{"plugins": ["/src/agent-deck-pico/opencode"]}')
    assert ig.opencode_also_configured() == [str(cfg / "opencode.json")]


def test_cmux_hooks_status():
    found = ig.cmux_hooks(exists=lambda p: p.endswith("hooks.json"),
                          find=lambda b: b in ("codex", "opencode"))
    assert dict(found) == {"opencode": False, "codex": True}


def test_install_cmux_hooks_reports_the_last_line():
    class R:
        returncode, stdout, stderr = 0, "a\nInstalled 3 agents\n", ""
    seen = {}

    def run(args, **kw):
        seen["args"] = args
        return R()
    assert ig.install_cmux_hooks("/x/cmux", run=run) == (True, "Installed 3 agents")
    assert seen["args"] == ["/x/cmux", "hooks", "setup", "--yes"]
