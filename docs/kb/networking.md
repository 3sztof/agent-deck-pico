# Networking (Wi-Fi on the deck)

The deck runs over USB today. These are the measurements behind the Wi-Fi idea
(`docs/ideas/wifi.md`): can the Pico 2 W run the deck with its radio on, and is there RAM for
a link and its crypto? Pimoroni MicroPython `pico2_w v1.29.0-2`, RGB565, FAST_SPI.

## Step 1: the radio on, no network joined (2026-12-04)

`tools/deck-device/wifi_spike.py`, `wifi_spike_heap.py`, `wifi_spike_tls.py` (`tools/dev.py
run ...`, quiet boot, the full deck imported).

| Measured | Radio off | Radio on (CYW43 active, after a scan) |
|---|---|---|
| Free heap, deck loaded | 110 KB | 97-98 KB (**about 12 KB** for the radio driver) |
| Largest free block | 9.3 KB | 9.3 KB (the radio doesn't fragment further) |
| Full render + push | 73.9 ms | 72.5 ms |
| Animation step + push | 20.5 ms | 21.6 ms (**+1 ms**, ~46 fps instead of ~49) |
| `wlan.active(True)` | | 926 ms, once |
| `wlan.scan()` | | 644 ms (13 networks) |

The radio costs ~12 KB of heap and ~1 ms per frame. The deck stays smooth.

**The heap is the constraint: fragmentation, not size.** With the deck loaded, ~98 KB is
free but the largest block is only 9-20 KB (varies by run and by which screens were drawn):

| Point (from a quiet boot) | Free | Largest block |
|---|---|---|
| quiet boot | 206 KB | 193 KB |
| `gfx` imported | 193 KB | 154 KB |
| `theme` imported | 158 KB | 67 KB |
| `main` imported | 120 KB | 20 KB |
| screens rendered, radio on | 99 KB | 20 KB |

So anything big must be taken **at boot**, before `theme` and `main` import:
- A 6 KB allocation (an HMAC over a 6 KB snapshot built with `bytes + bytes`) failed late in a
  run. Sign in place (HMAC over the existing line buffer, no copies).
- **TLS fits if reserved first.** mbedtls needs a contiguous 16.7 KB IN and 4.4 KB OUT
  buffer. Taking a 22 KB reserve right after boot, loading the whole deck and rendering six
  screens, then releasing it: a 22.6 KB hole, and both TLS buffers allocated
  (`wifi_spike_tls.py`, RESULT PASS). Same rule as the sister dashboard's TLS reserve
  (memory.md rule 7): a reserve taken late fails.
- Present in this firmware: `hashlib.sha256`, `cryptolib.aes`, `ssl.SSLContext`.

Verdict after step 1: **feasible**. The radio doesn't slow the deck meaningfully, and HMAC
signing and even TLS fit, as long as the link's buffers are allocated at boot. Not yet known:
the heap and frame time with a joined network and a live socket (step 2), and stability over
hours (reconnects, the Mac sleeping).

## Step 2: joined to Wi-Fi, a live socket

Not run yet; the Wi-Fi idea is deferred until the USB deck holds steady for days
(`docs/ideas/wifi.md`, "Resume when"). `uv run python tools/wifi_spike.py` (board attached, the app stopped) asks for
the network in your terminal, starts an echo server on the computer and measures join time,
heap, frame time and 6 KB round trips. The network details only exist on the board for that
run (`/wifi_spike.json`, deleted afterwards), never in the repo.
