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
