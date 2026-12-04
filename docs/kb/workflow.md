# Workflow, testing & recovery

## Staging (2026-11-26, updated 2026-11-28)

The board's filesystem is `lib/` (hardware, ui, pet, fonts, boot splash) merged with
`device/`. `make stage` builds it in `build/stage/` with `host/deviceset.py`, which refuses a
file that exists in both and writes `deck_version.py` (a hash of the code, not of
`config.py`). `make deploy` copies that to `/`. The deck sends the version in its `hi`
message; the menu bar app compares it with its own copy. To check what's on the board:
`make ls`.

## Device tooling: `tools/dev.py` (2026-11-22)

Host script plus device helpers in `tools/device/` (`shot.py`) and `tools/deck-device/`
(`app.py`, regression scripts), all copied to `:/devtools/` on every run. Shots go to
`build/shots/`. Use these instead of ad-hoc `/tmp` scripts; extend them when you need
something new.

| Command | What it does |
|---|---|
| `make quiet` | Hard reset with `main.py` parked: board boots to an idle REPL, nothing drawn or allocated. Then `main.py` is put back (it only autoruns at boot). |
| `make shot PAGE=Ask` | Boots quiet, builds the deck, renders one screen through the real `main.render()` (chrome included), streams the framebuffer, writes `build/shots/Ask.png` (2x). |
| `uv run python tools/dev.py shot Agents --setup '...'` | Same, with device code run before rendering: `p` is the screen, `m` is `main`, `app` the helper. Multi-line is fine. |
| `uv run python tools/dev.py run tools/deck-device/completion_test.py` | Run a device script with `app` and `shot` importable. The regression scripts end with `RESULT PASS`. |
| `make live` | Hard reset into the deck again: shots and device scripts leave a still frame that looks like a hang. |

Quiet boot can silently fail when the board is out of heap (2026-11-26): the `exec` that
renames `main.py` raises MemoryError inside mpremote, the app boots again, and every later
test runs on a full heap (28 KB free with 33 modules loaded instead of ~200 KB and 7).
`reset(quiet=True)` checks the module count after boot and retries; it exits if the board
won't go quiet (replug USB).

How the pieces work:
- `tools/deck-device/app.py` imports `main.py` without starting its loop (`main.py` only runs
  under `__main__`), so you get the built deck (`app.main`, `render()`) and `app.page(name)`
  loads a canned snapshot. Requires a quiet boot: building the display twice needs RAM we
  don't have.
- Screenshots: `memoryview(display)` works on PicoGraphics v1.29 and is zero-copy (153600 B for
  RGB565). `shot.py` hex-dumps rows over the REPL; `dev.py` decodes RGB565 as
  `(b[0] << 8) | b[1]` (high byte first) into a PNG with Pillow. ~5 s per shot.
- Pitfall seen: `--setup` code runs at module level of a generated script, but a list
  comprehension inside it can't see names defined in the same exec'd snippet on MicroPython
  (NameError). Use a plain `for` loop.

When to use what:
- Visual change (layout, a screen, a theme): `make shot`, then look at the PNG. The PNG is the
  exact framebuffer, so it's proof of what the panel shows (minus panel colour/gamma).
- Completion, LED or reply logic: the host tests (`make test-host`, `host/test_device_state.py`
  runs `device/deck_state.py` on CPython) and then the two device regression scripts.
- Timing: `tools/dev.py run` with a small script using `time.ticks_us()`; see graphics.md for
  the numbers we already have, `tools/deck-device/bench.py` for frame costs per theme.

## Never soft-reset after the display is up

- Re-creating PicoGraphics/PicoVector after a **soft reset** hangs the board: the C++ objects
  live on the MicroPython heap (frozen boot.py `cppmem`), and re-init after soft reset deadlocks.
  Symptom: `mpremote` "could not enter raw repl", black or frozen screen.
- Always `mpremote connect auto resume ...` (no soft reset) and `reset` (hard) to restart.
  `make` targets, `tools/dev.py` and the menu bar app's board install do this.
- Seen again 2026-11-27: the first version of the menu bar app's install ran
  `mpremote connect <port> exec ...` without `resume`; the board stopped answering until a
  replug. `tray/agent_deck_tray/board.py` now always passes `resume`, and a test checks it.
- `resume` also means modules already imported stay cached: after copying a changed file, do a
  hard `reset` or you test stale code.
- `mpremote cp a b :dir/` copies into `dir/`; to place files in different directories use
  separate `cp` commands chained with `+`. `mpremote` has no `mv`.

## Recovering a hung board

1. Unplug/replug USB. The port name can change (`/dev/cu.usbmodem101` -> `...2101`): use
   `connect auto`.
2. If `main.py` itself hangs at boot, rename it right after replug:
   `mpremote connect auto resume exec "import os; os.rename('main.py','main_off.py')"`.
3. A watcher that waits for a *new* port (compare `stat -f %m`) before connecting works; one that
   only checks existence fires too early.
4. Deploying over a running deck once left the board hung on the boot splash until a replug:
   `make deploy` boots quiet first.
5. A deploy that only copies some files can leave a stale `config.py` on the board if you copy
   by hand: `make deploy` always copies the deck's own config. Check with
   `mpremote exec "import config; print(config.FPS)"` (seen 2026-11-26: deck ran at 4 fps
   with the new code because the old config was still there).
6. Only one program can hold the serial port: the bridge (`make deck` or the menu bar app),
   `make deploy`, `make shot` and `mpremote` each need it alone. `lsof /dev/cu.usbmodem101`
   shows who has it. A second bridge once caused `could not enter raw repl`.

## Mounting

- `mpremote ... mount .` + reading fonts over the mount broke mpremote (UnicodeDecodeError on a
  binary read) and left the board waiting forever. Copy files to flash instead of mounting when
  the code loads binary assets.

## Checks

- `make check` = ruff + mpy-cross for every file; catches MicroPython syntax errors.
- Editor type errors from stubs (PicoVector `Polygon.path` etc.) are stub gaps, not bugs.

## Asking the user

- When asking the user to confirm something on screen, never pre-select "looks good": the
  default gets submitted when they don't answer, and we once took that as confirmation of a
  screen that had actually crashed. Prefer `make shot` and look yourself.

## Packaging and CI (2026-11-29)

- `uv build` in `tray/` builds the sdist first and the wheel from it. With the bundle hook
  reading `../host`, `../device`, `../lib`, that wheel had 20 files instead of 46: no bridge,
  no board code (`uv build --wheel` from the checkout was fine). `tray/hatch_build.py` now
  puts them into the sdist as `host/`, `device/`, `lib/`; both wheels then had the same 42
  files with equal CRCs. `uv pip install "git+file://...#subdirectory=tray"` (how the
  update installs) also got `agent_deck_tray/host/bridge.py`.
- detect-secrets flags a sha256 checksum in a workflow as "Hex High Entropy String"; the
  line carries `# pragma: allowlist secret`.
- The CI steps passed locally on Python 3.12 in a clean worktree: `make check`, `make test`
  (131 host + tools, 18 node, 36 tray), every pre-commit hook, gitleaks, `uv build`.
  actionlint 1.7.12 (`mise exec actionlint@1.7.12 -- actionlint`) found nothing.

## The user flow runs from the app (2026-11-30)

- The app now bundles `opencode/` too (wheel: `agent_deck_tray/opencode/{index,deck,reporter}.js`,
  `package.json`, no `*.test.js`). `hatch_build.source()` used to look for `*.py` only, so a
  JS-only folder raised `FileNotFoundError`; it now accepts `*.js`.
- `uv tool run --isolated --from "git+file://<repo>#subdirectory=tray" agent-deck --version`
  built and ran 0.1.0 from the committed HEAD in ~20 s: the README's git-URL install works
  with no checkout on the user's side.
- Pimoroni's release asset `pico2_w-v1.29.0-2-pimoroni-micropython.uf2` (2,574,848 bytes) has
  sha256 `fbe9ad38...cae8fd81` (GitHub API `digest`). The app and `make firmware` both check it.
- Host and tray tests that bind Unix sockets under `tmp_path` fail with
  `OSError: AF_UNIX path too long` when `$TMPDIR` is a long sandbox path (macOS socket paths
  max out at 104 bytes). `TMPDIR=/tmp make test` passed: 139 host + tools, 18 node, 56 tray.
- `agent-deck doctor` on a Mac with cmux in password mode listed every cmux-app check as ok
  (cmux hooks found for opencode, codex, omp). Not yet tested here: **Flash firmware** with a
  real board in BOOTSEL, and the guide's buttons on Linux. [INFERENCE: the flash path follows
  `make flash`, which is known to work.]

## The board's version after a quick app restart (2026-11-30)

- The deck sends `{"t":"hi","v":...}` only while it has no host, and it counts the host as
  gone after `HOST_TIMEOUT_S` (15 s). An app restart or mode change reconnects within a few
  seconds, so the deck never said hi: `agent-deck status` showed `board version: unknown` and
  the setup guide stayed on "waiting for the deck to answer". The bridge now asks
  (`{"t":"hey"}`) on every connection and every `HEY_S` (5 s) until the deck answers. After
  deploying cff59a9fe563, `agent-deck stop; agent-deck start` reported the version within 6 s.
  Decks older than "hey" ignore it, so they need one board update from the app first.

## Settings windows (2026-12-01)

- `agent-deck settings board|bridge` (Settings > Board settings / Bridge settings) is a
  separate process like the guide: Tk on macOS (`settings_window.py`), GTK 3 on Linux
  (`settings_gtk.py`), both on `settings_edit.Form`. The options come from `device/config.py`
  and `host/settings.py` themselves (`# ---- section ----` lines group them), so a new option
  needs no window code.
- Checked on macOS (Tk 9.0, uv's Python 3.14): both windows render, scroll, and Save wrote
  only the changed lines (a value set back to its default is commented out). Screenshots
  with a throwaway `AGENT_DECK_CONFIG_DIR`, `screencapture -R` on the window's root position.
- Not yet seen: the GTK window on Linux, and Save and install / Save and restart through a
  running app (the `install_board` / `restart` requests are unit-tested only).

## Long framebuffer recordings over USB lose bytes (2026-12-02)

- `make demo` with moving frames (about 80 framebuffer dumps of 153.6 KB as hex, ~25 MB
  through `mpremote run`) arrived with bytes missing from the middle of rows: 15 of 96 frames
  on the first try, then 40 % of all rows once each row was written in pieces. Short shots
  (`make shot`, one dump) never showed it.
- `shot.dump_checked()` ends each row with its CRC32 (`binascii.crc32`, the same as
  CPython's `zlib.crc32`; the board has no `zlib`), writes a row in one call from one
  buffer, and sleeps 2 ms after each row. 30 dumps in a row then arrived with 0 bad rows of
  9600 (1.37 s per dump). `tools/demo.py` sends every frame twice and `dev.decode_shot`
  takes each row from the copy where its CRC matches (`tools/test_dev.py`).
- A frame then takes ~2.7 s, so a recording runs past the deck's 15 s host timeout:
  `tools/deck-device/demo.py` sets `host_ok` to always true, or every screen after the first
  few turns into "host lost".

## The app's windows in the Dock (macOS 26.7, 2026-12-03)

- The setup guide and the settings windows showed as **"python"** in the Dock and the app
  switcher (`lsappinfo info -only name <pid>`). Setting `CFBundleName` in
  `NSBundle.mainBundle().infoDictionary()` before or after `tk.Tk()`, and
  `NSProcessInfo.setProcessName_`, made no difference.
- macOS names a process after the bundle its executable sits in. `Agent Deck.app/Contents/
  MacOS/python` is a symlink to the app's interpreter (written by `write_app`, refreshed at
  every tray start by `autostart.link_python`); windows start from it with the app's
  `sys.path` in `PYTHONPATH` (the link loses the venv's `pyvenv.cfg`). Result: "Agent Deck",
  bundle id `io.github.3sztof.agent-deck`, the app's icon, type Foreground even with
  `LSUIElement` set. A copied binary instead of a link aborted at start.
- Menu bar, dark mode: the template shape is tinted like the system icons next to it; the
  blue "working" dot keeps its colour (screenshot, Retina and an external 1x display).
- Finder's icon cache: rewriting the bundle with a different `AgentDeck.icns`, `touch` and
  `lsregister -f` still returned the old icon from `NSWorkspace.iconForFile_` 3 s later.
  Not fixed yet (improve-icon-ux 1.3).
- Menu bar, 2026-12-04 (user, dark mode): the deck-shaped icon with its whole screen in the
  status colour reads clearly; the per-session status dots in the menu show on macOS 26.7.

## The virtual deck (2026-12-04, macOS 26.7)

- `agent-deck virtual` (menu: Show virtual deck) runs the unmodified `device/main.py` on
  CPython 3.14 against `tray/agent_deck_tray/virtual_hw/`: `picographics` is an RGB565
  `bytearray` (gfx.py takes `memoryview(display)` as on the board), `pimoroni` buttons get
  `down` from Tk keys and clicks, `micropython.viper` is the identity. viper's `ptr16` /
  `ptr8` mean 16-bit pixels and the text's bytes, so gfx.py casts and encodes when
  `micropython.mem_info` is missing (CPython only; board shot unchanged).
- Framebuffer to Tk: Pillow `frombuffer(..., "raw", "BGR;16")` decodes native little-endian
  RGB565 in 0.7 ms; a full deck render is ~0.7 ms. The window redraws at most every 33 ms.
- The window talks to the bridge over `virtual-deck.sock` (private run dir, 0600) with the USB
  protocol; `Service.serve(virtual=True)` serves it. `deck.sock` is the approval socket:
  the first try reused that name and the bridge refused it ("another bridge already serves").
- Size: 256 x 416 pt at scale 1 (the screen at its own 240 x 320). The first version at 2x
  was "half a page" (user): scale 1 is the default.
- bitmap8 (headings at scale 3+) is drawn with the Spleen 8x16 glyphs scaled into its cell:
  same size and place, a different face from the board.
- Lag (2026-12-04, user: "significant delay" opening a tab with q): the bridge side was fast
  (deck "go" to "gone" 63 ms over the socket: herdr-app `agent.focus` ~67 ms incl. raising
  Herdr). The deck loop on CPython had no 19.5 ms display push to pace it: 156 frames/s,
  holding the GIL against the window's Tk thread. `PicoGraphics.update()` now sleeps out a
  20 ms frame: 43 frames/s, 2 % CPU.
- Look (user): dark body with a bezel, pill buttons with a keycap under each saying which key
  presses it (virtual_skin.py), not always on top; the app's shortcut (VIRTUAL_SHORTCUT,
  default alt+cmd+d, Carbon RegisterEventHotKey: no Accessibility permission) brings it up
  with focus, or sends it away when it has focus. ctrl+alt+d was taken on the user's Mac.
- Shortcut clash (2026-12-04, user): alt+cmd+d is macOS's "hide the Dock". RegisterEventHotKey
  still returned 0 (success) and both fired: our window opened and the Dock hid. The OS
  doesn't report system shortcuts as taken, so `hotkey.SYSTEM` lists the common ones and the
  app refuses them (settings window and at start). Default now ctrl+alt+cmd+d.
