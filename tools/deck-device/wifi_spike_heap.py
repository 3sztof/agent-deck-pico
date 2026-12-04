"""Wi-Fi spike: where the deck's heap stands, step by step, from a quiet boot.

    uv run python tools/dev.py run tools/deck-device/wifi_spike_heap.py

Prints free heap and the largest free block after each import, so we see when the heap
fragments and how much contiguous room a network buffer (or TLS, 16.7 KB) could get.
"""

import gc

import micropython


def largest():
    lo, hi = 0, 1 << 18
    while lo < hi:
        mid = (lo + hi + 1) // 2
        gc.collect()
        try:
            bytearray(mid)
            lo = mid
        except MemoryError:
            hi = mid - 1
    return lo


def show(label):
    gc.collect()
    print("HEAP {:<34} free {:>7}  largest {:>7}".format(label, gc.mem_free(), largest()))


show("quiet boot")
# What a Wi-Fi deck would grab first, before anything else fragments the heap
reserve = bytearray(20480)
show("20 KB reserve taken first")
del reserve
gc.collect()
import hardware  # noqa: E402,F401  framebuffer + drivers

show("hardware (framebuffer)")
import ui  # noqa: E402,F401

show("ui (PicoVector, font)")
import gfx  # noqa: E402,F401

show("gfx")
import theme  # noqa: E402,F401

show("theme")
import main  # noqa: E402  the deck, not started

show("main imported")
main.T = theme.load(main.opt("THEME", "matrix_hacker"), main.FPS)
import app  # noqa: E402

app.page("Agents")
main.render()
show("one overview rendered")
for name in ("Ask", "Question", "Busy", "Idle", "Pet"):
    app.page(name)
    main.render()
show("five more screens rendered")
import network  # noqa: E402

w = network.WLAN(network.STA_IF)
w.active(True)
show("radio on")
w.active(False)
print("RESULT PASS")
micropython.mem_info()
