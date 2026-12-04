"""README screenshots and demo GIF from the real deck, on made-up data.

    make demo            # needs the board with the deck deployed and the bridge stopped
    make demo-themes     # README theme gallery: docs/demo/themes/<theme>-{overview,request}.png

Runs tools/deck-device/demo.py on the board (a scripted story: overview, a working tab, an
idle reply, a request allowed with a held Y, a question, a finished agent, the pet's screen,
then a tour of the themes), decodes each framebuffer, and draws it inside a picture of the
device: the four buttons (the pressed one lit, with its label) and the RGB LED in the colour
main.led_update() commanded. Finishes breathe in the GIF as they do on the board
(DONE_BREATHE_MS); the background and the pet move where the board recorded them moving.

Writes docs/demo/<scene>.png (2x) and docs/demo/agent-deck.gif; keeps the board's raw output
in build/demo-frames.txt, so `uv run python tools/demo.py --offline` re-renders without it.
"""

import pathlib
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dev  # noqa: E402

OUT = dev.ROOT / "docs" / "demo"
STILLS = ("overview", "working", "idle-reply", "request", "question", "done-card")
SCALE = 2  # screen pixels -> image pixels
PAD, BEZEL = 28, 18
BODY = (34, 36, 44)
BEZEL_C = (16, 17, 22)
BTN = (70, 74, 88)
BTN_ON = (230, 232, 240)
BREATHE_MS, BREATHE_FRAMES = 3000, 10


def scenes(text):
    """[(name, button, (r, g, b), hold_ms, Image, [(ms, Image)])] from the device output: each
    scene with the moving frames ("ANIM <ms>") that follow it."""
    out, lines = [], text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(("SCENE ", "ANIM ")):
            img = dev.decode_shot("\n".join(lines[i + 1:]), OUT / ".frame.png")
            if line.startswith("SCENE "):
                _, name, button, r, g, b, hold = line.split()
                out.append((name, button, (int(r), int(g), int(b)), int(hold), img, []))
            elif out:
                out[-1][5].append((int(line.split()[1]), img))
    (OUT / ".frame.png").unlink(missing_ok=True)
    return out


THEME_NAMES = {"matrix_hacker": "Matrix Hacker", "amber_terminal": "Amber Terminal",
               "synthwave_daemon": "Synthwave Daemon", "glitch_ghost": "Glitch Ghost",
               "pocket_mono": "Pocket Mono", "deep_ocean": "Deep Ocean",
               "paper_desk": "Paper Desk"}


def caption(img, text):
    """The theme's name on the device body, under the screen (theme tour)."""
    d = ImageDraw.Draw(img)
    d.text((img.width // 2, img.height - PAD - 52), text, font=font(24), anchor="mm",
           fill=(200, 204, 216))
    return img


def font(size):
    for name in ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc",
                 "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def device(screen, button, rgb, level=40):
    """The board in portrait: screen, X/Y above, A/B below, the LED between X and Y. RGBA:
    the body is drawn to the image's edge on a transparent background (it used to sit on
    white with a 4 px margin: a light ring around the dark frame on GitHub)."""
    sw, sh = screen.width * SCALE, screen.height * SCALE
    w = sw + 2 * (PAD + BEZEL)
    h = sh + 2 * (PAD + BEZEL) + 2 * 46
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mask = Image.new("L", (w * 4, h * 4), 0)  # smooth rounded corners: draw at 4x
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=36 * 4,
                                           fill=255)
    img.paste(BODY + (255,), (0, 0, w, h), mask.resize((w, h), Image.LANCZOS))
    d = ImageDraw.Draw(img)
    top = PAD + 46
    d.rounded_rectangle((PAD, top, w - PAD, top + sh + 2 * BEZEL), radius=10, fill=BEZEL_C)
    img.paste(screen.resize((sw, sh), Image.NEAREST), (PAD + BEZEL, top + BEZEL))
    f = font(22)
    spots = {"X": (PAD + 70, PAD + 22), "Y": (w - PAD - 70, PAD + 22),
             "A": (PAD + 70, h - PAD - 22), "B": (w - PAD - 70, h - PAD - 22)}
    for label, (cx, cy) in spots.items():
        on = label == button
        d.rounded_rectangle((cx - 34, cy - 14, cx + 34, cy + 14), radius=14,
                            fill=BTN_ON if on else BTN)
        d.text((cx + (-58 if cx < w // 2 else 44), cy), label, font=f, anchor="mm",
               fill=(255, 255, 255) if on else (150, 154, 168))
    # LED: duty 0..level from the deck, shown 0..255 with a soft glow
    lx, ly = w // 2, PAD + 22
    gain = 255 / max(1, level)
    colour = tuple(min(255, int(c * gain)) for c in rgb)
    if any(rgb):
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((lx - 30, ly - 30, lx + 30, ly + 30), fill=colour + (150,))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(14)))
    d.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), fill=colour if any(rgb) else (52, 54, 62),
              outline=(20, 20, 24), width=2)
    d.text((lx, ly + 26), "LED", font=font(14), anchor="mm", fill=(130, 134, 148))
    return img


GIF_MATTE = (13, 17, 23)  # GitHub's dark background: a GIF has no soft alpha


def on_matte(img, matte=GIF_MATTE):
    """RGBA -> RGB on a solid background (for the GIF)."""
    out = Image.new("RGB", img.size, matte)
    out.paste(img, (0, 0), img)
    return out


def breathing(rgb, t):
    sys.path.insert(0, str(dev.ROOT / "device"))
    import deck_state

    k = deck_state.breath(t, BREATHE_MS)
    return tuple(int(c * k + 0.5) for c in rgb)


RAW = dev.ROOT / "build" / "demo-frames.txt"  # the board's output, to re-render offline


def themes():
    """Two framed stills per theme (tools/deck-device/themes_demo.py)."""
    out = OUT / "themes"
    out.mkdir(parents=True, exist_ok=True)
    dev.push_tools()
    dev.reset(quiet=True)
    text = dev.run_device(open(dev.ROOT / "tools" / "deck-device" / "themes_demo.py").read(),
                          timeout=900)
    if "DEMO END" not in text:
        sys.exit("theme demo did not finish:\n" + text[-1500:])
    n = 0
    for name, _, rgb, _, screen, _ in scenes(text):
        img = device(screen, "-", rgb)
        img = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
        img.save(out / "{}.png".format(name[len("theme-"):]), optimize=True)
        n += 1
    print("wrote", n, "stills ->", out.relative_to(dev.ROOT))
    dev.reset(quiet=False)


def main():
    if "--themes" in sys.argv:
        return themes()
    OUT.mkdir(parents=True, exist_ok=True)
    if "--offline" in sys.argv:  # re-render the last recording, no board needed
        text = RAW.read_text()
    else:
        dev.push_tools()
        dev.reset(quiet=True)
        text = dev.run_device(open(dev.ROOT / "tools" / "deck-device" / "demo.py").read(),
                              timeout=900)
        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(text)
    if "DEMO END" not in text:
        sys.exit("demo did not finish:\n" + text[-1500:])
    frames, durations = [], []
    for name, button, rgb, hold, screen, moving in scenes(text):
        label = THEME_NAMES.get(name[len("theme-"):]) if name.startswith("theme-") else None

        def frame(img, b="-", c=rgb, label=label):
            f = device(img, b, c)
            return caption(f, label) if label else f

        if name in STILLS:
            device(screen, "-", rgb).save(OUT / "{}.png".format(name))
        if name in ("done", "overview-done"):  # breathing green, as on the board
            step = hold // BREATHE_FRAMES
            for i in range(BREATHE_FRAMES):
                frames.append(device(screen, button if i == 0 else "-",
                                     breathing(rgb, i * BREATHE_MS // BREATHE_FRAMES)))
                durations.append(step)
            continue
        if name.startswith("hold"):  # Y stays down while the bar fills
            frames.append(device(screen, button, rgb))
            durations.append(hold)
            continue
        if button != "-":  # the press itself: lit button on the previous screen... then result
            frames.append(frame(screen, button))
            durations.append(min(400, hold))
            hold -= min(400, hold)
        frames.append(frame(screen))
        durations.append(max(60, hold))
        for ms, img in moving:  # the background and the pet, as the board drew them
            frames.append(frame(img))
            durations.append(ms)
    small = [on_matte(f.resize((f.width // 2, f.height // 2), Image.LANCZOS)) for f in frames]
    small[0].save(OUT / "agent-deck.gif", save_all=True, append_images=small[1:],
                  duration=durations, loop=0, optimize=True)
    print("wrote", len(frames), "frames ->", (OUT / "agent-deck.gif").relative_to(dev.ROOT))
    if "--offline" not in sys.argv:
        dev.reset(quiet=False)


if __name__ == "__main__":
    main()
