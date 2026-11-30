# Setup details

The [README](../README.md#get-started) covers installing the app and its setup guide. This
page explains what each step does, so you can check it or do it by hand. Working from a
checkout with `make`: [Development](development.md#working-from-a-checkout).

## The board

**Flash firmware** (the guide, or **Board > Flash firmware** in the menu, or `agent-deck flash`)
downloads Pimoroni MicroPython `v1.29.0-2` for the Pico 2 W from Pimoroni's GitHub release and
checks its SHA-256 before using it. It then waits up to two minutes for the board's `RP2350`
drive. That drive appears when you hold **BOOTSEL** while plugging the board in: at
`/Volumes/RP2350` on macOS, `/run/media/$USER/RP2350` or `/media/$USER/RP2350` on Linux. The
app copies the file onto the drive and the board restarts into MicroPython. By hand: download
the `.uf2` and drag it onto the drive.

**Install the deck** (or **Board > Install / Update / Reinstall agent-deck on the board**, or
`agent-deck board`) copies the deck's code, shipped inside the app, to the board. It pauses
the app's own connection to the board, stops the running deck, copies the files and restarts
the board. This takes about a minute, and the screen shows a still frame meanwhile. Your
board settings (`~/.config/agent-deck/config.py`) go on with it.

The app finds the board by its USB vendor id (2e8a). If the menu says "connected, no deck on
it", the board runs MicroPython but not the deck: install it.

## cmux socket access

cmux only lets programs talk to its control socket when its **Socket control mode** allows
them (Settings > Automation). The default, **cmux processes only**, covers programs started in
a cmux terminal. The app starts at login, outside cmux, so it needs **password** mode. The
setup guide walks you through it:

1. Open cmux **Settings > Automation** (the guide's button, or `cmux settings automation`).
2. Set **Socket control mode** to **password** and type a new password into **Socket
   password**. Use one you don't use anywhere else; never paste it into a chat or a file in a
   repo.
3. Type the same password into the guide and press **Save**. The guide tries it against cmux
   and only then stores it in the macOS Keychain (service `agent-deck`, account
   `cmux-socket`). By hand, this prompts for it, so it never lands in your shell history:

   ```sh
   security add-generic-password -U -s agent-deck -a cmux-socket -w
   ```

4. Check: `cmux socket-status --json` shows `"effective_mode" : "password"`, and
   `agent-deck doctor` shows the password step as ok.

The bridge looks for the password in `$CMUX_SOCKET_PASSWORD`, then the file named by
`$CMUX_SOCKET_PASSWORD_FILE`, then that Keychain item. It sends it as the first line of each
socket connection (`auth <password>`, the same as the `cmux` CLI) and never logs it. cmux's own
CLI and your agents' hooks keep working in password mode: the CLI uses the password saved in
Settings.

What the password protects: any program that knows it can do everything the `cmux` CLI can,
including typing into terminals and answering agent requests. The deck itself still only
sends allow-once, deny, plan-with-manual-edits, listed answers and "open tab".

To go back: set Socket control mode to **cmux processes only**, and press **Forget password**
in the guide (or `security delete-generic-password -s agent-deck -a cmux-socket`).

## cmux hooks

cmux learns what each agent does from hooks the agent loads when it starts. **Install cmux
hooks** in the guide (or `agent-deck connect cmux`) runs `cmux hooks setup --yes`, which
installs them for every supported agent on your PATH; running it again is safe. Claude Code
and Pi need nothing: cmux's wrappers add their hooks when you start them in a cmux terminal.
Restart agents that were already running.

## Which agents work with the cmux app

| Agent, running on the Mac in a cmux terminal | Hooks come from | On the deck |
|---|---|---|
| Claude Code | cmux wrapper (Settings > Claude Code integration) | approve / deny, questions, plans, status |
| OpenCode | `cmux hooks opencode install` (`~/.config/opencode/plugins/cmux/`) | approve / deny, questions, status; your prompt, the running tool and its reply with the agent-deck plugin (**Connect OpenCode**, [details](../opencode/README.md)) |
| Gemini, Cursor, Copilot, Grok, Kiro, CodeBuddy, Factory, Qoder | `cmux hooks <agent> install` | approve / deny, status [INFERENCE: not tested here] |
| Pi | cmux wrapper | status, your prompt, its reply; no approvals (cmux treats them as telemetry) |
| Codex | `cmux hooks codex install` | same as Pi |
| omp | `cmux hooks omp install` | status pill only (lifecycle hooks) |
| Anything in a container, VM or plain `ssh` | none: the hooks can't reach the Mac's cmux socket | not shown |

To get a container session on the deck, run the agent itself on the Mac and keep builds and tests in the container. `cmux ssh` relays Claude Code's hooks from remote hosts (cmux docs); not tested with the deck.

## herdr and cmux-tui

The app works with [herdr](https://herdr.dev) (Omarchy's agent multiplexer, also on macOS) and
cmux-tui (the terminal version of cmux, Linux). Neither has a password: their sockets are
private to your user. Pick one with **Mode** in the menu, and a named session with **Mode >
Session** (default: herdr's `default`, cmux-tui's `main`).

**Automatic** mode uses the multiplexer the app runs in. Outside one, on Linux it picks herdr
when `~/.config/herdr/herdr.sock` exists (Omarchy starts the herdr server at login), else
cmux-tui when `$XDG_RUNTIME_DIR/cmux-tui-<uid>/` exists. On macOS it picks the cmux app, or
herdr when cmux isn't installed. Set the mode by hand when you use cmux-tui on a machine that
also has herdr, or herdr on a Mac with cmux.

1. **Serial port (Linux).** The board's `/dev/ttyACM*` belongs to a group: `uucp` on Arch,
   `dialout` on Debian and Ubuntu. Add yourself once and log in again:
   `sudo usermod -aG uucp $USER`. The setup guide checks this.
2. **Approvals.** herdr and cmux-tui see when an agent waits for approval but can't answer
   it, so the agents ask the app directly over `$XDG_RUNTIME_DIR/agent-deck/deck.sock`
   (`~/.local/state/agent-deck/run/deck.sock` without `XDG_RUNTIME_DIR`, as on macOS):
   - **Connect Claude Code** (or `agent-deck connect claude`) copies the agent-deck hook into
     the app's data folder and adds it to `~/.claude/settings.json`. Your other hooks and
     settings stay, and a backup of the file is saved next to it first. The same hook sends
     your prompt, the running tool and Claude's last reply to the deck. Restart Claude.
   - **Connect OpenCode** (or `agent-deck connect opencode`) copies the agent-deck plugin to
     `~/.config/opencode/plugins/agent-deck/`, which OpenCode loads by itself. It answers
     permission prompts and choice questions, and reports state and activity per pane.
     Restart OpenCode.

   **Disconnect** in the guide (or `agent-deck disconnect claude|opencode`) removes exactly
   what was added. App updates refresh the installed copies. Whatever answers first wins:
   when you answer in the terminal, the request leaves the deck. With no board connected, or
   after 110 s (Claude) / 120 s (OpenCode), the agent asks in its terminal as usual.
3. **Status on herdr.** herdr detects Claude, OpenCode, Codex and others by itself. Its own
   integrations (`herdr integration install claude`, `... opencode`) make the status exact;
   they work next to the agent-deck hook and plugin.

| Agent, in a herdr pane or cmux-tui terminal | On the deck |
|---|---|
| Claude Code (connected) | approve / deny, questions, plans, status, context |
| OpenCode (connected) | approve / deny, choice questions, status, context |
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
| "open" button (X) | selects the tab and raises the cmux window | switches the herdr window to the pane | hidden: cmux-tui can't switch an attached window |
| "your turn" clears when | you look at the tab in cmux | you look at the pane in herdr | you read the tab's notification in cmux-tui |
| Setup | socket password, cmux hooks | Connect Claude Code / OpenCode | same as herdr |

The cmux-tui gap is in cmux-tui 0.1.0 (`7a0b00e`): its API has no operation that moves an
attached window ([kb](kb/cmux.md#linux-host-with-cmux-tui-2026-11-29)). So on cmux-tui the
deck shows no "open" button and the tray's agent rows are greyed out; switch tabs in cmux-tui
yourself.
