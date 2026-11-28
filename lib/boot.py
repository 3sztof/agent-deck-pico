# Runs before main.py on every (soft) reset. Draws a splash immediately so the screen is
# never black while the app imports, connects to Wi-Fi, or when main.py is absent
# (e.g. disabled for debugging). Must never raise: a broken splash must not block boot.
try:
    import os

    import pet
    import ui

    ui.display.set_pen(ui.BG)
    ui.display.clear()
    has_main = "main.py" in os.listdir("/")
    pet.draw(ui.WIDTH // 2, 140, 60, "think" if has_main else "work", 1)
    ui.btext("waking up..." if has_main else "SERVICE MODE", 236, ui.WHITE, 2)
    if not has_main:
        ui.btext("no main.py - waiting for host", 262, ui.GREY, 1)
    ui.display.set_backlight(0.6)
    ui.display.update()
except Exception as e:  # noqa: BLE001
    print("boot splash failed:", e)
