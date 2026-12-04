"""Pixel drawing for agent-deck: raster primitives only (no PicoVector).

Text sizes ("scale"): 1 = Spleen 6x12, 2 = Spleen 8x16 (glyphs.py, drawn by a viper blitter
straight into the framebuffer), 3+ = the firmware's bitmap8 scaled up (big headings, cards).
Spleen is monospaced: width() is len(s) * cell width, no font calls.

Frames are drawn in two ways (see main.py):
- full render: backdrop, then the screen's UI, then display.update(). While the UI is drawn,
  marking is on: every gfx drawing call marks the 10x10 "rain cells" it covers in `mask`.
- animation step: only backdrop cells that aren't masked, the pet's zone, a blinking cursor,
  then display.update(). That keeps a step at a few ms, so the push (19.5 ms) sets the pace.

Sprites are lists of strings, one char per pixel ("." = transparent). runs() turns one into a
flat array of (pen, col, row, length) runs once; draw_runs() is then one rectangle per run.
rnd() is a seeded LCG so screenshots are reproducible.
"""

from array import array

import micropython

import glyphs
import ui
from hardware import display

W, H = ui.WIDTH, ui.HEIGHT
FONTS = {1: glyphs.F6x12, 2: glyphs.F8x16}
_fb = memoryview(display)
_DEEP = len(_fb) == 2 * W * H  # RGB565: one 16-bit word per pixel, else one byte
BLACK = ui.pen(0, 0, 0)
WHITE = ui.pen(255, 255, 255)

# ---- rain-cell mask ---------------------------------------------------------------------
# Cell (c, r) covers x 2+10c .. 2+10c+6, y 10r .. 10r+9 (a bitmap8 glyph plus spacing).
COLS, ROWS = 24, H // 10
mask = bytearray(COLS * ROWS)
_ZERO = bytes(COLS * ROWS)
_ONES = b"\x01" * COLS
_mark = False


def mark(on):
    global _mark
    _mark = on


def clear_mask():
    mask[:] = _ZERO


def block(x, y, w, h):
    """Mark the cells a rectangle touches, so animation leaves them alone."""
    c0 = max(0, (x + 1) // 10)
    c1 = min(COLS - 1, (x + w - 3) // 10)
    if c1 < c0:
        return
    n = c1 - c0 + 1
    for r in range(max(0, y // 10), min(ROWS - 1, (y + h - 1) // 10) + 1):
        a = r * COLS + c0
        mask[a:a + n] = _ONES[:n]


def free(c, r):
    return not mask[r * COLS + c]


def row_free(r):
    a = r * COLS
    return not any(mask[a:a + COLS])


# ---- primitives (mark while marking is on) -----------------------------------------------

_seed = 1


def seed(n):
    global _seed
    _seed = n


def rnd(n):
    global _seed
    _seed = (_seed * 1103515245 + 12345) & 0x7FFFFFFF
    return (_seed >> 8) % n


def largest_free():
    """The largest block the heap can hand out now, in bytes (bisection; debugging only)."""
    import gc

    lo, hi = 0, 1 << 18
    while lo < hi:
        mid = (lo + hi + 1) // 2
        gc.collect()
        try:
            bytearray(mid)
            lo = mid
        except MemoryError:
            hi = mid - 1
    return lo


def rect(x, y, w, h, pen):
    display.set_pen(pen)
    display.rectangle(x, y, w, h)
    if _mark:
        block(x, y, w, h)


def box(x, y, w, h, pen):
    display.set_pen(pen)
    display.rectangle(x, y, w, 1)
    display.rectangle(x, y + h - 1, w, 1)
    display.rectangle(x, y, 1, h)
    display.rectangle(x + w - 1, y, 1, h)
    if _mark:
        block(x, y, w, h)


def height(scale=1):
    f = FONTS.get(scale)
    return f[1] if f else 8 * scale


def width(s, scale=1):
    f = FONTS.get(scale)
    if f:
        return len(s) * f[0]
    display.set_font("bitmap8")
    return display.measure_text(s, scale)


@micropython.viper
def _blit16(fb: ptr16, s: ptr8, n: int, x: int, y: int, pen: int, cw: int, ch: int,  # noqa: F821
            data: ptr8, w: int, h: int):  # noqa: F821 (viper types)
    for i in range(n):
        c = int(s[i]) - 32
        if c < 0 or c > 94:
            c = 31  # "?"
        gx = x + i * cw
        if gx >= w:
            break
        base = c * ch
        for r in range(ch):
            yy = y + r
            bits = int(data[base + r])
            if bits == 0 or yy < 0 or yy >= h:
                continue
            row = yy * w
            for k in range(cw):
                if bits & (0x80 >> k):
                    xx = gx + k
                    if xx >= 0 and xx < w:
                        fb[row + xx] = pen


@micropython.viper
def _blit8(fb: ptr8, s: ptr8, n: int, x: int, y: int, pen: int, cw: int, ch: int,  # noqa: F821
           data: ptr8, w: int, h: int):  # noqa: F821 (viper types)
    for i in range(n):
        c = int(s[i]) - 32
        if c < 0 or c > 94:
            c = 31
        gx = x + i * cw
        if gx >= w:
            break
        base = c * ch
        for r in range(ch):
            yy = y + r
            bits = int(data[base + r])
            if bits == 0 or yy < 0 or yy >= h:
                continue
            row = yy * w
            for k in range(cw):
                if bits & (0x80 >> k):
                    xx = gx + k
                    if xx >= 0 and xx < w:
                        fb[row + xx] = pen


_blit = _blit16 if _DEEP else _blit8


def text(s, x, y, pen, scale=1, bg=None):
    """bg: fill the text's box first. Needed for text not on a panel: the glyphs only draw
    their lit pixels, so backdrop glyphs (Matrix rain) underneath would show through."""
    if bg is not None and s:
        rect(x - 1, y - 1, width(s, scale) + 2, height(scale) + 2, bg)
    f = FONTS.get(scale)
    if f:
        # ASCII only (the bridge folds text); a pen value is the framebuffer pixel value.
        _blit(_fb, s, len(s), x, y, pen, f[0], f[1], f[2], W, H)
        if _mark:
            block(x, y, len(s) * f[0], f[1])
        return
    display.set_pen(pen)
    display.set_font("bitmap8")
    display.text(s, x, y, scale=scale)
    if _mark:
        block(x, y, display.measure_text(s, scale), 8 * scale)


def centre(s, y, pen, scale=1, cx=W // 2, bg=None):
    text(s, cx - width(s, scale) // 2, y, pen, scale, bg)


def right(s, y, pen, scale=1, margin=6, bg=None):
    text(s, W - margin - width(s, scale), y, pen, scale, bg)


def chip(s, x, y, fg, bg, scale=1, pad=3):
    """Text on a filled block (status tags). Returns the block width."""
    w = width(s, scale) + 2 * pad
    rect(x, y, w, height(scale) + 2, bg)
    text(s, x + pad, y + 1, fg, scale)
    return w


def fit(s, w, scale=1):
    """Cut s to fit w px, with '~' marking the cut (no ellipsis glyph)."""
    if width(s, scale) <= w:
        return s
    f = FONTS.get(scale)
    if f:
        return s[:max(0, w // f[0] - 1)] + "~"
    while s and width(s + "~", scale) > w:
        s = s[:-1]
    return s + "~"


def wrap(s, w, scale=1, max_lines=12):
    """Greedy word wrap that also hard-breaks long tokens (paths, commands)."""
    out = []
    for para in s.split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = word if not cur else cur + " " + word
            if width(cand, scale) <= w:
                cur = cand
                continue
            if cur:
                out.append(cur)
                if len(out) >= max_lines:
                    return out
            while width(word, scale) > w:
                n = len(word)
                while n > 1 and width(word[:n], scale) > w:
                    n -= 1
                out.append(word[:n])
                if len(out) >= max_lines:
                    return out
                word = word[n:]
            cur = word
        out.append(cur)
        if len(out) >= max_lines:
            break
    return out


def bar(x, y, w, h, frac, on, off, n=12, gap=2):
    """Segmented progress bar."""
    sw = (w - gap * (n - 1)) // n
    k = int(frac * n + 0.5)
    for i in range(n):
        display.set_pen(on if i < k else off)
        display.rectangle(x + i * (sw + gap), y, sw, h)
    if _mark:
        block(x, y, w, h)


def scan(x, y, w, h, pen, step=3):
    display.set_pen(pen)
    for yy in range(y, y + h, step):
        display.rectangle(x, yy, w, 1)


# ---- sprites -----------------------------------------------------------------------------


def patch(rows, patches):
    rows = list(rows)
    for r, t, c in patches:
        rows[r] = rows[r][:c] + t + rows[r][c + len(t):]
    return rows


def runs(rows, pal):
    """Sprite rows -> array of (pen, col, row, length), sorted by pen so set_pen is rare."""
    out = []
    for j, row in enumerate(rows):
        i, n = 0, len(row)
        while i < n:
            ch = row[i]
            k = i + 1
            while k < n and row[k] == ch:
                k += 1
            if ch != ".":
                out.append((pal[ch], i, j, k - i))
            i = k
    out.sort(key=lambda t: t[0])
    a = array("i", bytes(16 * len(out)))
    for n, (p, i, j, k) in enumerate(out):
        a[4 * n], a[4 * n + 1], a[4 * n + 2], a[4 * n + 3] = p, i, j, k
    return a


def draw_runs(r, x, y, s, pen=None):
    d = display
    last = -1
    rect_ = d.rectangle
    for n in range(0, len(r), 4):
        p = r[n] if pen is None else pen
        if p != last:
            d.set_pen(p)
            last = p
        rect_(x + r[n + 1] * s, y + r[n + 2] * s, r[n + 3] * s, s)


# ---- backdrops -----------------------------------------------------------------------------

GLYPHS = b"01<>{}[]/\\|=+*#$%&"


class Rain:
    """Matrix rain as a simulation on the cell grid, so a frame only redraws what moved:
    each step the head advances one cell and the cells where the trail changes colour are
    repainted (head, near, mid, far, erased tail): ~5 cells per moving column."""

    def __init__(self, fps, skip=3, accents=0):
        seed(7)
        self.fps = fps
        self.head = array("h", bytes(2 * COLS))
        self.len = array("B", bytes(COLS))
        self.per = array("B", bytes(COLS))  # frames per cell step
        self.t = array("B", bytes(COLS))
        self.salt = array("B", bytes(COLS))
        self.acc = array("b", bytes(COLS))  # accent pen index, -1 = none
        self.on = bytearray(COLS)
        self.skip = skip
        self.accents = accents
        for c in range(COLS):
            self._spawn(c, rnd(ROWS + 10) - 4)

    def _spawn(self, c, head):
        self.on[c] = rnd(self.skip) != 0
        self.head[c] = head
        self.len[c] = 4 + rnd(14)
        rate = 5 + rnd(12)  # cells per second
        self.per[c] = max(1, self.fps // rate)
        self.t[c] = rnd(self.per[c]) + 1
        self.salt[c] = rnd(251)
        self.acc[c] = rnd(self.accents) if self.accents and rnd(9) == 0 else -1

    def _pen(self, c, k, pens, accents):
        if self.acc[c] >= 0 and k < 3:
            return accents[self.acc[c]]
        return pens[0 if k == 0 else 1 if k < 3 else 2 if k < 7 else 3]

    def draw_all(self, pens, accents):
        """Full redraw (backdrop of a full render). Ignores the mask: UI is drawn on top."""
        d = display
        d.set_font("bitmap8")
        for c in range(COLS):
            if not self.on[c]:
                continue
            x = 2 + 10 * c
            h = self.head[c]
            for k in range(self.len[c]):
                r = h - k
                if 0 <= r < ROWS:
                    d.set_pen(self._pen(c, k, pens, accents))
                    d.character(GLYPHS[(c * 7 + r * 13 + self.salt[c]) % len(GLYPHS)], x, r * 10, 1)

    def step(self, pens, accents, bg):
        """Advance one frame; repaint only changed, unmasked cells. Returns True if drawn."""
        d = display
        drew = False
        for c in range(COLS):
            t = self.t[c] - 1
            if t:
                self.t[c] = t
                continue
            self.t[c] = self.per[c]
            h = self.head[c] + 1
            self.head[c] = h
            n = self.len[c]
            if h - n > ROWS:
                self._spawn(c, -rnd(8))
                continue
            if not self.on[c]:
                continue
            x = 2 + 10 * c
            salt = self.salt[c]
            for k in (0, 1, 3, 7, n):
                if k > n:
                    continue
                r = h - k
                if r < 0 or r >= ROWS or mask[r * COLS + c]:
                    continue
                d.set_pen(bg)
                d.rectangle(x, r * 10, 7, 10)
                if k < n:
                    d.set_pen(self._pen(c, k, pens, accents))
                    d.character(GLYPHS[(c * 7 + r * 13 + salt) % len(GLYPHS)], x, r * 10, 1)
                drew = True
        return drew


def synth_sun(sun_pens, bg, horizon):
    cx = W // 2
    r = 52
    bh = r // len(sun_pens) + 1
    for i, pen in enumerate(sun_pens):
        display.set_pen(pen)
        y0 = horizon - r + i * bh
        # one band of the circle as horizontal spans (no clip juggling)
        for y in range(y0, min(horizon, y0 + bh)):
            dy = horizon - y
            hw = int((r * r - dy * dy) ** 0.5)
            display.rectangle(cx - hw, y, 2 * hw, 1)
    display.set_pen(bg)
    for i in range(4):
        display.rectangle(cx - r, horizon - 22 + i * 6, 2 * r, 1 + i)


def synth_floor(grid, edge, floor, horizon, phase, y0=None, y1=H):
    """Perspective grid; horizontal lines at horizon + 1.5 (k + phase)^2, phase in [0, 1).
    y0/y1 limit drawing to a band (animation repaints only free rows)."""
    cx = W // 2
    top = max(horizon, y0 if y0 is not None else horizon)
    if top >= y1:
        return
    display.set_clip(0, top, W, y1 - top)
    display.set_pen(floor)
    display.rectangle(0, top, W, y1 - top)
    display.set_pen(grid)
    k = 0.0
    while True:
        y = horizon + 2 + int(1.5 * (k + phase) * (k + phase))
        if y >= y1:
            break
        if y >= top:
            display.rectangle(0, y, W, 1)
        k += 1
    for j in range(-9, 10):
        display.line(cx + j * 8, horizon, cx + j * 48, H)
    display.set_pen(edge)
    display.rectangle(0, horizon, W, 2)
    display.remove_clip()


def noise(pens, n, seed_=11, y1=H):
    """n random pixels above y1, cycling pens. Seeded: the same dots every full render."""
    seed(seed_)
    for i in range(n):
        display.set_pen(pens[i % len(pens)])
        display.pixel(rnd(W), rnd(y1))


@micropython.viper
def _shift16(fb: ptr16, y0: int, h: int, off: int, w: int):  # noqa: F821 (viper type)
    for yy in range(y0, y0 + h):
        a = yy * w
        if off > 0:
            i = w - 1
            while i >= off:
                fb[a + i] = fb[a + i - off]
                i -= 1
        else:
            i = 0
            while i < w + off:
                fb[a + i] = fb[a + i - off]
                i += 1


@micropython.viper
def _shift8(fb: ptr8, y0: int, h: int, off: int, w: int):  # noqa: F821 (viper type)
    for yy in range(y0, y0 + h):
        a = yy * w
        if off > 0:
            i = w - 1
            while i >= off:
                fb[a + i] = fb[a + i - off]
                i -= 1
        else:
            i = 0
            while i < w + off:
                fb[a + i] = fb[a + i - off]
                i += 1


_shift = _shift16 if _DEEP else _shift8
if not hasattr(micropython, "mem_info"):  # CPython (the app's virtual deck): viper is a plain
    # function there, so give it what ptr16 / ptr8 mean: 16-bit pixels and the text's bytes
    _vb, _vs, _fb16 = _blit, _shift, _fb.cast("H") if _DEEP else _fb

    def _blit(fb, s, *a):
        _vb(_fb16, s.encode(), *a)

    def _shift(fb, *a):
        _vs(_fb16, *a)


def slices(n, seed_=23):
    """Shift a few horizontal bands sideways, in place (viper: ~80 us per row)."""
    seed(seed_)
    for _ in range(n):
        y = rnd(H - 12)
        h = 2 + rnd(9)
        off = rnd(17) - 8
        if off:
            _shift(_fb, y, h, off, W)
