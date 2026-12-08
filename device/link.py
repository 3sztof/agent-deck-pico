"""USB serial link to the host bridge (host/bridge.py).

The deck talks over the same USB CDC port as the REPL: when main.py runs, sys.stdin/stdout
are that port. One JSON object per line in each direction. json.dumps escapes every control
character, so a Ctrl-C byte (0x03) can never appear in a message and interrupt the app; that
is why kbd_intr stays enabled and `make deploy` / mpremote can still break in as usual.

host -> deck   {"t": "s", ...}    full state snapshot (sessions + pending decisions);
                                  "go": 0 = the host can't open tabs (no "open" button)
               {"t": "ack", "rid", "ok", "m"}   result of a reply
deck -> host   {"t": "hi", "app", "v"}  sent at start and while no snapshot arrives;
                                  v = deck_version.VERSION (hash of the deployed files)
               {"t": "r", "rid", "k", "a", ["oi"]}  answer; oi = option indices per question

Reading: select.poll on stdin, then read(1) per available byte into a preallocated buffer,
capped per call so a big snapshot can't stall a frame. No allocation per byte.
"""

import json
import select
import sys

MAX_LINE = 6144
_buf = bytearray(MAX_LINE)
_n = 0
_overflow = False
_poll = select.poll()
_poll.register(sys.stdin, select.POLLIN)
_in = sys.stdin.buffer


def read_messages(budget=768):
    """Return the list of complete messages received so far (usually empty)."""
    global _n, _overflow
    out = []
    while budget and _poll.poll(0):
        b = _in.read(1)
        budget -= 1
        if not b:
            break
        c = b[0]
        if c == 10:  # \n
            if _n and not _overflow:
                try:
                    # Parse in place: a bytes() copy needs one free block the size of the
                    # line, which a heap fragmented by days of snapshots may not have
                    # (MemoryError allocating 3060 bytes after ~3 days, 2026-12-08).
                    msg = json.loads(memoryview(_buf)[:_n])
                    if isinstance(msg, dict):
                        out.append(msg)
                except ValueError:
                    pass  # boot noise or a line cut by a replug
                except MemoryError:
                    pass  # this snapshot is lost; the bridge sends the next within seconds
            _n = 0
            _overflow = False
        elif c != 13:
            if _n < MAX_LINE:
                _buf[_n] = c
                _n += 1
            else:
                _overflow = True  # drop whole line; host snapshots are budgeted to MAX_LINE
    return out


def send(msg):
    sys.stdout.write(json.dumps(msg))
    sys.stdout.write("\n")
