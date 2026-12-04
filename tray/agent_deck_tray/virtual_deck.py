"""The virtual deck: the deck's own code (device/, lib/) in a small window, so you can use
Agent Deck without building one (add-virtual-deck).

    agent-deck virtual            # the app's menu starts it (Show virtual deck)

A separate process, like the setup guide: the deck's modules are globals, and Tk wants the
main thread. The deck runs on a worker thread against stand-in hardware (virtual_hw/) and
talks to the app's bridge over deck_socket (host/deck_socket.py) with the USB protocol, so
the bridge treats it as a deck: same snapshots, same answer rules, the lock sync.

Keys while the window has focus: settings.VIRTUAL_KEYS (q w / a s) are X Y / A B as laid out
on the deck, shown as keycaps under the buttons; hold a key to hold the button. Escape closes
the window. The app's global shortcut (settings.VIRTUAL_SHORTCUT, ctrl+alt+cmd+d) brings it
up with focus, or sends it away when it has focus: it writes "toggle" to the window's stdin.
"""

import json
import sys
import threading
import time
import types

PINS = {"A": 12, "B": 13, "X": 14, "Y": 15}  # lib/hardware.py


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
    """The deck's body (virtual_skin.py) with the live screen, the buttons and the LED.
    Not on top of other windows unless settings.VIRTUAL_ON_TOP; the app's shortcut brings it
    up ("toggle" on stdin)."""

    def __init__(self, deck, keys="qwas", on_top=False, scale=1):
        import tkinter as tk

        import pimoroni
        from PIL import ImageTk

        from agent_deck_tray import macos
        from agent_deck_tray import virtual_skin as skin

        self.tk, self.ImageTk, self.skin = tk, ImageTk, skin
        self.deck = deck
        self.display = deck.display
        self.buttons = {k: pimoroni.BUTTONS[PINS[k]] for k in PINS}
        self.led = pimoroni.LED[0] if pimoroni.LED else None
        self.keymap = key_map(keys)
        self.caps = {v: k for k, v in self.keymap.items() if len(k) == 1}
        self.scale = max(1, min(3, int(scale or 1)))
        self.root = tk.Tk(className="Agent Deck")
        macos.dock_identity()
        self.root.title("Agent Deck")
        if on_top:
            self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        self.lay = skin.layout(self.display.w * self.scale, self.display.h * self.scale)
        lay = self.lay
        c = self.canvas = tk.Canvas(self.root, width=lay.w, height=lay.h, highlightthickness=0,
                                    bg="#16181f")
        c.pack()
        self.images = {}  # keep PhotoImages alive
        self.images["body"] = self._photo(skin.body(lay, self.caps, 2))
        c.create_image(0, 0, anchor="nw", image=self.images["body"])
        self.screen = c.create_image(*lay.screen, anchor="nw")
        self.pills = {}
        for name, (x0, y0, _, _) in lay.buttons.items():
            for down in (False, True):
                self.images[(name, down)] = self._photo(skin.button(name, down, 2))
            self.pills[name] = c.create_image(x0, y0, anchor="nw",
                                              image=self.images[(name, False)])
            c.tag_bind(self.pills[name], "<ButtonPress-1>", lambda e, n=name: self.press(n, True))
            c.tag_bind(self.pills[name], "<ButtonRelease-1>",
                       lambda e, n=name: self.press(n, False))
        self.led_rgb = "unset"
        self.led_item = c.create_image(*lay.led, anchor="center")
        self.root.bind("<KeyPress>", lambda e: self.key(e, True))
        self.root.bind("<KeyRelease>", lambda e: self.key(e, False))
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.root.bind("<FocusOut>", lambda e: self.release_all())
        self.frames = -1
        self.commands = []  # from the app on stdin (the shortcut)
        threading.Thread(target=self._stdin, daemon=True).start()
        self.root.after(30, self.tick)
        self.front()

    def _photo(self, img):
        """A Pillow image drawn at 2x as a Tk image at 1x points (halved: crisp, smooth)."""
        if img.width % 2 == 0 and self.scale == 1:
            img = img.resize((img.width // 2, img.height // 2), 1)  # LANCZOS
        elif self.scale > 1:
            img = img.resize((img.width * self.scale // 2, img.height * self.scale // 2), 1)
        return self.ImageTk.PhotoImage(img)

    def _stdin(self):
        for line in sys.stdin:
            self.commands.append(line.strip())
        self.commands.append("quit")  # the app is gone: so is the window

    def front(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        from agent_deck_tray import macos

        macos.activate()

    def toggle(self):
        if self.root.focus_displayof() is not None and self.root.state() == "normal":
            self.root.iconify()  # had focus: get out of the way
        else:
            self.front()

    def press(self, name, down):
        self.buttons[name].down = down
        self.canvas.itemconfigure(self.pills[name], image=self.images[(name, down)])

    def release_all(self):
        for name, b in self.buttons.items():
            if b.down:
                self.press(name, False)

    def key(self, event, down):
        name = self.keymap.get((event.char or "").lower()) or self.keymap.get(
            (event.keysym or "").lower())
        if name and self.buttons[name].down != down:
            self.press(name, down)

    def tick(self):
        while self.commands:
            cmd = self.commands.pop(0)
            if cmd == "toggle":
                self.toggle()
            elif cmd == "quit":
                self.root.destroy()
                return
        if self.display.frames != self.frames:
            self.frames = self.display.frames
            img = self.display.image()
            if self.scale > 1:
                img = img.resize((img.width * self.scale, img.height * self.scale), 0)
            self.images["screen"] = self.ImageTk.PhotoImage(img)
            self.canvas.itemconfigure(self.screen, image=self.images["screen"])
        if self.led:
            r, g, b = self.led.rgb
            # The board's LED is bright even at the deck's dim levels (working is 1/4): show
            # the hue at full strength, as the eye sees the real one.
            rgb = None if not any((r, g, b)) else tuple(
                min(255, int(v * 255 / max(r, g, b))) for v in (r, g, b))
            if rgb != self.led_rgb:
                self.led_rgb = rgb
                self.images["led"] = self._photo(self.skin.led(rgb, 2))
                self.canvas.itemconfigure(self.led_item, image=self.images["led"])
        self.root.after(33, self.tick)

    def run(self):
        self.root.mainloop()


def key_map(keys):
    """settings.VIRTUAL_KEYS ("qwas": the keys for X Y A B) -> {key: button}; the printed
    letters x y a b also work unless one of them is taken."""
    keys = (str(keys or "") + "qwas")[:4].lower()
    out = {"x": "X", "y": "Y", "a": "A", "b": "B"}
    for k in list(out):
        if k in keys:
            del out[k]
    out.update({k: n for k, n in zip(keys, "XYAB", strict=True)})
    return out


def main():
    import settings  # host/settings.py with your bridge settings (bridgepath)

    deck = load_deck()
    win = Window(deck, keys=getattr(settings, "VIRTUAL_KEYS", "qwas"),
                 on_top=getattr(settings, "VIRTUAL_ON_TOP", False),
                 scale=getattr(settings, "VIRTUAL_SCALE", 1))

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
