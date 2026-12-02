# Agent Deck case

A 3D-printed case for the Pimoroni Pico Display Pack 2.0 on a Raspberry Pi Pico 2 W, with a
desk stand that holds it tilted back 50 degrees. Everything is one OpenSCAD file,
[`agent_deck_case.scad`](agent_deck_case.scad).

**Get the STLs:** download `agent-deck-case-<version>.zip` from the
[latest release](https://github.com/3sztof/agent-deck-pico/releases/latest) (print-ready,
already oriented, checked by CI), or render them yourself with `make case` (into `case/stl/`,
which git ignores: the STLs are generated, not source).

<p align="center">
  <img src="img/assembly.png" width="420" alt="The deck in its stand, seen from the front">
  <img src="img/exploded.png" width="420" alt="Exploded view: back shell, boards, face plate">
</p>

## Parts

| File | What | Print | Count |
|---|---|---|---|
| `agent-deck-front.stl` | face plate: screen window, the 4 buttons as flex tabs (X / Y / A / B engraved), LED hole | face down, as exported | 1 |
| `agent-deck-tab_test.stl` | the front's top strip only, with the X and Y tabs and the LED hole: a 10-minute test print | face down, as exported | 1, optional |
| `agent-deck-back.stl` | back shell: screw bosses, USB notch, BOOTSEL slot | floor down, as exported | 1 |
| `agent-deck-stand.stl` | desk stand with screw flanges | desk face down, as exported | 1 (or `stand_plain`) |
| `agent-deck-stand_plain.stl` | the same stand without the desk-screw flanges, for glue, tape or rubber feet | desk face down | 1 (or `stand`) |
| `agent-deck-back_snap.stl`, `agent-deck-stand_snap.stl`, `agent-deck-stand_plain_snap.stl` | snap-lock versions of the back and both stands: a spring tab in each stand wall clicks into a dimple in the back, no lock screws or side inserts. Print the back and stand from the same version | as the screw versions | instead of `back` + `stand` |
| `agent-deck-cable_bar.stl` | slides into the stand's underside and holds the USB cable in its channel | wide face down, as exported | 1 |

Every STL is already oriented for printing. Don't rotate them.

Hardware:

| Part | Count | For |
|---|---|---|
| M3 x 4 x 5 mm brass heat-set inserts | 6 (4 for the snap lock) | 4 in the front's corner posts (case screws), 2 in the back's outer sides (screw lock only) |
| M3 x 16 socket or button head screws | 4 | back shell to front |
| M3 x 6 or M3 x 8 screws | 2 | stand cheeks into the back's side inserts |
| 3.5-4 mm countersunk wood screws, or 10 mm stick-on rubber feet | 4 | the stand to the desk, or just rubber feet |

## Print settings

Suggested values for a 0.4 mm nozzle (not yet test-printed); PLA or PETG both work. PETG is a little tougher for
the stand's lock screws and survives a warm desk better.

| Setting | Front, back, bar | Stand |
|---|---|---|
| Layer height | 0.2 mm (the front's tabs are 3 layers at 0.2) | 0.2-0.28 mm |
| Perimeters / walls | 3 | 3 |
| Top / bottom layers | 5 / 4 | 4 / 4 |
| Infill | 25-30 % gyroid | 15-20 % gyroid: it's mostly solid volume; weight helps it stay put |
| Supports | none (the front's tabs need none face down) | none |
| Brim | none | none (optional 3 mm brim on a cold or smooth bed) |
| Elephant's foot compensation | 0.15 mm | 0.15 mm (the base also has a 0.4 mm chamfer) |
| Seam | rear / aligned | rear |

Approximate PLA at the settings above (estimated from the meshes, not weighed): front 9 g,
back 21 g, bar 2 g, stand about 78 g (a 184 cm³ solid at 18 % infill).

### Orientation and supports, part by part

- **Front: face down, no supports.** The screen's side sits on the bed, so the visible face is
  perfectly flat and the screen window's 45-degree chamfer prints as a gentle slope. The
  button tabs are the first 3 layers: each tongue lies flat on the bed, so it bends along its
  layers (the strong direction), and its nub grows straight up from it. Under the tongues
  the front is open (the button strips' pockets), so nothing has to bridge over them. A
  textured PEI sheet gives the face a matte finish.
  Don't print the front face up: the tongues and nubs would sit on supports, and pulling
  support off a 0.6 mm tongue breaks it or leaves it rough where it has to bend.
- **Back: floor down.** The rim the PCB rests on has a 45-degree underside, designed to
  print without supports. The screw bosses and the stand-lock blocks grow straight up. The
  USB notch is open to the floor, so it needs no bridge.
- **The letters** are engraved 0.4 mm into the face, on the bed side. To make them stand
  out, fill them with a paint pen or acrylic paint and wipe the face while wet.
- **Stand: desk face down.** It's a wedge: everything above the base slopes inward, so it
  needs no supports. The cable channel under the base is a 1.8 mm-high slot the slicer
  bridges over about 8 mm; that's an easy bridge. The plug pocket, the plug's opening and the
  bend slot are open to the front or the desk, so they print as walls, not ceilings.
- **Cable bar: wide face down.** It's a flat dovetail strip, 1.8 mm thick. If it slides in
  too loosely, a drop of glue holds it; if it's too tight, sand its sides or set
  `bar_fit = 0.2` in the SCAD file and re-render.

## Assembly

1. **Inserts.** See the picture below: the inserts are gold, each lifted out of its hole.
   - **Front, 4 inserts:** into the 4 posts at the corners of the front's inside (the side
     that faces the boards). Lay the front face down and press each insert straight down
     into its post.
   - **Back, 2 inserts (screw-lock stand only):** into the holes in the middle of the back's
     two long outer sides, one per side. Lay the back on its side and press each insert in
     horizontally. The snap-lock back has dimples there instead and takes no inserts.
   - **None in the back's 4 corner holes.** Those are clearance holes with a recess for the
     screw head: the M3 x 16 screws go through them from behind into the front's inserts.

   Use a soldering iron at about 220 °C (PLA) or 245 °C (PETG). Press until the insert sits
   flush with the plastic, and keep it straight: a tilted insert makes the screw bind.

   <p align="center"><img src="img/inserts.png" width="640" alt="Where the inserts go: 4 in the front's corner posts, 2 in the back's outer sides"></p>

2. **Boards.** Lay the Display Pack face down into the front, the button strips over the
   pockets. The Pico sits behind it on the headers, its micro-USB at the bottom.
3. **Buttons.** Nothing to fit: the buttons are part of the front. Each one is a tongue cut
   free on three sides, fixed near the deck's side, with a nub underneath over its switch.
   Pressing a letter bends the tongue about 0.4 mm until the switch clicks; it springs back by
   itself.
4. **Close.** Put the back on and screw in the 4 M3 x 16 screws from behind.
5. **Stand.** Neither plug has to fit through a cable-sized hole: the cable goes in from
   below, and the micro-USB plug through an opening of its own.
   1. Turn the stand over and slide the cable bar out to the back.
   2. Push the micro-USB plug up through the plug's opening (16 x 12 mm, in front of the
      channel) into the pocket under the cradle, and pull it out above. The opening has
      2 mm of room round a 12 x 8 mm plug body, flat plugs included.
   3. Lay the cable into the channel: it's 8 mm wide and open to the desk, so the cable
      drops in round the bend and runs out of the back.
   4. Slide the cable bar back in from the back until it stops. It runs under the whole
      channel and under the plug's opening, so the cable can't drop out; the opening's
      sides stay a little open, which doesn't matter.
   5. Plug the cable into the deck, set the deck into the cradle (the plug goes into its
      pocket) and lock it with the two short M3 screws through the cheeks. With the
      snap-lock version, push the deck in until both tabs click; to lift it out, pull it
      straight up out of the cradle.

   <p align="center"><img src="img/cable-in.png" width="420" alt="The stand from below with the cable bar half slid out: the plug's opening at the front, the cable in its 8 mm channel"></p>

   The screw lock is the safer first build: it holds the same on any printer. The snap tab
   bends about 1 % (fine for PLA), but its grip depends on your printer's accuracy, so the
   snap version is untested until someone prints it.

   <p align="center"><img src="img/snap-detail.png" width="360" alt="Cut through a snap tab: the bump on the stand's tab sits in the dimple in the deck's back"></p>

<p align="center">
  <img src="img/assembly-cut.png" width="420" alt="Cut through the middle: the plug, the cable's bend and the channel under the stand">
  <img src="img/stand-under.png" width="420" alt="The stand from below, with the cable bar (orange) closing the cable channel">
</p>

The cable bar runs under the whole cable path, the bend included, so the cable can't drop out
from under the stand or spring up; only the last few millimetres at the back stay open, where
the cable leaves.

## Before printing everything

The design follows Pimoroni's PIM580 drawing, but a few values are not on it and are marked
`[ASSUMED]` in the SCAD file (the LCD module's thickness, the switch height, the micro-USB
plug's size). The depth behind the board is measured: 13 mm from the back of the Display
Pack's PCB to the top of the Pico's micro-USB socket (`usb_depth`). Print `tab_test` (the
front's top strip, about 10 minutes) and then the front, fit them on your board, and check:

- the screen window lines up with the active area (`active_cy` moves it up or down);
- each tab clicks its switch with a light press and springs back. The nub stops 0.15 mm over
  the switch (`nub_gap`), and the design tolerates a switch about 0.4 mm taller or lower
  than assumed (`switch_top`): a taller switch only preloads the tongue, which is too soft
  to press it (1 N/mm, the switch needs 1.6 N). If a tab needs a long push before it clicks,
  lower `nub_gap` or raise `switch_top`; if a switch is pressed all the time, do the
  opposite. Stiffer tabs: `flex_t = 0.8` (4 layers; it also presses about 1 N harder);
- the LED shows through its hole.

Then print the back and the stand. If your headers differ, measure that depth on your
board and set `usb_depth`. The back leaves room for the JST debug socket that a Pico 2 W
with headers has in the middle of its back (`debug_h`, 4.25 mm).

## Changing the design

Every dimension is a named value near the top of `agent_deck_case.scad`, and every other
number follows from them. `assert()`s stop the render when a change makes parts run into each
other, a screw too short, or leaves too little plastic: for example around the inserts, or between a
button tab and the screen window (the plate there is 1.0 mm). They also check the tabs: they
bend under 1.2 % (0.8 % now) and are too soft to press a switch they rest on.

```sh
make case        # all STLs into case/stl/, the views into case/img/, then the mesh checks
```

`make case` needs [OpenSCAD](https://openscad.org) 2025 or newer (the Manifold engine; the
2021.01 release is too old: `brew install --cask openscad@snapshot`) and
[uv](https://docs.astral.sh/uv/). The mesh checks (`check_meshes.py`) fail when a part is not
one watertight solid, when the front's back is closed, or when the cable bar overlaps the stand.

Board references: Pimoroni's dimensional drawing and product photo are in [`ref/`](ref/).

## Source control

Only the source is tracked: the SCAD file, the mesh checks, this guide, the rendered views in
`img/` and Pimoroni's dimensional drawing in `ref/`. The STLs are generated (about 8 MB, and
they change completely with any dimension), so `case/stl/` is gitignored. CI renders and
checks them on every push (`ci.yml`, job "case"); a release tag attaches them to the GitHub
release (`release.yml`).
