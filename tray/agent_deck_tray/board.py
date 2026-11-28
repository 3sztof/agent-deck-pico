"""Put agent-deck on the board: the same steps as `make deploy`.

1. Park main.py (rename to main_off.py) and hard-reset: the board boots to an idle REPL.
   Copying over a running deck has hung it until a replug (docs/kb/workflow.md).
2. Put main.py back (it only autoruns at boot), copy every file, hard-reset into the deck.

Everything goes through `mpremote connect <port> resume ...` in a subprocess with a timeout,
the way tools/dev.py does it. `resume` matters: without it mpremote soft-resets the board first,
and a soft reset after PicoGraphics hangs this board until a replug (seen 2026-11-27 from the
first version of this module). Only hard resets (`reset`). The caller must release the serial
port first (bridge Service.pause()).
"""

import os
import subprocess
import sys
import time


class InstallError(RuntimeError):
    pass


def mpremote(args, timeout=120):
    """Run mpremote with this interpreter: (exit code, combined output)."""
    try:
        r = subprocess.run([sys.executable, "-m", "mpremote", *args], capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "timed out after {} s".format(timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


PARK = "import os\ntry: os.rename('main.py', 'main_off.py')\nexcept OSError: pass"
UNPARK = "import os\ntry: os.rename('main_off.py', 'main.py')\nexcept OSError: pass"


def install(stage_dir, port, run=mpremote, progress=None):
    """Copy the staged files in stage_dir onto the board at port and start the deck."""
    if not port:
        raise InstallError("no board found on USB")
    say = progress or (lambda step: None)
    names = sorted(os.listdir(stage_dir))
    if "main.py" not in names:
        raise InstallError("nothing to install: {} has no main.py".format(stage_dir))

    def step(name, args, timeout=60, check=True):
        say(name)
        code, out = run(["connect", port, "resume", *args], timeout=timeout)
        if check and code:
            raise InstallError("{} failed: {}".format(name, out.strip()[-200:] or code))
        return code, out

    step("stopping the deck", ["exec", PARK], timeout=30)
    step("restarting the board", ["reset"], timeout=20, check=False)
    if run is mpremote:
        time.sleep(2)  # the USB port comes back about 1-2 s after a hard reset
    step("preparing", ["exec", UNPARK], timeout=30)
    cwd = os.getcwd()
    try:
        os.chdir(stage_dir)  # mpremote cp -r copies relative paths as they are
        step("copying files", ["cp", "-r", *names, ":", "+", "reset"], timeout=300)
    finally:
        os.chdir(cwd)
    say("done")


def stage(out_dir):
    """Build the board's file set from the files shipped with the app. Returns the version."""
    import deviceset
    from agent_deck_tray import bridgepath

    return deviceset.stage(bridgepath.LIB, bridgepath.DEVICE, out_dir)


def version():
    import deviceset
    from agent_deck_tray import bridgepath

    return deviceset.version(bridgepath.LIB, bridgepath.DEVICE)
