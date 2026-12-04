"""The menu's structure key: text changes update in place, new items rebuild
(docs/kb/tray-linux.md)."""

import types

import pytest

from agent_deck_tray import menu, mode, paths, tray, updates


@pytest.fixture
def app(tmp_path, monkeypatch):
    """A TrayApp without a bridge, an icon or a main loop: only what _items reads."""
    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(tray.autostart, "login_enabled", lambda: False)
    a = tray.TrayApp.__new__(tray.TrayApp)
    a.state = {"board": "connected", "hello": {"v": "abc"}, "snapshot": {"w": []}}
    a.version, a.busy, a.can_open = "abc", "", True
    a.release = {}
    a.backend, a.mode_text, a.auto_backend, a.sessions = "herdr", "herdr", "herdr", []
    return a


def tab(i, s="run", rs=5):
    return {"id": "t%d" % i, "n": "tab %d" % i, "wn": "demo-%d" % i, "s": s, "rs": rs}


def test_elapsed_time_and_summary_keep_the_structure(app):
    app.state["snapshot"]["w"] = [tab(1, rs=5)]
    first = app._items()
    app.state["snapshot"]["w"] = [tab(1, rs=65)]
    second = app._items()
    assert first[1].text != second[1].text
    assert menu.structure(first) == menu.structure(second)


def test_tabs_reordering_keeps_the_structure(app):
    app.state["snapshot"]["w"] = [tab(1, "run"), tab(2, "done")]
    first = app._items()
    app.state["snapshot"]["w"] = [tab(1, "done"), tab(2, "run")]
    assert menu.structure(first) == menu.structure(app._items())


def test_session_rows_start_with_their_status_dot(app):
    from agent_deck_tray import icons

    app.state["snapshot"]["w"] = [tab(1, "run"), tab(2, "done"), tab(3, "idle"),
                                  dict(tab(4, "run"), d=[{"r": "R"}])]
    rows = [i for i in app._items() if i.colour]
    assert [r.colour for r in rows] == ["ask", "done", "run", "idle"]  # most urgent first
    assert not rows[0].text.startswith(" "), "the dot replaces the old indent"
    px = lambda lv: icons.status_dot(lv).getpixel((12, 12))[:3]  # noqa: E731
    assert px("ask") == icons.COLOURS["ask"][:3] and px("idle") == icons.IDLE_DOT[:3]


def test_virtual_deck_item_toggles_and_is_remembered(app, tmp_path, monkeypatch):
    started = []

    class Proc:
        def __init__(self):
            self.alive = True

        def poll(self):
            return None if self.alive else 0

        def terminate(self):
            self.alive = False

    monkeypatch.setattr(app, "show_virtual",
                        lambda: started.append(1) or setattr(app, "virtual", Proc()))
    monkeypatch.setattr(app, "refresh", lambda: None)
    app.virtual = None
    item = next(i for i in app._items() if i.key == "virtual")
    assert item.text.startswith("Show virtual deck") and "\u2318D" in item.text, "the shortcut"
    item.action()
    assert started and (tmp_path / "virtual-deck").exists(), "remembered for the next start"
    assert next(i for i in app._items() if i.key == "virtual").text.startswith(
        "Hide virtual deck")
    next(i for i in app._items() if i.key == "virtual").action()
    assert not app.virtual_open() and not (tmp_path / "virtual-deck").exists()


def test_a_new_tab_changes_the_structure(app):
    app.state["snapshot"]["w"] = [tab(1)]
    first = app._items()
    app.state["snapshot"]["w"] = [tab(1), tab(2)]
    assert menu.structure(first) != menu.structure(app._items())


def test_an_update_line_changes_the_structure(app, monkeypatch):
    first = app._items()
    monkeypatch.setattr(updates, "available", lambda release, current: "9.9.9")
    assert menu.structure(first) != menu.structure(app._items())


def test_a_new_session_changes_the_structure(app, tmp_path):
    mode.save("herdr")
    first = app._items()
    app.sessions = ["work"]
    second = app._items()
    assert menu.structure(first) != menu.structure(second)
    app.sessions = ["work"]
    assert menu.structure(second) == menu.structure(app._items())


def test_a_tab_row_opens_the_tab_shown_when_clicked(app):
    opened = []
    app.bridge = types.SimpleNamespace(focus=lambda t: (opened.append(t["id"]), (True, ""))[1])
    app.state["snapshot"]["w"] = [tab(1, "run"), tab(2, "done")]
    row = app._items()[1]
    app.state["snapshot"]["w"] = [tab(1, "done"), tab(2, "done")]
    row.action()
    import time

    for _ in range(50):
        if opened:
            break
        time.sleep(0.01)
    assert opened == ["t1"]


def test_clean_drops_extra_separators():
    a = menu.Item("a")
    assert menu.clean([menu.SEP, a, menu.SEP, menu.SEP]) == [a]


def test_pystray_items_call_the_action(monkeypatch):
    # pystray picks a backend at import; CI has no display or tray, so use its dummy one
    monkeypatch.setenv("PYSTRAY_BACKEND", "dummy")
    import pystray

    called = []
    item = menu.to_pystray([menu.Item("x", lambda: called.append(1), checked=True)],
                           pystray)[0]
    item(None)
    assert called == [1] and item.checked is True
