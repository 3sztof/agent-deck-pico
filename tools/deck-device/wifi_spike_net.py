"""Wi-Fi spike, step 2: join your Wi-Fi with the full deck loaded and measure a live link.

    uv run python tools/wifi_spike.py      # asks for the network in your terminal

The network name and password come from /wifi_spike.json, which tools/wifi_spike.py writes
to the board's flash just before this runs and deletes right after (never in the repo).
Measures: join time, heap after joining, frame time with the link up, and a round trip of
6 KB lines to a local echo server on your computer (what a snapshot costs).
"""

import gc
import json
import socket
import time

import app

import gfx

m = app.main


def heap(label):
    gc.collect()
    print("HEAP {:<26} free {:>7}  largest {:>7}".format(label, gc.mem_free(),
                                                         gfx.largest_free()))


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
    print("FRAME {:<25} full {:5.1f} ms  step {:5.1f} ms".format(
        label, full, time.ticks_diff(time.ticks_us(), t) / (n * 3) / 1000))


with open("/wifi_spike.json") as f:
    cfg = json.load(f)
heap("deck loaded")
frames("radio off")
import network  # noqa: E402

w = network.WLAN(network.STA_IF)
w.active(True)
t = time.ticks_ms()
w.connect(cfg["ssid"], cfg["password"])
while not w.isconnected() and time.ticks_diff(time.ticks_ms(), t) < 20000:
    time.sleep_ms(50)
if not w.isconnected():
    print("RESULT FAIL: could not join the network (status {})".format(w.status()))
    raise SystemExit
print("TIME  joined                  {} ms, rssi {}".format(
    time.ticks_diff(time.ticks_ms(), t), w.status("rssi")))
del cfg
heap("joined")
frames("joined, idle")

s = socket.socket()
s.settimeout(5)
t = time.ticks_ms()
s.connect(socket.getaddrinfo(HOST, PORT)[0][-1])  # noqa: F821 (set by tools/wifi_spike.py)
print("TIME  tcp connect             {} ms".format(time.ticks_diff(time.ticks_ms(), t)))
heap("one socket open")
line = b"x" * 6143 + b"\n"
buf = bytearray(6144)
times = []
for _ in range(20):
    t = time.ticks_us()
    s.write(line)
    n = 0
    while n < len(line):
        n += s.readinto(memoryview(buf)[n:])
    times.append(time.ticks_diff(time.ticks_us(), t) / 1000)
times.sort()
print("TIME  6 KB echo round trip    median {:.1f} ms, worst {:.1f} ms".format(
    times[len(times) // 2], times[-1]))
# frames while snapshots stream: one 6 KB line every 3 s is the bridge's pace; stress it
# with one per frame
app.page("Agents")
t = time.ticks_us()
for i in range(30):
    s.write(line)
    n = 0
    while n < len(line):
        n += s.readinto(memoryview(buf)[n:])
    m.T.step(m.screen_kind(), i)
    m.display.update()
print("FRAME {:<25} step+6 KB echo {:5.1f} ms".format(
    "streaming", time.ticks_diff(time.ticks_us(), t) / 30 / 1000))
heap("after streaming")
s.close()
w.disconnect()
w.active(False)
print("RESULT PASS")
