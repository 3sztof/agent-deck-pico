from agent_deck_tray import status


def tab(tid, s, wn="WS", n=None, a="opencode", d=(), rs=-1, fin=-1, tn=1):
    return {"id": tid, "wid": "W" + wn, "wn": wn, "n": n or wn, "s": s, "a": a,
            "d": list(d), "rs": rs, "fin": fin, "tn": tn}


def state(*tabs, board="connected", cmux="ok", hello=None):
    snap = {"t": "s", "w": list(tabs)} if tabs or board != "waiting" else None
    return {"board": board, "cmux": cmux, "snapshot": snap, "hello": hello, "port": "/dev/x"}


def test_icon_colour_follows_the_deck_led_priorities():
    assert status.level(state(tab("A", "run"))) == "run"
    assert status.level(state(tab("A", "run"), tab("B", "done"))) == "done"
    assert status.level(state(tab("A", "done"), tab("B", "err"))) == "err"
    assert status.level(state(tab("A", "err"), tab("B", "ask"))) == "ask"
    assert status.level(state(tab("A", "idle"), tab("B", "run", d=["x"]))) == "ask"
    assert status.level(state(tab("A", "idle"))) == "idle"


def test_problems_beat_agent_state():
    assert status.level(state(tab("A", "ask"), cmux="cmux socket password: ERROR")) == "problem"
    assert status.level(state(board="waiting")) == "noboard"


def test_rows_most_urgent_first_with_labels():
    rows = status.rows(state(tab("I", "idle", "Idle"), tab("R", "run", "Run", rs=754),
                             tab("Q", "ask", "Ask", d=["x"]), tab("D", "done", "Done", fin=30)))
    assert [r.id for r in rows] == ["Q", "D", "R", "I"]
    assert rows[0].label == "Ask - NEEDS YOU (1 waiting)"
    assert rows[1].label == "Done - YOUR TURN 30s ago"
    assert rows[2].label == "Run - WORKING 12m"
    assert rows[3].label == "Idle - idle"


def test_multi_tab_workspace_names_the_tab():
    r = status.rows(state(tab("A", "run", "PICO", n="Restructure", tn=2)))[0]
    assert r.label.startswith("PICO / Restructure")


def test_summary_line():
    s = state(tab("A", "run"), tab("B", "run"), tab("C", "ask"))
    assert status.summary(s) == "1 needs you, 2 working"
    assert status.summary(state(tab("A", "idle"))) == "All quiet"
    # no board is fine (use-without-board): before the first snapshot it's only waiting
    assert status.summary(state(board="waiting")) == "Looking for your agents..."
    assert status.summary(state(tab("A", "run"), board="waiting")) == "1 working"
    assert "password" in status.summary(state(cmux="cmux socket password: ERROR: Invalid"))


def test_board_line_and_update_check():
    assert status.board_line(state(hello={"v": "abc"}), "abc") == "Board: connected, up to date"
    assert status.board_line(state(hello={"v": "old"}), "abc") == \
        "Board: connected, update available"
    assert status.board_line(state(hello={"t": "hi"}), "abc") == \
        "Board: connected, update available"
    assert status.board_line(state(board="waiting"), "abc") == "Board: not connected (optional)"
    assert status.board_line(state(board="paused"), "abc") == "Board: updating..."
    assert status.needs_update(state(hello={"v": "old"}), "abc")
    assert not status.needs_update(state(hello=None), "abc")  # unknown until it says hi


def test_icon_shows_board_connection_separately_from_agent_state():
    assert status.icon_parts(state(tab("A", "run"))) == ("run", True)
    assert status.icon_parts(state(tab("A", "run"), board="waiting")) == ("run", False)
    assert status.icon_parts(state(board="waiting")) == ("idle", False)
    assert status.icon_parts(state(tab("A", "ask"), cmux="refused")) == ("problem", True)
    assert status.icon_parts(state(tab("A", "ask"), board="paused")) == ("ask", True)


def test_top_level_board_line_only_when_something_needs_doing():
    assert status.board_attention(state(hello={"v": "abc"}), "abc") is None
    assert status.board_attention(state(hello={"v": "old"}), "abc") == \
        "Update agent-deck on the board"
    assert status.board_attention(state(board="waiting"), "abc") is None, \
        "unplugged is shown by the icon, not a menu item"
    assert status.board_attention(state(board="paused"), "abc") == "Board: updating..."


def test_icons_differ_with_and_without_board():
    from agent_deck_tray import icons

    on = icons.tray_icon("run", board=True)
    off = icons.tray_icon("run", board=False)
    assert on.size == off.size == (44, 44)
    assert on.tobytes() != off.tobytes()
    assert icons.tray_icon("idle", board=False).getbbox() is not None


def test_a_refused_answer_gets_a_notification_with_a_fix():
    # OpenCode 2.4.4 has no form API for plugins: the deck said only "not delivered"
    # (2026-12-04). The app now says what went wrong and what to do.
    hint = status.refused_hint({"why": "undefined is not an object (evaluating "
                                       "'ctx.session.form.reply')", "agent": "opencode"})
    assert "opencode refused" in hint and "update Agent Deck" in hint
    assert "answer it there" in status.refused_hint({"why": "Invalid option for form field: q0",
                                                     "agent": "opencode"})
    assert status.refused_hint({"why": "", "agent": ""}).endswith("Answer it in the agent.")
    assert status.refused_hint(None) is None
