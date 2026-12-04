"""Wi-Fi spike: can TLS's buffers fit next to the full deck?

    uv run python tools/dev.py run tools/deck-device/wifi_spike_tls.py

mbedtls (MicroPython v1.29) needs a contiguous 16.7 KB IN buffer and a 4.4 KB OUT buffer for
each session. A Wi-Fi deck would reserve them at boot, before the deck fragments the heap,
and free them right before the handshake. This checks that the reserve survives the deck
loading and rendering, and what's left after.
"""

import gc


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
r_in, r_out = bytearray(17 * 1024), bytearray(5 * 1024)  # held for TLS from the start
show("TLS reserve (22 KB) taken")
import app  # noqa: E402

import main  # noqa: E402

for name in ("Agents", "Ask", "Question", "Busy", "Idle", "Pet"):
    app.page(name)
    main.render()
show("deck loaded, six screens rendered")
del r_in, r_out
gc.collect()
show("reserve released for the handshake")
ok = []
try:
    a = bytearray(16 * 1024 + 717)
    b = bytearray(4 * 1024 + 400)
    ok.append("both TLS buffers allocated")
    del a, b
except MemoryError as e:
    ok.append("TLS buffers failed: {}".format(e))
show("after")
print("RESULT", "PASS" if ok and ok[0].startswith("both") else "FAIL", ok[0])
