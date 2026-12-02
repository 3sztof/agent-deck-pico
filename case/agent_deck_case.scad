// Agent Deck case: Pimoroni Pico Display Pack 2.0 (PIM580) on a Raspberry Pi Pico 2 W.
//
//   front    face plate: screen window, 4 flex-tab buttons, LED hole; 4 M3x4x5 heat-set inserts
//   back     shell: 4 M3 screws through it into the front; USB notch, BOOTSEL slot; 2 more
//            inserts in its sides for the stand
//   tab_test the front's top strip only (X, Y, the LED): print it first and press the tabs on
//            the board before printing the whole front
//   stand    cradle tilted back by `tilt` with a lip under the deck, on a wide base you screw
//            or glue to the desk; 2 M3 screws through its cheeks lock the deck in
//   cable_bar  slides into a dovetail under the stand from the back and closes the cable's
//            channel from below, along its whole path (print it wide face down)
//
// Board data (case/ref/): Pimoroni's PIM580 dimensional drawing and the Raspberry Pi Pico 2 W
// datasheet. Values not on those drawings are marked [ASSUMED]: change them here after the
// first print; every other number follows from them. assert()s stop the render when a change
// makes parts run into each other or a screw too short.
//
// Frame: the deck as you use it (device MOUNT = "portrait", verified 2026-11-21): X across the
// screen (right +), Y up the screen, Z out of the screen. Z = 0 is the BACK of the Display
// Pack's PCB. X and Y buttons and the RGB LED at the top. (Pimoroni's landscape drawing
// turned 90 degrees counter-clockwise: its right edge, with X and Y, is our top.)
//
// Render: make case   (every part into case/stl/, the views into case/img/, mesh checks), or
//         openscad -D 'part="front"' -o front.stl case/agent_deck_case.scad

part = "assembly";   // front | tab_test | back | back_snap | stand | stand_snap | stand_plain |
                     // stand_plain_snap | cable_bar | assembly | assembly_snap | snap_detail |
                     // assembly_cut | exploded | section

$fn = 64;

// ======================================================================== BOARD
// Display Pack 2.0, Pimoroni's drawing.
pcb_w = 34.60;
pcb_h = 55.20;
pcb_r = 2.0;               // [ASSUMED] corner radius
pcb_t = 1.60;              // [ASSUMED] standard FR4
strip = 3.60;              // button strip at the top and bottom, outside the glass
btn_x = 34.60 / 2 - 9.65;  // switch centres 9.65 and 24.95 from the side: +-7.65
btn_y = pcb_h / 2 - 1.80;  // 1.80 in from the top / bottom edge
led_xy = [0, pcb_h / 2 - 1.80];
glass_h = pcb_h - 2 * strip;   // 47.80
glass_t = 2.40;            // [ASSUMED] LCD module thickness
active_w = 30.60;          // Pimoroni: 40.8 x 30.6 usable area
active_h = 40.80;
active_cy = -1.80;         // [CHECK on the first front print] active area below (-) the middle
switch_top = 1.50;         // [ASSUMED] switch plunger top above the PCB face

// Behind it (Pico 2 W datasheet; headers standard 2.54 mm parts).
usb_depth = 13.0;          // MEASURED 2026-12-01: Display Pack PCB back to the top of the
                           // Pico's micro-USB socket (headers + Pico + socket)
usb_h = 2.8;               // micro-USB socket height on the Pico
debug_h = 4.25;            // JST-SH debug socket (BM03B-SRSS-TB, Raspberry Pi debug connector
                           // spec) on a Pico 2 W with headers: the tallest part, mid-board
male_spacer = 2.5;         // [ASSUMED] male header plastic on the Pico
pico_w = 21.0;
pico_h = 51.0;
pico_t = 1.0;
female_hdr = usb_depth - usb_h - pico_t - male_spacer;   // 6.7: what the measurement leaves
pico_parts = max(usb_h, debug_h);   // tallest part on the Pico's back
usb_at_top = false;        // the LED and X/Y are at the top, so the Pico's micro-USB is at
                           // the BOTTOM (as on the deck today); true if yours is the other way
usb_overhang = 1.3;        // micro-USB past the Pico's edge
bootsel_from_usb = 12.0;   // [ASSUMED] BOOTSEL centre from the Pico's USB edge
pico_z = -(female_hdr + male_spacer) - pico_t;   // Pico's component side, facing the back

// ======================================================================== CASE
fit = 0.40;                // clearance around the boards, per side
end_wall = 4.4;            // top and bottom walls (room for the USB plug and the LED)
side_margin = 8.4;         // solid sides that carry the screws
r_out = 7.0;               // corner radius, seen from the front
edge_front = 3.0;          // rounded edge around the face
edge_back = 4.0;           // rounder edge around the back: what your fingers wrap around
face = 1.2;                // front plate over the glass: thin, so the screen sits shallow
glass_gap = 0.3;           // air over the glass: the plate clamps the PCB, not the glass
ledge_side = 1.4;          // the back shell's rim under the PCB edges
ledge_end = 2.0;           //   (under the button strips: takes the button presses)
floor_t = 1.6;
shell = 2.0;               // the back's wall thickness (it's a shell now, not solid sides)
rim_h = 1.6;               // the rim under the PCB edges
boss_d = 8.0;              // screw bosses in the back

// M3x4x5 brass heat-set inserts (4 mm long, 5 mm outer).
insert_d = 4.4;            // the insert melts in to 5 mm
insert_depth = 5.0;        // 4 mm insert + 1 mm for the plastic it pushes ahead
post_h = 2.0;              // the front's insert posts reach this far into the back
lock_depth = 6.5;          // side inserts: deeper, so an M3x6 or an M3x8 both fit
screw_d = 3.4;
head_d = 6.2;              // M3 socket or button head
screw_len = 16;            // the 4 case screws: M3 x 16

// Buttons: flex tabs in the face plate (2026-12-01; separate caps bound in their holes:
// the hole, the cap and its height over the switch all had to fit to a fraction of a mm).
// Each tab is a tongue cut free on three sides, running sideways along the button strip from
// a root near the deck's side to a tip near the middle, thinned from below, with a nub under
// it over the switch. Pressing bends the tongue; nothing slides, so there is no fit to file.
// Tolerant of the switch height: a tab that's 0.1-0.4 mm preloaded by the switch still
// works, because the tab's spring force at that preload stays under the switch's
// actuation force (flex_k below): it bends, the switch doesn't fire.
flex_t = 0.6;              // tongue thickness: 3 layers at 0.2 (the plate is `face`, 1.2)
flex_w = 4.2;               // across the strip (y); centred flex_dy outside the switch
flex_dy = 0.6;             //   (away from the screen: the window side keeps its web)
flex_tip_x = 3.0;           // |x| of the tip, by the LED / the middle
flex_root_x = 16.8;         // |x| of the root, over the PCB's corner, inside the screw posts
flex_slot = 0.8;            // the cut round the tongue: 2 perimeters wide, nothing to file
flex_relief = 0.8;         // air under the tongue where the plate is solid below it
nub_d = 2.4;               // the nub under the tongue, centred on the switch
nub_gap = 0.15;            // nub tip over the switch's plunger, at rest
label_depth = 0.4;         // X / Y / A / B engraved on the tab over its nub (2 layers)
label_size = 2.6;
led_hole = 2.4;            // through the plate; a dab of clear glue makes a lens

// Stand.
tilt = 50;                 // degrees back from vertical: 0 upright, 90 flat on the desk
stand_w = 84;              // incl. the screw flanges either side of the wedge
stand_d = 84;              // desk footprint, front to back
base_t = 6;
plate_t = 4;               // cradle plate behind the deck
lip_t = 3;                 // lip under the deck's bottom edge
stand_lock = "screw";      // how the deck locks into the stand: "screw" (2 M3 screws through
                           // the walls into 2 inserts in the back's sides) or "snap" (a spring
                           // tab in each wall clicks into a dimple in the deck: no tools)
cheek = 3.0;               // side walls, with the lock screws or the snap tabs
cheek_h = 13;              // side wall height at the top of the cradle (from the plate)
cradle_top = 0.6;          // the cradle covers this fraction of the deck's height
// Snap tabs (stand_lock = "snap"): a tab cut free on three sides of each wall, thinned so it
// bends, with a bump that clicks into a dimple in the deck's side. PLA: keep the bend under
// about 1.5 % strain; the tab is straight once the deck is in, so it doesn't creep loose.
tab_len = 12;              // the tab's free length, along the deck's height
tab_w = 6;                 // its width
tab_t = 1.6;               // its thickness (the wall is `cheek`)
tab_slot = 0.8;            // the gap cut round it
bump = 0.9;                // how far the bump stands out of the wall (0.3 of it is clearance)
bump_r = 2.5;              // the bump is a cap of this sphere: about 50 degree ramps
desk_holes = true;         // false: no flanges, no screw holes (glue, tape or rubber feet)
desk_screw = 4.2;          // 4 countersunk holes for 3.5-4 mm wood screws
bumper_d = 10.5;           // 4 recesses for stick-on rubber feet (glue / tape works too)
stand_r = r_out;           // the stand's corners seen from above: same as the deck's
stand_edge = 3.0;          // the wedge's outer edges, rounded like the deck's face edge
foot_chamfer = 0.4;        // 45 degrees around the desk face: no elephant's foot
// A straight micro-USB plug sticks out of the deck's bottom: body + strain relief, and the
// cable needs a bend radius before it turns back along the desk.
plug_len = 24;             // [ASSUMED] plug body + strain relief past the deck's bottom face
plug_w = 12;               // [ASSUMED] widest plug body
plug_t = 8;                // [ASSUMED] plug body thickness
cable_d = 4.5;             // [ASSUMED] the cable's diameter (most micro-USB cables: 3-4.5)
// Room to get the cable in without cutting a plug off (2026-12-02: a 5.5 mm channel only
// just took the cable, so the plug couldn't pass). Generous, so other people's plugs fit too.
cable_gap = 8.0;           // the channel under the stand, wide and high: the cable drops in
                           // (cables up to ~6 mm)
plug_pass = [plug_w + 4, plug_t + 4];   // an opening from the plug's pocket straight down
                           // through the base: push the micro-USB plug through it, 2 mm of
                           // room each side of a 12 x 8 mm plug body
cable_bend_r = 8;          // the cable's bend radius in the stand (about 2 x cable_d)
cable_hold = "bar";        // "bar" | "none": the bar closes the cable's channel from below
                           // along its whole length (bend included), so it can't drop out

// ======================================================================== DERIVED
in_w = pcb_w + 2 * fit;
in_h = pcb_h + 2 * fit;
out_w = in_w + 2 * side_margin;
out_h = in_h + 2 * end_wall;
plate_under = pcb_t + glass_t + glass_gap;      // underside of the face plate
face_z = plate_under + face;                     // the front surface
floor_z = pico_z - pico_parts - 0.8 - floor_t;   // outside of the back's floor
back_depth = -floor_z;
screw_x = in_w / 2 + side_margin / 2;
screw_pos = [for (sx = [-1, 1], sy = [-1, 1]) [sx * screw_x, sy * (in_h / 2 - 5)]];
counterbore = back_depth - post_h + (insert_depth - 1) - screw_len;   // head seat depth in the floor
lock_y = -6;
lock_z = floor_z + 6;
snap_x = out_w / 2 + 0.3 - bump + bump_r;   // the bump's sphere centre (deck frame, +x side)
snap_strain = 1.5 * tab_t * (bump - 0.3) / (tab_len * tab_len);   // cantilever, at the root
usb_end = usb_at_top ? 1 : -1;
btns = [for (sx = [-1, 1], sy = [-1, 1]) [sx * btn_x, sy * btn_y]];
pocket_w = 2 * btn_x + 6.0;   // over the switches (4.5 wide) and the nubs, with room
flex_len = flex_root_x - flex_tip_x;
flex_a = flex_root_x - btn_x;   // root to the nub: the lever the switch's push acts on
flex_bottom = face_z - flex_t;
nub_bottom = pcb_t + switch_top + nub_gap;
flex_travel = nub_gap + 0.25 + 0.3;   // to the switch, its 0.25 mm travel, 0.3 mm of overpress
flex_strain = 1.5 * flex_t * flex_travel / (flex_a * flex_a);   // cantilever root, at the nub
flex_k = 3 * 3500 * (flex_w * pow(flex_t, 3) / 12) / pow(flex_a, 3);   // N/mm, PLA E ~3.5 GPa
flex_cy = btn_y + flex_dy;

// Checks: a change that breaks one of these stops the render.
assert(flex_strain <= 0.012, str("the tabs bend ", flex_strain * 100, " %: too much for PLA"));
assert(flex_k * 0.4 < 1.6, "a tab preloaded 0.4 mm by the switch would press it: make it softer");
web = min(flex_cy - flex_w / 2 - flex_slot - (active_cy + active_h / 2 + 0.3),
          (flex_cy - flex_w / 2 - flex_slot) - (-(active_cy - active_h / 2 - 0.3)));
assert(web >= 0.8, str("only ", web, " mm of plate between a tab and the screen window"));
assert(flex_cy - flex_w / 2 >= glass_h / 2 + 0.2, "a tab reaches over the glass: it would press it");
assert(abs(flex_cy - btn_y) + nub_d / 2 <= flex_w / 2, "the nub sticks out past its tab");
assert(nub_bottom - pcb_t > switch_top && nub_bottom < flex_bottom, "the nub doesn't fit");
assert(flex_cy + flex_w / 2 + flex_slot < out_h / 2 - edge_front, "a tab cuts into the rounded edge");
assert(flex_root_x < screw_x - insert_d / 2 - 1.5, "a tab's root runs into a screw post");
assert(flex_tip_x - flex_slot - led_hole / 2 >= 1.0, "too little plate between the tabs and the LED");
assert((side_margin - insert_d) / 2 >= 1.8, "too little plastic around the inserts");
assert(face_z + post_h - insert_depth >= 2.0, "too little plastic between the inserts and the face");
assert(counterbore >= 1.0 && counterbore <= back_depth - 4,
       str("screw_len ", screw_len, " doesn't fit: counterbore ", counterbore));
assert(pocket_w / 2 < in_w / 2 - 3, "button pocket leaves no corner to clamp the PCB");
assert(lock_depth <= side_margin - 1.6, "lock insert breaks into the cavity");
assert(snap_strain <= 0.015, str("snap tab bends ", snap_strain * 100, " %: too much for PLA"));
assert(shell - (bump - 0.3 + 0.2) >= 1.0, "the snap dimple leaves too little of the back's wall");

module rbox(w, h, d, r) { linear_extrude(d) offset(r) offset(-r) square([w, h], center = true); }
// A stadium (a rectangle with round ends) of size [w, h], w >= h, extruded by d.
module stadium(size, d) {
    linear_extrude(d) hull() for (sx = [-1, 1])
        translate([sx * (size[0] - size[1]) / 2, 0]) circle(d = size[1]);
}

// A rounded box from z = 0 to z = d whose bottom and/or top edge is rounded with radius e:
// the outside of the deck, so it sits well in the hand. Rounded only where `bottom` / `top`;
// the other face is flat and exactly at its z. The hull is clipped to [0, d]: before
// 2026-11-30 the sphere of an unrounded face reached e past it, which closed the front's
// back with a 0.47 mm skin and made the front 5.95 mm instead of 5.5 mm.
module soft_box(w, h, d, r, e, bottom = true, top = true) {
    assert(e > 0 && e <= r, str("soft_box: edge radius ", e, " must be in (0, corner radius ", r, "]"));
    assert(d >= (bottom && top ? 2 : 1) * e, str("soft_box: ", d, " mm too thin for edge radius ", e));
    intersection() {
        hull() {
            for (z = [e, d - e]) {
                is_round = (z == e && bottom) || (z == d - e && top);
                if (is_round)
                    translate([0, 0, z]) minkowski() {
                        rbox(w - 2 * e, h - 2 * e, 0.001, max(0.01, r - e));
                        sphere(e, $fn = 32);
                    }
            }
            if (!bottom) rbox(w, h, 0.001, r);
            if (!top) translate([0, 0, d - 0.001]) rbox(w, h, 0.001, r);
        }
        translate([0, 0, -0.001]) rbox(w + 1, h + 1, d + 0.002, r);
    }
}

// ------------------------------------------------------------------------ boards (preview)
module boards() {
    color("darkgreen") rbox(pcb_w, pcb_h, pcb_t, pcb_r);
    color("#111") translate([0, 0, pcb_t]) rbox(pcb_w - 0.2, glass_h, glass_t, 0.5);
    color("#2a4a8a") translate([0, active_cy, pcb_t + glass_t]) rbox(active_w, active_h, 0.05, 0.2);
    color("silver") for (b = btns) translate([b[0], b[1], pcb_t]) rbox(4.5, 3.4, switch_top, 0.4);
    color("white") translate([led_xy[0], led_xy[1], pcb_t + 0.3]) cube([1.6, 1.6, 0.6], center = true);
    color("#333") for (sx = [-1, 1]) translate([sx * 8.89, 0, -female_hdr]) rbox(2.6, 50.8, female_hdr, 0.2);
    color("green") translate([0, 0, pico_z]) rbox(pico_w, pico_h, pico_t, 0.6);
    color("silver") translate([-4, usb_end * (pico_h / 2 + usb_overhang) - (usb_at_top ? 5.6 : 0),
                               pico_z - 2.8]) cube([8, 5.6, 2.8]);
}

// ------------------------------------------------------------------------ front
module front() {
    difference() {
        union() {
            soft_box(out_w, out_h, face_z, r_out, edge_front, bottom = false);
            // posts for the inserts, into the back: the insert sits deep, clear of the face
            intersection() {   // inside the back's walls
                for (p = screw_pos) translate([p[0], p[1], -post_h]) cylinder(d = boss_d, h = post_h + 0.01);
                translate([0, 0, -post_h]) rbox(out_w - 2 * shell - 0.6, out_h - 2 * shell - 0.6, post_h + 0.01, r_out - shell - 0.3);
            }
        }
        translate([0, 0, -0.01]) rbox(in_w, in_h, pcb_t + 0.01, pcb_r + fit);   // the PCB
        // the glass, full width, with its air gap
        translate([0, 0, pcb_t - 0.01]) rbox(in_w, glass_h + 2 * fit, plate_under - pcb_t + 0.01, 1);
        // the button strips, except their outer corners: those clamp the PCB
        for (sy = [-1, 1]) translate([0, sy * btn_y, pcb_t - 0.01])
            rbox(pocket_w, strip + 2 * fit, plate_under - pcb_t + 0.01, 0.8);
        // screen window, chamfered 45 degrees on the long sides only (the bezel doesn't shade
        // the edges); straight at the ends, where the button holes are close
        translate([0, active_cy, plate_under - 0.01]) hull() {
            rbox(active_w + 0.6, active_h + 0.6, 0.01, 0.6);
            translate([0, 0, face + 0.02]) rbox(active_w + 0.6 + 2 * face + 2.0, active_h + 0.6, 0.01, 0.6);
        }
        for (b = btns) flex_cut(b);
        translate([led_xy[0], led_xy[1], pcb_t - 0.01]) cylinder(d = led_hole, h = face_z);
        for (p = screw_pos) translate([p[0], p[1], -post_h - 0.01]) cylinder(d = insert_d, h = insert_depth);
    }
    for (b = btns) flex_nub(b);
}

// One flex tab, for the switch at b (the sign of b[0] says which side its root is on).
function flex_rect(b, grow = 0) = let (sx = sign(b[0]), sy = sign(b[1]),
    x0 = sx * (flex_tip_x - grow), x1 = sx * flex_root_x, y = sy * flex_cy)
    [min(x0, x1), y - flex_w / 2 - grow, abs(x1 - x0), flex_w + 2 * grow];
module flex_cut(b) {
    r = flex_rect(b);
    g = flex_rect(b, flex_slot);
    z0 = flex_bottom - flex_relief;
    // the slot: three sides round the tongue, through the plate (the root side stays)
    difference() {
        translate([g[0], g[1], z0]) cube([g[2], g[3], face_z - z0 + 0.01]);
        translate([r[0] - (b[0] > 0 ? 0 : 1), r[1], z0 - 0.01]) cube([r[2] + 1, r[3], face_z - z0 + 0.03]);
    }
    // air under the tongue, so it can bend where the plate below is solid
    translate([r[0], r[1], z0]) cube([r[2], r[3], flex_relief + 0.01]);
    // the letter, engraved over the nub (the face is the bed side: it prints as a recess)
    translate([b[0], b[1], face_z - label_depth]) linear_extrude(label_depth + 0.01)
        text(tab_label(b), size = label_size, halign = "center", valign = "center",
                        font = "Liberation Sans:style=Bold");
}
module flex_nub(b) {
    translate([b[0], b[1], nub_bottom]) cylinder(d = nub_d, h = flex_bottom - nub_bottom + 0.01, $fn = 32);
}

// ------------------------------------------------------------------------ back
module back(lock = stand_lock) {
    inner_w = out_w - 2 * shell;
    inner_h = out_h - 2 * shell;
    rim_in_w = in_w - 2 * ledge_side;       // the opening inside the rim the PCB sits on
    rim_in_h = in_h - 2 * ledge_end;
    rim_s = (inner_w - rim_in_w) / 2;       // how far the rim reaches in from the wall
    difference() {
        union() {
            difference() {
                translate([0, 0, floor_z]) soft_box(out_w, out_h, back_depth, r_out, edge_back, top = false);
                translate([0, 0, floor_z + floor_t]) rbox(inner_w, inner_h, back_depth, r_out - shell);
            }
            // the rim the PCB edges rest on, with a 45 degree underside (prints without support)
            intersection() {
                translate([0, 0, floor_z]) rbox(inner_w + 0.02, inner_h + 0.02, back_depth, r_out - shell);
                difference() {
                    translate([0, 0, -rim_h - rim_s]) rbox(inner_w + 2, inner_h + 2, rim_h + rim_s, r_out);
                    hull() {
                        translate([0, 0, -rim_h - 0.01]) rbox(rim_in_w, rim_in_h, rim_h + 0.02, 1);
                        translate([0, 0, -rim_h - rim_s - 0.01]) rbox(rim_in_w + 2 * rim_s, rim_in_h + 2 * rim_s, 0.01, 1);
                    }
                }
            }
            // screw bosses, joined to the side walls
            intersection() {   // trimmed to the outside, so they don't bulge through the edge
                for (p = screw_pos) translate([p[0], p[1], floor_z + 0.5]) cylinder(d = boss_d, h = back_depth - post_h - 0.5);
                translate([0, 0, floor_z]) soft_box(out_w, out_h, back_depth, r_out, edge_back, top = false);
            }
            // blocks for the stand's side inserts
            if (lock == "screw") for (sx = [-1, 1]) translate([sx * (out_w / 2 - shell - (lock_depth + 1.4) / 2), lock_y, lock_z])
                cube([lock_depth + 1.4 + 0.02, 9, 9], center = true);
        }
        // room for the front's insert posts (through the rim)
        intersection() {
            for (p = screw_pos) translate([p[0], p[1], -post_h - 0.2]) cylinder(d = boss_d + 2 * 0.3, h = post_h + 0.3);
            translate([0, 0, -post_h - 0.3]) rbox(inner_w, inner_h, post_h + 0.5, r_out - shell);
        }
        // case screws: clearance, and a counterbore sized for screw_len
        for (p = screw_pos) {
            translate([p[0], p[1], floor_z - 0.01]) cylinder(d = screw_d, h = back_depth + 0.02);
            translate([p[0], p[1], floor_z - 0.01]) cylinder(d = head_d, h = counterbore + 0.01);
        }
        if (lock == "screw") for (sx = [-1, 1]) translate([sx * (out_w / 2 + 0.01), lock_y, lock_z])
            rotate([0, -sx * 90, 0]) cylinder(d = insert_d, h = lock_depth);
        // snap: a dimple each side for the stand's tab, 0.2 mm bigger than its bump
        if (lock == "snap") for (sx = [-1, 1]) translate([sx * snap_x, lock_y, lock_z]) sphere(bump_r + 0.2);
        // USB: a notch through the end wall at the Pico's level, open to the floor
        // (sized from the plug: its body slides in until it meets the Pico's receptacle)
        // and runs in to the receptacle's mouth, through the floor under it
        usb_notch_l = out_h / 2 + 1 - (pico_h / 2 + usb_overhang);
        translate([-(plug_w + 1) / 2, usb_at_top ? out_h / 2 + 1 - usb_notch_l : -out_h / 2 - 1, floor_z - 0.01])
            cube([plug_w + 1, usb_notch_l, (pico_z - 1.4 + plug_t / 2 + 0.6) - floor_z]);
        // BOOTSEL: a slot over the Pico's button, for a paperclip
        translate([0, usb_end * (pico_h / 2 - bootsel_from_usb), floor_z - 0.01])
            hull() for (dx = [-3, 3]) translate([dx, 0, 0]) cylinder(d = 2.2, h = floor_t + 0.02);
    }
}

// ------------------------------------------------------------------------ button labels
// X and Y at the top of the deck, A and B at the bottom, as hardware.ORIENTATIONS["portrait"]
// maps them.
function tab_label(b) = b[1] > 0 ? (b[0] < 0 ? "X" : "Y") : (b[0] < 0 ? "A" : "B");

// The front's top strip with the X and Y tabs and the LED, as a quick test print: hold it on
// the board's top strip, press each tab and listen for the click.
module tab_test() {
    intersection() {
        front();
        translate([-50, btn_y - 6, -10]) cube([100, 50, 30]);
    }
}

// ------------------------------------------------------------------------ stand
// One solid wedge (print it with ~20% infill: the weight keeps it put) under the deck, with
// flanges either side for the desk screws. The deck rests its back on the wedge's sloped top
// and its bottom edge on a lip; low side walls hold it, and an M3 screw through each wall
// into the back's side inserts locks it. The micro-USB plug goes straight out of the deck's
// bottom into a pocket, and the cable leaves through a groove under the wedge, out the back.
a = 90 - tilt;
y0 = -(out_h / 2) - 0.3 - lip_t;           // the lip's lower face, deck frame
y1 = -(out_h / 2) + cradle_top * out_h;    // top of the cradle
zp = floor_z - 0.3 - plate_t;              // the plate's back face
body_w = out_w + 2 * (0.3 + cheek);
function w(p) = [p[0], p[1] * cos(a) - p[2] * sin(a), p[1] * sin(a) + p[2] * cos(a)];
plug_c = [0, -(out_h / 2) - plug_len, pico_z - 1.4];       // the plug's tip, deck frame
plug_low = w(plug_c)[2] - (plug_t / 2 + 1) / cos(a);       // its lowest point (approx.)
// The cable leaves the plug pointing forward and down (a degrees below level), turns
// clockwise through 180 - a degrees on a circle of cable_bend_r, and runs back level in a
// groove under the base. u = forward (world -Y), v = up. The deck is lifted until that bend
// fits above the groove.
// the cable's centre in the groove: it lies on the cable bar (bar_h up), not on the desk
floor_v = cable_hold == "bar" ? 1.8 : 0;          // = bar_h (defined with the bar below)
groove_v = floor_v + cable_gap / 2;
need_v = groove_v + cable_bend_r * (1 + cos(a));  // the plug tip's height that makes it fit
lift = max(base_t - w([0, y0, zp])[2], 1.5 - plug_low,
           usb_at_top ? -1e9 : need_v - w(plug_c)[2]);
tip = w(plug_c) + [0, 0, lift];
c_u = -tip[1] - cable_bend_r * sin(a);            // the bend's centre
c_v = tip[2] - cable_bend_r * cos(a);
function bend_pt(t) = let(f = -a - t) [0, -(c_u + cable_bend_r * cos(f + 90)), c_v + cable_bend_r * sin(f + 90)];
bend = [for (t = [0:10:180 - a]) bend_pt(t), bend_pt(180 - a)];
bend_end = bend_pt(180 - a);                      // where the cable is level, heading back
front_cable = -(c_u + cable_bend_r) - cable_gap / 2 - 1;   // in front of the bend, world Y
front_y = min(w([0, y0, face_z])[1], usb_at_top ? 0 : front_cable) - 3;
// The cable bar runs from the back edge forward under the whole channel, past the bend's
// front, and stops at a blind end: lay the cable in from below, then slide the bar in.
bar_front = front_cable - 0.5;
bar_len = front_y + stand_d - bar_front;
assert(bar_front - front_y >= 1.5, "the cable bar's dovetail breaks through the stand's front");
// The plug's opening: a shaft from the desk up into the plug pocket's lowest corner (by the
// plug's tip), as wide as plug_pass. The bar closes it from below once the cable is in.
pass_corner = w([0, plug_c[1] - 1, plug_c[2] - plug_t / 2 - 1]) + [0, 0, lift];
pass_y0 = pass_corner[1] - plug_pass[1] / 2;
pass_top = pass_corner[2] + plug_pass[1];
assert(pass_y0 - bar_front >= 3, "the plug's opening leaves the cable bar's front end no dovetail");
module to_world() { translate([0, 0, lift]) rotate([a, 0, 0]) children(); }
module deck_envelope() { translate([0, 0, floor_z - 0.3]) rbox(out_w + 0.6, out_h + 0.6, back_depth + face_z + 20, r_out); }

module cradle_solid() {   // deck frame: plate, lip, side walls (the hull fills between)
    translate([-body_w / 2, y0, zp]) cube([body_w, y1 - y0, plate_t]);
    translate([-body_w / 2, y0, zp]) cube([body_w, lip_t, face_z - zp]);
    translate([-body_w / 2, y1 - 1, zp]) cube([body_w, 1, cheek_h]);
}
// The wedge's outside, rounded: a hull of rounded copies of the cradle and the base, then the
// sharp-edged hull intersected with that, so the cradle's inside faces (where the deck seats)
// stay exactly where they were. Only the outer edges and corners get rounder.
module wedge_rounded() {
    e = stand_edge;
    intersection() {
        hull() {   // the sharp wedge, as before
            to_world() cradle_solid();
            translate([-body_w / 2, front_y, 0]) cube([body_w, stand_d, base_t]);
        }
        hull() {   // the same, with every outer edge rounded by e and the corners by stand_r
            to_world() minkowski() {
                cradle_inset(e);
                sphere(e, $fn = 24);
            }
            translate([0, front_y + stand_d / 2, 0])
                rounded_slab(body_w, stand_d, base_t + 2 * e, stand_r);
        }
    }
}
module cradle_inset(e) {   // cradle_solid() shrunk by e on every outer side (for the minkowski)
    translate([-body_w / 2 + e, y0 + e, zp + e]) cube([body_w - 2 * e, y1 - y0 - 2 * e, plate_t - 2 * e + 0.01]);
    translate([-body_w / 2 + e, y0 + e, zp + e]) cube([body_w - 2 * e, max(0.01, lip_t - 2 * e), face_z - zp - 2 * e]);
    // the cheeks' top: 0.5 mm past the sharp hull, so the two hulls' top faces don't coincide
    // (coincident faces left zero-area slivers and a non-watertight mesh, 2026-11-30)
    translate([-body_w / 2 + e, y1 - 1, zp + e]) cube([body_w - 2 * e, 0.01, cheek_h - 2 * e + 0.5]);
}
// A slab on the desk with rounded corners (radius r, seen from above) and a small chamfer
// around its bottom edge.
module rounded_slab(w, d, t, r) {
    hull() {
        translate([0, 0, foot_chamfer]) rbox(w, d, t - foot_chamfer, r);
        rbox(w - 2 * foot_chamfer, d - 2 * foot_chamfer, 0.01, max(0.01, r - foot_chamfer));
    }
}
// Snap tab, deck frame, wall on side sx. The tab runs along the deck's height, rooted
// towards the lip, its free end just past the bump; it is the wall's inner tab_t, so the
// outside shows a shallow window round it.
tab_tip = lock_y + bump_r;
module snap_cut(sx) {
    x_in = out_w / 2 + 0.3;
    mirror([sx < 0 ? 1 : 0, 0, 0]) {
        difference() {   // the slot round the tab, through the wall
            translate([x_in - 0.01, tab_tip - tab_len, lock_z - tab_w / 2 - tab_slot])
                cube([cheek + 1, tab_len + tab_slot, tab_w + 2 * tab_slot]);
            translate([x_in - 0.02, tab_tip - tab_len - 0.01, lock_z - tab_w / 2])
                cube([tab_t + 0.02, tab_len + 0.01, tab_w]);
        }
        // the window outside the tab: thins it to tab_t
        translate([x_in + tab_t, tab_tip - tab_len, lock_z - tab_w / 2 - tab_slot])
            cube([cheek + 1, tab_len + tab_slot, tab_w + 2 * tab_slot]);
    }
}
module snap_bump(sx) {
    x_in = out_w / 2 + 0.3;
    mirror([sx < 0 ? 1 : 0, 0, 0]) intersection() {
        translate([snap_x, lock_y, lock_z]) sphere(bump_r);
        translate([x_in - bump - 0.01, tab_tip - tab_len, lock_z - tab_w / 2]) cube([bump + 0.02, tab_len, tab_w]);
    }
}
module stand(holes = desk_holes, lock = stand_lock) {
    back_y = front_y + stand_d;
    if (lock == "snap") for (sx = [-1, 1]) to_world() snap_bump(sx);
    difference() {
        union() {
            wedge_rounded();
            if (holes) translate([0, front_y + stand_d / 2, 0]) rounded_slab(stand_w, stand_d, base_t, stand_r);
        }
        to_world() deck_envelope();
        // side lock screws, through the walls into the back's side inserts
        if (lock == "snap") for (sx = [-1, 1]) to_world() snap_cut(sx);
        if (lock == "screw") for (sx = [-1, 1]) to_world() translate([sx * (body_w / 2), lock_y, lock_z])
            rotate([0, 90, 0]) cylinder(d = screw_d, h = 2 * (0.3 + cheek) + 2, center = true);
        if (!usb_at_top) {
            // the plug, straight out of the deck's bottom, 1 mm clear all round, and open
            // towards the deck's face: the deck goes in with the plug already in it
            to_world() translate([-plug_w / 2 - 1, plug_c[1] - 1, plug_c[2] - plug_t / 2 - 1])
                cube([plug_w + 2, plug_len + 2 + lip_t, face_z + 30 - (plug_c[2] - plug_t / 2 - 1)]);
            // the bend, as a slot open to the desk: lay the cable in from below
            for (k = [0:len(bend) - 2]) hull() for (q = [bend[k], bend[k + 1]]) {
                translate(q) sphere(d = cable_gap, $fn = 24);
                translate([0, q[1], -1]) cylinder(d = cable_gap, h = 0.01, $fn = 24);
            }
            // the plug's opening, from the desk up into the pocket
            translate([-plug_pass[0] / 2, pass_y0, -1]) cube([plug_pass[0], plug_pass[1], pass_top + 1]);
            // ... and the groove under the base, out of the back
            translate([-cable_gap / 2, bend_end[1] - 1, -0.01])
                cube([cable_gap, back_y - bend_end[1] + 2, floor_v + cable_gap]);
            if (cable_hold == "bar") bar_slot();   // dovetail for the bar, blind at the front
        }
        // desk screws in the flanges, countersunk
        if (holes) for (sx = [-1, 1], ry = [8, stand_d - 8])
            translate([sx * (body_w / 2 + (stand_w - body_w) / 4), front_y + ry, -0.01]) {
                cylinder(d = desk_screw, h = base_t + 0.02);
                translate([0, 0, base_t - 2.4]) cylinder(d1 = desk_screw, d2 = desk_screw + 4.8, h = 2.42);
            }
        // recesses for stick-on rubber feet, under the wedge
        for (sx = [-1, 1], ry = [9, stand_d - 9])
            translate([sx * (body_w / 2 - bumper_d / 2 - 2), front_y + ry, -0.01]) cylinder(d = bumper_d, h = 1.01);
    }
}

// Cable bar: slides into a dovetail under the stand from the back, over the full length of
// the cable's channel (the bend included), so the cable can't drop or spring out of it. Print
// it wide face down; it holds by friction (a drop of glue if it's loose).
//
// The channel is gw wide and open to the desk. The dovetail is a slot in the base's underside,
// bar_h deep, bar_bottom wide at the desk and bar_top (wider) inside: the bar can't fall out
// downward, only slide out to the back. The bar's top surface is the channel's new floor.
bar_h = floor_v;           // the bar's thickness: the channel's floor sits this high
bar_bottom = cable_gap + 4.0;   // its width at the desk
bar_top = bar_bottom + 2.0;       // its width at the top: 1 mm undercut each side
bar_fit = 0.15;            // per side: snug, slides with a firm push
module bar_profile(grow = 0) {   // x across, y up from the desk (z = 0)
    polygon([[-bar_bottom / 2 - grow, -0.01], [bar_bottom / 2 + grow, -0.01],
             [bar_top / 2 + grow, bar_h + grow], [-bar_top / 2 - grow, bar_h + grow]]);
}
module bar_slot() {   // in the stand, world frame: from bar_front to past the back edge
    translate([0, bar_front, 0]) rotate([-90, 0, 0]) mirror([0, 1, 0])
        linear_extrude(bar_len + 1) bar_profile(bar_fit);
}
module cable_bar_placed() {   // the bar in the stand, world frame (for the views)
    translate([0, bar_front, 0]) rotate([-90, 0, 0]) mirror([0, 1, 0])
        linear_extrude(bar_len) bar_profile();
}
module cable_bar() {   // for printing: lying along X, the wide desk face down on the bed
    rotate([0, 90, 0]) rotate([0, 0, 90]) linear_extrude(bar_len) bar_profile();
}
assert(cable_hold != "bar" || bar_h > 0, "cable bar needs a thickness");

// The plug and cable, for the assembly views only (not printed).
module usb_cable_preview() {
    if (!usb_at_top) {
        color("#222") to_world() translate([-plug_w / 2 + 1, plug_c[1], plug_c[2] - plug_t / 2 + 1])
            cube([plug_w - 2, plug_len - 2, plug_t - 2]);
        color("#222") {
            for (k = [0:len(bend) - 2]) hull() for (q = [bend[k], bend[k + 1]]) translate(q) sphere(d = cable_d, $fn = 16);
            hull() for (q = [bend_end, [0, front_y + stand_d + 25, bend_end[2]]]) translate(q) sphere(d = cable_d, $fn = 16);
        }
        if (cable_hold == "bar") color("orange") cable_bar_placed();
    }
}

// ------------------------------------------------------------------------ views
// Where the heat-set inserts go (case/img/inserts.png): the front and the back as they lie on
// the bed after printing, open side up, each insert (gold) lifted out of its hole.
module insert_model() {   // M3 x 4 x 5, along +z from its open end
    color("goldenrod") difference() {
        union() {
            cylinder(d = 5, h = 4, $fn = 24);
            for (z = [0.6, 2.4]) translate([0, 0, z]) cylinder(d = 5.4, h = 1.0, $fn = 12);   // knurls
        }
        translate([0, 0, -0.01]) cylinder(d = 3, h = 4.02, $fn = 16);
    }
}
module inserts_view() {
    lift_out = 9;
    gap = 36;
    module label(l1, l2) {
        color("#333") for (k = [0, 1]) translate([0, -out_h / 2 - 8 - 6 * k, 0]) linear_extrude(0.4)
            text([l1, l2][k], size = k == 0 ? 3.6 : 3.0, halign = "center",
                 font = k == 0 ? "Liberation Sans:style=Bold" : "Liberation Sans");
    }
    // front: inside up (turned over from how it's used), 4 inserts into the posts' tops
    translate([-out_w / 2 - gap / 2, 0, 0]) {
        color("#d8d8d8") rotate([180, 0, 0]) translate([0, 0, -face_z]) front();
        for (p = screw_pos) translate([p[0], -p[1], face_z + post_h + lift_out]) mirror([0, 0, 1]) insert_model();
        label("FRONT: 4 inserts", "into the 4 corner posts, from the inside");
    }
    // back: floor down, 2 inserts into the outer sides (screw-lock version only)
    translate([out_w / 2 + gap / 2, 0, 0]) {
        color("#9aa4b0") translate([0, 0, -floor_z]) back(lock = "screw");
        for (sx = [-1, 1]) translate([sx * (out_w / 2 + lift_out), lock_y, lock_z - floor_z])
            rotate([0, -sx * 90, 0]) insert_model();
        label("BACK: 2 inserts", "into the outer sides (screw lock only)");
    }
}

module deck(cut = false, lock = stand_lock) {
    module maybe_cut() { if (cut) difference() { children(); translate([0, -100, -100]) cube(200); } else children(); }
    maybe_cut() boards();
    maybe_cut() color("#d8d8d8") front();
    maybe_cut() color("#9aa4b0") back(lock);
}

if (part == "front") rotate([180, 0, 0]) translate([0, 0, -face_z]) front();   // face down
else if (part == "back") translate([0, 0, -floor_z]) back();                   // floor down
else if (part == "front_face") front();   // view: as it sits on the deck, face up
else if (part == "tab_test") rotate([180, 0, 0]) translate([0, 0, -face_z]) tab_test();   // face down
else if (part == "tabs") difference() {   // cut along the top strip through the X and Y tabs
    union() { boards(); color("#d8d8d8") front(); }
    translate([-100, btn_y, -100]) cube(200);
}
else if (part == "stand") stand();
else if (part == "stand_plain") stand(holes = false);
else if (part == "back_snap") translate([0, 0, -floor_z]) back(lock = "snap");
else if (part == "stand_snap") stand(lock = "snap");
else if (part == "stand_plain_snap") stand(holes = false, lock = "snap");
else if (part == "cable_bar") cable_bar();
else if (part == "stand_with_bar") { stand(); cable_bar_placed(); }          // checks only
else if (part == "stand_bar_overlap") intersection() { stand(); cable_bar_placed(); }   // must be empty
else if (part == "section") deck(cut = true);
else if (part == "inserts") inserts_view();
else if (part == "exploded") {
    color("darkgreen") boards();
    translate([0, 0, 18]) color("#d8d8d8") front();
    translate([0, 0, -14]) color("#9aa4b0") back();
}
else if (part == "stand_under") { color("#596273") stand(); color("orange") cable_bar_placed(); }
else if (part == "cable_in") {   // from below, bar half out: the plug's opening and the channel
    color("#596273") stand();
    color("orange") translate([0, bar_len * 0.55, 0]) cable_bar_placed();
    color("#222") {
        for (k = [0:len(bend) - 2]) hull() for (q = [bend[k], bend[k + 1]]) translate(q) sphere(d = cable_d, $fn = 16);
        hull() for (q = [bend_end, [0, front_y + stand_d + 25, bend_end[2]]]) translate(q) sphere(d = cable_d, $fn = 16);
    }
}
else if (part == "assembly_cut") difference() {   // cut down the middle: the cable's path
    union() { color("#596273") stand(); to_world() deck(); usb_cable_preview(); }
    translate([0, -200, -100]) cube(400);
}
else if (part == "assembly_snap") {
    color("#596273") stand(lock = "snap"); to_world() deck(lock = "snap"); usb_cable_preview();
}
else if (part == "snap_detail") rotate([-a, 0, 0]) translate([0, 0, -lift]) intersection() {
    // a slice across the deck through one tab: the bump sitting in the deck's dimple
    union() { color("#596273") stand(lock = "snap"); to_world() deck(lock = "snap"); }
    to_world() translate([out_w / 2 - 12, lock_y, lock_z - 14]) cube([20, 0.6, 24]);
}
else { color("#596273") stand(); to_world() deck(); usb_cable_preview(); }

echo(str("plate between the tabs and the window: ", web, " mm"));
echo(str("deck ", out_w, " x ", out_h, " x ", face_z + back_depth, " mm, tilt ", tilt,
         " deg. Tabs bend ", round(flex_strain * 1000) / 10, " %, ", round(flex_k * 10) / 10,
         " N/mm. Screw lock: 6 x M3x4x5 inserts, 4 x M3x", screw_len, ", 2 x M3x6 or M3x8. Snap lock: 4 inserts, 4 x M3x",
         screw_len, " (tab bend ", round(snap_strain * 1000) / 10, " %)"));
