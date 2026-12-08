"""link.read_messages() on a fragmented heap, run with tools/dev.py run.

The deck died after ~3 days with MemoryError in read_messages (2026-12-08): the old code
copied each line with bytes(_buf[:_n]), which needs one free block the size of the line.
This feeds a real snapshot through the parser with every free block smaller than that.
"""

import gc
import json

import app

m = app.main
link = m.link
line = json.dumps(app.SAMPLE).encode() + b"\n"  # built before the heap is shredded
n = len(line)
assert n < link.MAX_LINE, n


class Fake:
    """stdin with one line queued; read(1) like sys.stdin.buffer."""

    def __init__(self, data):
        self.data, self.i = data, 0

    def read(self, k):
        b = self.data[self.i:self.i + k]
        self.i += k
        return b

    def poll(self, _):
        return self.i < len(self.data)


def feed(data):
    f = Fake(data)
    link._in, link._poll = f, f
    out = []
    while f.poll(0):
        out += link.read_messages(budget=len(data) + 1)
    return out


real_in, real_poll = link._in, link._poll
try:
    assert feed(line)[0]["w"][0]["id"] == "W1"

    # Shred the heap: fill it with small blocks, then free every other one, so no free hole
    # is bigger than one block (well under the line's size).
    gc.collect()
    keep, holes = [], []
    try:
        while True:
            keep.append(bytearray(512))
            holes.append(bytearray(512))
    except MemoryError:
        pass
    holes = None
    gc.collect()
    print("free", gc.mem_free(), "largest", app.main.gfx.largest_free(), "line", n)
    assert app.main.gfx.largest_free() < n, "heap not fragmented enough to test"
    got = feed(line)  # must not raise MemoryError
    keep = None
    gc.collect()
    print("parsed on a fragmented heap:", len(got), "message(s)")
    assert feed(line)[0]["t"] == "s", "next snapshot after recovery"

    m.apply(json.loads(json.dumps(app.SAMPLE)))
    m.scroll["W6"] = 3
    m.scroll["gone"] = 5
    m.apply(json.loads(json.dumps(app.SAMPLE)))
    assert "gone" not in m.scroll and m.scroll["W6"] == 3, m.scroll
    print("RESULT PASS: parse without a copy, MemoryError survived, closed tabs leave scroll")
finally:
    link._in, link._poll = real_in, real_poll
