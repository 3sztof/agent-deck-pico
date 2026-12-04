# Setup details

The [README](../README.md#get-started) covers installing the app and its setup guide. This
page explains what each step does, so you can check it or do it by hand. Working from a
checkout with `make`: [Development](development.md#working-from-a-checkout).

## The board

The board is optional. Without one the app shows your agents in its menu bar icon and menu
(a status dot per session; click a row to open it), and requests are answered where the
agent runs, as when the deck is away. Plug a deck in at any time: it picks up the same
sessions within a few seconds.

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

## The herdr app, herdr and cmux-tui

The app works with three multiplexers that have no password (their sockets are private to
your user):

- **The herdr app** ([herdr](https://herdr.dev)'s desktop app, macOS and Linux), mode
  `herdr app`. Its terminals run in herdr-core; the app talks to it over
  `~/.local/state/herdr-core/default/default.sock`.
- **herdr**, the terminal multiplexer, mode `herdr (terminal)`, socket
  `~/.config/herdr/herdr.sock`.
- **cmux-tui**, the terminal version of cmux (Linux).

Pick one with **Mode** in the menu, and a named session with **Mode > Session** (default:
`default`; cmux-tui's is `main`).

**Automatic** mode uses the multiplexer the app runs in. Outside one, it picks the herdr app
when herdr-core's default socket exists, on macOS and Linux. Otherwise, on Linux it picks
herdr when `~/.config/herdr/herdr.sock` exists, else cmux-tui when
`$XDG_RUNTIME_DIR/cmux-tui-<uid>/` exists; on macOS the cmux app, or herdr when cmux isn't
installed. Set the mode by hand when you have more than one and want a different one.

1. **Serial port (Linux).** The board's `/dev/ttyACM*` belongs to a group: `uucp` on Arch,
   `dialout` on Debian and Ubuntu. Add yourself once and log in again:
   `sudo usermod -aG uucp $USER`. The setup guide checks this.
2. **Approvals.** These multiplexers see when an agent waits for approval but can't answer
   it, so the agents ask the app directly over `$XDG_RUNTIME_DIR/agent-deck/deck.sock`
   (`~/.local/state/agent-deck/run/deck.sock` without `XDG_RUNTIME_DIR`, as on macOS):
   - **Connect Claude Code** (or `agent-deck connect claude`) copies the agent-deck hook into
     the app's data folder and adds it to `~/.claude/settings.json`. Your other hooks and
     settings stay, and a backup of the file is saved next to it first. The same hook sends
     your prompt, the running tool and Claude's last reply to the deck. Restart Claude.
   - **Connect OpenCode** (or `agent-deck connect opencode`) copies the agent-deck plugin to
     `~/.config/opencode/plugins/agent-deck/`, which OpenCode loads by itself. It answers
     permission prompts and choice questions, and reports state and activity per terminal.
     Restart OpenCode.

   **Disconnect** in the guide (or `agent-deck disconnect claude|opencode`) removes exactly
   what was added. App updates refresh the installed copies. Whatever answers first wins:
   when you answer in the terminal, the request leaves the deck. With no board connected, or
   after 110 s (Claude) / 120 s (OpenCode), the agent asks in its terminal as usual.
3. **Status.** The herdr app shows the status each agent reports about itself (OpenCode does;
   others through herdr's integrations). The herdr terminal multiplexer detects Claude,
   OpenCode, Codex and others by itself; its integrations (`herdr integration install claude`,
   `... opencode`) make the status exact. Both work next to the agent-deck hook and plugin.

| Agent, in a herdr app, herdr or cmux-tui terminal | On the deck |
|---|---|
| Claude Code (connected) | approve / deny, questions, plans, status, context |
| OpenCode (connected) | approve / deny, choice questions, status, context |
| Codex, Pi, omp, others the multiplexer knows | status only (working, needs you, your turn) |

Without the agent-deck hook or plugin, an agent still shows its status, and "needs you"
when it waits for approval. You then answer in the terminal; on the herdr app and herdr the
deck's "open" button jumps there. Each agent terminal is its own deck screen; "your turn"
clears once you look at it in herdr.

## What works in each mode

T3 Code is planned, not built yet: its column is what the plan below would give.

| | herdr app (macOS, Linux) | herdr (Linux, macOS) | cmux app (macOS) | cmux-tui (Linux, macOS) | T3 Code (planned) |
|---|---|---|---|---|---|
| A deck screen is | an agent terminal | an agent pane | an agent tab | an agent tab | a thread |
| Status, "needs you", "your turn" | yes | yes | yes | yes | yes |
| Approve / deny (allow once) | Claude Code and OpenCode, through the agent-deck hook and plugin | same as the herdr app | most agents, through cmux's hooks | same as the herdr app | no: answer in T3 Code or on its phone app |
| Questions with listed answers | Claude Code and OpenCode | same as the herdr app | most agents | same as the herdr app | yes, every agent |
| Plans (Claude Code) | yes | yes | yes | yes | no: shown as "needs you" |
| Your prompt, the running tool, the last reply | Claude Code, OpenCode | Claude Code, OpenCode | Claude Code, OpenCode (with the plugin), Pi, Codex | Claude Code, OpenCode | every agent: your prompt and the last reply |
| Model name | yes | yes | yes | yes | yes |
| "open" button (X) | focuses the agent in the herdr window (`herdr-app do agent.focus`) | switches the herdr window to the pane | selects the tab and raises the cmux window | hidden: cmux-tui can't switch an attached window | hidden at first |
| "your turn" clears when | you look at the agent in herdr | you look at the pane in herdr | you look at the tab in cmux | you read the tab's notification in cmux-tui | the thread settles in T3 Code |
| Setup | Connect Claude Code / OpenCode | same as the herdr app | socket password, cmux hooks | same as the herdr app | approve Agent Deck once in T3 Code (see below) |

The cmux-tui gap is in cmux-tui 0.1.0 (`7a0b00e`): its API has no operation that moves an
attached window ([kb](kb/cmux.md#linux-host-with-cmux-tui-2026-11-29)). So on cmux-tui the
deck shows no "open" button and the tray's agent rows are greyed out; switch tabs in cmux-tui
yourself.

### T3 Code (planned)

[T3 Code](https://t3.codes) runs Claude Code, Codex, OpenCode, Cursor and others behind one
local server; its desktop, web and phone apps are clients of that server. The plan is to read
it over its MCP endpoint (`https://<host>/mcp`), the way its "outside agents" do: thread
status and its events feed for turns, approvals and questions. Checked against T3 Code's docs
and source (`pingdotgg/t3code`), 2026-11-30; nothing of it runs here yet.

- **Questions, yes.** The MCP tool `t3_pending_request` answers a pending question with its
  listed options, so the deck can too.
- **Approvals, no.** The same tool "cannot approve a permission request", and no MCP tool
  can. The only way is T3 Code's own client API (`runtime-request.respond`), which needs a
  session with the `orchestration:operate` scope. That scope also lets its holder run
  commands as your user, more than Agent Deck asks for anywhere else, so the deck shows a
  waiting approval as "needs you" and you answer it in T3 Code or on your phone.
- **Few approvals by default.** New T3 Code threads start in **Full access**, which never asks.
  In **Supervised** or **Auto-accept edits**, approvals show on the deck as "needs you".
- **Read-only access.** Agent Deck would sign in to `/mcp` with T3 Code's **Read only** access
  level for status, plus answering questions (which T3 Code allows read-only agents to do in
  their own thread only; [INFERENCE: whether an outside client may answer another thread's
  question at that level needs checking against a running server]).
