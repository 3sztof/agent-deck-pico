"""Device checks for the computer's screen lock and A/B navigation, run with
`uv run python tools/dev.py run tools/deck-device/lock_test.py`."""

import json
import time

import app

m = app.main
sent = []
real_send = m.link.send
try:
    m.link.send = sent.append
    app.page("Ask")  # a permission request on screen
    tab = m.screens[m.cur]["id"]
    d = m.current()
    assert d is not None

    # A snapshot repeating the same request must not restart its ARM_MS delay: presses on
    # a question were ignored after every resend (2026-12-04).
    d.armed_at = time.ticks_add(time.ticks_ms(), -5000)
    m.apply(json.loads(json.dumps(app.SAMPLE)))
    assert m.armed(m.current()), "the same request stays armed across snapshots"

    m.apply({"t": "s", "lk": 1, "n": [1, 2, 0, 0], "w": []})
    assert m.locked and m.lock_n == (1, 2, 0, 0)
    assert m.screens[m.cur]["id"] == tab, "a locked snapshot keeps the last screen"
    assert m.dimmed and m.led_rgb[0] > 0 and m.led_rgb[2] == 0, "dim, amber LED"
    m.render()  # draws the lock screen, not the request
    assert m.timer_box == (), "no request countdown on the lock screen"

    m.apply(json.loads(json.dumps(app.SAMPLE)))
    assert not m.locked and not m.dimmed
    assert m.screens[m.cur]["id"] == tab, "unlock returns to the same screen"

    # A/B: tap A = previous (wraps), hold A = overview.
    m.cur = 0
    m.go(-1)
    assert m.cur == len(m.screens) - 1, "A from the overview wraps to the last screen"
    m.go(1)
    assert m.cur == 0
    m.cur = 2
    t = time.ticks_ms()
    h = m.prev_hold
    h.update(False, t)  # the lock reset A's press; the loop sees the release first
    assert h.update(True, t) is None
    assert h.update(True, t + m.NAV_HOLD_MS) == "hold"
    m.home()
    assert m.cur == 0 and m.pick_id is None
    assert h.update(True, t + 5000) is None and h.update(False, t + 5100) is None
    assert sent == [], "nothing was sent to the host"
    print("RESULT PASS: lock keeps the screen, dims, no request drawn; unlock restores; "
          "A/B cycle and hold A goes home")
finally:
    m.link.send = real_send
