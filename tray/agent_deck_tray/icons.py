"""Menu bar and app icons, drawn with Pillow at 4x and scaled down for smooth edges.

Menu bar (tray_icon): the deck in portrait, a screen in a frame, as a black-on-transparent
template shape (macOS tints it like every other menu bar icon: light, dark, highlighted).
The LED dot is drawn separately (tray_dot) in the status colour, outside the template, so it
keeps its colour. Board connected: solid outline, filled screen. No board: a thin outline and
an empty screen with a slash, so you can tell at a glance even when the dot shows agent state.

App icon (app_icon): macOS's icon grid (a 824/1024 rounded square with its shadow margin):
the board in a dark case with its screen, four buttons and a green LED.
"""

from PIL import Image, ImageDraw, ImageFilter

COLOURS = {
    "ask": (255, 184, 0, 255),  # amber: a request / an agent waiting for you
    "err": (235, 64, 64, 255),  # red: a run failed
    "problem": (235, 64, 64, 255),  # red: the multiplexer refused / unreachable
    "done": (52, 211, 120, 255),  # green: an agent finished
    "run": (80, 150, 255, 255),  # blue: working
    "idle": None,  # no dot
}

# A status item image is 18 pt tall in a 22 pt menu bar (Apple's HIG); 2x for Retina.
MENU_PT = 18
DOT_Y = 0.74  # the LED's centre, as a fraction of the icon's height


def _deck_shape(s, board, ink, cut_dot=True):
    """The deck outline on an s x s transparent canvas. The LED spot is cut out of the
    frame so a dot drawn there reads cleanly."""
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = round(s * (0.085 if board else 0.055))
    frame = (s * 0.2, s * 0.04, s * 0.8, s * 0.96)
    screen = (s * 0.32, s * 0.16, s * 0.68, s * 0.56)
    d.rounded_rectangle(frame, radius=round(s * 0.12), outline=ink, width=w)
    if board:
        d.rounded_rectangle(screen, radius=round(s * 0.04), fill=ink)
    else:
        thin = max(2, w // 2)
        d.rounded_rectangle(screen, radius=round(s * 0.04), outline=ink, width=thin)
        d.line((screen[0] + w, screen[3] - w, screen[2] - w, screen[1] + w), fill=ink, width=thin)
    if cut_dot:  # a ring of clear space around the dot, inside the frame
        r = s * 0.125
        cx, cy = s * 0.5, s * DOT_Y
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0, 0, 0, 0))
    return img


def _dot(s, level):
    colour = COLOURS.get(level)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    if colour:
        d = ImageDraw.Draw(img)
        r = s * 0.095
        cx, cy = s * 0.5, s * DOT_Y
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colour)
    return img


def tray_template(size=2 * MENU_PT, board=True):
    """Black shape on transparent, for an NSImage template (macOS tints it)."""
    s = 4 * size
    alpha = 255 if board else 140
    return _deck_shape(s, board, (0, 0, 0, alpha), cut_dot=False).resize((size, size),
                                                                          Image.LANCZOS)


def tray_dot(level, size=2 * MENU_PT):
    """Only the coloured LED dot (transparent elsewhere), or None when idle."""
    if not COLOURS.get(level):
        return None
    return _dot(4 * size, level).resize((size, size), Image.LANCZOS)


def tray_icon(level, dark=True, size=44, board=True):
    """One flattened image (shape in the given ink plus the dot): Linux panels, and macOS
    when the template path isn't available."""
    s = 4 * size
    alpha = 235 if board else 120
    ink = (255, 255, 255, alpha) if dark else (0, 0, 0, alpha - 15)
    img = _deck_shape(s, board, ink, cut_dot=bool(COLOURS.get(level)))
    img.alpha_composite(_dot(s, level))
    return img.resize((size, size), Image.LANCZOS)


def app_icon(size=1024):
    """The board as an app icon on macOS's grid: 824/1024 body, 100 px margin for the
    shadow."""
    s = 4 * size
    u = s / 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # body with a soft drop shadow
    body = (100 * u, 100 * u, 924 * u, 924 * u)
    shadow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (body[0], body[1] + 12 * u, body[2], body[3] + 12 * u), radius=185 * u,
        fill=(0, 0, 0, 110))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18 * u)))
    grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    top, bottom = (58, 66, 92), (22, 26, 38)
    for y in range(int(body[1]), int(body[3])):
        t = (y - body[1]) / (body[3] - body[1])
        gd.line((body[0], y, body[2], y),
                fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom, strict=True))
                + (255,))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle(body, radius=185 * u, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # the board: a portrait PCB with the screen, four buttons and the LED
    pcb = (300 * u, 170 * u, 724 * u, 854 * u)
    d.rounded_rectangle(pcb, radius=46 * u, fill=(12, 14, 20, 255),
                        outline=(96, 108, 140, 255), width=round(8 * u))
    screen = (348 * u, 230 * u, 676 * u, 640 * u)
    d.rounded_rectangle(screen, radius=18 * u, fill=(8, 40, 28, 255))
    # a few deck-like rows on the screen
    for i, (w, c) in enumerate(((0.8, (52, 211, 120)), (0.55, (80, 150, 255)),
                                (0.7, (255, 184, 0)))):
        y = screen[1] + (50 + i * 115) * u
        d.rounded_rectangle((screen[0] + 30 * u, y, screen[0] + 30 * u + w * 268 * u,
                             y + 60 * u), radius=12 * u, fill=c + (255,))
    for bx, by in ((380, 700), (644, 700), (380, 800), (644, 800)):
        r = 26 * u
        d.ellipse((bx * u - r, by * u - r, bx * u + r, by * u + r), fill=(150, 160, 185, 255))
    # the LED, glowing green
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    r = 46 * u
    cx, cy = 512 * u, 750 * u
    ImageDraw.Draw(glow).ellipse((cx - r * 1.8, cy - r * 1.8, cx + r * 1.8, cy + r * 1.8),
                                 fill=(52, 211, 120, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(26 * u)))
    d = ImageDraw.Draw(img)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=COLOURS["done"])
    return img.resize((size, size), Image.LANCZOS)


def write_icns(path, base=None):
    """An .icns with every size macOS asks for (16 to 1024 px)."""
    base = base or app_icon(1024)
    sizes = [(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)]
    base.save(path, format="ICNS", sizes=sizes)
