"""Menu bar and app icons, drawn with Pillow at 4x and scaled down for smooth edges. Both
show the deck as you see it on the desk: the printed face plate (case/agent_deck_case.scad,
52 x 65 mm) with the screen window, the X / Y buttons at the top with the LED between them,
and A / B at the bottom.

Menu bar (tray_template / tray_icon): the face's outline, the screen, four buttons and the
LED, as a black-on-transparent template shape (macOS tints it like every other menu bar
icon: light, dark, highlighted). The status colour (tray_dot) fills the whole screen,
outside the template so it keeps its colour: an LED-sized dot was too small to see at 18 pt
(2026-12-04). Board connected: solid outline, a filled (or coloured) screen. No board: a
thin outline and an empty screen with a slash; the colour then fills only its inside.

App icon (app_icon): macOS's icon grid (a 824/1024 rounded square with its shadow margin):
the white face plate with the screen showing three status rows and the LED glowing green.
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

# The face plate in mm (case/agent_deck_case.scad out_w x out_h) and its screen window.
CASE_W, CASE_H = 52.2, 64.8
WIN_W, WIN_H = 33.0, 43.0
LED_Y = 28.4  # the LED above the centre (the top button strip)


def _menu_layout(s):
    """The menu bar shape on an s x s canvas, laid out on the 36 px (18 pt @2x) grid it is
    shown at: the face, its screen in the middle, the four buttons (X / Y above it, A / B
    below) and the LED between X and Y. The button strips are taller than on the real case
    (11 of 65 mm) so the buttons and the LED read at 18 pt."""
    g = s / 36
    face = (6 * g, 0.5 * g, 30 * g, 35.5 * g)
    screen = (10 * g, 10 * g, 26 * g, 26 * g)
    top, bottom = 5.5 * g, 30.5 * g
    buttons = [(11.5 * g, top), (24.5 * g, top), (11.5 * g, bottom), (24.5 * g, bottom)]
    led = (18 * g, top)
    return face, screen, buttons, led, g


DOT_Y = 0.5  # the coloured screen's centre, as a fraction of the height
DOT_R = 2.3  # LED radius on the 36 px grid
BUTTON_R = 2.1


def _deck_shape(s, board, ink, cut_dot=True):
    """The face on an s x s transparent canvas: outline, screen, four buttons and the LED
    as a small ring. cut_dot: a status colour is shown, so leave the screen out (tray_dot
    fills it) with a thin clear gap around it."""
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    face, screen, buttons, (lx, ly), g = _menu_layout(s)
    w = round(g * (2.4 if board else 1.6))
    d.rounded_rectangle(face, radius=5 * g, outline=ink, width=w)
    if not board:
        thin = max(2, round(g * 1.2))
        d.rounded_rectangle(screen, radius=1.2 * g, outline=ink, width=thin)
        d.line((screen[0] + 2 * g, screen[3] - 2 * g, screen[2] - 2 * g, screen[1] + 2 * g),
               fill=ink, width=thin)
    elif not cut_dot:
        d.rounded_rectangle(screen, radius=1.2 * g, fill=ink)
    r = BUTTON_R * g
    for bx, by in buttons:
        d.ellipse((bx - r, by - r, bx + r, by + r), fill=ink)
    r = DOT_R * g
    d.ellipse((lx - r, ly - r, lx + r, ly + r), outline=ink, width=max(2, round(g)))
    return img


def _dot(s, level, board=True):
    """The status colour: the whole screen lights up in it (the LED alone was too small to
    see at 18 pt). Without a board the screen is an outline, so only its inside is filled."""
    colour = COLOURS.get(level)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    if colour:
        screen, g = _menu_layout(s)[1], s / 36
        inset = 0 if board else 1.8 * g
        box = (screen[0] + inset, screen[1] + inset, screen[2] - inset, screen[3] - inset)
        ImageDraw.Draw(img).rounded_rectangle(box, radius=1.2 * g, fill=colour)
    return img


def tray_template(size=2 * MENU_PT, board=True, level="idle"):
    """Black shape on transparent, for an NSImage template (macOS tints it). With a status
    colour the screen is left out for tray_dot."""
    s = 4 * size
    alpha = 255 if board else 140
    return _deck_shape(s, board, (0, 0, 0, alpha), cut_dot=bool(COLOURS.get(level))).resize(
        (size, size), Image.LANCZOS)


def tray_dot(level, size=2 * MENU_PT, board=True):
    """Only the coloured screen (transparent elsewhere), or None when idle."""
    if not COLOURS.get(level):
        return None
    return _dot(4 * size, level, board).resize((size, size), Image.LANCZOS)


def tray_icon(level, dark=True, size=44, board=True):
    """One flattened image (shape in the given ink plus the dot): Linux panels, and macOS
    when the template path isn't available."""
    s = 4 * size
    alpha = 235 if board else 120
    ink = (255, 255, 255, alpha) if dark else (0, 0, 0, alpha - 15)
    img = _deck_shape(s, board, ink, cut_dot=bool(COLOURS.get(level)))
    img.alpha_composite(_dot(s, level, board))
    return img.resize((size, size), Image.LANCZOS)


IDLE_DOT = (142, 146, 158, 255)  # grey: idle, no status


def status_dot(level, size=24):
    """A round dot in a session's status colour for its menu row (grey when idle)."""
    s = 4 * size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    r = s * 0.3
    ImageDraw.Draw(img).ellipse((s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r),
                                fill=COLOURS.get(level) or IDLE_DOT)
    return img.resize((size, size), Image.LANCZOS)


def _blurred(size, draw, radius):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw(ImageDraw.Draw(layer))
    return layer.filter(ImageFilter.GaussianBlur(radius))


def app_icon(size=1024):
    """The deck's face plate as an app icon on macOS's grid: 824/1024 tile, 100 px margin
    for the shadow."""
    s = 4 * size
    u = s / 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # the tile: dark blue-grey gradient with a soft drop shadow
    body = (100 * u, 100 * u, 924 * u, 924 * u)
    img.alpha_composite(_blurred((s, s), lambda d: d.rounded_rectangle(
        (body[0], body[1] + 12 * u, body[2], body[3] + 12 * u), radius=185 * u,
        fill=(0, 0, 0, 110)), 18 * u))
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

    # the face plate, white like the printed case, with its own shadow
    mm = 11.0 * u
    cx, cy = 512 * u, 512 * u
    hw, hh = CASE_W / 2 * mm, CASE_H / 2 * mm
    face = (cx - hw, cy - hh, cx + hw, cy + hh)
    img.alpha_composite(_blurred((s, s), lambda d: d.rounded_rectangle(
        (face[0], face[1] + 10 * u, face[2], face[3] + 10 * u), radius=9 * mm,
        fill=(0, 0, 0, 140)), 14 * u))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(face, radius=9 * mm, fill=(240, 241, 244, 255),
                        outline=(200, 203, 212, 255), width=round(1.1 * mm))
    ww, wh = WIN_W / 2 * mm, (WIN_H - 4) / 2 * mm  # a little shorter: room for the buttons
    screen = (cx - ww, cy - wh, cx + ww, cy + wh)
    d.rounded_rectangle(screen, radius=1.6 * mm, fill=(10, 22, 40, 255))
    # three status rows, as on the deck's overview
    sx, sw = screen[0] + 3.5 * mm, (screen[2] - screen[0]) - 7 * mm
    for i, (f, c) in enumerate(((0.85, COLOURS["done"]), (0.6, COLOURS["run"]),
                                (0.75, COLOURS["ask"]))):
        y = screen[1] + (5 + i * 11) * mm
        d.rounded_rectangle((sx, y, sx + f * sw, y + 6 * mm), radius=1.4 * mm, fill=c)
    # the four buttons: X / Y either side of the LED at the top, A / B at the bottom
    r = 3.2 * mm
    for sy in (-1, 1):
        y = cy + sy * LED_Y * mm
        for side in (-1, 1):
            bx = cx + side * 11.5 * mm
            d.ellipse((bx - r, y - r, bx + r, y + r), fill=(150, 156, 172, 255),
                      outline=(120, 126, 142, 255), width=round(0.5 * mm))
    # the LED, glowing green
    lx, ly, r = cx, cy - LED_Y * mm, 1.9 * mm
    img.alpha_composite(_blurred((s, s), lambda d: d.ellipse(
        (lx - 5 * mm, ly - 5 * mm, lx + 5 * mm, ly + 5 * mm),
        fill=COLOURS["done"][:3] + (170,)), 3 * mm))
    ImageDraw.Draw(img).ellipse((lx - r, ly - r, lx + r, ly + r), fill=COLOURS["done"])
    return img.resize((size, size), Image.LANCZOS)


def write_icns(path, base=None):
    """An .icns with every size macOS asks for (16 to 1024 px)."""
    base = base or app_icon(1024)
    sizes = [(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)]
    base.save(path, format="ICNS", sizes=sizes)
