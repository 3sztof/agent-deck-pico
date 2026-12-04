"""The virtual deck runs the deck's own code on CPython (add-virtual-deck). Every screen the
board shots cover renders here too, so a MicroPython-only change to device/ fails in CI.
One subprocess: the deck's modules are globals that can be imported once per process."""

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SCRIPT = r"""
import json, sys
sys.path.insert(0, {tools!r})
from agent_deck_tray import virtual_deck
sent = []
class FakeConn:
    def setblocking(self, b): pass
    def recv(self, n): raise BlockingIOError
    def sendall(self, b): sent.append(json.loads(b))
deck = virtual_deck.load_deck(connect=lambda: FakeConn())
import app  # tools/deck-device: canned snapshots and pages, as for `make shot`
out = {{}}
for name in list(app.SCREENS) + ["Agents", "Pet", "Locked", "NoHost", "Boot"]:
    app.page(name)
    deck.render()
    img = deck.display.image()
    out[name] = len(set(img.getdata()))
# a key press: hold Y on the permission request, as the board does
import pimoroni, time
app.page("Ask")
y = pimoroni.BUTTONS[15]
print(json.dumps({{"screens": out, "frames": deck.display.frames}}))
"""


def test_every_screen_renders_on_cpython():
    code = SCRIPT.format(tools=str(REPO / "tools" / "deck-device"))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       timeout=120, cwd=REPO)
    assert r.returncode == 0, r.stderr[-3000:]
    data = json.loads(r.stdout.strip().splitlines()[-1])
    screens = data["screens"]
    assert {"Ask", "Question", "Agents", "Locked", "Pet"} <= set(screens)
    for name, colours in screens.items():
        assert colours > 3, "{} drew next to nothing".format(name)
    assert data["frames"] >= len(screens)


def test_keys_follow_the_deck_layout():
    from agent_deck_tray import virtual_deck

    assert [virtual_deck.KEYS[k] for k in "qwas"] == ["X", "Y", "A", "B"]
