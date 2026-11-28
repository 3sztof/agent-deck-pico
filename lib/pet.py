"""The creature that lives in the device.

Drawn from PicoVector primitives so it scales cleanly and costs no image RAM.
Reuse it anywhere: pet.draw(cx, cy, size, mood, frame).

Moods: "happy", "work" (service mode / busy), "sleep", "sad" (errors), "think" (loading).
`frame` is any increasing int; it drives blinking and the work gear.
"""

import math
from array import array

from picovector import Polygon

import ui

_P = ui.pen  # nearest-colour pens (RGB332 rounding, see ui.pen)
EYE = _P(250, 250, 250)
INK = _P(20, 24, 36)
GEAR = _P(255, 170, 40)

# Skins: palette + head topper + body shape. Pick with config PET_SKIN; add your own here.
#   topper: "antenna" | "ears" (cat) | "horns" (dragon) | "leaf" (sprout) | "flame" | "none"
#   shape:  "box" (rounded square) | "blob" (round) | "tall" (bean)
SKINS = {
    "robot": {"body": (70, 200, 170), "dark": (40, 140, 120), "cheek": (255, 130, 150),
              "topper": "antenna", "shape": "box"},
    "cat": {"body": (250, 170, 90), "dark": (200, 120, 60), "cheek": (255, 120, 140),
            "topper": "ears", "shape": "blob"},
    "dragon": {"body": (140, 110, 230), "dark": (95, 70, 180), "cheek": (255, 150, 90),
               "topper": "horns", "shape": "tall"},
    "sprout": {"body": (150, 210, 90), "dark": (95, 160, 60), "cheek": (255, 160, 170),
               "topper": "leaf", "shape": "blob"},
    "ghost": {"body": (235, 235, 250), "dark": (180, 180, 210), "cheek": (200, 200, 255),
              "topper": "none", "shape": "tall"},
    "ember": {"body": (255, 140, 60), "dark": (210, 90, 40), "cheek": (255, 210, 90),
              "topper": "flame", "shape": "box"},
}


def set_skin(name):
    """Switch the pet's look. Unknown names fall back to "robot"."""
    global BODY, BODY_DARK, CHEEK, TOPPER, SHAPE
    sk = SKINS.get(name, SKINS["robot"])
    BODY, BODY_DARK, CHEEK = _P(*sk["body"]), _P(*sk["dark"]), _P(*sk["cheek"])
    TOPPER, SHAPE = sk["topper"], sk["shape"]


try:
    from config import PET_SKIN
except ImportError:
    PET_SKIN = "robot"
set_skin(PET_SKIN)

MOODS = ("happy", "work", "sleep", "sad", "think")


def _fill(pen, poly):
    ui.display.set_pen(pen)
    ui.vector.draw(poly)


_curves = {}  # (rx, ry, a0, a1, thick, steps) -> array("h") of x, y offsets in 1/16 px


def _curve(cx, cy, rx, ry, a0, a1, thick, pen, steps=10):
    """Thick elliptical stroke from angle a0 to a1 (degrees, 0 = right, 90 = DOWN).

    Built from explicit points so orientation never depends on library arc conventions.
    The trig is cached per shape: measured 2.3 ms -> 1.1 ms per curve, and the pet draws
    three of them per frame (eyes + mouth).
    """
    key = (rx, ry, a0, a1, thick, steps)
    offs = _curves.get(key)
    if offs is None:
        if len(_curves) > 24:
            _curves.clear()
        outer, inner = [], []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            c, s = math.cos(a), math.sin(a)
            outer += (int(c * (rx + thick / 2) * 16), int(s * (ry + thick / 2) * 16))
            inner = [int(c * (rx - thick / 2) * 16), int(s * (ry - thick / 2) * 16)] + inner
        offs = _curves[key] = array("h", outer + inner)
    cx16, cy16 = cx * 16, cy * 16
    _fill(pen, Polygon().path(*[((cx16 + offs[i]) >> 4, (cy16 + offs[i + 1]) >> 4)
                                for i in range(0, len(offs), 2)]))


def _eye(x, y, r, mood, blink, facing=0):
    if mood == "sleep" or blink:
        _curve(x, y - r // 3, r, r // 2, 20, 160, max(2, r // 3), INK)  # closed: smile-line
        return
    if mood == "happy":
        _curve(x, y + r // 3, r, r, 200, 340, max(2, r // 3), INK)  # ^ shape
        return
    _fill(EYE, Polygon().circle(x, y, r))
    look = {"think": (r // 3, -r // 3), "work": (r // 4, r // 4)}.get(mood, (facing * r // 3, 0))
    _fill(INK, Polygon().circle(x + look[0], y + look[1], r // 2))
    if mood == "sad":
        # Droopy lid: body-coloured block over the top half.
        _fill(BODY, Polygon().rectangle(x - r - 1, y - r - 1, 2 * r + 2, r))


def _gear(x, y, r, frame):
    from picovector import Transform

    t = Transform()
    t.rotate((frame * 15) % 360, (x, y))
    if _base is not None:
        t = _base  # inside a tilted pet: keep the body's rotation, skip the spin
    ui.vector.set_transform(t)
    _fill(GEAR, Polygon().star(x, y, 8, int(r * 0.75), r))
    ui.vector.set_transform(_base or Transform())
    _fill(ui.BG, Polygon().circle(x, y, r // 3))

def _topper(cx, cy, s, face, frame=0):
    """Head decoration per skin. Everything above the body box (cy - s)."""
    top = cy - s
    if TOPPER == "antenna":
        bulb = {"work": GEAR, "sad": ui.RED, "sleep": ui.DIM}.get(face, ui.GREEN)
        _fill(BODY_DARK, Polygon().rectangle(cx - s // 16, top - s // 2, s // 8, s // 2))
        _fill(bulb, Polygon().circle(cx, top - s // 2, s // 7))
    elif TOPPER == "ears":
        for sx in (-1, 1):
            bx = cx + sx * s * 3 // 5
            _spike(bx, top, s // 3, s // 4, s // 2, sx * s // 8, BODY)
            _spike(bx, top, s // 6, s // 6, s // 4, sx * s // 12, CHEEK)  # inner ear
    elif TOPPER == "horns":
        for sx in (-1, 1):
            _spike(cx + sx * s // 2, top, s // 7, s // 6, s // 2, sx * s // 4, GEAR)
    elif TOPPER == "flame":
        flick = (frame // 2) % 3
        _spike(cx, top, s // 3, s // 6, s // 2 + flick * 2, (flick - 1) * 2, GEAR)
        _spike(cx, top, s // 6, s // 8, s // 4 + flick, 1 - flick, ui.YELLOW)
    elif TOPPER == "leaf":
        _fill(BODY_DARK, Polygon().rectangle(cx - s // 20, top - s // 3, max(2, s // 10), s // 3))
        _fill(ui.GREEN, Polygon().circle(cx - s // 4, top - s // 3, s // 4))
        _fill(ui.GREEN, Polygon().circle(cx + s // 4, top - s // 2, s // 5))

def _spike(bx, top, half_w, base_dy, height, lean, pen):
    """Triangle rising from the head top: ears, horns. lean shifts the tip sideways."""
    _fill(pen, Polygon().path((bx - half_w, top + base_dy), (bx + lean, top - height),
                              (bx + half_w, top + base_dy)))



def _body(cx, cy, s, frame):
    """Body per skin, kept inside cx +/- s, cy - s .. cy + 7s/8 so props fit every skin."""
    h = 2 * s - s // 8
    if SHAPE == "blob":
        _fill(BODY, Polygon().circle(cx, cy - s // 16, s))
        _fill(BODY, Polygon().rectangle(cx - s, cy, 2 * s, h - s, corners=(0, 0, s // 2, s // 2)))
    elif SHAPE == "tall":
        r = s * 3 // 4
        _fill(BODY, Polygon().rectangle(cx - s * 7 // 8, cy - s, s * 7 // 4, h,
                                        corners=(r, r, s // 3, s // 3)))
        if TOPPER == "none":  # ghost: wavy hem instead of feet
            wob = (frame // 3) % 2 * 2
            hem = cy + h - s
            for k in range(4):
                _fill(BODY, Polygon().circle(cx - s * 3 // 4 + k * s // 2, hem + wob * (k % 2),
                                             s // 4))
    else:  # box
        r = s // 2
        _fill(BODY, Polygon().rectangle(cx - s, cy - s, 2 * s, h, corners=(r, r, r, r)))
    # Soft belly highlight adds depth on every shape.
    _fill(BODY_DARK, Polygon().rectangle(cx - s // 2, cy + s // 2, s, max(2, s // 8),
                                         corners=(2, 2, 2, 2)))

_base = None  # active tilt transform while drawing a rotated pet


def draw(cx, cy, size=60, mood="happy", frame=0, facing=0, wear=(), tilt=0):
    """Draw the pet centred at (cx, cy). size ~ half body width in px.

    facing: -1 left, 0 front, 1 right (shifts the pupils, e.g. while walking).
    wear:   prop names from props.WEARABLE ("umbrella", "coat", "guitar", ...), drawn on the
            body after the bob/jump offset so they move with the pet.
    tilt:   degrees to rotate the whole pet around its centre (-90 = lying with head left,
            e.g. in bed). Vector shapes rotate; bitmap text (the sleep Z's) stays upright.
    mood "love": happy face + floating hearts (being petted).
    """
    global _base
    if tilt:
        from picovector import Transform

        _base = Transform()
        _base.rotate(tilt, (cx, cy))
        ui.vector.set_transform(_base)
    try:
        _draw(cx, cy, size, mood, frame, facing, wear, tilt)
    finally:
        if tilt:
            from picovector import Transform

            _base = None
            ui.vector.set_transform(Transform())
    if mood == "sleep":
        s = size
        # Z's float up and away from the head, upright even when the pet is lying down.
        zx = cx + (s if not tilt else -s // 2)
        zy = cy - (s + s // 3 if not tilt else s)
        rise = (frame // 2) % 8
        ui.btext("z", zy - rise, ui.GREY, 2, x=zx + rise)
        ui.btext("Z", zy - 18 - rise, ui.GREY, 3, x=zx + 14 + rise)


def _draw(cx, cy, size, mood, frame, facing, wear, tilt):
    """Body of draw(); runs under the tilt transform, if any."""
    s = size
    face = {"party": "happy", "cry": "sad", "love": "happy"}.get(mood, mood)
    blink = face not in ("sleep", "happy") and frame % 24 == 0
    if mood == "party":
        cy -= (0, s // 3, s // 2, s // 3)[frame % 4]  # jumping for joy
    elif face != "sleep":
        cy += (frame // 4) % 2 * max(1, s // 20)  # idle bob

    _topper(cx, cy, s, face, frame)

    # Arms up while partying.
    if mood == "party":
        wave = (frame % 2) * (s // 6)
        _fill(BODY_DARK, Polygon().circle(cx - s - s // 6, cy - s // 2 - wave, s // 4))
        _fill(BODY_DARK, Polygon().circle(cx + s + s // 6, cy - s // 2 - (s // 6 - wave), s // 4))

    # Feet (the ghost floats instead), body.
    if TOPPER != "none":
        _fill(BODY_DARK, Polygon().circle(cx - s // 2, cy + s - s // 8, s // 4))
        _fill(BODY_DARK, Polygon().circle(cx + s // 2, cy + s - s // 8, s // 4))
    _body(cx, cy, s, frame)

    # Face.
    er = max(3, s // 5)
    ey = cy - s // 5
    for ex in (cx - s // 2 + s // 10, cx + s // 2 - s // 10):
        _eye(ex, ey, er, face, blink, facing)
        if mood == "cry":
            # Tears roll down from each eye and restart.
            ty = ey + er + (frame * max(2, s // 6)) % max(4, s)
            _fill(ui.BLUE, Polygon().circle(ex, ty, max(2, s // 8)))
    if face in ("happy", "work"):
        _fill(CHEEK, Polygon().circle(cx - s + s // 4, cy + s // 6, s // 9))
        _fill(CHEEK, Polygon().circle(cx + s - s // 4, cy + s // 6, s // 9))

    my, mw, mt = cy + s // 3, s // 3, max(2, s // 12)
    if face == "happy":
        _curve(cx, my - s // 10, mw, s // 5, 20, 160, mt, INK)  # smile (opens up)
    elif face == "sad":
        _curve(cx, my + s // 6, mw, s // 6, 200, 340, mt, INK)  # frown
    elif face == "sleep":
        _fill(INK, Polygon().circle(cx, my, s // 12))
    elif face == "think":
        _fill(INK, Polygon().rectangle(cx - s // 6, my, s // 3, mt))
    else:  # work: concentrated little "o"
        _fill(INK, Polygon().circle(cx, my, s // 9))
        _fill(BODY, Polygon().circle(cx, my, max(1, s // 9 - mt)))

    if face == "work":
        _gear(cx + s + s // 6, cy - s + s // 6, max(8, s // 3), frame)
    if mood == "party":
        _confetti(cx, cy, s, frame)
    if mood == "love":
        _hearts(cx, cy, s, frame)
    if wear:
        import props

        props.wear(wear, cx, cy, s, frame)


def _hearts(cx, cy, s, frame):
    for i in range(3):
        t = (frame + i * 5) % 15
        x = cx - s + i * s + (t % 4) - 2
        y = cy - s - s // 2 - t * s // 8
        r = max(2, s // 8)
        _fill(CHEEK, Polygon().circle(x - r // 2, y, r))
        _fill(CHEEK, Polygon().circle(x + r // 2, y, r))
        heart = ((x - r - r // 2, y + 1), (x + r + r // 2, y + 1), (x, y + r * 2))
        _fill(CHEEK, Polygon().path(*heart))


def _confetti(cx, cy, s, frame):
    cols = (ui.ORANGE, ui.YELLOW, ui.GREEN, ui.BLUE, CHEEK)
    d = ui.display
    for i in range(8):
        x = cx - 2 * s + (i * 37 + frame * 7) % (4 * s)
        y = cy - 2 * s + (i * 23 + frame * 5) % (2 * s)
        d.set_pen(cols[i % len(cols)])
        d.rectangle(x, y, 3, 3)
