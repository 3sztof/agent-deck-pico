"""Wi-Fi spike, step 1 (no network joined): can the deck run with the radio on?

    uv run python tools/dev.py run tools/deck-device/wifi_spike.py

Measures, with the full deck loaded (main.py imported, a screen rendered):
- free heap and the largest free block, before and after the CYW43 radio is switched on
  and scanning (what Wi-Fi costs on the GC heap);
- full render + push and one animation step, with the radio off and on;
- what the firmware offers for the link's crypto: hashlib.sha256, an HMAC on top of it,
  cryptolib, ssl.SSLContext, and whether a 16 KB TLS buffer still fits.
Step 2 (joining your Wi-Fi) is wifi_spike_net.py; it reads the network from a file that
only exists in RAM for that run.
"""

import gc
import time

import app
import micropython

import gfx

m = app.main


def heap(label):
    gc.collect()
    big = gfx.largest_free()
    print("HEAP {:<24} free {:>7}  largest {:>7}".format(label, gc.mem_free(), big))
    return gc.mem_free(), big


def frames(label, n=20):
    app.page("Agents")
    t = time.ticks_us()
    for _ in range(n):
        m.render()
    full = time.ticks_diff(time.ticks_us(), t) / n / 1000
    kind = m.screen_kind()
    t = time.ticks_us()
    for i in range(n * 3):
        m.T.step(kind, i)
        m.display.update()
    step = time.ticks_diff(time.ticks_us(), t) / (n * 3) / 1000
    print("FRAME {:<23} full render+push {:5.1f} ms  animation step+push {:5.1f} ms".format(
        label, full, step))
    return full, step


def check(name, fn):
    try:
        out = fn()
        print("HAVE  {:<23} {}".format(name, out if out is not None else "yes"))
        return True
    except Exception as e:  # noqa: BLE001 - we're probing what exists
        print("MISS  {:<23} {}: {}".format(name, type(e).__name__, e))
        return False


def hmac_sha256(key, msg):
    import hashlib

    block = 64
    if len(key) > block:
        key = hashlib.sha256(key).digest()
    key = key + bytes(block - len(key))
    ipad = bytes(b ^ 0x36 for b in key)
    opad = bytes(b ^ 0x5C for b in key)
    inner = hashlib.sha256(ipad + msg).digest()
    return hashlib.sha256(opad + inner).digest()


heap("deck loaded")
off = frames("radio off")

import network  # noqa: E402

wlan = network.WLAN(network.STA_IF)
t = time.ticks_ms()
wlan.active(True)
print("TIME  radio on (active)     {} ms".format(time.ticks_diff(time.ticks_ms(), t)))
on_heap = heap("radio on")
t = time.ticks_ms()
nets = wlan.scan()
print("TIME  scan                  {} ms, {} networks".format(
    time.ticks_diff(time.ticks_ms(), t), len(nets)))
del nets
heap("after a scan")
on = frames("radio on, idle")

# HMAC over a typical 6 KB snapshot: what signing every message costs
check("hashlib.sha256", lambda: __import__("hashlib").sha256(b"x").digest()[:4])
msg = bytes(6000)
key = bytes(range(32))
if check("hmac (sha256, 6 KB)", lambda: len(hmac_sha256(key, msg))):
    t = time.ticks_us()
    for _ in range(5):
        hmac_sha256(key, msg)
    print("TIME  hmac 6 KB             {:.1f} ms".format(
        time.ticks_diff(time.ticks_us(), t) / 5 / 1000))
check("cryptolib.aes", lambda: __import__("cryptolib").aes(bytes(16), 1).encrypt(bytes(16))[:4])
check("ssl.SSLContext", lambda: type(__import__("ssl").SSLContext(2)).__name__)
check("bytearray(16384)", lambda: len(bytearray(16384)))
check("bytearray(32768)", lambda: len(bytearray(32768)))
heap("after crypto probes")

wlan.active(False)
heap("radio off again")
print("RESULT PASS: frames {:.1f} -> {:.1f} ms full, {:.1f} -> {:.1f} ms step (radio off -> on); "
      "heap free with radio on {} B, largest {} B".format(off[0], on[0], off[1], on[1],
                                                        on_heap[0], on_heap[1]))
micropython.mem_info()
