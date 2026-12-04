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

    keys = virtual_deck.key_map("qwas")
    assert [keys[k] for k in "qwas"] == ["X", "Y", "A", "B"]
    assert keys["x"] == "X" and keys["y"] == "Y" and keys["b"] == "B", "printed letters too"
    custom = virtual_deck.key_map("ijkl")
    assert [custom[k] for k in "ijkl"] == ["X", "Y", "A", "B"]


def test_shortcut_parsing():
    from agent_deck_tray import hotkey

    assert hotkey.parse("alt+cmd+d") == (2, 0x0800 | 0x0100)
    assert hotkey.parse("ctrl + shift + 5") == (23, 0x1000 | 0x0200)
    assert hotkey.parse("d") is None, "a bare key would steal typing"
    assert hotkey.parse("cmd+F13") is None and hotkey.parse("") is None
    assert hotkey.label("ctrl+alt+cmd+d") == "\u2303\u2325\u2318D"
    # macOS's own shortcuts still fire alongside ours: alt+cmd+d hid the Dock (2026-12-04)
    assert hotkey.system_use("Cmd + Alt + D") == "shows and hides the Dock"
    assert hotkey.system_use("ctrl+alt+cmd+d") is None
    assert not hotkey.register("alt+cmd+d", lambda: None)


def test_the_window_skin_shows_which_key_presses_each_button():
    from agent_deck_tray import virtual_skin as skin

    lay = skin.layout(240, 320)
    img = skin.body(lay, {"X": "q", "Y": "w", "A": "a", "B": "s"}, 2)
    assert img.size == (lay.w * 2, lay.h * 2)
    # under each button: a keycap (lighter than the body behind it)
    for name, (x0, _, x1, y1) in lay.buttons.items():
        px = img.getpixel((int((x0 + x1)), int((y1 + 3) * 2 + 1)))
        assert sum(px[:3]) > sum(skin.BODY_BOTTOM) - 30, name
    assert lay.w < 300 and lay.h < 470, "a small widget"
