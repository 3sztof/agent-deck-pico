import time

from picovector import ANTIALIAS_FAST, HALIGN_LEFT, PicoVector, Polygon, Transform

from hardware import COLOR_DEPTH, HEIGHT, WIDTH, display


def pen(r, g, b):
    """create_pen that picks the NEAREST displayable colour. In RGB332 (COLOR_DEPTH = 8)
    the firmware keeps the top bits (r>>5, g>>5, b>>6), i.e. rounds every channel down:
    colours came out darker and hue-shifted (warm wall -> pink, sky -> green). Measured
    2026-11-26, docs/kb/graphics.md. Use this for every pen, not display.create_pen."""
    if COLOR_DEPTH == 8:
        r = ((r * 7 + 127) // 255) << 5
        g = ((g * 7 + 127) // 255) << 5
        b = ((b * 3 + 127) // 255) << 6
    return display.create_pen(r, g, b)


BG = pen(12, 16, 28)
PANEL = pen(28, 34, 52)
WHITE = pen(255, 255, 255)
GREY = pen(130, 140, 160)
DIM = pen(60, 70, 92)
GREEN = pen(40, 210, 110)
RED = pen(240, 70, 70)
ORANGE = pen(255, 153, 0)
BLUE = pen(80, 160, 255)
YELLOW = pen(255, 210, 60)

vector = PicoVector(display)
vector.set_antialiasing(ANTIALIAS_FAST)
vector.set_transform(Transform())
# Load the vector font ONCE, at import, while the heap is still unfragmented. The .af file
# (~23 KB) lives on the MicroPython heap (cppmem); loading it later, after network fetches have
# fragmented the heap, can fail inside C++ and lock the board up instead of raising
# MemoryError. So there is exactly one vector font and it is never reloaded.
FONT = "fonts/Roboto-Bold.af"
vector.set_font(FONT, 24)


def vtext(text, size, y, pen, x=None):
    """Anti-aliased text. y is the top of the text; x=None centres horizontally."""
    display.set_pen(pen)
    vector.set_font_size(size)
    # Always left-align and centre ourselves: with HALIGN_CENTER, text() still started at x
    # (seen on the clock: "09:41" sat ~45 px right of centre, half its 90 px width).
    vector.set_font_align(HALIGN_LEFT)
    bx, _, w, h = vector.measure_text(text)
    if x is None:
        x = (WIDTH - w) / 2 - bx
    # measure_text returns floats; text() requires ints.
    vector.text(text, int(x), int(y + h))


def btext(text, y, pen, scale=2, x=None):
    """Bitmap text; x=None centres horizontally."""
    display.set_pen(pen)
    display.set_font("bitmap8")
    if x is None:
        x = (WIDTH - display.measure_text(text, scale)) // 2
    display.text(text, x, y, scale=scale)


def panel(x, y, w, h, pen=PANEL, r=8):
    display.set_pen(pen)
    vector.draw(Polygon().rectangle(x, y, w, h, corners=(r, r, r, r)))


def arc(cx, cy, r, start, end, stroke, pen):
    display.set_pen(pen)
    vector.draw(Polygon().arc(cx, cy, r, start, end, stroke))



def ring(cx, cy, r, a0, a1, stroke, pen, step=8):
    """Thick arc from angle a0 to a1 in degrees, 0 = right, increasing CLOCKWISE (screen y
    down). Built from explicit points so the angle convention is ours, not the library's."""
    import math

    n = max(2, int(abs(a1 - a0) / step) + 1)
    ro, ri = r + stroke / 2, r - stroke / 2
    outer, inner = [], []
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        c, s = math.cos(a), math.sin(a)
        outer.append((int(cx + c * ro), int(cy + s * ro)))
        inner.append((int(cx + c * ri), int(cy + s * ri)))
    inner.reverse()
    display.set_pen(pen)
    vector.draw(Polygon().path(*(outer + inner)))

def dot(x, y, r, pen):
    display.set_pen(pen)
    vector.draw(Polygon().circle(x, y, r))


def sparkline(values, x, y, w, h, pen, baseline=None):
    if len(values) < 2:
        return
    lo, hi = min(values), max(values)
    if baseline is not None:
        lo, hi = min(lo, baseline), max(hi, baseline)
    span = (hi - lo) or 1
    if baseline is not None:
        py = y + h - int((baseline - lo) / span * h)
        display.set_pen(DIM)
        for dx in range(0, w, 8):
            display.line(x + dx, py, x + dx + 3, py)
    display.set_pen(pen)
    n = len(values) - 1
    last = None
    for i, v in enumerate(values):
        pt = (x + i * w // n, y + h - int((v - lo) / span * h))
        if last:
            display.line(last[0], last[1], pt[0], pt[1], 2)
        last = pt
    dot(last[0], last[1], 4, pen)


def age(ts):
    """Human-readable age of a time.time() timestamp."""
    s = time.time() - ts
    if s < 90:
        return "just now"
    if s < 3600:
        return "{} min ago".format(s // 60)
    return "{} h ago".format(s // 3600)


__all__ = ("WIDTH", "HEIGHT", "display")
