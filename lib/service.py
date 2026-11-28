"""Service-mode screen: shown while the board is driven from the host (tests, deploys).

Host usage:  mpremote exec "import service; service.show('testing weather')"
The pet keeps 'working' on screen until something else draws.
"""

import pet
import ui


def show(msg="", mood="work", frame=1):
    ui.display.set_pen(ui.BG)
    ui.display.clear()
    ui.btext("SERVICE MODE", 18, ui.ORANGE, 3)
    pet.draw(ui.WIDTH // 2, 150, 60, mood, frame)
    if msg:
        ui.display.set_pen(ui.WHITE)
        ui.display.set_font("bitmap8")
        ui.display.text(msg, 12, 246, ui.WIDTH - 24, 2)
    ui.btext("connected to host", ui.HEIGHT - 14, ui.DIM, 1)
    ui.display.update()
