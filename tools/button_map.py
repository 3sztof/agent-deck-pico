"""docs/demo/buttons.png: what each button does, around a real overview screenshot.

    uv run --group dev python tools/button_map.py      # after `make demo`

Uses the device picture from tools/demo.py (same body, buttons and LED) and the last
recording in build/demo-frames.txt, so it needs no board.
"""

import pathlib
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import demo  # noqa: E402

LABELS = {  # button: lines under its title
    "X": ["deny / next option", "or: open the tab in cmux"],
    "Y": ["hold: allow / approve plan", "tap: pick an answer", "or: scroll the reply"],
    "A": ["home (the overview)", "on the overview: jump to", "the tab that needs you most"],
    "B": ["next screen", "hold: back"],
}
INK, MUTED, ACCENT = (30, 32, 40), (110, 114, 128), (52, 140, 230)
SIDE, TOP, BOTTOM, GAP = 400, 24, 110, 18
LINE_H = 28


def main():
    shots = {name: screen for name, _, _, _, screen in demo.scenes(demo.RAW.read_text())}
    dev_img = demo.device(shots["overview"], "-", (0, 0, 0))
    w, h = dev_img.size
    out = Image.new("RGB", (w + 2 * SIDE, TOP + h + BOTTOM), (255, 255, 255))
    out.paste(dev_img, (SIDE, TOP))
    d = ImageDraw.Draw(out)
    title, body = demo.font(26), demo.font(20)
    p = demo.PAD
    # button centres and letter positions, as demo.device() draws them
    spots = {"X": (p + 70, p + 22), "Y": (w - p - 70, p + 22),
             "A": (p + 70, h - p - 22), "B": (w - p - 70, h - p - 22)}
    for key, (cx, cy) in spots.items():
        left = cx < w // 2
        bx, by = cx + SIDE, cy + TOP
        lines = LABELS[key]
        width = max(d.textlength(s, font=body) for s in lines + ["Button " + key])
        assert width < SIDE - 2 * GAP, "label too wide for the margin: " + key
        tx = SIDE - GAP - width if left else SIDE + w + GAP
        # the leader starts outside the button's letter (left: letter at cx-58, right: cx+44)
        x0 = bx - 74 if left else bx + 62
        x1 = SIDE - GAP // 2 if left else SIDE + w + GAP // 2
        d.line((x0, by, x1, by), fill=ACCENT, width=3)
        d.text((tx, by), "Button " + key, font=title, fill=INK, anchor="lm")
        for i, s in enumerate(lines):
            d.text((tx, by + 26 + LINE_H * i), s, font=body, fill=MUTED, anchor="lm")
    target = demo.OUT / "buttons.png"
    out.save(target)
    print("wrote", target.relative_to(demo.dev.ROOT))


if __name__ == "__main__":
    main()
