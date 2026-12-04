"""Stand-in for Pimoroni's PicoGraphics on CPython (the virtual deck): an RGB565
framebuffer the deck draws into exactly as on the board. Only what device/ and lib/ use.

The buffer is the object itself (a bytearray), because gfx.py takes memoryview(display) and
writes pixels straight into it, as on the board. Pixels are native-endian 16-bit words.
bitmap8 (the firmware font, used for headings at scale 3+) is drawn with the deck's Spleen
8x16 glyphs scaled to the same cell: not the board's font, but the same size and place.
"""

from array import array

DISPLAY_PICO_DISPLAY_2 = 1
PEN_RGB332 = 2
PEN_RGB565 = 3

W, H = 240, 320  # portrait (rotate 90), the only verified mount


class PicoGraphics(bytearray):
    def __init__(self, display=None, pen_type=PEN_RGB565, rotate=90, **kw):
        super().__init__(W * H * 2)
        self.w, self.h = (H, W) if rotate in (0, 180) else (W, H)
        self.px = memoryview(self).cast("H")
        self.pen = 0
        self.clip = (0, 0, self.w, self.h)
        self.backlight = 1.0
        self.frames = 0  # bumped by update(): the window redraws when it changes

    # -- setup --
    def get_bounds(self):
        return self.w, self.h

    def set_backlight(self, v):
        self.backlight = max(0.0, min(1.0, float(v)))

    def update(self):
        # The board's push takes 19.5 ms and paces the deck's loop. Without it the loop spins
        # (156 frames/s measured) and starves the window's thread of the GIL: key presses
        # and clicks lagged (2026-12-04). Sleep out the rest of a 20 ms frame.
        import time

        now = time.monotonic()
        wait = getattr(self, "_next", 0) - now
        if wait > 0:
            time.sleep(wait)
        self._next = max(now, getattr(self, "_next", 0)) + 0.02
        self.frames += 1

    # -- pens --
    def create_pen(self, r, g, b):
        return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

    def set_pen(self, p):
        self.pen = p

    # -- shapes --
    def clear(self):
        self.px[:] = array("H", [self.pen]) * (self.w * self.h)

    def set_clip(self, x, y, w, h):
        self.clip = (x, y, w, h)

    def remove_clip(self):
        self.clip = (0, 0, self.w, self.h)

    def rectangle(self, x, y, w, h):
        cx, cy, cw, ch = self.clip
        x0, y0 = max(int(x), cx, 0), max(int(y), cy, 0)
        x1 = min(int(x + w), cx + cw, self.w)
        y1 = min(int(y + h), cy + ch, self.h)
        if x1 <= x0 or y1 <= y0:
            return
        row = array("H", [self.pen]) * (x1 - x0)
        W_ = self.w
        for yy in range(y0, y1):
            self.px[yy * W_ + x0:yy * W_ + x1] = row

    def pixel(self, x, y):
        self.rectangle(x, y, 1, 1)

    def line(self, x0, y0, x1, y1, t=1):
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(n + 1):
            self.rectangle(round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n), t, t)

    def circle(self, x, y, r):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            self.rectangle(x - dx, y + dy, 2 * dx + 1, 1)

    # -- bitmap8 text --
    def set_font(self, name):
        pass

    def measure_text(self, s, scale=1, spacing=1, *a):
        return len(s) * 6 * scale

    def character(self, c, x, y, scale=1):
        self.text(chr(c) if isinstance(c, int) else c, x, y, scale=scale)

    def text(self, s, x, y, wrap=None, scale=1, *a, **k):
        import glyphs

        cw, ch, data = glyphs.F8x16
        lines = str(s).split("\n")
        for li, line in enumerate(lines):
            yy0 = y + li * 9 * scale
            for i, c in enumerate(line):
                code = ord(c) - 32
                if code < 0 or code > 94:
                    code = 31
                gx = x + i * 6 * scale
                if wrap and gx + 6 * scale > x + wrap:
                    break
                # an 8x16 glyph drawn into a 6x8 bitmap8 cell at this scale
                for r in range(8 * scale):
                    bits = data[code * ch + r * ch // (8 * scale)]
                    if not bits:
                        continue
                    for k in range(5 * scale):
                        if bits & (0x80 >> (k * cw // (6 * scale))):
                            self.rectangle(gx + k, yy0 + r, 1, 1)

    # -- for the window --
    def image(self):
        """The frame as a Pillow RGB image, dimmed by the backlight (~1 ms)."""
        import sys

        from PIL import Image, ImageEnhance

        mode = "BGR;16" if sys.byteorder == "little" else "RGB;16"  # native 565 words
        img = Image.frombuffer("RGB", (self.w, self.h), bytes(self), "raw", mode, 0, 1)
        if self.backlight < 0.99:
            img = ImageEnhance.Brightness(img).enhance(0.25 + 0.75 * self.backlight)
        return img
