"""Host-side device tooling: screenshots, device scripts, quiet boot. See docs/kb/workflow.md.

    uv run python tools/dev.py quiet               # hard reset with the deck NOT running
    uv run python tools/dev.py live                # hard reset into the deck
    uv run python tools/dev.py shot Ask            # framebuffer -> build/shots/Ask.png
    uv run python tools/dev.py shot Agents --setup "app.page('Idle', theme_name='amber_terminal')"
    uv run python tools/dev.py run tools/deck-device/completion_test.py

The board must run the deck (`make deploy`): device scripts import its main.py from flash.

Everything goes through `mpremote connect $PORT resume` (never a soft reset: re-creating
PicoGraphics after one hangs the board) and hard resets.

Device side is copied to :/devtools/ on every command: tools/device/*.py (shot.py streams the
framebuffer as hex rows) plus tools/deck-device/*.py (app.py imports main.py without starting
its loop: app.main, app.page(name); the regression scripts).
"""

import argparse
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEVICE_TOOLS = (ROOT / "tools" / "device", ROOT / "tools" / "deck-device")
SHOTS = ROOT / "build" / "shots"
PORT = os.environ.get("PORT", "auto")


def mpr(*args, timeout=120, check=True, capture=False):
    cmd = [sys.executable, "-m", "mpremote", "connect", PORT, "resume", *args]
    r = subprocess.run(cmd, timeout=timeout, text=True, capture_output=capture)
    if check and r.returncode:
        out = (r.stdout or "") + (r.stderr or "") if capture else ""
        sys.exit("mpremote {} failed ({}){}".format(args[0], r.returncode, "\n" + out))
    return r


def exec_py(code, timeout=30):
    return mpr("exec", code, timeout=timeout, check=False, capture=True)


def push_tools():
    exec_py("import os\ntry: os.mkdir('/devtools')\nexcept OSError: pass")
    files = sorted(str(p) for d in DEVICE_TOOLS for p in d.glob("*.py"))
    mpr("cp", *files, ":devtools/", capture=True)


def reset(quiet):
    """Hard reset. quiet=True: boot with main.py parked so nothing draws or allocates.

    Checks it worked: on a board that is out of heap the rename `exec` itself can fail
    (MemoryError in mpremote's helper), the app then boots again, and every later test
    silently runs on a full heap. Seen 2026-11-26: "quiet" boards had 28 KB free and all 33
    app modules loaded instead of ~200 KB and 7.
    """
    for attempt in (1, 2, 3):
        if quiet:
            exec_py("import os\ntry: os.rename('main.py', 'main_off.py')\n"
                    "except OSError: pass")
        mpr("reset", check=False, capture=True, timeout=15)
        time.sleep(2)
        if not quiet:
            return
        r = exec_py("import gc, sys\ngc.collect()\nprint('QUIET', len(sys.modules), gc.mem_free())")
        exec_py("import os\ntry: os.rename('main_off.py', 'main.py')\nexcept OSError: pass")
        line = [x for x in r.stdout.split("\n") if x.startswith("QUIET")]
        if line and int(line[0].split()[1]) < 12:
            return
        print("  quiet boot didn't take (attempt {}): {}".format(
            attempt, (line[0] if line else (r.stdout + r.stderr).strip()[-120:])))
    sys.exit("could not boot the board without the deck; replug USB and retry")


def run_device(script, timeout=240):
    """Run a device script with /devtools importable; returns stdout."""
    body = "import sys\nsys.path.append('/devtools')\n" + script
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
    try:
        r = mpr("run", f.name, timeout=timeout, check=False, capture=True)
    finally:
        os.unlink(f.name)
    return r.stdout + r.stderr


def decode_shot(text, out):
    from PIL import Image

    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith("SHOT "):
            w, h, bpp = map(int, line.split()[1:])
            break
    else:
        sys.exit("no SHOT header in device output:\n" + text[-2000:])
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        row = bytes.fromhex(next(lines))
        for x in range(w):
            if bpp == 2:  # RGB565, high byte first
                v = (row[2 * x] << 8) | row[2 * x + 1]
                px[x, y] = ((v >> 11) * 255 // 31, ((v >> 5) & 63) * 255 // 63,
                            (v & 31) * 255 // 31)
            else:  # RGB332
                v = row[x]
                px[x, y] = ((v >> 5) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return img


def cmd_shot(a):
    push_tools()
    reset(quiet=True)
    script = ["import gc", "import app", "m = app.main", "p = app.page({!r})".format(a.page)]
    if a.setup:
        script.append(a.setup)
    script += ([] if a.raw else ["m.render()"]) + ["import shot", "shot.dump(m.display)"]
    text = run_device("\n".join(script))
    out = pathlib.Path(a.out) if a.out else SHOTS / "{}.png".format(a.page)
    img = decode_shot(text, out)
    if a.scale > 1:
        img.resize((img.width * a.scale, img.height * a.scale), 0).save(out)
    for line in text.splitlines():  # surface prints/errors from the setup code
        if not line.startswith(("SHOT", "END")) and not all(c in "0123456789abcdef" for c in line):
            print(line)
    print("wrote", out.relative_to(ROOT) if out.is_relative_to(ROOT) else out)


def cmd_run(a):
    push_tools()
    reset(quiet=True)
    print(run_device(pathlib.Path(a.script).read_text(), timeout=a.timeout))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("quiet", help="hard reset with the deck not running")
    sub.add_parser("live", help="hard reset into the deck")
    s = sub.add_parser("shot", help="screenshot one screen to build/shots/<screen>.png")
    s.add_argument("page", help="screen name (Agents, Ask, Question, Busy, Done, ...)")
    s.add_argument("--setup", help="device code run before rendering; `p` is the screen, `m` main")
    s.add_argument("--scale", type=int, default=2, help="PNG upscale factor (nearest)")
    s.add_argument("--out", help="output path (default build/shots/<screen>.png)")
    s.add_argument("--raw", action="store_true",
                   help="don't call m.render(): dump what --setup drew (concepts, splash)")
    r = sub.add_parser("run", help="run a device script with app/shot importable")
    r.add_argument("script")
    r.add_argument("--timeout", type=int, default=240)
    a = ap.parse_args()
    if a.cmd == "quiet":
        push_tools()
        reset(quiet=True)
    elif a.cmd == "live":
        reset(quiet=False)
    else:
        {"shot": cmd_shot, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
