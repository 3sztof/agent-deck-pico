# Graphics & animation

## Measured draw costs (RGB565, 150 MHz, 2026-11-22)

| Operation | ms |
|---|---|
| `display.update()` stock / FAST_SPI | 60.8 / 19.5 |
| `display.clear()` | 4.2 |
| rectangle 240x100 | 1.3 |
| 16-band vertical gradient | 4.5 |
| vector circle r=20 | 0.8 |
| rounded panel 200x60 | 3.8 |
| pet (`pet.draw`, s=22) | 8.5 (lying: 6.9); s=14 after curve cache: 4.8 |
| thought bubble, bitmap text | 8 |
| thought bubble, PicoVector text | 27 |
| full garden scene | ~46 |
| full room scene | ~40 |

## Vector vs raster (measured 2026-11-22)

| Operation | PicoVector (AA) | `display.*` (no AA) |
|---|---|---|
| hills, 2 polygons x 14 pts | 3.1 | 0.7 (`display.polygon`) |
| 8 dots r=2 | 1.6 | 0.2 (`display.circle`) |
| 15 circles r=8 | 3.7 build+draw, 2.6 draw prebuilt | 0.5 |
| 1 Polygon holding 15 circles | 1.3 | - |

- `Polygon()` construction is cheap (15 circles: 0.8 ms); the fill is what costs. Merging
  shapes of one colour into one Polygon halves it.
- `set_antialiasing(ANTIALIAS_NONE)` saves almost nothing (render 22.8 -> 20.7 ms): the cost
  is the PicoVector rasterizer, not AA. To go faster, switch to `display.*` primitives.
- Python-side point math is real cost: `pet._curve` was 2.3 ms with trig per call, 1.1 ms
  with cached offsets (`array("h")` in 1/16 px). The pet's two eyes were 5.3 ms of 9.7.
- `display.clear()` is 4.2 ms; a page that paints every pixel can set `opaque = True`
  (pages/__init__.py) and the dashboard skips the clear. Verified with a magenta pre-fill:
  0 unpainted pixels on Hop. Paint the chrome strips yourself (top 16 px, bottom 36 px).

## Frame budget and Hop

At 30 fps a frame is 33 ms; the push (`update()`, FAST_SPI) is 19.5 ms, leaving ~13 ms.

| Hop frame (`main.render`, real chrome) | before | after |
|---|---|---|
| page.render | ~23 | 13.6 |
| draw_chrome | ~3 | 2.9 |
| clear | 4.2 | 0 (opaque) |
| update | 19.5 | 19.5 |
| **total** | ~50 (20 fps) | **36.2 (~27 fps)** |

What did it: cached gradient pens (no `create_pen` per band per frame), raster hills/sun/
rocks/page dots, cached `_curve` offsets in the pet, opaque page. Only the pet stays vector
(4.8 ms). Remaining gap to 33 ms: draw_chrome text (~0.15 ms per label) and the pet.
[INFERENCE] next step would be pre-rendering the pet's frames once, but that needs RAM.

## PicoVector gotchas (v1.29)

- `measure_text()` returns floats; `text()` requires ints -> crashed the first stock screen.
- `set_font_align(HALIGN_CENTER)` did not centre on `text(s, x, y)` here: the text still
  started at x, so "centred" text sat half its width right of centre (clock, 2026-11-22; the
  stock price had the same offset unnoticed). `ui.vtext` now left-aligns and centres itself:
  `x = (WIDTH - w) / 2 - bx` from `measure_text()`. Don't use HALIGN_CENTER.
- **RGB332 (`COLOR_DEPTH = 8`, 2026-11-26).** `create_pen(r, g, b)` keeps the top bits
  (r>>5, g>>5, b>>6; checked on device over a 52x16x18 grid, 0 mismatches), i.e. it rounds
  every channel DOWN. Designed colours came out darker and shifted (warm wall -> pink).
  Pens now snap to the NEAREST displayed level first: 8 levels of 255/7 for red/green, 4 of
  255/3 for blue. A first version masked after adding half a step without clamping:
  `(240 + 16) & 0xE0` is 0, which turned the sky green.
- **All pens go through `ui.pen(r, g, b)`.** The fix first lived only in `scenery.P`, so the
  pet, props, pages and `ui` colours still went through `create_pen` and were darkened: the
  "ember" pet turned a muddy pink-orange. `ui.pen` does the snap for everyone; `scenery.P`
  and `pet._P` call it. Don't call `display.create_pen` directly.
- Subtle gradients don't survive 256 colours: a wall from (240,222,190) to (212,182,148)
  became 2-3 hard stripes. `gradient()` fills one flat colour when the two ends are at most
  one RGB332 step apart, and for real gradients (sky) merges bands with the same snapped
  colour. A 2x2 checkered seam between bands was tried and removed: it read as rows of dots.
- Sparse 2x2 dots as texture (the old wallpaper) read as dirt in RGB332, because the dot
  colour snaps a whole step away from the wall. Use lines or stripes for texture instead.
- Hershey fonts are gone; `set_font("sans")` raises. Smooth text = PicoVector + `.af` font.
- `Polygon.arc()` angle convention is not obvious; we draw arcs from explicit points instead
  (`ui.ring`, `pet._curve`): 0 deg = right, clockwise.
- `set_transform(Transform().rotate(deg, (x, y)))` rotates subsequent vector draws (used to lay
  the pet down in bed). Bitmap text ignores it.
- Loading an `.af` font allocates on the GC heap: load once at boot (memory.md).

## Patterns that worked

- Prop/skin system: the pet body stays inside a fixed box (cx +/- s, cy - s .. cy + 7s/8), so
  every prop (coat, umbrella, scarf, mask) fits every skin.
- Scenes are data-driven: `pages/home.py` `ACTIVITIES` (weight, duration, place, mood, wear,
  extras); scenery pieces are pure functions in `scenery.py`.
- Cache derived geometry (hill outlines, curve offsets, gradient pens) instead of recomputing
  `sin()`/`create_pen()` per frame.
- Check visuals with `make shot PAGE=...` (workflow.md): exact framebuffer as a PNG.
- Only the visible page animates; games set `frame_ms` and use elapsed-time physics so a slow
  frame doesn't slow the game.

## 40-50 fps with partial redraws (agent-deck, 2026-11-26, RGB565, FAST_SPI)

`partial_update()` does nothing on this panel (hardware-display.md), so every frame pushes all
150 KB: **19.5 ms**, a hard ceiling of ~51 fps. Full redraws of the deck screens cost 40-55 ms
plus the push (~15 fps) because the Matrix rain alone was 27 ms (bitmap8 `text()` per glyph)
and the pet 20 ms. Redrawing everything at 4 fps looked bad.

What works: draw the screen once, then animate only what changes, straight into the
framebuffer, and push.
- A 24x32 grid of 10x10 "rain cells" (`gfx.mask`). While the UI draws, every gfx call marks
  the cells it covers; animation never touches marked cells, so text can't flicker.
- Rain as a simulation: each column's head moves one cell per step; only the 5 cells whose
  colour changes are repainted. `display.character()` 47 us vs `text()` 57 us per glyph.
- Sprites precomputed into colour runs sorted by pen (`gfx.runs`), cached per mood/frame. The
  pet at 4 fps costs 5-8 ms, restoring its own zone first.
- Per-frame step cost: hoodie 1-3 ms, crt 0.2 ms, daemon 2-6 ms (grid bands under the UI),
  glitch 1-3 ms. Measured loop on the board: **39 fps** (234 pushes in 6 s with the pet,
  serial and buttons running). `tools/device/bench.py` in agent-deck measures it.

Primitive costs (us): `set_pen` 6, `pixel` 7, `rectangle` 6x6 11, `set_font` 8.5,
`measure_text` 15, `character` 47, `text` one glyph 57, `line` 240x300 162, `circle` r=52 534.
Moving framebuffer rows: memoryview slice assignment ~790 us per 480 B row (slow on this
port), `@micropython.viper` with `ptr16` **78 us** per row. viper needs
`mpy-cross -march=armv7emsp` in `make check`, otherwise "invalid arch".

## Content rules

- Don't recreate trademarked characters (e.g. Amazon's Peccy) or copyrighted script lines (Disco
  Elysium). The "disco" thought bank is original writing in that style.

## Readable text on agent-deck (2026-11-27, RGB565, FAST_SPI)

Measured on the board, one 33-character line: bitmap8 x1 851 us, bitmap8 x2 976 us,
bitmap6 x2 1.1 ms, bitmap14_outline 1.6 ms, PicoVector Roboto Bold (13-20 px) 18-19 ms.
For PicoVector that is ~0.55 ms per glyph (`measure_text` 0.5 ms, `set_font_size` 22 us): a
screen of 20 lines would cost ~400 ms. Firmware fonts are 5 px wide (bitmap6/8, too small
at x1, blocky at x2) or outlined (bitmap14_outline: hollow, hard to read in small colours).

What we use: Spleen 6x12 and 8x16 (BSD-2) as 1-bit rows in `glyphs.py` (95 glyphs, 1140 +
1520 bytes), blitted by `@micropython.viper` (`ptr16` framebuffer, `ptr8` string). A pen
value from `create_pen` is the raw framebuffer pixel (checked: (255,0,0) -> 0x00f8 read back
at pixel 0), so the blitter writes pens directly. Full renders got faster: Agents 83 -> 63
ms, Idle 74 -> 61 ms (hoodie). Free heap after the bench 118.0 -> 114.5 KB.

The blitter only draws lit pixels, so text that isn't on a panel showed backdrop glyphs
(Matrix rain) between its strokes. `gfx.text(..., bg=T.bg)` fills the text box first; every
label drawn straight on the backdrop uses it.

## Seven themes and the pet screen (2026-12-01, RGB565, FAST_SPI)

`tools/deck-device/bench.py` on the board, after the three new themes (`pocket_mono`,
`deep_ocean`, `paper_desk`), the renames and the pet screen. Full render (ms) / animation
step incl. the 19.5 ms push (fps):

| Theme | Agents | Ask | NoHost |
|---|---|---|---|
| matrix_hacker | 71 / 48 | 64 / 48 | 61 / 46 |
| amber_terminal | 60 / 50 | 56 / 50 | 52 / 48 |
| synthwave_daemon | 63 / 46 | 56 / 46 | 54 / 37 |
| glitch_ghost | 72 / 49 | 64 / 50 | 83 / 45 |
| pocket_mono | 61 / 51 | 55 / 51 | 52 / 51 |
| deep_ocean | 65 / 50 | 56 / 50 | 48 / 50 |
| paper_desk | 62 / 49 | 57 / 51 | 47 / 51 |

- Free heap after the bench: 95.7 KB (114.5 KB on 2026-11-27, four themes). All theme classes
  stay in one module; only the selected one is instantiated. Before adding more, measure
  again: past ~60 KB free, load the theme module per theme instead.
- The new backdrops are cheap because they move few cells: pocket_mono's clouds step twice a
  second, deep_ocean's 9 bubbles one cell each at their own rate, paper_desk's pencil one
  4 px segment.
- The pet at scale 6 (pet screen) is ~5-9 ms per redraw at PET_FPS. `mood_decor` caps its
  text scale at 2: at s // 2 = 3 the "ok" and "Z" decor covered the pet's face.
- paper_desk is the only light theme: the shared AGENTS colours are made for dark screens,
  so it has its own darker agent pens.
