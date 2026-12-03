# Configuration

Every option has a default, so you only set what you want to change. Your settings live in
two files of your own, outside the app and the repo, so app updates and `git pull` keep them:

| File | Changes | Change it with | Takes effect |
|---|---|---|---|
| `~/.config/agent-deck/settings.py` | the bridge on your computer (tables below: "Computer") | **Settings > Bridge settings** | **Save and restart** in that window (or restart the app, or `make deck`) |
| `~/.config/agent-deck/config.py` | the board (tables below: "Board") | **Settings > Board settings** | **Save and install on board** in that window (or **Board > Reinstall agent-deck on the board**, or `make deploy`) |

The settings windows list every option below with its explanation, and write only the lines
of the options you change. **Open file** in a window opens the file itself, created with
every option listed and commented out: uncomment a line and change the value. Values you set
with code (an `if`, an expression) show in the window but are changed only in the file. Both are Python, with the same names as the defaults in
`host/settings.py` and `device/config.py`. `$XDG_CONFIG_HOME` replaces `~/.config`. A file
with a syntax error is skipped with a line in the log (bridge), or stops the board install
with the error before anything is copied (board). `agent-deck status` shows which files exist.

The backend and session in the menu (**Mode**, **Mode > Session**, `agent-deck mode`) win over
`BACKEND` and `SESSION` in your settings file. **Automatic** uses what the files say.

## Board (`config.py`)

| Option | Default | What it does |
|---|---|---|
| `THEME` | `"matrix_hacker"` | `matrix_hacker` (hooded hacker, Matrix rain with cyan/magenta/amber glyphs), `amber_terminal` (amber terminal robot, scanlines), `synthwave_daemon` (horned daemon, synthwave grid), `glitch_ghost` (invader ghost, RGB split, static), `pocket_mono` (handheld-console greens, pixel cat, clouds), `deep_ocean` (navy water, octopus, bubbles), `paper_desk` (light: ruled paper, ink-blue text, a sprout). The first names `hoodie`, `crt`, `daemon` and `glitch` still work. Pictures: [README](../README.md#everyday-use) |
| `BIG_TEXT` | `True` | Replies, prompts, requests and answers in the 8x16 font (~30 characters per line). `False` = 6x12 (~38 per line, more fits). Labels and chips are always 6x12 |
| `ANIMATE` | `True` | Animate the background and the pet. `False` = redraw only on changes; countdowns still tick each second |
| `FPS` | `60` | Background frames per second. Only cells the UI doesn't cover are redrawn (1-3 ms) plus the 19.5 ms push, so 45-50 fps is the real ceiling |
| `PET_FPS` | `4` | Pet animation (walk, blink, decor) |
| `BOOT_SCREEN` | `True` | Show the theme's boot log while waiting for the first message from the host |
| `BOOT_MIN_MS` | `1500` | Minimum time the boot screen stays up |
| `SHOW_CONTEXT` | `True` | Show what led to a decision (agent's last message) and, per workspace, your last prompt and the agent's last reply. The bridge's `CONTEXT` must also be on |
| `SHOW_IDLE_WORKSPACES` | `True` | List agent tabs with nothing running and nothing to answer |
| `PET_SCREEN` | `True` | The pet's own screen after the tabs: X feeds, Y plays, finished turns are treats. It lives in RAM, so a restart starts a fresh pet |
| `PET_ON_OVERVIEW` | `True` | The pet below the overview's rows when there's room, in the mood of the most urgent state |
| `JUMP_TO_DECISION` | `True` | Switch to a tab when it gets a new decision |
| `ARM_MS` | `700` | A decision that just came on screen ignores action buttons for this long, so a press meant for the previous screen can't answer it |
| `HOLD_MS` | `600` | Allow / approve need the right action button (Y by default) held this long. Deny stays a tap. `0` = a tap allows too |
| `POPUP_MS` | `1500` | How long the ALLOWED / DENIED / SENT card stays up |
| `REPLY_TIMEOUT_S` | `10` | How long to wait for a reply acknowledgement before showing UNKNOWN |
| `DONE_CARD` | `True` | Show a DONE card when an agent finishes its turn |
| `DONE_CARD_MS` | `2500` | How long the DONE card stays up |
| `DONE_JUMP` | `True` | Switch to the tab whose agent just finished (from the overview, or after `DONE_JUMP_IDLE_S`) |
| `DONE_JUMP_IDLE_S` | `30` | Away from the overview, a finish only jumps when no button was pressed for this long |
| `DONE_LED` | `True` | Green (red for a failed run) while any shown tab has an unseen finish. Buttons or cmux acknowledgement clear it; removed tabs stop contributing. Amber for a waiting request wins |
| `HOST_TIMEOUT_S` | `15` | Seconds without a message from the bridge before showing "host lost" |
| `BACKLIGHT` | `1.0` | Screen brightness, 0.0 - 1.0 |
| `DIM_AFTER_S` | `0` | Dim after this many seconds without a press (0 = never: full brightness all the time). Never while a request or a waiting agent is on the deck; presses, new requests, finishes and new waits wake it |
| `DIM_LEVEL` | `0.25` | Brightness while dimmed |
| `LED` | `True` | RGB LED, most urgent first: amber request / waiting agent (blinks under 20 s left), red unseen failure, green unseen finish (breathing), dim blue working, slow red blink bridge gone. `False` = always off |
| `LED_WORKING` | `True` | Dim blue while agents work and nothing needs you |
| `LED_HOST_LOST` | `True` | Slow red blink when the bridge stops (only after it connected once) |
| `DONE_BREATHE_MS` | `3000` | An unseen finish breathes (dims to ~12 % and back) with this period. `0` = steady green |
| `LED_BRIGHTNESS` | `40` | 0 - 255 |
| `MOUNT` | `"portrait"` | Physical orientation (`lib/hardware.py` ORIENTATIONS); moves the screen and the button roles together |
| `NAV_BUTTONS` | `"bottom"` | Which button pair navigates (left: previous screen, hold for the overview; right: next, hold to keep going; the screen dots row sits next to it); the other pair answers, opens the tab in cmux and scrolls |
| `COLOR_DEPTH` | `16` | 16 = RGB565, 8 = RGB332 (half the RAM, colour banding) |
| `FAST_SPI` | `True` | Display link at 75 MHz (19.5 ms per frame) instead of 24 MHz |
| `PET_SKIN` | `"robot"` | Pet on the shared boot splash shown before the deck starts |
| `MEM_LOG_S` | `0` | Debugging: every N seconds print `mem <free> largest <bytes>` (free heap, largest allocatable block). The bridge logs it with `VERBOSE`. Each sample briefly stalls the loop. `0` = off |

## Computer (`settings.py`)

| Option | Default | What it does |
|---|---|---|
| `BACKEND` | `None` | `"herdr-app"`, `"herdr"`, `"cmux-app"` or `"cmux-tui"`. `None` = the multiplexer the bridge runs in, else the herdr app when herdr-core's default socket exists, else on Linux herdr (if `~/.config/herdr/herdr.sock` exists), then cmux-tui; on macOS the cmux app, or herdr when cmux isn't installed. The app's **Mode** menu wins over this |
| `SESSION` | `None` | herdr app, herdr or cmux-tui session. `None` = the one the bridge runs in, else `$HC_SESSION` / `$HERDR_SESSION` / `$CMUX_TUI_SESSION`, else `default` (cmux-tui: `main`). The app's **Mode > Session** wins over this |
| `SOCKET` | `None` | Multiplexer socket path. `None` = cmux app: `$CMUX_SOCKET_PATH`, else `~/.local/state/cmux/cmux.sock`; herdr app, herdr and cmux-tui: the socket of `SESSION` |
| `PORT` | `None` | Serial port. `None` = first USB device with vendor id 2e8a. `make deck PORT=...` / `--port` override it |
| `CONTEXT_MAX_AGE_H` | `6` | Ignore Feed activity older than this many hours when showing context (cmux app). `0` = no limit |
| `PROMPTS` | `3` | How many of your latest prompts per workspace to send |
| `CONTEXT` | `True` | Send prompts, replies and the current tool to the deck. `False` = titles, status and decisions only (`--no-context`) |
| `SHOW_MODEL` | `True` | Show the model (`opus-5.5`, `auto`) next to the agent. cmux doesn't report it, so the bridge reads it from the agent's own session log (omp, pi, Claude Code; `host/models.py`). If an agent changes its log format, the model just isn't shown |
| `HIDE_WORKSPACES` | `[]` | Workspace titles (or substrings, case-insensitive) to leave off the deck |
| `LOCK_SYNC` | `True` | While your computer's screen is locked, send the deck only counts (no names or text); the deck shows a lock screen and ignores its buttons, and the bridge refuses answers. macOS, and Linux desktops that report their lock to logind. [Using the deck](using.md#when-you-lock-your-computer) |
| `STALE_WORKING_S` | `20` | A tab whose agent keeps re-sending "working" (omp) and then goes quiet this long counts as done. Agents that report once per turn (OpenCode) aren't affected |
| `MAX_SCREENS` | `8` | At most this many screens: one per agent tab |
| `MAX_DECISIONS` | `3` | Decisions shown per tab; the deck answers the first unanswered one |
| `RESEND_S` | `3.0` | Seconds between snapshots when nothing changes (heartbeat). Keep it well under the deck's `HOST_TIMEOUT_S` |
| `VERBOSE` | `False` | Log every snapshot and the deck's own output (`-v`) |

From a checkout, `uv run python host/bridge.py --dump --pretty` prints the snapshots with no
board attached, which shows exactly what the deck would get.

With the herdr app, herdr and cmux-tui, agents ask the bridge for approvals over its own socket,
`$XDG_RUNTIME_DIR/agent-deck/deck.sock` (else `~/.local/state/agent-deck/run/deck.sock`).
`AGENT_DECK_SOCKET` overrides the path for the bridge, the Claude hook and the OpenCode plugin
alike. Its directory must be yours and closed to others (0700); otherwise nothing connects.
On macOS it is `~/.local/state/agent-deck/run/deck.sock`.
