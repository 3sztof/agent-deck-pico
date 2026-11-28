# agent-deck

A small USB screen on your desk for the coding agents running in [cmux](https://cmux.com) on
your Mac. It shows what every agent is doing, lights up when one needs you or has finished, and
lets you allow, deny or answer an agent's request with its four buttons, without switching
windows.

<p align="center">
  <img src="docs/demo/agent-deck.gif" width="286" alt="agent-deck: overview, a working tab, an
  agent's reply, allowing a request by holding Y, a question, then a finished agent with the LED
  breathing green">
</p>

<p align="center"><sub>Recorded from the board's framebuffer on made-up data (<code>make demo</code>);
the buttons and the LED are drawn around it from what the deck pressed and commanded.</sub></p>

It shows an overview plus one screen per agent tab (status, which agent, your last prompt, the
agent's last reply). A workspace with several agent tabs gets one screen per tab, headed by the
workspace name and the tab title (`tab 1/2`); the overview groups those tabs under their
workspace.

## What you need

- A [Raspberry Pi Pico 2 W](https://www.raspberrypi.com/products/raspberry-pi-pico-2/) with a
  [Pimoroni Pico Display Pack 2.0](https://shop.pimoroni.com/products/pico-display-pack-2-0)
  (320x240 screen, four buttons, RGB LED), and a USB cable. No Wi-Fi is used.
- A Mac with [cmux](https://cmux.com) and your agents running in cmux terminals.
- [uv](https://docs.astral.sh/uv/) for the host tools; Node.js only to run the optional
  OpenCode reporter's tests.

Quick start: `make setup`, flash the firmware, `make deploy`, `make cmux-setup`, then
`make tray-install` for the menu bar app. Details in [Setup](#setup).

## Using the deck

<table>
  <tr>
    <td align="center"><img src="docs/demo/overview.png" width="200" alt="Overview"><br><sub>Overview</sub></td>
    <td align="center"><img src="docs/demo/working.png" width="200" alt="A working tab"><br><sub>Working: your prompt, the tool now</sub></td>
    <td align="center"><img src="docs/demo/idle-reply.png" width="200" alt="An idle tab"><br><sub>Idle: the agent's last reply</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/request.png" width="200" alt="A permission request"><br><sub>Request: hold Y to allow</sub></td>
    <td align="center"><img src="docs/demo/question.png" width="200" alt="A question"><br><sub>Question: X next, Y pick</sub></td>
    <td align="center"><img src="docs/demo/done-card.png" width="200" alt="DONE card"><br><sub>Finished: DONE card, LED breathes green</sub></td>
  </tr>
</table>

The deck has an **overview** and one **tab screen** per agent tab. The overview lists the tabs that are doing something, most urgent workspace first, each with its state, agent, model and either the current tool or how long ago it changed ("for 4m" while working, "2m ago" once done). Idle tabs fold into one line at the bottom ("3 idle: ..."); they still get a screen.

### Buttons (portrait, `NAV_BUTTONS = "bottom"`)

```
        X                   Y
   +-----------------------------+
   |  deny / next option         |  hold: allow, approve plan
   |  or: open tab in cmux       |  tap: pick answer
   |                             |  or: scroll the reply
   |                             |
   |  home / jump        next    |  hold B: back
   +-----------------------------+
        A                   B
```

| Button | Overview | Tab screen, nothing to answer | Tab screen with a request |
|---|---|---|---|
| **A** | jump to the tab that needs you most | home (overview) | home (overview) |
| **B** | next screen (hold: back, repeats) | next screen (hold: back) | next screen (hold: back) |
| **X** | - | open this tab in cmux | deny / deny plan / move to the next answer |
| **Y** | - | scroll the agent's last reply (wraps to the top) | **hold** 0.6 s: allow once / approve plan; tap: pick or tick an answer |

"Needs you most" means, in order: a request or an agent waiting in its terminal, an unseen failure, an unseen finish, a failure, a working tab, a finish. The hints on screen follow the buttons: `A home` / `A jump` and `next B` by the bottom pair, the action chips by the top pair. `NAV_BUTTONS = "top"` swaps the pairs.

**Open in cmux** (X) selects the workspace, focuses the tab, flashes it and brings cmux to the front. The deck shows OPENED, or NOT OPENED with cmux's error. Use it for agents the deck can't answer (Codex, pi, "answer in the terminal") and to read a finished turn in full. The bridge only opens tabs from its last snapshot.

### States

| Chip | Meaning | LED |
|---|---|---|
| NEEDS YOU | a request on the deck, or the agent waits for you in its terminal | amber (blinks under 20 s left) |
| FAILED | the run failed (OpenCode, needs the optional reporter) | red until you look |
| YOUR TURN | the agent finished a task and waits for your next prompt | green, breathing slowly, until you look |
| WORKING | the agent is running | dim blue |
| NO STATUS | the OpenCode reporter for a busy session stopped; the real state is unknown | - |
| IDLE | nothing running | off |

The LED shows the most urgent colour across all tabs. With the bridge gone (after it had connected once) it blinks red slowly. "Until you look" means any button press, or looking at the tab in cmux (reading or dismissing its notification, or being in the tab when it finishes).

When an agent finishes, its tab shows YOUR TURN and a DONE card pops up (FAILED for a failed run). The deck jumps to that tab only if you're on the overview or haven't pressed a button for `DONE_JUMP_IDLE_S` (30 s), so it doesn't pull you off a screen you're reading. A request on screen is never covered by the card or the jump.

The screen dims after `DIM_AFTER_S` (5 min) without a press, unless a request or a waiting agent is on the deck. A new request, a finish or a new wait wakes it.

### How the bridge decides

omp sends no "finished" event, so the bridge counts an omp tab as done after `STALE_WORKING_S` (20 s) without a fresh "working" report. OpenCode reports "working" once per turn and stays WORKING until it reports idle. A subagent still running after the main turn ends isn't visible through cmux alone; load the optional reporter in [`opencode/`](opencode/README.md) to keep such tabs WORKING (it also provides FAILED and NO STATUS). The reporter is also how OpenCode tabs show your prompt, the running tool and the agent's reply: cmux's OpenCode plugin doesn't send tools or replies to the Feed. Quitting an agent removes its tab from the deck: cmux reports nothing on exit, so the bridge checks whether the agent's process is still running.

### Replies

An answer first shows SENDING. Only cmux's explicit delivery confirmation produces
ALLOWED / DENIED / SENT. A rejection shows FAILED; an ambiguous result or a 10-second
acknowledgement timeout shows UNKNOWN and asks you to check cmux. Unknown replies are not
automatically retried. Delivery confirms cmux accepted the reply, not that the agent acted on it.

USB snapshots are capped at 6,144 bytes. The bridge removes optional context first, then
leaves whole excess decisions in cmux; the deck shows how many requests remain there.
Question replies use option indices, not the ASCII display labels. Deploy the device and
restart the bridge together when upgrading from the older label-based protocol.

The screenshots and the GIF are in `docs/demo/`; `make demo` re-records them from your board (see Development).

## Setup

1. Flash the firmware once: hold BOOTSEL on the Pico while plugging it in, then `make firmware flash` (Pimoroni MicroPython v1.29.0-2 for the Pico 2 W). Install the host tools first with `make setup` (needs [uv](https://docs.astral.sh/uv/)).
2. Put the deck on the board: `make deploy`
3. Hook your agents into cmux, with the cmux app running: `make cmux-setup`. It runs `cmux hooks <agent> install --yes` for every agent on your PATH (it's safe to run again) and prints a table:

   ```
   agent      on-PATH  hooks          deck
   claude     yes      wrapper        approve + status
   opencode   yes      installed      approve + status
   pi         yes      wrapper        status + context (no approvals)
   codex      yes      installed      status + context (no approvals)
   omp        yes      installed      status only (lifecycle hooks)
   ```

   `make cmux-check` prints the table again without installing anything.
4. **Restart any agent that was already running.** Agents load hooks at startup, so an OpenCode started before step 3 never reports to cmux.
5. Run the bridge on the Mac. Either install the menu bar app (`make tray-install`, see [Menu bar app](#menu-bar-app)), which runs it for you and starts at login, or run it in a terminal with `make deck` (Ctrl-C stops it). Don't run both: they compete for the board's port. The bridge finds the board by its USB vendor id; override it with `make deck PORT=/dev/cu.usbmodem101`.

The bridge holds the serial port. Stop it (quit the menu bar app, or Ctrl-C `make deck`) before `make deploy`, `make shot` or `make repl`; the menu bar app's own board install pauses it for you.

### cmux socket access

cmux only lets programs talk to its control socket when its **Socket control mode** allows
them (Settings > Automation). The default, **cmux processes only**, works for `make deck` run
in a cmux terminal. Anything started outside cmux (a menu bar app, a LaunchAgent, a terminal
in another app) needs **password** mode:

1. Open cmux **Settings > Automation** (`cmux settings automation`).
2. Set **Socket control mode** to **password** and type a new password into **Socket
   password**. Use one you don't use anywhere else; never paste it into a chat or a file in a
   repo.
3. Store the same password for the bridge in the macOS Keychain. This prompts for it, so it
   never lands in your shell history:

   ```sh
   security add-generic-password -U -s agent-deck -a cmux-socket -w
   ```

4. Check: `cmux socket-status --json` shows `"effective_mode" : "password"`, and the bridge
   log shows snapshots, not `cmux socket password: ERROR: Invalid password`.

The bridge looks for the password in `$CMUX_SOCKET_PASSWORD`, then the file named by
`$CMUX_SOCKET_PASSWORD_FILE`, then that Keychain item. It sends it as the first line of each
socket connection (`auth <password>`, the same as the `cmux` CLI) and never logs it. cmux's own
CLI and your agents' hooks keep working in password mode: the CLI uses the password saved in
Settings.

What the password protects: any program that knows it can do everything the `cmux` CLI can,
including typing into terminals and answering agent requests. The deck itself still only
sends allow-once, deny, plan-with-manual-edits, listed answers and "open tab".

To go back: set Socket control mode to **cmux processes only**, and delete the Keychain item
with `security delete-generic-password -s agent-deck -a cmux-socket`.

### Which agents work

| Agent, running on the Mac in a cmux terminal | Hooks come from | On the deck |
|---|---|---|
| Claude Code | cmux wrapper (Settings > Claude Code integration) | approve / deny, questions, plans, status |
| OpenCode | `cmux hooks opencode install` (`~/.config/opencode/plugins/cmux/`) | approve / deny, questions, status; your prompt, the running tool and its reply with the optional [`opencode/`](opencode/README.md) reporter |
| Gemini, Cursor, Copilot, Grok, Kiro, CodeBuddy, Factory, Qoder | `cmux hooks <agent> install` | approve / deny, status [INFERENCE: not tested here] |
| Pi | cmux wrapper | status, your prompt, its reply; no approvals (cmux treats them as telemetry) |
| Codex | `cmux hooks codex install` | same as Pi |
| omp | `cmux hooks omp install` | status pill only (lifecycle hooks) |
| Anything in a container, VM or plain `ssh` | none: the hooks can't reach the Mac's cmux socket | not shown |

To get a container session on the deck, run the agent itself on the Mac and keep builds and tests in the container. `cmux ssh` relays Claude Code's hooks from remote hosts (cmux docs); not tested with the deck.

## Menu bar app

`tray/` is a macOS menu bar app that runs the bridge for you (no terminal), starts at login,
lists your agents in the menu (click one to open its tab in cmux), shows their state as a
coloured dot, and installs or updates the deck's code on the board. It needs cmux's socket in
password mode, because cmux didn't start it; its setup guide walks you through that. Install:
`make tray-install`. Guide, menu and commands: [`tray/README.md`](tray/README.md).

## How it connects

There is no cmux plugin. `host/bridge.py` is a normal process that talks to the cmux app over its local control socket, the same one the `cmux` CLI uses:

```mermaid
flowchart LR
  A[Claude Code / OpenCode / ...] -->|cmux hooks| C[cmux Feed]
  C -->|socket: snapshot, feed.list, events.stream| B[bridge.py]
  B -->|JSON lines over USB serial| D[agent-deck]
  D -->|button: allow / deny / answer| B
  B -->|feed.permission.reply / question / exit_plan| C
  D -->|button: open tab| B
  B -->|workspace.select / surface.focus / trigger_flash| C
  C -->|hook returns the decision| A
```

cmux waits at most 120 s for an answer. After that the agent asks in its own terminal, and the deck shows the countdown. API details and measurements: [`docs/kb/cmux.md`](docs/kb/cmux.md).

What the deck can send is fixed in the bridge on purpose: permission **once** or **deny**, plan **manual** (approve, edits still ask) or **deny**, and question answers from the listed options only. It never sends "always", "all tools", "bypass" or auto-accept modes. The bridge also checks that the request is still pending and the answer is one of the options.

## Configuration

Two files, both committed (no secrets). Every option is optional; the defaults are shown.

### Board: `device/config.py` (needs `make deploy` after a change)

| Option | Default | What it does |
|---|---|---|
| `THEME` | `"hoodie"` | `hoodie` (hooded hacker, Matrix rain with cyan/magenta/amber glyphs), `crt` (amber terminal robot, scanlines), `daemon` (horned daemon, synthwave grid), `glitch` (invader ghost, RGB split, static) |
| `BIG_TEXT` | `True` | Replies, prompts, requests and answers in the 8x16 font (~30 characters per line). `False` = 6x12 (~38 per line, more fits). Labels and chips are always 6x12 |
| `ANIMATE` | `True` | Animate the background and the pet. `False` = redraw only on changes; countdowns still tick each second |
| `FPS` | `60` | Background frames per second. Only cells the UI doesn't cover are redrawn (1-3 ms) plus the 19.5 ms push, so 45-50 fps is the real ceiling |
| `PET_FPS` | `4` | Pet animation (walk, blink, decor) |
| `BOOT_SCREEN` | `True` | Show the theme's boot log while waiting for the first message from the host |
| `BOOT_MIN_MS` | `1500` | Minimum time the boot screen stays up |
| `SHOW_CONTEXT` | `True` | Show what led to a decision (agent's last message) and, per workspace, your last prompt and the agent's last reply. The bridge's `CONTEXT` must also be on |
| `SHOW_IDLE_WORKSPACES` | `True` | List agent tabs with nothing running and nothing to answer |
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
| `BACKLIGHT` | `0.8` | Screen brightness, 0.0 - 1.0 |
| `DIM_AFTER_S` | `300` | Dim after this many seconds without a press (0 = never). Never while a request or a waiting agent is on the deck; presses, new requests, finishes and new waits wake it |
| `DIM_LEVEL` | `0.25` | Brightness while dimmed |
| `LED` | `True` | RGB LED, most urgent first: amber request / waiting agent (blinks under 20 s left), red unseen failure, green unseen finish (breathing), dim blue working, slow red blink bridge gone. `False` = always off |
| `LED_WORKING` | `True` | Dim blue while agents work and nothing needs you |
| `LED_HOST_LOST` | `True` | Slow red blink when the bridge stops (only after it connected once) |
| `DONE_BREATHE_MS` | `3000` | An unseen finish breathes (dims to ~12 % and back) with this period. `0` = steady green |
| `LED_BRIGHTNESS` | `40` | 0 - 255 |
| `MOUNT` | `"portrait"` | Physical orientation (`lib/hardware.py` ORIENTATIONS); moves the screen and the button roles together |
| `NAV_BUTTONS` | `"bottom"` | Which button pair navigates (left: home / jump, right: next, hold for back; the screen dots row sits next to it); the other pair answers, opens the tab in cmux and scrolls |
| `COLOR_DEPTH` | `16` | 16 = RGB565, 8 = RGB332 (half the RAM, colour banding) |
| `FAST_SPI` | `True` | Display link at 75 MHz (19.5 ms per frame) instead of 24 MHz |
| `PET_SKIN` | `"robot"` | Pet on the shared boot splash shown before the deck starts |

### Mac: `host/settings.py` (read when `make deck` starts)

| Option | Default | What it does |
|---|---|---|
| `SOCKET` | `None` | cmux socket path. `None` = `$CMUX_SOCKET_PATH`, else `~/.local/state/cmux/cmux.sock` |
| `PORT` | `None` | Serial port. `None` = first USB device with vendor id 2e8a. `make deck PORT=...` / `--port` override it |
| `CONTEXT` | `True` | Send prompts, replies and the current tool to the deck. `False` = titles, status and decisions only (`--no-context`) |
| `SHOW_MODEL` | `True` | Show the model (`opus-5.5`, `auto`) next to the agent. cmux doesn't report it, so the bridge reads it from the agent's own session log (omp, pi, Claude Code; `host/models.py`). If an agent changes its log format, the model just isn't shown |
| `HIDE_WORKSPACES` | `[]` | Workspace titles (or substrings, case-insensitive) to leave off the deck |
| `STALE_WORKING_S` | `20` | A tab whose agent keeps re-sending "working" (omp) and then goes quiet this long counts as done. Agents that report once per turn (OpenCode) aren't affected |
| `MAX_SCREENS` | `8` | At most this many screens: one per agent tab |
| `MAX_DECISIONS` | `3` | Decisions shown per tab; the deck answers the first unanswered one |
| `RESEND_S` | `3.0` | Seconds between snapshots when nothing changes (heartbeat). Keep it well under the deck's `HOST_TIMEOUT_S` |
| `VERBOSE` | `False` | Log every snapshot and the deck's own output (`-v`) |

`uv run python host/bridge.py --dump --pretty` prints the snapshots with no board attached, which shows exactly what the deck would get.

## Development

```sh
make setup                                             # host tools into .venv
make hooks                                             # secret / PII scans before every commit
make check                                             # ruff + mpy-cross for all device code
make test                                              # host tests: bridge, device state, reporter, tray
make shot PAGE=Ask                                     # build/shots/Ask.png (needs the board, bridge stopped)
uv run --group dev python tools/dev.py run \
    tools/deck-device/completion_test.py               # completion + LED regression checks
uv run --group dev python tools/dev.py shot Agents \
    --setup "app.page('Multi', theme_name='glitch')"   # any screen, any theme
make demo                                              # docs/demo/ stills + GIF, made-up data
make live                                              # restore the deck after shots/tests
```

Screens for `PAGE`: `Agents`, `Ask`, `Question`, `Multi`, `Plan`, `Busy`, `Done`, `Failed`, `Idle`, `Boot`, `NoHost`; sample data is in `tools/deck-device/app.py`. For service mode, use `--raw --setup "app.page('Agents'); m.service()"`.

### Devcontainer and commits

`.devcontainer/` has Python, uv, Node, gh, OpenCode, gitleaks and pre-commit, for editing,
testing and committing. The board stays on the Mac: Docker Desktop can't pass USB devices
through, so flashing, deploying, shots and the bridge run on the host.

Every commit runs `.pre-commit-config.yaml`: gitleaks and detect-secrets for credentials, and
`tools/pii_check.py` for personal data (home-directory paths, email addresses, and the words in
your local, gitignored `.pii-denylist`: put your workspace names, employer and aliases there).
`make hooks` installs them in a clone (the devcontainer does it on create); `make scan` runs them
over every file. Use made-up names in sample data and tests.

Commits are GPG-signed. In the devcontainer, VS Code forwards your host's gpg-agent, so the
secret key never enters the container; the setup script imports your public key from GitHub.

| Path | Purpose |
|---|---|
| `device/main.py` | Screens, buttons, LED |
| `device/deck_state.py` | Completion, reply, button-hold, LED and "most urgent" logic; tested on the host (`host/test_device_state.py`) |
| `device/theme.py` | The four themes: colour roles, pixel-art pet and moods, backdrops, boot / service / no-host screens |
| `device/gfx.py` | Raster drawing: sprites, text, bars, Matrix rain, synthwave grid, glitch effects |
| `device/glyphs.py` | Spleen 6x12 and 8x16 pixel fonts (BSD 2-Clause), generated by `tools/bdf2py.py` |
| `device/link.py` | USB serial JSON lines |
| `lib/` | Device library shared with the boot splash: hardware pins and orientation, UI helpers, the pet, fonts |
| `host/bridge.py` | cmux <-> board: snapshots, replies, open-in-cmux, socket password |
| `host/tabs.py` | Per-tab state from cmux events, hook sessions and reporter files |
| `host/deviceset.py` | The board's file set and code version (shared by `make deploy` and the menu bar app) |
| `tray/` | Menu bar app (its own uv package) |
| `opencode/` | Optional OpenCode execution reporter |
| `tools/dev.py`, `tools/device/`, `tools/deck-device/` | Device tooling: quiet boot, screenshots, device scripts |
| `docs/kb/` | Measured findings (cmux, display, memory, workflow); read before changing an area |
| `docs/vendor/` | Pimoroni and MicroPython reference docs (API source of truth) |

### Fonts

Text uses the [Spleen](https://github.com/fcambus/spleen) pixel fonts by Frederic Cambus
(BSD 2-Clause, notice in `device/glyphs.py`): 6x12 for labels and hints, 8x16 for anything
you read. `gfx.text` draws them with a viper blitter straight into the framebuffer, because
the firmware's own fonts are either small (bitmap6 / bitmap8) or blocky when scaled. Big
headings and cards (scale 3+) still use bitmap8 scaled up. To regenerate or change a size,
see the docstring in `tools/bdf2py.py`. Spleen is fixed-width ASCII; the bridge already folds
text to ASCII.

## License

MIT, see [`LICENSE`](LICENSE). Third-party parts keep their own licenses: the Spleen pixel
fonts (BSD 2-Clause, notice in `device/glyphs.py`), Roboto (`lib/fonts/OFL.txt`), and the
Pimoroni and MicroPython reference docs in `docs/vendor/` and `examples/vendor/` (MIT, from
their upstream repos).
