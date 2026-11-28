"""Completion/acknowledgement regression checks on the real device.

uv run --group dev python tools/dev.py run \
    tools/deck-device/completion_test.py
"""

import time

import app

m = app.main


class LedProbe:
    """Record the commanded colour while also driving the real LED."""

    def __init__(self, led):
        self.led = led
        self.rgb = None

    def set_rgb(self, r, g, b):
        self.rgb = (r, g, b)
        self.led.set_rgb(r, g, b)


def tab(tid, seen=False):
    return {"id": tid, "wid": "WS", "wn": "Workspace", "n": "Tab " + tid,
            "tn": 1, "s": "done", "fin": 0, "sn": int(seen), "a": "opencode", "d": []}


def apply(*tabs):
    m.apply({"w": list(tabs)})


probe = LedProbe(m.led)
real_led = m.led
try:
    m.led = probe
    m.LED_ON = m.DONE_LED = m.DONE_CARD = True
    m.last_host = time.ticks_ms()  # host present: no lost-bridge blink
    apply(tab("A"), tab("B"))
    assert m.done_new == {"A", "B"}
    assert probe.rgb != (0, 0, 0)
    assert m.popup[2].split("\n") == ["Workspace", "Tab A", "opencode: your turn"]

    apply(tab("A", seen=True), tab("B"))
    assert m.done_new == {"B"}
    assert probe.rgb != (0, 0, 0), "another unread tab must keep the LED lit"

    apply(tab("A", seen=True), tab("B", seen=True))
    assert not m.done_new
    assert probe.rgb == (0, 0, 0), "all seen must extinguish the LED"

    apply()
    apply(tab("C"))
    assert m.done_new == {"C"}
    apply()
    assert not m.done_new and not m.completion.seen and not m.completion.previous
    assert probe.rgb == (0, 0, 0), "closed tab must not leave an orphaned glow"

    k = m.LED_LEVEL
    m.DONE_BREATHE_MS = 0  # steady, so the colour is exact
    apply(tab("A"))
    assert probe.rgb == (0, k, k // 4), "unseen finish: green"
    m.DONE_BREATHE_MS = 3000
    seen = set()
    for _ in range(30):
        m.led_update()
        seen.add(probe.rgb[1])
        time.sleep_ms(50)
    assert len(seen) > 3 and max(seen) <= k and min(seen) > 0, "breathing: varies, never off"
    m.DONE_BREATHE_MS = 0
    failed = dict(tab("F"), s="err")
    apply(tab("A"), failed)
    assert probe.rgb == (k, 0, 0), "unseen failure beats a finish: red"
    assert m.popup[0] == "DONE" or m.popup[0] == "FAILED"
    apply(dict(tab("R"), s="run"))
    assert probe.rgb == (0, 0, k // 4), "working only: dim blue"
    apply()
    print("RESULT PASS: completion identity, seen flags, LED colours, closed-tab cleanup")
finally:
    m.led = real_led
    m.led.set_rgb(0, 0, 0)
