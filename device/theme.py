"""agent-deck themes: pick one with config THEME (THEMES below). The names say what you see:
matrix_hacker, amber_terminal, synthwave_daemon, glitch_ghost, pocket_mono, deep_ocean,
paper_desk. The first names (hoodie, crt, daemon, glitch) still work (ALIASES).

A theme is the look of every screen: colour roles, the pixel-art pet and its moods,
backdrops, panel and title styles, and the boot / service / no-host screens. The deck code
only uses roles (theme.ok, theme.warn, theme.panel(...)); it never picks colours.

Colour roles (all themes):
    bg, panel_pen, line  screen background, card fill, card border
    fg, text, dim        theme colour, body text, secondary text
    ok, warn, err        working / allowed, needs you, denied / error
    info, plan           questions, plans
Agent tags use AGENTS colours (claude orange, opencode blue, ...), shared by all themes.

Drawing has two speeds (gfx.py explains the mask):
    backdrop(kind)        full background, once per full render
    step(kind, t)         animate the background by one fast frame; only free cells
    pet(...)              pet + its decor, restoring its own zone first; redrawn at PET_FPS
kind is "full" (boot, no host, service) or "ui" (screens with content on top).
Pet moods: idle, work, ask, sleep, ok, err.
"""

import gfx
import ui
from gfx import H, W

P = ui.pen

AGENTS = {
    "claude": P(255, 140, 60), "opencode": P(90, 170, 255), "pi": P(190, 120, 255),
    "omp": P(0, 220, 220), "codex": P(235, 235, 235), "gemini": P(80, 140, 255),
    "cursor": P(200, 200, 210), "copilot": P(120, 200, 120), "kiro": P(170, 110, 255),
}


class Theme:
    name = "base"
    title = "Agent Deck"
    prompt = ">"
    boot_lines = ()
    rows: tuple = ()
    pal: dict = {}
    moods: dict = {}  # mood -> (frame A patches, frame B patches); "blink" -> (patches,)
    walk: tuple = ()  # extra patches on odd frames (legs, tail), not while asleep
    # Colour roles; every theme sets all of them in __init__.
    bg = panel_pen = line = fg = text = dim = ok = warn = err = info = plan = done = 0

    def __init__(self, fps=30):
        self.fps = fps
        self.agent_pens = AGENTS
        self._cache = {}
        self.pet_args = None  # last pet() call, for redraws at PET_FPS
        self.cur_box = None  # blinking cursor (x, y, w, h)

    # -- roles --
    def state_pen(self, s):
        return {"ask": self.warn, "run": self.ok, "done": self.done, "err": self.err,
                "review": self.info}.get(s, self.dim)

    def agent_pen(self, name):
        return self.agent_pens.get(name, self.text)

    # -- pieces --
    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x, y, w, h, self.panel_pen)
        gfx.box(x, y, w, h, edge if edge is not None else self.line)

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x, y, self.fg, scale)

    def cursor(self, s, x, y, scale=1):
        self.cur_box = (x + gfx.width(s, scale) + 2, y, gfx.width("_", scale) - 1,
                        gfx.height(scale))
        gfx.rect(*self.cur_box, self.fg)

    def blink(self, on):
        if self.cur_box:
            gfx.rect(*self.cur_box, self.fg if on else self.panel_pen)

    # -- pet --
    def _sprite(self, mood, frame):
        odd = frame % 2
        blink = mood in ("idle", "ok") and frame % 23 == 7
        key = (mood, odd, blink)
        hit = self._cache.get(key)
        if hit is None:
            a, b = (self.moods.get(mood) or ((), ())) + ((),) * 0
            patches = list(b if odd else a)
            if blink:
                patches += self.moods.get("blink", ((),))[0]
            if odd and mood != "sleep":
                patches += self.walk
            rows = gfx.patch(self.rows, patches) if patches else self.rows
            hit = (gfx.runs(rows, self.pal), len(rows[0]), len(rows))
            if len(self._cache) > 24:
                self._cache.clear()
            self._cache[key] = hit
        return hit

    def pet(self, mood, cx, cy, s, frame=0, kind="ui", y_min=0, y_max=H):
        r, cols, nrows = self._sprite(mood, frame)
        w, h = cols * s, nrows * s
        x, y = cx - w // 2, cy - h // 2
        sc = max(1, s // 2)
        zx, zy = max(0, x - 12 * sc), max(y_min, y - 8 * sc)
        zw, zh = min(W, x + w + 12 * sc) - zx, min(y_max, y + h + 3 * sc) - zy
        self.restore(kind, zx, zy, zw, zh)
        gfx.block(zx, zy, zw, zh)  # the backdrop animation stays out of the pet's zone
        self.draw_sprite(r, x, y, s)
        self.mood_decor(mood, x, y, w, h, s, frame)
        self.pet_args = (mood, cx, cy, s, kind, y_min, y_max)

    def redraw_pet(self, frame):
        if self.pet_args:
            mood, cx, cy, s, kind, y0, y1 = self.pet_args
            self.pet(mood, cx, cy, s, frame, kind, y0, y1)

    def draw_sprite(self, r, x, y, s):
        gfx.draw_runs(r, x, y, s)

    def mood_decor(self, mood, x, y, w, h, s, frame):
        sc = min(2, max(1, s // 2))  # a big pet keeps small decor
        if mood == "ask":
            if frame % 2 == 0:
                gfx.text("!", x + w - s, y - 3 * sc, self.warn, sc * 2)
        elif mood == "sleep":
            gfx.text("z", x + w - s, y + s, self.dim, sc)
            gfx.text("Z", x + w + sc * 2, y - sc * 4 - (frame % 3) * sc, self.dim, sc + 1)
        elif mood == "work":
            bits = ("01", "10", "11", "00")
            gfx.text(bits[frame % 4], x - sc * 10, y + s + (frame % 3) * sc, self.dim, sc)
            gfx.text(bits[(frame + 2) % 4], x + w + sc * 2, y + 3 * s - (frame % 3) * sc,
                     self.dim, sc)
        elif mood == "ok":
            gfx.text("ok", x + w, y, self.ok, sc + 1)
        elif mood == "err":
            gfx.text("x", x + w, y, self.err, sc + 1)

    # -- background --
    def backdrop(self, kind):
        gfx.rect(0, 0, W, H, self.bg)

    def restore(self, kind, x, y, w, h):
        """Repaint the background of one region (the pet's zone)."""
        if w > 0 and h > 0:
            gfx.rect(x, y, w, h, self.bg)

    def step(self, kind, t):
        """Advance the background one fast frame. Returns 0 (nothing drawn), 1 (drawn) or
        2 (drawn over the UI: the caller re-renders soon)."""
        return 0

    def post(self, kind):
        """Effects drawn over everything at a full render (scanlines, glitches)."""

    # -- whole screens --
    def boot(self, frac, frame=0, status=None):
        self.backdrop("full")
        gfx.mark(True)
        self.pet("work" if frac < 1 else "ok", W // 2, 96, 6, frame, "full", 0, 160)
        self.heading(self.title, 164, 3)
        self.panel(8, 196, W - 16, 98)
        y = 202
        lines = list(self.boot_lines)
        if status:
            lines[-1] = (status, lines[-1][1])
        for s, role in lines:
            gfx.text(gfx.fit(s, W - 28), 14, y, getattr(self, role))
            y += 13
        self.cursor(lines[-1][0], 14, y - 13)
        gfx.bar(14, y + 6, W - 28, 10, frac, self.fg, self.line)
        gfx.text("{}%".format(int(frac * 100)), 14, y + 22, self.dim)
        gfx.right("usb:cdc v0.3", y + 22, self.dim, 1, 14)
        gfx.mark(False)
        self.post("full")

    def service(self, frame=0, msg="updating the deck"):
        """The computer drives the board (a deploy, a test): the theme's look, its pet at
        work, and a plain message."""
        self.backdrop("full")
        gfx.mark(True)
        self.heading(self.title, 22, 3)
        gfx.rect(0, 58, W, 22, self.warn)
        gfx.centre("SERVICE MODE", 61, self.bg, 2)
        self.pet("work", W // 2, 140, 5, frame, "full", 86, 196)
        self.panel(8, 206, W - 16, 64)
        gfx.text(self.prompt + " " + gfx.fit(msg, W - 40 - gfx.width(self.prompt)), 14, 212,
                 self.fg)
        gfx.text("Agent Deck on your computer", 14, 228, self.dim)
        gfx.text("is using the board.", 14, 242, self.dim)
        gfx.text("Don't unplug it.", 14, 256, self.warn)
        gfx.mark(False)
        self.post("full")

    def lock(self, frame, n):
        """The computer is locked: the pet asleep and only counts (the bridge sends no
        names or text). n = [requests, working, finished, failed]."""
        self.backdrop("full")
        gfx.mark(True)
        self.pet("sleep", W // 2, 96, 6, frame, "full", 0, 158)
        self.heading("LOCKED", 162, 3)
        rows = [(c, s, pen) for c, s, pen in (
            (n[0], "waiting for you", self.warn), (n[3], "failed", self.err),
            (n[2], "your turn", self.done), (n[1], "working", self.fg)) if c]
        self.panel(8, 198, W - 16, 26 + 15 * max(1, len(rows)))
        gfx.text(self.prompt + " screen locked", 14, 204, self.fg)
        y = 220
        for c, s, pen in rows:
            gfx.text("{} {}".format(c, s), 14, y, pen)
            y += 15
        if not rows:
            gfx.text("all quiet", 14, y, self.dim)
        gfx.mark(False)
        self.post("full")

    def nohost(self, frame=0, seen=False):
        self.backdrop("full")
        gfx.mark(True)
        self.pet("sleep", W // 2, 110, 6, frame, "full", 0, 172)
        self.heading(self.title, 176, 3)
        self.panel(8, 210, W - 16, 62)
        gfx.text(self.prompt + (" host lost" if seen else " waiting for host"), 14, 216, self.fg)
        gfx.text("start Agent Deck", 14, 232, self.dim)
        gfx.text("on your computer", 14, 246, self.text)
        self.cursor("on your computer", 14, 246)
        gfx.mark(False)
        self.post("full")


class Hoodie(Theme):
    """Faceless hacker in a hood behind a sticker-covered laptop; Matrix rain with colour."""

    name = "matrix_hacker"
    title = "Agent Deck"
    prompt = "root@deck:~#"
    boot_lines = (("root@deck:~# ./agent-deck", "fg"), ("[ ok ] usb cdc link", "dim"),
                  ("[ ok ] fb 240x320 rgb565", "dim"), ("[ .. ] handshake cmux", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(0, 8, 3), P(3, 20, 8), P(20, 90, 34)
        self.fg, self.text, self.dim = P(57, 255, 20), P(205, 255, 205), P(50, 140, 60)
        self.ok, self.warn, self.err = P(57, 255, 20), P(255, 190, 0), P(255, 50, 80)
        self.info, self.plan = P(0, 220, 255), P(190, 120, 255)
        self.done = self.info
        self.pens = {
            "full": ((P(220, 255, 220), P(57, 230, 40), P(22, 130, 30), P(8, 64, 16)),
                     (P(0, 220, 255), P(255, 60, 200), P(255, 190, 0))),
            "ui": ((P(60, 170, 70), P(24, 100, 34), P(12, 60, 20), P(6, 34, 12)),
                   (P(0, 110, 130), P(130, 30, 100), P(130, 96, 0))),
        }
        self.rain = {}
        self.pal = {"h": P(24, 50, 30), "H": P(46, 88, 54), "f": P(3, 6, 4),
                    "e": P(57, 255, 20), "a": self.warn, "r": self.err, "g": self.ok,
                    "d": P(25, 110, 25), "l": P(62, 68, 80), "L": P(112, 120, 134),
                    "R": P(255, 60, 90), "c": P(0, 220, 255), "y": P(255, 210, 0),
                    "m": P(255, 60, 200), "G": P(57, 255, 20)}
        self.rows = (
            "......hhhh......",
            "....hhHHHHhh....",
            "...hHHhhhhHHh...",
            "..hHhffffffhHh..",
            "..hHffffffffHh..",
            ".hHffffffffffHh.",
            ".hHffeeffeeffHh.",
            ".hHffffffffffHh.",
            ".hHffffffffffHh.",
            "..hHffffffffHh..",
            ".hhhHffffffHhhh.",
            "hhhhhHHHHHHhhhhh",
            "hhlRRllllllcllhh",
            "hhllllllGGlyllhh",
            "hhlmllllllllllhh",
            "LLLLLLLLLLLLLLLL",
        )
        eyes_down = ((6, "ffffffffff", 3), (7, "ffeeffeeff", 3))
        self.moods = {
            "idle": ((), ()),
            "blink": (((6, "ffffffffff", 3), (7, "ffddffddff", 3)),),
            "work": (eyes_down + ((13, "GG", 8),),
                     eyes_down + ((13, "ll", 8), (8, "ffffddffff", 3))),
            "ask": (((6, "ffaaffaaff", 3),), ((6, "ffaaffaaff", 3), (7, "ffaaffaaff", 3))),
            "sleep": (((6, "ffffffffff", 3), (7, "ffddffddff", 3), (13, "ll", 8)),) * 2,
            "ok": (((6, "ffggffggff", 3),),) * 2,
            "err": (((6, "ffrrffrrff", 3), (13, "RR", 8)), ((6, "ffrrffrrff", 3),)),
        }

    def _rain(self, kind):
        r = self.rain.get(kind)
        if r is None:
            r = self.rain[kind] = gfx.Rain(self.fps, 3 if kind == "full" else 2, 3)
        return r

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x + 1, y + 1, self.pens["full"][0][3], scale)
        gfx.text(s, x, y, self.fg, scale)

    def panel(self, x, y, w, h, edge=None):
        e = edge if edge is not None else self.line
        gfx.rect(x, y, w, h, self.panel_pen)
        gfx.box(x, y, w, h, e)
        for cx, cy in ((x, y), (x + w - 4, y), (x, y + h - 2), (x + w - 4, y + h - 2)):
            gfx.rect(cx, cy, 4, 2, self.fg if edge is None else e)  # corner ticks

    def backdrop(self, kind):
        gfx.rect(0, 0, W, H, self.bg)
        pens, acc = self.pens[kind]
        self._rain(kind).draw_all(pens, acc)

    def step(self, kind, t):
        pens, acc = self.pens[kind]
        return 1 if self._rain(kind).step(pens, acc, self.bg) else 0


class CRT(Theme):
    """Amber phosphor terminal robot with an antenna; C64-style boot."""

    name = "amber_terminal"
    title = "Agent Deck"
    prompt = ">"
    boot_lines = (("READY.", "fg"), ('LOAD "DECK",8,1', "fg"), ("SEARCHING FOR CMUX", "dim"),
                  ("LOADING", "fg"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(12, 7, 0), P(30, 18, 2), P(130, 86, 0)
        self.fg, self.text, self.dim = P(255, 176, 0), P(255, 222, 150), P(150, 100, 10)
        self.ok, self.warn, self.err = P(150, 255, 90), P(255, 236, 120), P(255, 80, 50)
        self.info, self.plan = P(120, 220, 255), P(255, 150, 210)
        self.done = self.info
        self.scan_pen, self.glow = P(6, 3, 0), P(34, 20, 2)
        self.roll = 0
        self.pal = {"a": P(160, 128, 74), "c": P(96, 74, 40), "C": P(160, 128, 74),
                    "s": P(22, 13, 2), "e": self.fg, "m": self.fg, "k": P(70, 56, 32),
                    "r": self.err, "g": self.ok, "w": self.warn, "d": P(120, 80, 0),
                    "L": P(255, 80, 50)}
        self.rows = (
            "........L.......",
            ".......a........",
            "..cccccccccccc..",
            ".cCCCCCCCCCCCCc.",
            ".cCssssssssssCc.",
            ".cCssssssssssCc.",
            ".cCsseesseessCc.",
            ".cCsseesseessCc.",
            ".cCssssssssssCc.",
            ".cCsssmmmmsssCc.",
            ".cCssssssssssCc.",
            ".cCCCCCCCCCCCCc.",
            "..cccccccccccc..",
            ".....kkkkkk.....",
            "....kkkkkkkk....",
            "...kk......kk...",
        )
        prompt = ((5, "ssssssssss", 3), (6, "sessssssss", 3), (7, "ssesssssss", 3),
                  (8, "sesssssss", 3), (9, "ssssssssss", 3))
        bang = ((4, "ssssrrssss", 3), (5, "ssssrrssss", 3), (6, "ssssrrssss", 3),
                (7, "ssssrrssss", 3), (8, "ssssssssss", 3), (9, "ssssrrssss", 3))
        self.moods = {
            "idle": ((), ((0, ".", 8),)),
            "blink": (((6, "ssssssssss", 3),),),
            "work": (prompt + ((8, "sesssmmmss", 3),), prompt),
            "ask": (tuple((r, t.replace("r", "w"), c) for r, t, c in bang), bang),
            "sleep": (((6, "ssssssssss", 3), (7, "ssddssddss", 3), (9, "ssssddssss", 3),
                       (0, ".", 8)),) * 2,
            "ok": (((6, "ssggssggss", 3), (7, "ssggssggss", 3), (9, "sssgsgssss", 3)),) * 2,
            "err": (((6, "ssrssssrss", 3), (7, "sssrssrsss", 3), (9, "ssrrrrrrss", 3)),) * 2,
        }

    def frame_border(self):
        c = self.pal["c"]
        for r in ((0, 0, W, 5), (0, H - 5, W, 5), (0, 0, 5, H), (W - 5, 0, 5, H)):
            gfx.rect(*r, c)
        for x, y in ((0, 0), (W - 3, 0), (0, H - 3), (W - 3, H - 3)):
            gfx.rect(x, y, 3, 3, gfx.BLACK)

    def draw_sprite(self, r, x, y, s):
        gfx.draw_runs(r, x, y, s)
        gfx.scan(x + 3 * s, y + 4 * s, 10 * s, 7 * s, self.pal["s"])

    def _band(self, kind, y, pen):
        """Repaint one 2-px row of the rolling refresh band, only where the row is free."""
        r = y // 10
        if 0 < r < gfx.ROWS - 1 and gfx.row_free(r):
            gfx.rect(5, y, W - 10, 2, pen)
            if pen == self.bg and kind == "full" and y < 183:
                gfx.rect(5, y + (y % 4 == 3), W - 10, 1, self.scan_pen)

    def step(self, kind, t):
        # A dim band sweeping down the glass, 2 px per frame; erased behind itself.
        old = self.roll
        self.roll = (old + 2) % (H - 10)
        self._band(kind, old, self.bg)
        self._band(kind, self.roll, self.glow)
        return 1

    def post(self, kind):
        if kind == "full":  # scanlines over the art and title only: text panels stay legible
            gfx.scan(5, 5, W - 10, 178, self.scan_pen, 4)
        self.frame_border()


class Daemon(Theme):
    """Horned Unix daemon with a tail on a synthwave grid."""

    name = "synthwave_daemon"
    title = "Agent Deck"
    prompt = "~$"
    boot_lines = (("~$ summon agent-deck", "fg"), ("binding /dev/cu.usbmodem", "dim"),
                  ("waking daemons...", "dim"), ("~$ cmux --listen", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(16, 4, 30), P(30, 8, 50), P(150, 40, 150)
        self.fg, self.text, self.dim = P(0, 230, 255), P(225, 225, 255), P(150, 90, 190)
        self.ok, self.warn, self.err = P(0, 255, 170), P(255, 220, 0), P(255, 46, 100)
        self.info, self.plan = P(0, 200, 255), P(255, 110, 230)
        self.done = self.info
        self.shadow = P(255, 46, 160)
        self.sun = (P(255, 220, 60), P(255, 160, 60), P(255, 100, 110), P(255, 46, 160))
        self.grid, self.floor = P(150, 40, 150), P(10, 0, 22)
        self.stars = (P(255, 255, 255), P(0, 230, 255), P(150, 90, 190))
        self.pal = {"h": P(0, 230, 255), "r": P(255, 46, 160), "R": P(176, 24, 112),
                    "w": P(255, 255, 255), "p": P(0, 200, 255), "m": P(70, 0, 40),
                    "t": P(0, 230, 255), "a": self.warn, "d": P(130, 10, 80), "g": self.ok,
                    "x": P(255, 230, 230)}
        self.rows = (
            "..h..........h..",
            "..hh........hh..",
            "...hrrrrrrrrh...",
            "...rrrrrrrrrr...",
            "..rrrrrrrrrrrr..",
            "..rrwwrrrrwwrr..",
            "..rrwprrrrwprr..",
            "..rrrrrrrrrrrr..",
            "..rrrwmmmmwrrr..",
            "...rrrrrrrrrr...",
            "....rrrrrrrr....",
            "...RRrrrrrrRR...",
            "..RR.rrrrrr.RR..",
            ".....rrrrrr....t",
            ".....rr..rr...t.",
            "....rrr..rrrtt..",
        )
        self.walk = ((13, "..t", 13), (14, ".t.", 13), (15, "tt..", 12))
        self.moods = {
            "idle": ((), ()),
            "blink": (((5, "rrrrrrrrrrrr", 2), (6, "rrddrrrrddrr", 2)),),
            "work": (((6, "rrpwrrrrpwrr", 2),), ((6, "rrwprrrrwprr", 2), (8, "rrrrwmmwrrrr", 2))),
            "ask": (((6, "rrwarrrrwarr", 2), (8, "rrrrrmmrrrrr", 2)),
                    ((5, "rrwwrrrrwwrr", 2), (6, "rrwarrrrwarr", 2), (8, "rrrrmmmmrrrr", 2))),
            "sleep": (((5, "rrrrrrrrrrrr", 2), (6, "rrddrrrrddrr", 2),
                       (8, "rrrrrddrrrrr", 2)),) * 2,
            "ok": (((6, "rrwgrrrrwgrr", 2),),) * 2,
            "err": (((5, "rrxrrrrrrxrr", 2), (6, "rrrxrrrrxrrr", 2)),) * 2,
        }

    @staticmethod
    def horizon(kind):
        return 150 if kind == "full" else H - 36

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x + 2, y + 2, self.shadow, scale)
        gfx.text(s, x, y, self.fg, scale)

    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x, y, w, h, self.panel_pen)
        e = edge if edge is not None else self.shadow
        gfx.rect(x, y, w, 2, e)
        gfx.rect(x, y + h - 1, w, 1, self.line)

    def _scene(self, kind, phase, y0=0, y1=H):
        hz = self.horizon(kind)
        if y0 < hz and kind == "full":
            gfx.synth_sun(self.sun, self.bg, hz)
        gfx.synth_floor(self.grid, self.shadow, self.floor, hz, phase, y0, y1)

    def backdrop(self, kind):
        gfx.rect(0, 0, W, H, self.bg)
        gfx.noise(self.stars, 40 if kind == "full" else 25, 5, self.horizon(kind))
        self._scene(kind, 0.0)

    def restore(self, kind, x, y, w, h):
        if w <= 0 or h <= 0:
            return
        gfx.rect(x, y, w, h, self.bg)
        hz = self.horizon(kind)
        if kind == "full" and y < hz + 2:
            gfx.display.set_clip(x, y, w, h)
            gfx.synth_sun(self.sun, self.bg, hz)
            gfx.display.remove_clip()

    def step(self, kind, t):
        """Scroll the floor grid toward the viewer, in bands of free cell rows."""
        hz = self.horizon(kind)
        period = max(1, self.fps * 2 // 3)
        phase = (t % period) / period
        drew = 0
        r = (hz + 2) // 10 + 1
        y0 = hz + 2
        while r <= gfx.ROWS:
            if r < gfx.ROWS and gfx.row_free(r):
                r += 1
                continue
            y1 = min(H, r * 10)
            if y1 > y0:
                gfx.synth_floor(self.grid, self.shadow, self.floor, hz, phase, y0, y1)
                drew = 1
            r += 1
            y0 = r * 10
        return drew


class Glitch(Theme):
    """Space-invader ghost with an RGB split; static and torn scanlines."""

    name = "glitch_ghost"
    title = "Agent Deck"
    prompt = "[sys]"
    boot_lines = (("[sys] boot sequence", "fg"), ("[sys] cdc link: up", "dim"),
                  ("[!!] host: not found", "err"), ("[sys] retrying...", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(4, 6, 22), P(10, 14, 40), P(0, 110, 130)
        self.fg, self.text, self.dim = P(0, 255, 200), P(220, 240, 255), P(70, 130, 170)
        self.ok, self.warn, self.err = P(0, 255, 140), P(255, 200, 0), P(255, 40, 90)
        self.info, self.plan = P(60, 160, 255), P(200, 90, 255)
        self.done = self.info
        self.split = (P(255, 0, 110), P(0, 110, 255))
        self.pal = {"x": self.fg, "e": P(6, 8, 28), "a": self.warn, "d": P(0, 110, 90),
                    "g": self.ok, "r": self.err}
        self.rows = (
            "......xxxx......",
            "...xxxxxxxxxx...",
            "..xxxxxxxxxxxx..",
            "..xxxeexxeexxx..",
            "..xxxeexxeexxx..",
            "..xxxxxxxxxxxx..",
            "....xxx..xxx....",
            "...xx.xxxx.xx...",
            "..xx........xx..",
        )
        self.walk = ((7, ".xx.xxxx.xx.", 2), (8, "..xx....xx..", 2))
        self.moods = {
            "idle": ((), ()),
            "blink": (((3, "xxxxxxxxxxxx", 2), (4, "xxxeexxeexxx", 2)),),
            "work": (((3, "xxeexxeexxxx", 2), (4, "xxeexxeexxxx", 2)),
                     ((3, "xxxxeexxeexx", 2), (4, "xxxxeexxeexx", 2))),
            "ask": (((3, "xxxaaxxaaxxx", 2), (4, "xxxaaxxaaxxx", 2)),
                    ((2, "xxxaaxxaaxxx", 2), (3, "xxxaaxxaaxxx", 2), (4, "xxxaaxxaaxxx", 2))),
            "sleep": (((3, "xxxxxxxxxxxx", 2), (4, "xxxddxxddxxx", 2)),) * 2,
            "ok": (((3, "xxxggxxggxxx", 2), (4, "xxxggxxggxxx", 2)),) * 2,
            "err": (((3, "xxxrxxxxrxxx", 2), (4, "xxxxrxxrxxxx", 2)),) * 2,
        }
        self.noise_pens = (self.dim,) + self.split

    def draw_sprite(self, r, x, y, s):
        o = s // 2 + 1
        gfx.draw_runs(r, x - o, y, s, self.split[0])
        gfx.draw_runs(r, x + o, y, s, self.split[1])
        gfx.draw_runs(r, x, y, s)

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x - 2, y, self.split[0], scale)
        gfx.text(s, x + 2, y, self.split[1], scale)
        gfx.text(s, x, y, gfx.WHITE, scale)

    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x, y, w, h, self.panel_pen)
        if edge is None:
            gfx.box(x - 1, y, w, h, self.split[0])
            gfx.box(x + 1, y, w, h, self.split[1])
        gfx.box(x, y, w, h, edge if edge is not None else self.line)

    def backdrop(self, kind):
        gfx.rect(0, 0, W, H, self.bg)
        gfx.noise(self.noise_pens, 260 if kind == "full" else 70, 11)

    def step(self, kind, t):
        """Static shimmer in free cells; every ~1.5 s a tear across the screen (2 = the
        caller re-renders a few frames later to heal the UI)."""
        n = 8 if kind == "full" else 4
        d = gfx.display
        for _ in range(n):
            c, r = gfx.rnd(gfx.COLS), gfx.rnd(gfx.ROWS)
            if gfx.free(c, r):
                x, y = 2 + 10 * c, 10 * r
                d.set_pen(self.bg)
                d.rectangle(x, y, 7, 10)
                for _ in range(gfx.rnd(3)):
                    d.set_pen(self.noise_pens[gfx.rnd(3)])
                    d.pixel(x + gfx.rnd(7), y + gfx.rnd(10))
        if t % max(1, self.fps * 3 // 2) == self.fps // 2:
            gfx.slices(2 if kind == "ui" else 4, 31 + t)
            return 2
        return 1

    def post(self, kind):
        if kind == "full":
            gfx.slices(7, 23)


class PocketMono(Theme):
    """Handheld-console look: four shades of green, a pixel cat, clouds drifting by."""

    name = "pocket_mono"
    title = "Agent Deck"
    prompt = "P1>"
    boot_lines = (("PRESS START", "fg"), ("LINK CABLE: OK", "dim"), ("SAVE FILE 1", "dim"),
                  ("FINDING CMUX", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        # the four shades, darkest to lightest: everything is one of them, plus the urgent
        # colours (a request or a failure has to stand out, even here)
        k0, k1, k2, k3 = P(15, 56, 15), P(48, 98, 48), P(139, 172, 15), P(155, 188, 15)
        self.shades = (k0, k1, k2, k3)
        self.bg, self.panel_pen, self.line = k0, P(26, 74, 26), k1
        self.fg, self.text, self.dim = k3, P(200, 220, 140), P(110, 150, 40)
        self.ok, self.warn, self.err = k3, P(255, 200, 40), P(255, 90, 70)
        self.info, self.plan = P(170, 230, 120), P(200, 230, 90)
        self.done = self.info
        self.pal = {"k": k0, "b": k2, "B": k3, "s": k1, "e": k0, "n": P(255, 140, 120),
                    "a": self.warn, "r": self.err, "g": P(220, 255, 160), "d": k1}
        self.rows = (
            "................",
            "..b.........b...",
            "..bb.......bb...",
            "..bBbbbbbbbBb...",
            "..bBBBBBBBBBb...",
            ".bBBBBBBBBBBBb..",
            ".bBBeeBBBeeBBb..",
            ".bBBeeBBBeeBBb..",
            ".bBBBBBnBBBBBb..",
            "..bBBBsBsBBBb...",
            "...bbbbbbbbb....",
            "...bBBBBBBBb..b.",
            "..bBBBBBBBBBbbb.",
            "..bBBBBBBBBBb...",
            "..bBBb...bBBb...",
            "..bbb.....bbb...",
        )
        eyes = (6, "BBBBBBBBBB", 2), (7, "BBBBBBBBBB", 2)
        self.walk = ((14, "bBBb..bBBb", 2), (11, "..", 13), (10, "b", 14))
        self.moods = {
            "idle": ((), ()),
            "blink": (((6, "BBBBBBBBBB", 2), (7, "BBddBBBddB", 2)),),
            "work": (((6, "BBBBBBBBBB", 2), (7, "BBeeBBBeeB", 2)),
                     ((6, "BBBBBBBBBB", 2), (7, "BBBeeBBBee", 2))),
            "ask": (((6, "BBaaBBBaaB", 2), (7, "BBaaBBBaaB", 2)),
                    ((5, "BBaaBBBaaBB", 2), (6, "BBaaBBBaaB", 2))),
            "sleep": (eyes + ((7, "BBddBBBddB", 2),),) * 2,
            "ok": (((6, "BgBBBBBgBB", 2), (7, "gBgBBBgBgB", 2)),) * 2,
            "err": (((6, "BrBrBBrBrB", 2), (7, "BBrBBBBrBB", 2)),) * 2,
        }
        self.cloud = [10, 140, 230]  # x of each cloud, scrolled left

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x + 1, y + 1, self.shades[1], scale)
        gfx.text(s, x, y, self.fg, scale)

    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x, y, w, h, self.panel_pen)
        e = edge if edge is not None else self.shades[2]
        gfx.box(x, y, w, h, e)
        gfx.rect(x + 2, y + h, w - 2, 2, self.shades[1])  # a hard drop shadow

    def _clouds(self, kind, erase=False):
        """Three blocky clouds near the top, in cells that are free."""
        # "ui": low on the screen, clear of the heading and the first rows
        rows = (2, 5, 9) if kind == "full" else (19, 23, 26)
        for i, x in enumerate(self.cloud):
            r = rows[i]
            for dx, dy, w in ((0, 0, 3), (-1, 1, 5)):
                for c in range(w):
                    cc = (x // 10 + dx + c) % gfx.COLS
                    rr = r + dy
                    if rr < gfx.ROWS and gfx.free(cc, rr):
                        gfx.display.set_pen(self.bg if erase else self.shades[1])
                        gfx.display.rectangle(2 + 10 * cc, 10 * rr + 2, 7, 6)

    def backdrop(self, kind):
        gfx.rect(0, 0, W, H, self.bg)
        for y in range(H - 6, H, 2):  # the ground line
            gfx.rect(0, y, W, 1, self.shades[1])
        self._clouds(kind)

    def step(self, kind, t):
        if t % max(1, self.fps // 2):  # clouds move one cell twice a second
            return 0
        self._clouds(kind, erase=True)
        self.cloud = [(x - 10) % (gfx.COLS * 10) for x in self.cloud]
        self._clouds(kind)
        return 1


class DeepOcean(Theme):
    """Calm deep water: navy and teal, a small octopus, bubbles rising past."""

    name = "deep_ocean"
    title = "Agent Deck"
    prompt = "~>"
    boot_lines = (("~> descending", "fg"), ("pressure: nominal", "dim"),
                  ("sonar: usb cdc", "dim"), ("~> pinging cmux", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(2, 14, 34), P(6, 30, 60), P(20, 90, 120)
        self.fg, self.text, self.dim = P(80, 230, 220), P(210, 240, 245), P(70, 130, 160)
        self.ok, self.warn, self.err = P(90, 240, 170), P(255, 200, 70), P(255, 90, 110)
        self.info, self.plan = P(110, 190, 255), P(200, 150, 255)
        self.done = self.info
        self.deep = P(1, 8, 22)
        self.bubble = (P(140, 220, 240), P(60, 140, 180), P(30, 90, 130))
        self.pal = {"o": P(255, 120, 150), "O": P(255, 170, 190), "w": P(255, 255, 255),
                    "e": P(20, 20, 50), "a": self.warn, "g": self.ok, "r": self.err,
                    "d": P(180, 80, 110)}
        self.rows = (
            "................",
            ".....oooooo.....",
            "...ooOOOOOOoo...",
            "..oOOOOOOOOOOo..",
            "..oOOOOOOOOOOo..",
            ".oOOwwOOOOwwOOo.",
            ".oOOweOOOOweOOo.",
            ".oOOOOOOOOOOOOo.",
            ".oOOOOOddOOOOOo.",
            "..oOOOOOOOOOOo..",
            "..ooOooOOooOoo..",
            ".o.o.oo..oo.o.o.",
            ".o.o..o..o..o.o.",
            "o..o..o..o..o..o",
            "o...o.o..o.o...o",
            "....o......o....",
        )
        self.walk = ((13, ".o.o..o..o..o.o.", 0), (14, ".o..o.o..o.o..o.", 0),
                     (15, "o..............o", 0))
        self.moods = {
            "idle": ((), ()),
            "blink": (((5, "OOOOOOOOOO", 3), (6, "OddOOOOddO", 3)),),
            "work": (((6, "OewOOOOewO", 3),), ((6, "OweOOOOweO", 3), (8, "OOOOddOOOO", 3))),
            "ask": (((5, "OwwOOOOwwO", 3), (6, "OaaOOOOaaO", 3)),
                    ((5, "OaaOOOOaaO", 3), (6, "OwwOOOOwwO", 3))),
            "sleep": (((5, "OOOOOOOOOO", 3), (6, "OddOOOOddO", 3)),) * 2,
            "ok": (((5, "OgOOOOOOgO", 3), (6, "gOgOOOOgOg", 3)),) * 2,
            "err": (((5, "OrOrOOrOrO", 3), (6, "OOrOOOOrOO", 3)),) * 2,
        }
        gfx.seed(5)
        self.bubbles = [[gfx.rnd(gfx.COLS), gfx.rnd(gfx.ROWS), 1 + gfx.rnd(3)]
                        for _ in range(9)]

    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x, y, w, h, self.panel_pen)
        gfx.box(x, y, w, h, edge if edge is not None else self.line)
        if edge is None:
            gfx.rect(x + 1, y + 1, w - 2, 1, self.dim)  # light from the surface

    def _sea(self, x, y, w, h):
        """The water: lighter at the top, darker towards the bottom, in 4 bands."""
        bands = (self.bg, self.bg, self.deep, self.deep)
        for i, pen in enumerate(bands):
            y0, y1 = max(y, i * H // 4), min(y + h, (i + 1) * H // 4)
            if y1 > y0:
                gfx.display.set_pen(pen)
                gfx.display.rectangle(x, y0, w, y1 - y0)

    def backdrop(self, kind):
        self._sea(0, 0, W, H)
        if kind == "full":  # sand ripples at the bottom (the deck's screens put hints there)
            for x in range(0, W, 40):
                gfx.rect(x + 6, H - 4, 22, 1, self.line)
        for b in self.bubbles:
            self._bubble(b, True)

    def restore(self, kind, x, y, w, h):
        if w > 0 and h > 0:
            self._sea(x, y, w, h)

    def _bubble(self, b, on):
        """One bubble in its 7x10 cell (the rain-cell grid), only when the cell is free."""
        c, r, size = b
        if not (0 <= r < gfx.ROWS) or not gfx.free(c, r):
            return
        x, y = 2 + 10 * c, 10 * r
        self._sea(x, y, 7, 10)
        if on:
            gfx.display.set_pen(self.bubble[3 - size])
            gfx.display.circle(x + 3, y + 5, size)
            if size > 1:  # a ring: the water shows through
                self._sea(x + 3, y + 5, 1, 1)

    def step(self, kind, t):
        drew = 0
        for i, b in enumerate(self.bubbles):
            if (t + i * 3) % max(1, self.fps // (2 + b[2])):
                continue
            self._bubble(b, False)
            b[1] -= 1
            if b[1] < 0:
                b[0], b[1], b[2] = gfx.rnd(gfx.COLS), gfx.ROWS - 1, 1 + gfx.rnd(3)
            self._bubble(b, True)
            drew = 1
        return drew


class PaperDesk(Theme):
    """A light theme for a bright desk: warm paper, ink-blue text, a sprout in a pot."""

    name = "paper_desk"
    title = "Agent Deck"
    prompt = "note:"
    boot_lines = (("note: open the notebook", "fg"), ("ruling the lines", "dim"),
                  ("sharpening pencils", "dim"), ("note: calling cmux", "info"))

    def __init__(self, fps=30):
        super().__init__(fps)
        self.bg, self.panel_pen, self.line = P(244, 238, 222), P(255, 252, 242), P(190, 182, 160)
        self.fg, self.text, self.dim = P(30, 60, 140), P(40, 40, 52), P(120, 116, 104)
        self.ok, self.warn, self.err = P(30, 140, 70), P(200, 110, 0), P(200, 40, 50)
        self.info, self.plan = P(20, 110, 190), P(130, 60, 170)
        self.done = self.info
        self.rule, self.margin = P(214, 224, 238), P(240, 170, 170)
        # darker agent colours: the shared ones are made for dark screens
        self.agent_pens = {
            "claude": P(200, 90, 20), "opencode": P(30, 110, 200), "pi": P(130, 70, 200),
            "omp": P(0, 130, 140), "codex": P(60, 60, 70), "gemini": P(40, 90, 200),
            "cursor": P(90, 90, 100), "copilot": P(40, 130, 60), "kiro": P(110, 60, 200)}
        self.pal = {"l": P(60, 160, 70), "L": P(110, 200, 100), "s": P(50, 120, 50),
                    "p": P(200, 100, 60), "P": P(230, 140, 90), "k": P(40, 40, 52),
                    "a": self.warn, "g": self.ok, "r": self.err, "d": P(150, 140, 120),
                    "w": P(255, 255, 255)}
        self.rows = (
            "......LL........",
            ".....LllL..LL...",
            "....LllllLLllL..",
            "....LlllllllllL.",
            ".....LlllLlllL..",
            "......LLLsLLL...",
            ".........s......",
            "...PPPPPPPPPPP..",
            "...PwkPPPPwkPP..",
            "....PPPPPPPPP...",
            "....PPPkkkPPP...",
            "....PPPPPPPPP...",
            ".....PPPPPPP....",
            ".....ppppppp....",
            "................",
            "................",
        )
        self.walk = ((0, "...LL...", 4), (1, "..LllL.LL.", 4))
        self.moods = {
            "idle": ((), ()),
            "blink": (((8, "PkkPPPPkkP", 4),),),
            "work": (((8, "PPwkPPPPwk", 3),), ((8, "PwkPPPPwkP", 3), (10, "PPPPkPPP", 5))),
            "ask": (((8, "PwaPPPPwaP", 3), (10, "PPPkkPPP", 5)),
                    ((8, "PaaPPPPaaP", 3), (10, "PPPkkPPP", 5))),
            "sleep": (((8, "PkkPPPPkkP", 4), (10, "PPPPPPP", 5)),) * 2,
            "ok": (((8, "PgPPPPPgPP", 4), (10, "PPkPPPkP", 5), (11, "PPPkkkPP", 5)),) * 2,
            "err": (((8, "PrPPPPPrPP", 4), (10, "PPPPPPPP", 5), (11, "PPkkkPPP", 5)),) * 2,
        }
        self.pencil = 0

    def panel(self, x, y, w, h, edge=None):
        gfx.rect(x + 2, y + 2, w, h, self.line)  # paper card with a soft shadow
        gfx.rect(x, y, w, h, self.panel_pen)
        gfx.box(x, y, w, h, edge if edge is not None else self.line)

    def heading(self, s, y, scale=2, x=None):
        x = (W - gfx.width(s, scale)) // 2 if x is None else x
        gfx.text(s, x, y, self.fg, scale)
        gfx.rect(x, y + gfx.height(scale) + 1, gfx.width(s, scale), 2, self.margin)

    def _paper(self, x, y, w, h):
        gfx.display.set_pen(self.bg)
        gfx.display.rectangle(x, y, w, h)
        gfx.display.set_pen(self.rule)
        for yy in range(((y + 9) // 12) * 12 + 2, y + h, 12):  # ruled lines
            gfx.display.rectangle(x, yy, w, 1)
        if x < 22 <= x + w:
            gfx.display.set_pen(self.margin)
            gfx.display.rectangle(22, y, 1, h)

    def backdrop(self, kind):
        self._paper(0, 0, W, H)

    def restore(self, kind, x, y, w, h):
        if w > 0 and h > 0:
            self._paper(x, y, w, h)

    def step(self, kind, t):
        """A pencil doodles a small wave along the bottom ruled line, then erases it."""
        if t % max(1, self.fps // 8):
            return 0
        y = (H // 12 - 1) * 12 + 2
        r = (y - 4) // 10
        n = W // 4
        i = self.pencil % (2 * n)
        x = (i % n) * 4
        self.pencil += 1
        if not (gfx.free(x // 10, r) and gfx.free(x // 10, min(gfx.ROWS - 1, r + 1))):
            return 0
        if i < n:
            gfx.display.set_pen(self.fg)
            gfx.display.rectangle(x, y - 3 + (i % 4 if i % 8 < 4 else 4 - i % 4), 4, 1)
        else:
            self._paper(x, y - 4, 4, 9)
        return 1


THEMES = {"matrix_hacker": Hoodie, "amber_terminal": CRT, "synthwave_daemon": Daemon,
          "glitch_ghost": Glitch, "pocket_mono": PocketMono, "deep_ocean": DeepOcean,
          "paper_desk": PaperDesk}
# The first names, so a config.py written before the renames still loads its theme.
ALIASES = {"hoodie": "matrix_hacker", "crt": "amber_terminal", "daemon": "synthwave_daemon",
           "glitch": "glitch_ghost"}


def load(name, fps=30):
    return THEMES.get(ALIASES.get(name, name), Hoodie)(fps)
