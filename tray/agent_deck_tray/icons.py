"""Menu bar and app icons: the deck in portrait (a screen in a frame) with its LED dot in the
status colour, drawn with Pillow at 4x and scaled down for smooth edges.

Board connected: solid outline, filled screen. No board: thin dimmed outline, an empty
screen with a slash, so you can tell at a glance even when the dot shows agent state."""

from PIL import Image, ImageDraw

COLOURS = {
    "ask": (255, 184, 0, 255),  # amber: a request / an agent waiting for you
    "err": (235, 64, 64, 255),  # red: a run failed
    "problem": (235, 64, 64, 255),  # red: cmux refused / unreachable
    "done": (52, 211, 120, 255),  # green: an agent finished
    "run": (80, 150, 255, 255),  # blue: working
    "idle": None,  # no dot
}


def tray_icon(level, dark=True, size=44, board=True):
    """Template-style outline (white in dark mode, black in light) plus a coloured dot."""
    s = 4 * size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    alpha = 235 if board else 120
    ink = (255, 255, 255, alpha) if dark else (0, 0, 0, alpha - 15)
    w = s // 14 if board else s // 22
    frame = (s * 0.22, s * 0.08, s * 0.78, s * 0.92)
    screen = (s * 0.33, s * 0.2, s * 0.67, s * 0.6)
    d.rounded_rectangle(frame, radius=s // 10, outline=ink, width=w)
    if board:
        d.rounded_rectangle(screen, radius=s // 30, fill=ink)
    else:
        d.rounded_rectangle(screen, radius=s // 30, outline=ink, width=max(2, w // 2))
        d.line((screen[0] + w, screen[3] - w, screen[2] - w, screen[1] + w), fill=ink,
               width=max(2, w // 2))
    colour = COLOURS.get(level)
    if colour:
        r = s * 0.11
        cx, cy = s * 0.5, s * 0.76
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colour)
    return img.resize((size, size), Image.LANCZOS)


def app_icon(size=512):
    s = 4 * size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((s * 0.06, s * 0.06, s * 0.94, s * 0.94), radius=s // 5,
                        fill=(24, 28, 40, 255))
    img.alpha_composite(tray_icon("done", dark=True, size=s))
    return img.resize((size, size), Image.LANCZOS)
