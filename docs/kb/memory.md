# Memory

## Budget (measured 2026-11-22, RGB565, all widgets enabled)

| Stage | Free heap |
|---|---|
| Interpreter start | ~426 KB |
| after `hardware` (150 KB framebuffer + drivers) | ~266 KB |
| after `ui` (PicoVector + 23 KB Roboto font) | ~205 KB |
| after `ahttp` (28 KB shared buffer + 32 KB TLS reserve) | ~138 KB |
| after all modules imported (9 pages, 2026-11-26) | ~38 KB |
| all caches, every page visited once, hidden pages trimmed | ~27 KB (`make test-fx`) |
| same, RGB332 (`COLOR_DEPTH = 8`, 75 KB framebuffer), ZTM off, 8 pages (2026-11-26) | **~120 KB** |

RGB565 left too little for HTTPS once ZTM's RSA-4096 handshake (~39 KB) was in the mix.

Before hidden pages dropped their extras this was ~28 KB: each ticker kept 8 ranges (~5 KB)
and weather kept every city (~5 KB) while off screen. A new widget with a big cache must do
the same in `on_hide()` (rule 6).

Module import costs (as `.py`): `scenery` 11.5 KB, `pages.home` 10 KB, `props` 6 KB, `pet`
5.4 KB, most pages 2-5 KB. `thoughts` was 12.7 KB of quote strings; the quotes now live in
the dashboard's `quotes/*.txt` files and only line offsets stay in RAM (see rule 8). Precompiled `.mpy` was **not**
smaller overall (string constants still land on the heap): don't expect wins there.

## Fragmentation is what fails, not total free

- `micropython.mem_info()` -> look at **"max free sz"** (in 16-byte blocks). We saw
  `free: 120 KB, max free sz: 5351` (= 85 KB contiguous) degrade to `free: 35 KB, max free sz:
  255` (= 4 KB contiguous) after loading every cache.
- At that point any allocation over ~4 KB fails, even a 14 KB HTTP body, even though "free" says
  35 KB. This is the AMZN "memory allocation failed" the user saw.
- TLS hits the same wall. mbedtls needs a 16.7 KB IN buffer + 4.4 KB OUT buffer, contiguous
  (`MBEDTLS_SSL_IN_CONTENT_LEN` 16384 in MicroPython v1.29 `mbedtls_config_common.h`). With
  caches full we measured 67 KB free, largest hole 4 KB, and `bytearray(16384)` failed. Every
  HTTPS fetch after that would die.

## Rules that came out of it

1. **One shared receive buffer.** `ahttp.BUF` (28 KB) is allocated at import, while the heap is
   clean. Every response is read into it; parse in place (`ahttp.get_json` ->
   `json.loads(memoryview)`, no copy) or scan it (`BUF.find(sub, start, n)`). No per-response
   allocation ever happens after boot.
2. **Never grow bytes with `+=`.** Each step copies and needs a bigger contiguous block;
   that is how the heap got shredded in the first place.
3. **Store series as `array`, not lists.** A boxed float is ~16 B + list slot; `array("f")` is
   4 B. Stock closes, ZTM departure minutes (`array("H")`) and direction indexes
   (`array("B")`) all use arrays.
4. **Load big C++ resources once, at boot.** The PicoVector `.af` font (~23 KB) is loaded in
   `ui.py` at import and never switched. Reloading it later on a fragmented heap **locked the
   board up** (no MemoryError; the allocation fails inside C++). Only one vector font exists.
5. **Keep only what's visible when the data is big.** ZTM keeps timetables for the visible stop
   only and prunes departed rows; switching stops drops the others.
6. **Hidden pages are asleep and small.** They don't tick or draw (main.py). `main.go` sets
   `page.shown` and calls `on_hide()`, where a page drops everything not on screen: stocks
   keep only the visible range, places pages (Weather, Air, Sky) only the visible place.
   While hidden, `next_due()` refreshes just that one item; the prefetch of the rest resumes
   when the page is shown (the visible item is already there, so the screen never waits).
   Measured: +12.8 KB free with all caches (27.6 -> 40.4 KB).
7. **Hold a hole for TLS** (`ahttp._reserve`, 32 KB; see networking.md for why not 40).
   Freed just before connecting, re-taken
   right after. It must sit at the **top** of the heap: the allocator is first-fit from low
   addresses, so with a reserve allocated in the middle, sockets/tasks/strings created during
   the request settled into the hole and the re-take failed on the 9th request. `_grab()`
   allocates reserve-sized chunks until MemoryError, keeps the last (highest) one, frees the
   rest. Also import `ssl` and touch `asyncio.wait_for`/`open_connection` before taking the
   reserve: asyncio loads those submodules lazily and their code would otherwise land in it.
   Verified with fixtures: 51 requests, reserve re-taken every time, 16+4+8 KB allocs OK with
   all caches full. `make test-fx` and `make live-test` check this on every run
   ("reserve at boot True", "reserve_lost 0").
   **Import order matters** (2026-11-22, found by the first live run): `main.py` didn't import
   `ahttp` itself; the first page module did, after ~110 KB of other modules. By then the
   largest free block was ~25 KB, `_grab()` got nothing, and every TLS handshake ran without
   the reserve (`reserve_lost 80` in 80 requests). It still worked on a fresh boot only
   because the heap had other holes. The fixture test missed it because it imported `ahttp`
   (via the shim) before the app, onto a clean heap. Fix: `main.py` imports `ahttp` first, and
   the device tests build the app in boot order before patching anything.
   Live result after the fix (phone hotspot, 4 runs of `make live-test`, 80 HTTPS requests
   each, two rounds over all pages): every request succeeded; the reserve was held at boot
   and at the end of every run; 2 of 320 re-takes failed transiently and were recovered on
   the next request. Free heap after both rounds: ~45 KB.
8. **Static data belongs in flash, not in module constants.** Quote banks are text files read
   one line at a time (offsets in `array("H")`, 2 B per quote). Per-frame geometry is
   precomputed: the ISS land map is 1.2 KB of row spans drawn as rectangles. Building
   PicoVector `Polygon`s from point tuples each frame allocated ~2 KB and raised MemoryError
   on a full heap.
9. **Nothing allocates while the TLS reserve is released** (2026-11-26). Rule 7's hole only
   works if the request is the only thing using the heap. Every violation we found pinned it
   and caused ENOMEM bursts later: drawing and ticking, page switches (`on_hide`/`on_show`),
   and a streaming sink that grew arrays per row. Enforced by `ui_task` idling while
   `ahttp.busy()` and by allocation-free sinks (networking.md). `make soak` is the test.

## The deck after days of uptime (2026-12-08)

- The deck (not the dashboard) died after ~3 days: `MemoryError: memory allocation failed,
  allocating 3060 bytes` in `link.read_messages`, then the bridge logged `serial: Write
  timeout` and mpremote could not enter the raw REPL until a replug. The cause was
  `json.loads(bytes(_buf[:_n]))`: two copies of every snapshot line (one every `RESEND_S`, 3 s),
  each needing one contiguous block the size of the line. Days of snapshots shredded the heap.
- Measured on the board with the heap shredded on purpose (512 B blocks, every other one freed:
  ~67 KB free, largest block ~1.1 KB, a 3719 B snapshot): `json.loads(bytes(buf[:n]))` raised
  `allocating 3719 bytes`; `json.loads(memoryview(buf)[:n])` parsed it. `link.py` now parses in
  place and drops a line on MemoryError instead of crashing. `tools/deck-device/link_test.py`.
- Same rule as rule 1: parse received data where it lies, never copy it first.

## Things that did not help or don't exist

- `.mpy` precompilation: no RAM win here (see table above).
- `re` cannot search `bytes`/`bytearray`/`memoryview` in this build (TypeError) -> use
  `bytearray.find/rfind` with start/end.
- `json.loads(memoryview_slice)` fails (ValueError) when the slice comes from a *slice of a
  memoryview* over JSON text mid-document; `json.loads(memoryview(buf)[:n])` from offset 0 works.
