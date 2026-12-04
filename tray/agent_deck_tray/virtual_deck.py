"""The virtual deck: the deck's own code (device/, lib/) in an always-on-top window, so you
can use Agent Deck without building one (add-virtual-deck).

    agent-deck virtual            # the app's menu starts it (Show virtual deck)

A separate process, like the setup guide: the deck's modules are globals, and Tk wants the
main thread. The deck runs on a worker thread against stand-in hardware (virtual_hw/) and
talks to the app's bridge over deck_socket (host/deck_socket.py) with the USB protocol, so
the bridge treats it as a deck: same snapshots, same answer rules, the lock sync.

Keys while the window has focus: q w / a s are X Y / A B as laid out on the deck (also
x y a b); hold a key to hold the button. Escape closes the window. Mouse: the drawn buttons.
"""

import json
import sys
import threading
import time
import types

# The deck's screen at its own 240 x 320 by default (about the real deck's size on a Retina
# screen): a small widget. VIRTUAL_DECK_SCALE = 2 in your board settings doubles it.
PAD, BTN_H, BTN_W = 8, 18, 46
KEYS = {"q": "X", "w": "Y", "a": "A", "s": "B", "x": "X", "y": "Y", "b": "B"}
PINS = {"A": 12, "B": 13, "X": 14, "Y": 15}  # lib/hardware.py
BODY, BEZEL, BTN, BTN_ON, TEXT = "#f0f1f4", "#11131a", "#969cac", "#4f8cff", "#6e7486"


class SocketLink(types.ModuleType):
    """`link` for the deck: read_messages() / send() over the bridge's deck socket instead
    of USB serial. Reconnects every 2 s while the bridge isn't there (the deck shows
    "host lost" meanwhile, as with a board)."""

    def __init__(self, connect):
        super().__init__("link")
        self.connect = connect
        self.sock = None
        self.buf = b""
        self.next_try = 0.0

    def _ensure(self):
        if self.sock is None and time.monotonic() >= self.next_try:
            self.next_try = time.monotonic() + 2
            self.sock = self.connect()
            if self.sock:
                self.sock.setblocking(False)
        return self.sock

    def _drop(self):
        try:
            self.sock.close()
        except (OSError, AttributeError):
            pass
        self.sock, self.buf = None, b""

    def read_messages(self, budget=768):
        out = []
        s = self._ensure()
        if not s:
            return out
        try:
            chunk = s.recv(65536)
            if not chunk:
                self._drop()
                return out
            self.buf += chunk
        except BlockingIOError:
            pass
        except OSError:
            self._drop()
            return out
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            try:
                msg = json.loads(line)
                if isinstance(msg, dict):
                    out.append(msg)
            except ValueError:
                pass
        return out

    def send(self, msg):
        s = self._ensure()
        if not s:
            return
        try:
            s.setblocking(True)
            s.sendall((json.dumps(msg) + "\n").encode())
            s.setblocking(False)
        except OSError:
            self._drop()


def board_config():
    """The deck's config module: device/config.py with your board settings on top, as a
    board install stages it (host/deviceset.py)."""
    import userconfig  # host/, on sys.path through bridgepath
    from agent_deck_tray import bridgepath

    src = (bridgepath.DEVICE / "config.py").read_text()
    try:
        src += "\n" + userconfig.board_file().read_text()
    except OSError:
        pass
    mod = types.ModuleType("config")
    try:
        exec(compile(src, "config.py", "exec"), mod.__dict__)
    except Exception as e:  # a broken settings file: the defaults
        print("virtual deck: board settings ignored:", e, file=sys.stderr)
        exec(compile((bridgepath.DEVICE / "config.py").read_text(), "config.py", "exec"),
             mod.__dict__)
    mod.MOUNT = "portrait"  # the window is drawn in portrait
    return mod


def load_deck(connect=None):
    """Import the deck (device/main.py) on stand-in hardware. Returns the main module."""
    from agent_deck_tray import bridgepath, virtual_hw

    virtual_hw.install()
    sys.modules["config"] = board_config()
    for p in (str(bridgepath.LIB), str(bridgepath.DEVICE)):
        if p not in sys.path:
            sys.path.insert(1, p)
    import deck_socket

    sys.modules["link"] = SocketLink(connect or deck_socket.connect)
    import main

    return main


class Window:
    def __init__(self, deck):
        import tkinter as tk

        import pimoroni

        from agent_deck_tray import macos

        self.tk = tk
        self.deck = deck
        self.display = deck.display
        self.buttons = {k: pimoroni.BUTTONS[PINS[k]] for k in PINS}
        self.led = pimoroni.LED[0] if pimoroni.LED else None
        self.root = tk.Tk(className="Agent Deck")
        macos.dock_identity()
        self.root.title("Agent Deck")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        self.scale = max(1, min(3, int(getattr(sys.modules.get("config"), "VIRTUAL_DECK_SCALE",
                                                    1) or 1)))
        sw, sh = self.display.w * self.scale, self.display.h * self.scale
        self.w, self.h = sw + 2 * PAD, sh + 2 * PAD + 2 * (BTN_H + PAD)
        c = self.canvas = tk.Canvas(self.root, width=self.w, height=self.h, bg=BODY,
                                    highlightthickness=0)
        c.pack()
        top = PAD + BTN_H + PAD
        c.create_rectangle(PAD - 3, top - 3, PAD + sw + 3, top + sh + 3, fill=BEZEL,
                           outline=BEZEL)
        self.photo = None
        self.screen = c.create_image(PAD, top, anchor="nw")
        self.spots = {}
        bx = PAD + BTN_W / 2 + 14
        for name, (cx, cy) in {"X": (bx, PAD + BTN_H / 2),
                               "Y": (self.w - bx, PAD + BTN_H / 2),
                               "A": (bx, self.h - PAD - BTN_H / 2),
                               "B": (self.w - bx, self.h - PAD - BTN_H / 2)}.items():
            item = c.create_oval(cx - BTN_W / 2, cy - BTN_H / 2, cx + BTN_W / 2, cy + BTN_H / 2,
                                 fill=BTN, outline="")
            key = {v: k for k, v in KEYS.items() if k in "qwas"}[name]
            label = c.create_text(cx, cy, text="{} {}".format(name, key), fill="white",
                                  font=("Helvetica", 10, "bold"))
            self.spots[name] = item
            for it in (item, label):  # the label is on top: clicks on it count too
                c.tag_bind(it, "<ButtonPress-1>", lambda e, n=name: self.press(n, True))
                c.tag_bind(it, "<ButtonRelease-1>", lambda e, n=name: self.press(n, False))
        lx, ly = self.w / 2, PAD + BTN_H / 2
        self.led_glow = c.create_oval(lx - 9, ly - 9, lx + 9, ly + 9, fill=BODY, outline="")
        self.led_dot = c.create_oval(lx - 4, ly - 4, lx + 4, ly + 4, fill="#3a3d48",
                                     outline="")
        self.root.bind("<KeyPress>", lambda e: self.key(e, True))
        self.root.bind("<KeyRelease>", lambda e: self.key(e, False))
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.frames = -1
        self.root.after(30, self.tick)

    def press(self, name, down):
        self.buttons[name].down = down
        self.canvas.itemconfigure(self.spots[name], fill=BTN_ON if down else BTN)

    def key(self, event, down):
        name = KEYS.get((event.char or event.keysym or "").lower())
        if name and self.buttons[name].down != down:
            self.press(name, down)

    def tick(self):
        from PIL import ImageTk

        if self.display.frames != self.frames:
            self.frames = self.display.frames
            img = self.display.image()
            if self.scale > 1:
                img = img.resize((img.width * self.scale, img.height * self.scale), 0)
            self.photo = ImageTk.PhotoImage(img)
            self.canvas.itemconfigure(self.screen, image=self.photo)
        if self.led:
            # The board's LED is bright even at the deck's dim levels (working is 1/4); a
            # drawn dot isn't, so show the colour at full strength, as the eye sees the LED.
            r, g, b = self.led.rgb
            on = any(self.led.rgb)
            k = 255 / max(1, r, g, b)
            col = "#{:02x}{:02x}{:02x}".format(*(min(255, int(v * k)) for v in (r, g, b)))
            self.canvas.itemconfigure(self.led_dot, fill=col if on else "#3a3d48")
            self.canvas.itemconfigure(self.led_glow, fill=_mix(col, BODY, 0.55) if on else BODY)
        self.root.after(33, self.tick)

    def run(self):
        self.root.mainloop()


def _mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    mixed = (round(x * (1 - t) + y * t) for x, y in zip(pa, pb, strict=True))
    return "#{:02x}{:02x}{:02x}".format(*mixed)


def main():
    deck = load_deck()
    win = Window(deck)

    def loop():
        try:
            deck.run()
        except Exception as e:  # the window shows the deck's error screen
            deck.show_error(e)
            import traceback

            traceback.print_exc()

    threading.Thread(target=loop, name="deck", daemon=True).start()
    win.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
