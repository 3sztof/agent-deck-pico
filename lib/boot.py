# Runs before main.py on every reset. Draws a splash at once, so the screen is never black
# while the deck imports, or when main.py is parked for a deploy or a test (service mode).
# Must never raise: a broken splash must not block boot. Raster only (no PicoVector: it
# costs ~25 ms per text line and needs the font loaded): the Agent Deck mark, as on the app
# icon (the white face plate, three status rows on its screen and the LED: green while
# starting, amber in service mode), the name, and one line of status.
try:
    import os

    import ui

    d = ui.display
    W, H = ui.WIDTH, ui.HEIGHT
    has_main = "main.py" in os.listdir("/")
    P = ui.pen
    bg = P(14, 16, 24)
    screen = P(10, 22, 40)
    green, blue, amber = P(52, 211, 120), P(80, 150, 255), P(255, 184, 0)

    d.set_pen(bg)
    d.clear()
    # the mark: the deck's white face plate, as on the app icon (2.8 px per mm of the case):
    # screen with three status rows, X / Y tabs either side of the LED, A / B below. It ends
    # 20 px above the title.
    cx, cy = W // 2, 116
    fw, fh = 146, 182
    x0, y0 = cx - fw // 2, cy - fh // 2
    face, edge = P(240, 241, 244), P(200, 203, 212)
    for rx, ry, rw, rh, pen in ((x0 + 8, y0 + 4, fw - 16, fh - 8, edge),
                                (x0 + 4, y0 + 8, fw - 8, fh - 16, edge),
                                (x0 + 10, y0 + 6, fw - 20, fh - 12, face),
                                (x0 + 6, y0 + 10, fw - 12, fh - 20, face)):
        d.set_pen(pen)  # rounded corners from overlapping rectangles (no PicoVector here)
        d.rectangle(rx, ry, rw, rh)
    sw, sh = 92, 120
    sx, sy = cx - sw // 2, cy - sh // 2
    d.set_pen(screen)
    d.rectangle(sx, sy, sw, sh)
    for i, (w, pen) in enumerate(((0.85, green), (0.6, blue), (0.75, amber))):
        d.set_pen(pen)
        d.rectangle(sx + 10, sy + 14 + i * 33, int((sw - 20) * w), 16)
    d.set_pen(P(150, 156, 172))  # X / Y and A / B: round, as on the app and menu bar icons
    for ty in (cy - 74, cy + 74):  # the middle of each strip
        for bx in (cx - 32, cx + 32):
            d.circle(bx, ty, 8)
    d.set_pen(green if has_main else amber)
    d.circle(cx, cy - 74, 5)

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
