"""Frame-cost benchmark for agent-deck, per theme and screen (run on the board):

    uv run python tools/dev.py run tools/deck-device/bench.py

full    a full render() (backdrop + screen + push), what a change costs
step    one animation frame: T.step() + push, what runs at FPS between changes
pet     pet redraw (runs at PET_FPS), without the push
fps     frames per second the step path sustains (1000 / step)
"""

import gc
import time

import app

import theme as themes

m = app.main
N = 30
SCREENS = ("Agents", "Ask", "Idle", "NoHost")


def bench(th, name):
    app.page(name, theme_name=th, frame=0)
    t0 = time.ticks_us()
    for _ in range(4):
        m.render()
    full = time.ticks_diff(time.ticks_us(), t0) / 4000
    kind = m.screen_kind()
    t0 = time.ticks_us()
    for t in range(1, N + 1):
        m.T.step(kind, t)
        m.display.update()
    step = time.ticks_diff(time.ticks_us(), t0) / N / 1000
    t0 = time.ticks_us()
    for f in range(8):
        m.T.redraw_pet(f)
    pet = time.ticks_diff(time.ticks_us(), t0) / 8000
    return full, step, pet


t0 = time.ticks_us()
for _ in range(10):
    m.display.update()
print("push {:.1f} ms".format(time.ticks_diff(time.ticks_us(), t0) / 10000))
for th in sorted(themes.THEMES):
    gc.collect()
    row = []
    for name in SCREENS:
        full, step, pet = bench(th, name)
        row.append("{} full {:4.0f} step {:4.1f} ({:2.0f} fps) pet {:4.1f}".format(
            name, full, step, 1000 / step, pet))
    print("BENCH {:7s} | {}".format(th, " | ".join(row)))
gc.collect()
print("free", gc.mem_free())
