# Runs before main.py on every reset. Draws a splash at once, so the screen is never black
# while the deck imports, or when main.py is parked for a deploy or a test (service mode).
# Must never raise: a broken splash must not block boot. Raster only (no PicoVector: it
# costs ~25 ms per text line and needs the font loaded): the Agent Deck mark, as on the app
# icon (a deck with three status rows and the green LED), the name, and one line of status.
try:
    import os

    import ui

    d = ui.display
    W, H = ui.WIDTH, ui.HEIGHT
    has_main = "main.py" in os.listdir("/")
    P = ui.pen
    bg, card, edge = P(14, 16, 24), P(30, 34, 50), P(96, 108, 140)
    screen = P(8, 40, 28)
    green, blue, amber = P(52, 211, 120), P(80, 150, 255), P(255, 184, 0)

    d.set_pen(bg)
    d.clear()
    # the mark: a deck in portrait, as on the app icon
    cx, top = W // 2, 54
    bw, bh = 96, 150
    x0 = cx - bw // 2
    d.set_pen(edge)
    d.rectangle(x0 - 3, top - 3, bw + 6, bh + 6)
    d.set_pen(card)
    d.rectangle(x0, top, bw, bh)
    d.set_pen(screen)
    d.rectangle(x0 + 10, top + 12, bw - 20, 80)
    for i, (w, pen) in enumerate(((0.8, green), (0.55, blue), (0.7, amber))):
        d.set_pen(pen)
        d.rectangle(x0 + 18, top + 22 + i * 22, int((bw - 36) * w), 12)
    d.set_pen(P(150, 160, 185))
    for bx, by in ((x0 + 22, top + 110), (x0 + bw - 22, top + 110),
                   (x0 + 22, top + 132), (x0 + bw - 22, top + 132)):
        d.circle(bx, by, 6)
    d.set_pen(green if has_main else amber)
    d.circle(cx, top + 121, 6)

    ui.btext("Agent Deck", 226, P(235, 238, 245), 3)
    if has_main:
        ui.btext("starting...", 262, P(130, 140, 160), 2)
    else:  # main.py parked: a deploy or a test drives the board from the computer
        d.set_pen(amber)
        d.rectangle(0, 258, W, 22)
        ui.btext("SERVICE MODE", 262, bg, 2)
        ui.btext("the computer is updating the deck", 290, P(130, 140, 160), 1)
        ui.btext("don't unplug it", 304, P(130, 140, 160), 1)
    d.set_backlight(0.6)
    d.update()
except Exception as e:  # noqa: BLE001
    print("boot splash failed:", e)
