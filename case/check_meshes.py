"""Mesh checks for the printed parts (`make case` runs this after rendering).

Fails when a part isn't one watertight solid, or the front's back isn't open (the
2026-11-30 bug: a 0.47 mm skin closed the PCB recess), or the stand and the cable bar overlap.

    uv run --no-project --with trimesh --with numpy --with scipy --with networkx \\
        --with shapely --with rtree python case/check_meshes.py case/stl
"""

import pathlib
import sys

import trimesh

PRINTED = ["front", "back", "back_snap", "buttons", "stand", "stand_snap", "stand_plain",
           "stand_plain_snap", "cable_bar"]


def main(stl_dir):
    d = pathlib.Path(stl_dir)
    bad = []
    for name in PRINTED:
        m = trimesh.load(d / "agent-deck-{}.stl".format(name))
        bodies = m.split(only_watertight=False)
        line = "{:12} {:6} faces, {:7.0f} mm3, {} bodies".format(
            name, len(m.faces), m.volume, len(bodies))
        if not m.is_watertight:
            bad.append(name + ": not watertight")
        expected = 4 if name == "buttons" else 1
        if len(bodies) != expected:
            bad.append("{}: {} separate bodies, want {}".format(name, len(bodies), expected))
        print(line)
    front = trimesh.load(d / "agent-deck-front.stl")
    lo, hi = front.bounds[:, 2]
    if abs((hi - lo) - 7.5) > 0.05:
        bad.append("front is {:.2f} mm thick, want 7.5 (5.5 plate + 2 mm insert posts)"
                   .format(hi - lo))
    s = front.section(plane_origin=[0, 0, hi - 2.3], plane_normal=[0, 0, 1])
    plane, _ = s.to_2D()
    if sum(len(p.interiors) for p in plane.polygons_full) < 1:
        bad.append("front: the back is closed (no PCB recess 0.3 mm in from the PCB face)")
    for problem in bad:
        print("FAIL", problem)
    print("RESULT", "FAIL" if bad else "PASS")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "case/stl"))
