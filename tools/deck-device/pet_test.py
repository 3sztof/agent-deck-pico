"""Pet screen on the board: X feeds, Y plays, nothing is sent to the bridge, next wraps to
the overview. `uv run python tools/dev.py run tools/deck-device/pet_test.py` (RESULT PASS)."""

import time

import app

m = app.main
app.page("Pet")
p = m.pet
f0 = p.food
m.press(False)  # X: feed
assert p.food == min(100, f0 + 25), p.food
assert p.reacting(time.ticks_ms()) == "fed"
fun0 = p.fun
m.press(True)  # Y: play
assert p.fun == min(100, fun0 + 20)
m.render()
sent = []
m.link.send = sent.append
m.open_tab()
assert not sent, "the pet screen opens nothing"
assert m.screens[-1].get("pet") and m.openable(m.screens[-1]) is False
m.go(1)
assert m.screens[m.cur] is None, "next from the pet screen wraps to the overview"
print("RESULT PASS")
