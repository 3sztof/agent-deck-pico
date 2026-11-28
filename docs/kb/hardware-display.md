# Hardware & display

## Display SPI runs at 24 MHz unless you fix clk_peri (2026-11-22)

- The ST7789 driver calls `spi_init(spi, 75_000_000)` on RP2350. The SPI divider is derived from
  `clk_peri`, which MicroPython leaves at **48 MHz**, so the request silently becomes **24 MHz**.
- Full RGB565 frame (240x320, 150 KB): **60.8 ms** at stock settings.
- `machine.freq(150_000_000, 150_000_000)` *before* `PicoGraphics()` runs `clk_peri` from the
  150 MHz system clock -> real 75 MHz: **19.5 ms** per frame. Picture verified clean (colour
  bars, 1-px checkerboard, small text). Implemented in `hardware.py`, toggle `FAST_SPI`.
- USB serial stayed fine after the change (3 consecutive mpremote sessions + hard reset).
- Raising the CPU clock does **not** speed up the push (still 60.8 ms at 250 MHz without the
  clk_peri change); it only speeds drawing (Hop render 26 -> 18 ms at 150 -> 250 MHz).

## partial_update() does nothing on this display

- `PicoGraphics.partial_update()` exists, but `ST7789` never overrides `DisplayDriver::
  partial_update`, so it is a no-op. Every frame pushes the whole buffer.

## Colour depth

- RGB565 (`COLOR_DEPTH = 16`): 150 KB framebuffer, smooth gradients. Native format: no
  conversion on push.
- RGB332: 75 KB, visible banding, and each push converts to RGB565 in chunks.
- In RGB565/RGB332 `create_pen()` just packs the colour (no palette slot), so creating pens in a
  loop (gradients) is free.

## Buttons and orientation

- Mounted portrait with the display's bottom edge on the left: `rotate=90` -> 240x320.
- In that mount: **X top-left, Y top-right, A bottom-left, B bottom-right** (verified by pressing
  each one, 2026-11-21). Other mounts in `hardware.ORIENTATIONS` are inferred from the board
  layout `[INFERENCE]`.
- Pages never refer to printed letters. `hardware.py` maps corners -> roles: a **nav** pair
  (switch pages) and an **action** pair (`on_left` / `on_right`). `NAV_BUTTONS = "top"` puts nav
  on X/Y. `ACT_LABELS` / `NAV_LABELS` give the printed letters for on-screen hints.
- Pins: A=GP12, B=GP13, X=GP14, Y=GP15 (active low). RGB LED GP6/7/8 (common anode).

## Firmware facts

- `boot.py` is frozen into the Pimoroni firmware: it switches C++ allocations to the MicroPython
  heap (`cppmem.set_mode(cppmem.MICROPYTHON)`) and then runs `/boot.py` if present. This is why
  PicoGraphics/PicoVector objects live on the GC heap (see memory.md, workflow.md).
- `vfs.rom_ioctl` is not available: no ROMFS in this build.

## RGB LED breathing (2026-11-28)

- `pimoroni.RGBLED.set_rgb(r, g, b)` maps 0..255 linearly to PWM duty at 1 kHz (common
  anode, inverted in the driver); there is no gamma. The deck drives it at
  `LED_BRIGHTNESS` (40 by default), so 40 is "full".
- An unseen finish breathes: `deck_state.breath()` is a smoothstep raised triangle (no
  float trig), peak at t = 0, floor 12 % so the LED never goes fully dark. Updated every
  40 ms while breathing (100 ms otherwise); at level 40 adjacent steps differ by at most 6
  duty units (host test). On the board `completion_test.py` saw more than 3 distinct green
  levels in 1.5 s, all between 1 and 40. [INFERENCE] With linear PWM the dim end of the
  breath looks shorter than the bright end; a gamma curve would even it out if it bothers.
