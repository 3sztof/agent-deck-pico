"""How the virtual deck's window looks: a dark deck body with the screen in a bezel, the four
buttons as soft pills, a keycap under each that says which key presses it, and the LED.
Drawn with Pillow at 2x and scaled (smooth edges; Tk's own shapes are jagged). No UI imports:
the window (virtual_deck.py) shows these images and maps clicks to `layout().buttons`.
"""

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BODY_TOP, BODY_BOTTOM = (36, 39, 48), (22, 24, 31)
EDGE = (58, 62, 75)
BEZEL = (8, 9, 12)
BTN, BTN_EDGE, BTN_DOWN = (64, 69, 84), (82, 88, 106), (98, 140, 255)
LABEL, LABEL_DOWN = (222, 226, 236), (255, 255, 255)
CAP, CAP_EDGE, CAP_TEXT = (28, 30, 38), (70, 75, 92), (160, 166, 182)
LED_OFF = (46, 49, 60)

PAD = 14  # around the screen (points)
STRIP = 46  # each button strip, above and below the screen


@dataclass
class Layout:
    w: int
    h: int
    screen: tuple  # x, y of the screen image
    buttons: dict  # name -> (x0, y0, x1, y1) in points
    led: tuple  # cx, cy


def layout(sw, sh):
    """Where everything goes for a screen of sw x sh points."""
    w, h = sw + 2 * PAD, sh + 2 * PAD + 2 * STRIP
    bw, bh = 64, 22
    left, right = PAD + 6, w - PAD - 6 - bw
    top, bottom = 10, h - 10 - bh - 14  # 14: the keycap row under the pill
    return Layout(w, h, (PAD, STRIP + PAD), {
        "X": (left, top, left + bw, top + bh), "Y": (right, top, right + bw, top + bh),
        "A": (left, bottom, left + bw, bottom + bh), "B": (right, bottom, right + bw, bottom + bh),
    }, (w / 2, top + bh / 2))


def _font(size, bold=False):
    names = (("/System/Library/Fonts/SFNSRounded.ttf", "/System/Library/Fonts/SFNS.ttf",
              "/System/Library/Fonts/Helvetica.ttc", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf")
             if bold else ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc",
                           "DejaVuSansMono.ttf"))
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _gradient(size, top, bottom):
    w, h = size
    g = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        g.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom, strict=True)))
    return g.resize((w, h))


def body(lay, keys, s=2):
    """The window's background at s x (the screen is pasted on top by the window)."""
    w, h = lay.w * s, lay.h * s
    img = _gradient((w, h), BODY_TOP, BODY_BOTTOM).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w - 1, h - 1), outline=EDGE, width=s)
    sx, sy = lay.screen
    sw, sh = lay.w - 2 * PAD, lay.h - 2 * PAD - 2 * STRIP
    m = 5 * s  # the bezel around the screen, with a soft inner shadow
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (sx * s - m, sy * s - m + 2 * s, (sx + sw) * s + m, (sy + sh) * s + m + 2 * s),
        radius=8 * s, fill=(0, 0, 0, 150))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(4 * s)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((sx * s - m, sy * s - m, (sx + sw) * s + m, (sy + sh) * s + m),
                        radius=8 * s, fill=BEZEL, outline=(44, 47, 58), width=s)
    cap_font = _font(9 * s)
    for name, (x0, _y0, x1, y1) in lay.buttons.items():
        key = keys.get(name, "").upper()
        if not key:
            continue
        # a keycap under the button: [Q] means the Q key presses this button
        cw, ch = 16 * s, 12 * s
        cx, cy = (x0 + x1) / 2 * s, (y1 + 3) * s
        d.rounded_rectangle((cx - cw / 2, cy, cx + cw / 2, cy + ch), radius=3 * s, fill=CAP,
                            outline=CAP_EDGE, width=s)
        d.text((cx, cy + ch / 2), key, font=cap_font, fill=CAP_TEXT, anchor="mm")
    return img


def button(name, down, s=2):
    """One button pill (RGBA, at s x): the printed letter, lit while pressed."""
    bw, bh = 64 * s, 22 * s
    img = Image.new("RGBA", (bw, bh + 3 * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    face = BTN_DOWN if down else BTN
    off = 2 * s if down else 0  # pressed: the cap sinks onto its shadow
    d.rounded_rectangle((0, 3 * s, bw - 1, bh + 3 * s - 1), radius=bh / 2, fill=(10, 11, 15))
    d.rounded_rectangle((0, off, bw - 1, bh - 1 + off), radius=bh / 2, fill=face,
                        outline=BTN_EDGE if not down else (140, 170, 255), width=s)
    d.text((bw / 2, bh / 2 + off), name, font=_font(12 * s, bold=True),
           fill=LABEL_DOWN if down else LABEL, anchor="mm")
    return img


def led(rgb, s=2):
    """The LED with its glow (RGBA, 28 x 28 points at s x); rgb None = off."""
    n = 28 * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    c = n / 2
    if rgb:
        glow = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((c - 10 * s, c - 10 * s, c + 10 * s, c + 10 * s),
                                     fill=tuple(rgb) + (170,))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(4 * s)))
    d = ImageDraw.Draw(img)
    r = 4.5 * s
    d.ellipse((c - r, c - r, c + r, c + r), fill=tuple(rgb) if rgb else LED_OFF,
              outline=(0, 0, 0), width=max(1, s // 2))
    return img


def preview(sw=240, sh=320, keys=None, s=2):
    """The whole window as one image (for docs and checks): body, buttons, a lit LED."""
    lay = layout(sw, sh)
    keys = keys or {"X": "q", "Y": "w", "A": "a", "B": "s"}
    img = body(lay, keys, s)
    for name, (x0, y0, _, _) in lay.buttons.items():
        b = button(name, name == "Y", s)
        img.alpha_composite(b, (int(x0 * s), int(y0 * s)))
    lx, ly = lay.led
    l_img = led((80, 150, 255), s)
    img.alpha_composite(l_img, (int(lx * s - l_img.width / 2), int(ly * s - l_img.height / 2)))
    return img
