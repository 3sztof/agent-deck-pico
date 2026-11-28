---
name: pico-display-micropython
description: Use for any code in this repo targeting Raspberry Pi Pico 2 W + Pimoroni Pico Display Pack 2.0 (320x240 ST7789) with Pimoroni MicroPython - PicoGraphics, PicoVector, buttons, RGB LED, USB serial, RAM limits, deploy via mpremote.
---

# Pico 2 W + Pimoroni Pico Display Pack 2.0 (MicroPython)

Offline references (read these, not guesses):
- `docs/vendor/pimoroni/picographics.md` - full PicoGraphics API
- `docs/vendor/pimoroni/picovector.md` - anti-aliased shapes + `.af` fonts
- `docs/vendor/pimoroni/setting-up-micropython.md` - flashing
- `docs/vendor/micropython/*.rst` - v1.29.0 docs: rp2 quickref, network/WLAN, asyncio, time, gc, mpremote, constrained/speed
- `docs/vendor/micropython/requests__init__.py`, `ntptime.py` - exact on-device lib source
- `examples/vendor/common/pimoroni.py` - Button / RGBLED source as shipped in the firmware

## Hardware

| Item | Value |
|---|---|
| MCU | RP2350, 2x Cortex-M33 @150 MHz, 520 KB SRAM, 4 MB flash; CYW43439 Wi-Fi 2.4 GHz + BLE |
| Display | 2.0" IPS 320x240, ST7789 over SPI0: CS=GP17, DC=GP16, SCK=GP18, MOSI=GP19, backlight PWM=GP20 |
| Buttons | A=GP12, B=GP13, X=GP14, Y=GP15; active-low, need `Pin.PULL_UP` |
| RGB LED | R=GP6, G=GP7, B=GP8; common-anode (`RGBLED` inverts) |
| Default orientation | `rotate=0` landscape 320x240. `rotate=90/180/270` supported |

Do not reuse GP6-8, 12-20 for other peripherals. Free GPIO for sensors: e.g. GP4/GP5 (I2C0), GP26-28 (ADC). GP23-25, 29 are owned by the CYW43 on the W.
The 2.8" Display Pack uses the same `DISPLAY_PICO_DISPLAY_2` constant but LED on GP26-28 - not our board.

## Firmware

Pimoroni build, not stock MicroPython (stock lacks `picographics`):
`pico2_w-v1.29.0-2-pimoroni-micropython.uf2` from https://github.com/pimoroni/pimoroni-pico/releases (MicroPython v1.29.0).
`make flash`: hold BOOTSEL, plug USB, drive mounts as `/Volumes/RP2350`.
The old `pimoroni-pico-rp2350` repo is archived; ignore forum posts pointing at it.

Built in: `picographics`, `picovector`, `pimoroni` (Button, RGBLED, PWMLED, Analog), `jpegdec`, `pngdec`, `qrcode`, `ulab`, `network`, `requests`, `ntptime`, `mip`, `aioble`, `asyncio`, `ssl`, `sdcard`. `boot.py` is frozen: it routes C++ allocations into the MicroPython heap and imports `/boot.py` if present.

## PicoGraphics essentials

```python
from picographics import PicoGraphics, DISPLAY_PICO_DISPLAY_2, PEN_RGB332
display = PicoGraphics(display=DISPLAY_PICO_DISPLAY_2, pen_type=PEN_RGB332, rotate=0)
W, H = display.get_bounds()           # (320, 240)
pen = display.create_pen(r, g, b)     # create once at startup, reuse
display.set_pen(pen); display.clear()
display.set_font("bitmap8")           # bitmap6 | bitmap8 | bitmap14_outline only
display.text(s, x, y, wordwrap, scale)  # scale int/float; bitmap8 at scale 2 = 16 px tall
w = display.measure_text(s, scale)
display.rectangle(x, y, w, h); display.line(x1, y1, x2, y2, thickness); display.circle(x, y, r)
display.set_clip(x, y, w, h); display.remove_clip()
display.set_backlight(0.0..1.0)
display.update()                      # pushes whole framebuffer over SPI; nothing shows until this
```

Pen modes / RAM for 320x240 framebuffer:

| pen_type | Bytes | Colours |
|---|---|---|
| `PEN_P4` | 38 KB | 16-entry palette (`create_pen` consumes slots) |
| `PEN_P8` | 75 KB | 256-entry palette |
| `PEN_RGB332` (default) | 75 KB | fixed 256, dithered |
| `PEN_RGB565` | 150 KB | 65K, smooth gradients |

Breaking changes in v1.29 (old tutorials are wrong):
- Hershey vector fonts are gone. `set_font("sans")` raises `ValueError`; `set_thickness` does nothing. Use PicoVector + `.af` fonts for smooth or large text.
- `line()` draws both endpoints. `polygon()` fills from its topmost coordinate.

Images: `jpegdec.JPEG(display).open_file(f); .decode(x, y, jpegdec.JPEG_SCALE_FULL)` (baseline JPEG only, not progressive). `pngdec.PNG(display).open_file(f); .decode(x, y, source=..., scale=...)`. Small icons: PNG spritesheet + `source=` crop.

## PicoVector (anti-aliased text/shapes)

```python
from picovector import PicoVector, Polygon, Transform, ANTIALIAS_FAST, HALIGN_LEFT
vector = PicoVector(display)
vector.set_antialiasing(ANTIALIAS_FAST)
vector.set_transform(Transform())     # set one, even if identity
vector.set_font("/fonts/Roboto-Bold.af", 48)   # `make fonts` copies into lib/fonts
vector.set_font_align(HALIGN_LEFT)    # HALIGN_CENTER does NOT centre here; centre yourself
bx, by, w, h = vector.measure_text("12:34")   # floats
vector.text("12:34", int((W - w) / 2 - bx), int(y + h))   # y = top; ui.vtext does this
vector.draw(Polygon().rectangle(10, 10, 100, 40, corners=(8, 8, 8, 8)))
vector.draw(Polygon().arc(cx, cy, r, 0, 270, stroke))   # gauges
```
Pen comes from `display.set_pen`. Fonts: https://github.com/pimoroni/picovector-fonts/releases (~20-25 KB per `.af`). Create `PicoVector` once.

## Input / LED

```python
from pimoroni import Button, RGBLED
a = Button(12)           # .read(): True once per press, auto-repeat on hold. .is_pressed: raw state
led = RGBLED(6, 7, 8); led.set_rgb(0, 0, 0)   # 0-255, keep low: it's bright
```
Poll in the UI loop (every 20-50 ms). Don't use `time.sleep` inside asyncio tasks.

## Networking

The deck doesn't use Wi-Fi: everything comes over USB serial from the bridge on the Mac. If a
future feature needs it: `network.country(...)` + `network.hostname(...)` before
`wlan.active(True)`, 2.4 GHz only, HTTPS needs ~30-40 KB of contiguous heap per handshake
(`docs/kb/memory.md`), and `requests` blocks for 1-7 s: use asyncio streams.

## Memory & performance

- The deck has ~115 KB heap free with RGB565 (`tools/deck-device/bench.py`). Check `micropython.mem_info()` "max free sz": fragmentation, not total free, is what fails (`docs/kb/memory.md`, measured on a Wi-Fi app on the same board).
- Frame budget: `update()` is 19.5 ms, so 30 fps leaves ~13 ms to draw. PicoVector fills cost 3-8x `display.*` raster primitives; games draw the backdrop raster, set `opaque = True` to skip the 4.2 ms clear, and cache pens/geometry (numbers: `docs/kb/graphics.md`).
- Static data goes in flash or precomputed compact form, not module constants or per-frame tuples (the pixel fonts are packed bytes in `device/glyphs.py`).
- Full measured findings and their reasons: `docs/kb/` (index `docs/kb/README.md`); add new ones there.
- Store numeric series as `array("f")` / `array("H")`, not lists: a boxed float costs ~16 B + slot, array 4 B.
- `gc.collect()` after network fetches and JSON parsing, and on page switches.
- Display push: MicroPython leaves `clk_peri` at 48 MHz, so the ST7789's 75 MHz SPI request silently becomes 24 MHz (61 ms per full frame). `machine.freq(150_000_000, 150_000_000)` BEFORE `PicoGraphics()` gives real 75 MHz: 19.5 ms per frame, picture verified clean (hardware.py, config FAST_SPI).
- `partial_update()` is a no-op for ST7789 (driver never implements it): every frame pushes 150 KB.
- Measured draw costs (RGB565): clear 4 ms, 16-band gradient 4.5 ms, vector circle r=20 0.8 ms, rounded panel 3.8 ms, pet 8.5 ms, full garden scene ~46 ms, bitmap text bubble 8 ms, PicoVector text bubble 27 ms.
- The deck redraws fully only on changes; between them the theme animates cells the UI doesn't cover (`gfx.mask`): ~48 fps (`docs/kb/graphics.md`).
- `micropython.const()` for int constants; `@micropython.native` for hot pixel loops.

## Project workflow

```
make setup        # uv: mpremote, mpy-cross, ruff, pytest, stubs, pre-commit
make firmware flash
make deploy       # ruff + mpy-cross, stage lib/ + device/ (+ deck_version.py), copy, hard reset
make repl | run | ls | df
make quiet        # hard reset with the deck NOT running (for device scripts)
make live         # hard reset into the deck (after shots / device scripts)
make shot PAGE=Ask   # exact framebuffer -> build/shots/Ask.png (look at it!)
make deck         # the bridge in the foreground (cmux <-> board); holds the serial port
make test         # host tests: bridge, device state, reporter, menu bar app
```
- Verify visual changes with `make shot` (and `tools/dev.py shot <Screen> --setup '<device code>'` to put the deck in a specific state; `m` = main, `app` = the loader) and read the PNG. Details and pitfalls: `docs/kb/workflow.md`.
- Device scripts: `tools/dev.py run x.py` with `import app; m = app.main; app.page("Ask")` gives the built deck without its loop (`tools/deck-device/app.py`). Don't write new ad-hoc /tmp harnesses; extend `tools/dev.py` / `tools/deck-device/`.
- `make check` compiles every device file with mpy-cross v1.29. It catches MicroPython-incompatible syntax that CPython accepts.
- `lib/` and `device/` must not contain the same file: `make stage` refuses. `lib/` modules read optional settings from `device/config.py` with defaults (`MOUNT`, `COLOR_DEPTH`, `NAV_BUTTONS`, `FAST_SPI`, `PET_SKIN`).
- NEVER soft-reset after the display was initialised: re-creating PicoGraphics/PicoVector after a soft reset hangs the board (C++ objects on the MicroPython heap via cppmem). Always `mpremote ... resume` and hard `reset`. If it hangs anyway: replug USB; the host sees a new /dev/cu.usbmodem* (its number can change: use `connect auto`).
- If `main.py` on flash hangs the board, replug and immediately `mpremote connect auto resume exec "import os; os.rename('main.py','main_off.py')"`.
- Uncaught exceptions are drawn on screen by each app's `show_error`, so failures are visible without USB.
- `ruff` treats `asyncio`/`network`/`machine` as third-party. Stubs (`micropython-rp2-rpi_pico2_w-stubs`, `pimoroni-pico-stubs` 1.21 - older than firmware, PicoVector stubs incomplete) are for editor hints only. The firmware docs win.

## Layout

```
lib/                     device library -> board root (/)
  hardware.py            display/LED/buttons singletons + pins
  ui.py                  pens, vector font, text/panel helpers
  pet.py                 the pet on the boot splash (skins, moods)
  boot.py, service.py    boot splash, service-mode screen
  fonts/                 .af fonts (make fonts)
device/                  -> / : main.py (sync loop), deck_state.py, gfx.py, theme.py, link.py,
                         glyphs.py (pixel fonts), config.py
host/                    bridge.py (cmux <-> board, make deck), tabs.py, deviceset.py; tests
tray/                    menu bar app (uv package; bundles host/, device/, lib/)
opencode/                optional OpenCode execution reporter
tools/dev.py             host: quiet boot, screenshots, device scripts (docs/kb/workflow.md)
tools/device/shot.py     framebuffer dump
tools/deck-device/       app loader + sample snapshots, regression scripts, bench
tools/pii_check.py       pre-commit PII scan
docs/kb/                 measured findings: read before changing an area, add what you learn
docs/vendor/             fetched reference docs
```
