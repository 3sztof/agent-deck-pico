# Setup

1. Flash the firmware once: hold BOOTSEL on the Pico while plugging it in, then `make firmware flash` (Pimoroni MicroPython v1.29.0-2 for the Pico 2 W). Install the host tools first with `make setup` (needs [uv](https://docs.astral.sh/uv/)).
2. Put the deck on the board: `make deploy`
3. Hook your agents into cmux, with the cmux app running: `make cmux-setup`. It runs `cmux hooks <agent> install --yes` for every agent on your PATH (it's safe to run again) and prints a table:

   | agent | on PATH | hooks | on the deck |
   |---|---|---|---|
   | claude | yes | wrapper | approve + status |
   | opencode | yes | installed | approve + status |
   | pi | yes | wrapper | status + context (no approvals) |
   | codex | yes | installed | status + context (no approvals) |
   | omp | yes | installed | status only (lifecycle hooks) |

   `make cmux-check` prints the table again without installing anything.
4. **Restart any agent that was already running.** Agents load hooks at startup, so an OpenCode started before step 3 never reports to cmux.
5. Run the bridge on the Mac. Either install the menu bar app (`make tray-install`, see [the menu bar app guide](../tray/README.md)), which runs it for you and starts at login, or run it in a terminal with `make deck` (Ctrl-C stops it). Don't run both: they compete for the board's port. The bridge finds the board by its USB vendor id; override it with `make deck PORT=/dev/cu.usbmodem101`.

The bridge holds the serial port. Stop it (quit the menu bar app, or Ctrl-C `make deck`) before `make deploy`, `make shot` or `make repl`; the menu bar app's own board install pauses it for you.

## cmux socket access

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

## Which agents work

| Agent, running on the Mac in a cmux terminal | Hooks come from | On the deck |
|---|---|---|
| Claude Code | cmux wrapper (Settings > Claude Code integration) | approve / deny, questions, plans, status |
| OpenCode | `cmux hooks opencode install` (`~/.config/opencode/plugins/cmux/`) | approve / deny, questions, status; your prompt, the running tool and its reply with the optional [`opencode/`](../opencode/README.md) reporter |
| Gemini, Cursor, Copilot, Grok, Kiro, CodeBuddy, Factory, Qoder | `cmux hooks <agent> install` | approve / deny, status [INFERENCE: not tested here] |
| Pi | cmux wrapper | status, your prompt, its reply; no approvals (cmux treats them as telemetry) |
| Codex | `cmux hooks codex install` | same as Pi |
| omp | `cmux hooks omp install` | status pill only (lifecycle hooks) |
| Anything in a container, VM or plain `ssh` | none: the hooks can't reach the Mac's cmux socket | not shown |

To get a container session on the deck, run the agent itself on the Mac and keep builds and tests in the container. `cmux ssh` relays Claude Code's hooks from remote hosts (cmux docs); not tested with the deck.

## Linux with herdr or cmux-tui

On Linux the bridge works with [herdr](https://herdr.dev) (Omarchy's agent multiplexer) or
[cmux-tui](https://cmux.com), the terminal version of cmux. It uses the one it runs in;
outside both it picks herdr when `~/.config/herdr/herdr.sock` exists (Omarchy starts the
herdr server at login), else cmux-tui when `$XDG_RUNTIME_DIR/cmux-tui-<uid>/` exists. Set
`BACKEND` in `host/settings.py` to force one, and `SESSION` for a named session (default:
herdr's default session, cmux-tui's `main`). No socket password: both sockets are private to
your user.

1. **Serial port.** On Arch the board's `/dev/ttyACM*` belongs to group `uucp`. Add yourself
   once and log in again: `sudo usermod -aG uucp $USER`.
2. **Flash and deploy** as above. `make flash` copies to `BOOT_VOLUME`, which defaults to the
   macOS path. Pass the mount point, for example `make flash BOOT_VOLUME=/run/media/$USER/RP2350`.
3. **Approvals.** herdr and cmux-tui see when an agent waits for approval but can't answer
   it, so the agents ask the bridge directly over `$XDG_RUNTIME_DIR/agent-deck/deck.sock`:
   - Claude Code: `make claude-hook` prints a hooks block. Merge it into
     `~/.claude/settings.json` and restart Claude. The same hook sends your prompt, the
     running tool and Claude's last reply to the deck.
   - OpenCode: load the [`opencode/`](../opencode/README.md) plugin. It answers permission
     prompts and choice questions, and reports state and activity per pane.

   Whatever answers first wins. When you answer in the terminal, the request leaves the deck.
   With no board connected, or after 110 s (Claude) / 120 s (OpenCode), the agent asks in its
   terminal as usual.
4. **Status on herdr.** herdr detects Claude, OpenCode, Codex and others by itself. Its own
   integrations (`herdr integration install claude`, `... opencode`) make the status exact;
   they work next to the agent-deck hook and plugin.
5. **Run the bridge**: `make deck`, or the tray app (`make tray-install`). The tray app needs
   the system's `libayatana-appindicator` (Omarchy has it) and shows in the panel's tray. It
   starts at login through `~/.config/autostart/` and appears in the app launcher. The setup
   guide window also needs Tk (`sudo pacman -S tk`).
   Pick the multiplexer in the tray's **Mode** menu: Automatic, herdr or cmux-tui (the app
   restarts). From a terminal: `agent-deck mode herdr`, `agent-deck mode auto`. Automatic
   prefers herdr; set the mode by hand if you run your agents in cmux-tui.
6. `make herdr-check [HERDR_SESSION=name]` or `make tui-check [TUI_SESSION=name]` shows the
   session, its agents and whether the agent-deck hook and plugin are set up.

| Agent, in a herdr pane or cmux-tui terminal | On the deck |
|---|---|
| Claude Code (with `make claude-hook`) | approve / deny, questions, plans, status, context |
| OpenCode (with the `opencode/` plugin) | approve / deny, choice questions, status, context |
| Codex, Pi, omp, others the multiplexer knows | status only (working, needs you, your turn) |

Without the agent-deck hook or plugin, an agent still shows its status, and "needs you"
when it waits for approval. You then answer in the terminal; on herdr the deck's "open"
button jumps there. On herdr each agent pane is its own deck screen; "your turn" clears once
you look at the pane in herdr.

## What works in each mode

| | cmux app (macOS) | herdr (Linux, macOS) | cmux-tui (Linux) |
|---|---|---|---|
| Status, "needs you", "your turn" | yes | yes | yes |
| Approve / deny, questions | most agents, through cmux's hooks | Claude Code and OpenCode, through the agent-deck hook and plugin | same as herdr |
| Plans (Claude Code) | yes | yes | yes |
| Your prompt, the running tool, the last reply | Claude Code, OpenCode (with `opencode/`), Pi, Codex | Claude Code, OpenCode | Claude Code, OpenCode |
| Model name | yes | yes | yes |
| "open" button | selects the tab and raises the cmux window | switches the herdr window to the pane | **no visible effect**: cmux-tui moves its session focus, but an attached cmux-tui window keeps showing what it showed |
| "your turn" clears when | you look at the tab in cmux | you look at the pane in herdr | you read the tab's notification in cmux-tui |
| Setup | socket password (setup guide) | none | none |

The cmux-tui "open" gap is in cmux-tui 0.1.0 (`7a0b00e`): its API has no operation that moves
an attached window ([kb](kb/cmux.md#linux-host-with-cmux-tui-2026-11-29)). The deck still
shows "OPENED". Switch to the tab in cmux-tui yourself.
