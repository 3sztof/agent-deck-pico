"""Device state runs on the host without display, serial, or Pimoroni stubs."""

import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "device" / "deck_state.py"
spec = importlib.util.spec_from_file_location("deck_state", path)
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)


class Clock:
    # Small wrap period exercises the same modular arithmetic as MicroPython ticks.
    @staticmethod
    def ticks_add(t, delta):
        return (t + delta) % 65536

    @staticmethod
    def ticks_diff(a, b):
        return (a - b + 32768) % 65536 - 32768


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(state, "time", Clock)


def test_completion_survives_resends_but_not_closed_tabs():
    c = state.Completion()
    tab = {"id": "A", "s": "done", "fin": 0}
    assert c.update([tab]) == ["A"]
    c.mark_seen()
    assert c.update([tab]) == []
    assert not c.new
    c.update([])
    assert not c.previous and not c.seen


def test_one_seen_finish_does_not_clear_another():
    c = state.Completion()
    c.update([{"id": "A", "s": "done", "fin": 0}, {"id": "B", "s": "done", "fin": 0}])
    c.update([{"id": "A", "s": "done", "sn": 1}, {"id": "B", "s": "done", "fin": 0}])
    assert c.new == {"B"}


def test_new_turn_finishes_between_snapshots_of_same_done_tab():
    c = state.Completion()
    c.update([{"id": "A", "s": "done", "fin": 0, "fid": 100}])
    c.mark_seen()
    assert c.update([{"id": "A", "s": "done", "fin": 0, "fid": 200}]) == ["A"]


def test_reply_timeout_across_tick_wrap():
    d = state.Decision({"r": "R"}, 65000)
    replies = state.Replies()
    assert replies.start(d, "allowed", "Bash", 65000, 1000)
    assert not replies.expire(65530, {"R": d})
    assert replies.expire(500, {"R": d})
    assert d.sent == "unknown"
    assert not replies.start(d, "allowed", "Bash", 501, 1000)


def test_unrelated_ack_does_not_complete_reply():
    d = state.Decision({"r": "R"}, 0)
    r = state.Replies()
    r.start(d, "denied", "Bash", 0, 1000)
    assert r.ack("other", True, {"R": d}, 10) is None
    assert d.sent == "sending"
    assert r.ack("R", True, {"R": d}, 20)[:2] == ("denied", "Bash")
    assert d.sent == "denied"


def test_multi_question_selection_and_failed_ack_reset():
    d = state.Decision({"r": "R", "k": "q", "q": [
        {"o": ["one", "two"]}, {"o": ["a", "b"], "m": True}]}, 0)
    assert not d.choose(True)  # first answer; advance to second question
    assert d.qi == 1
    assert not d.choose(True)  # tick first multi option
    d.cur = 2
    assert d.choose(True)  # multi-select done
    assert d.picks == [[0], [0]]
    r = state.Replies()
    r.start(d, "sent", "answers", 0, 1000)
    r.ack("R", False, {"R": d}, 100)
    assert d.picks == [[], []] and d.qi == d.cur == 0
    assert not d.sent and d.armed_at == 100


def test_tap_fires_on_release_hold_repeats():
    h = state.Hold(500, 300)
    assert h.update(True, 0) is None
    assert h.update(False, 100) == "tap"
    assert h.update(True, 1000) is None
    assert h.update(True, 1499) is None
    assert h.update(True, 1500) == "hold"
    assert h.update(True, 1700) is None
    assert h.update(True, 1800) == "hold"
    assert h.update(False, 1900) is None  # a release after a hold is not also a tap


def test_hold_without_repeat_fires_once():
    h = state.Hold(500, 0)  # A: hold goes to the overview once, however long it's held
    assert h.update(True, 0) is None
    assert h.update(True, 500) == "hold"
    assert [h.update(True, t) for t in (800, 2000, 9000)] == [None, None, None]
    assert h.update(False, 9100) is None
    assert h.update(True, 10000) is None
    assert h.update(False, 10100) == "tap"
    h.update(True, 11000)
    h.reset()
    assert h.update(True, 12000) is None, "a reset press held on does nothing"
    assert h.update(False, 12100) is None, "a reset press is no tap"
    assert h.update(True, 13000) is None
    assert h.update(False, 13100) == "tap", "the next press works"


def tab(tid, s, d=()):
    return {"id": tid, "s": s, "d": list(d)}


def test_most_urgent_prefers_requests_then_unseen_finishes():
    ws = [tab("R", "run"), tab("D", "done"), tab("E", "err"), tab("Q", "ask", ["x"])]
    assert state.most_urgent(ws, set()) == 3
    ws = ws[:3]
    assert state.most_urgent(ws, {"D"}) == 1  # an unseen finish beats a seen failure
    assert state.most_urgent(ws, {"D", "E"}) == 2
    assert state.most_urgent(ws, set()) == 2
    assert state.most_urgent([tab("I", "idle"), tab("R", "run")], set()) == 1
    assert state.most_urgent([], set()) is None


def test_led_colour_priorities():
    def led(**kw):
        args = dict(now=0, level=40, host=True, decision_left=None, asks=False,
                    err_new=False, done_new=False, running=False)
        args.update(kw)
        return state.led_colour(**args)

    amber, red, green = (40, 30, 0), (40, 0, 0), (0, 40, 10)
    assert led() == (0, 0, 0)
    assert led(running=True) == (0, 0, 10)
    assert led(running=True, working=False) == (0, 0, 0)
    assert led(done_new=True, running=True, now=0) == green, "breathing peaks at t=0"
    assert led(err_new=True, done_new=True) == red
    assert led(asks=True, err_new=True) == amber
    assert led(decision_left=90, err_new=True) == amber
    assert {led(decision_left=10, now=t) for t in (0, 500)} == {amber, (0, 0, 0)}
    assert {led(host=False, now=t) for t in (0, 1000)} == {red, (0, 0, 0)}
    assert led(host=False, lost=False) == (0, 0, 0)


def test_failed_run_counts_as_a_finish():
    c = state.Completion()
    c.update([{"id": "A", "s": "run"}])
    assert c.update([{"id": "A", "s": "err", "fin": 0}]) == ["A"]
    assert c.new == {"A"}


def test_done_breathes_smoothly_between_dim_and_full():
    def g(t, period=3000):
        return state.led_colour(now=t, level=40, host=True, decision_left=None, asks=False,
                                err_new=False, done_new=True, running=False,
                                breathe_ms=period)[1]
    peak, trough = g(0), g(1500)
    assert peak == 40 and 3 <= trough <= 8, "never fully off: it should read as 'glowing'"
    samples = [g(t) for t in range(0, 3000, 100)]
    steps = [abs(a - b) for a, b in zip(samples, samples[1:], strict=False)]
    assert max(steps) <= 6, "no visible jumps"
    assert g(250) == g(3250), "periodic"
    assert state.led_colour(now=1500, level=40, host=True, decision_left=None, asks=False,
                            err_new=False, done_new=True, running=False,
                            breathe_ms=0) == (0, 40, 10), "breathe_ms=0: steady"
    blue = state.led_colour(now=1500, level=40, host=True, decision_left=None, asks=False,
                            err_new=False, done_new=False, running=True, breathe_ms=3000)
    assert blue == (0, 0, 10), "only the finish breathes"


def test_overview_rows_busy_first_then_idle_in_tab_order():
    ws = [tab("I1", "idle"), tab("R", "run"), tab("I2", "idle"), tab("Q", "idle", ["x"]),
          tab("D", "done")]
    assert state.overview_rows(ws) == [1, 3, 4, 0, 2], "a request makes an idle tab busy"
    assert state.overview_rows([]) == []


def test_next_pick_walks_the_rows_and_wraps():
    rows = [1, 3, 4, 0, 2]
    assert state.next_pick(rows, None) == 1, "no highlight yet: the first row"
    assert state.next_pick(rows, 4) == 0
    assert state.next_pick(rows, 2) == 1, "from the last row back to the first"
    assert state.next_pick(rows, 7) == 1, "a tab that went away: start over"
    assert state.next_pick([], 1) is None


@pytest.fixture
def quick_pet(monkeypatch):
    # the test clock wraps at 65536 ms: shorter steps than the board's minutes
    monkeypatch.setattr(state.Pet, "FOOD_MS", 1000)
    monkeypatch.setattr(state.Pet, "FUN_MS", 1500)


def test_pet_needs_drop_and_buttons_refill():
    p = state.Pet(0)  # board timings: no decay within these few seconds
    assert p.mood(0, busy=False) == "idle" and p.status(0, False) == "happy"
    p.food, p.fun = 15, 50
    assert p.mood(0, False) == "ask" and "hungry" in p.status(0, False)
    p.food = 5
    p.play(0)
    assert p.reacting(0) == "hungry" and p.fun == 50, "too hungry to play"
    p.food = 15
    p.feed(10)
    assert p.food == 40 and p.reacting(10) == "fed" and p.mood(10, False) == "ok"
    assert p.reacting(10 + state.Pet.REACT_MS) is None
    p.food = 100
    p.feed(20)
    assert p.reacting(20) == "full" and p.food == 100
    p.fun = 10
    assert p.mood(20 + state.Pet.REACT_MS, False) == "sleep"
    p.play(3000)
    assert p.fun == 30 and p.food == 97, "playing costs a little food"
    assert p.mood(3000 + state.Pet.REACT_MS, True) == "work"


def test_pet_decays_and_takes_treats(quick_pet):
    p = state.Pet(0)
    p.tick(state.Pet.FOOD_MS - 1)
    assert p.food == 80
    p.tick(state.Pet.FOOD_MS)
    assert p.food == 79, "one step per FOOD_MS"
    p.treat(state.Pet.FOOD_MS, 2)
    assert p.treats == 2 and p.food == 99 and p.fun == 90
    p.treat(state.Pet.FOOD_MS, 5)
    assert p.food == 100 and p.fun == 100, "capped"
