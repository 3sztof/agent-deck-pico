"""docs/demo/menubar-icons.png: the menu bar icon in each state, from the app's own icon code.

    uv run --project tray python tools/icon_sheet.py
"""

import pathlib

from PIL import Image, ImageDraw, ImageFont

from agent_deck_tray import icons

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATES = [("ask", True, "needs you"), ("err", True, "failed"), ("done", True, "finished"),
          ("run", True, "working"), ("idle", True, "all quiet"), ("run", False, "no board")]
CELL, ICON = 150, 88


def font(size):
    for name in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc",
                 "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main():
    rows = [(True, (40, 40, 46)), (False, (236, 236, 240))]  # dark and light menu bars
    out = Image.new("RGB", (CELL * len(STATES), CELL * len(rows) + 40), (255, 255, 255))
    d = ImageDraw.Draw(out)
    f = font(20)
    for r, (dark, bg) in enumerate(rows):
        for c, (level, board, _label) in enumerate(STATES):
            x, y = c * CELL, r * CELL
            d.rectangle((x + 6, y + 6, x + CELL - 6, y + CELL - 6), fill=bg)
            out.paste(icons.tray_icon(level, dark=dark, size=ICON, board=board),
                      (x + (CELL - ICON) // 2, y + (CELL - ICON) // 2),
                      icons.tray_icon(level, dark=dark, size=ICON, board=board))
    for c, (_, _, label) in enumerate(STATES):
        d.text((c * CELL + CELL // 2, CELL * len(rows) + 18), label, font=f, anchor="mm",
               fill=(60, 64, 76))
    target = ROOT / "docs" / "demo" / "menubar-icons.png"
    out.save(target)
    print("wrote", target.relative_to(ROOT))


if __name__ == "__main__":
    main()
