# cmux integration (agent-deck)

How `apps/agent-deck/host/bridge.py` talks to [cmux](https://cmux.com) and to the board.
Measured on cmux 0.65.1 (110), macOS, 2026-11-26. Upstream docs:
[events.md](https://github.com/manaflow-ai/cmux/blob/main/docs/events.md),
[feed.md](https://github.com/manaflow-ai/cmux/blob/main/docs/feed.md),
[agent-hooks.md](https://github.com/manaflow-ai/cmux/blob/main/docs/agent-hooks.md).

## Socket

- `$CMUX_SOCKET_PATH`, default `~/.local/state/cmux/cmux.sock`. Plain Unix socket; a process
  started outside cmux (`env -i`) connected fine, so no auth token was needed on this machine.
  [INFERENCE] other setups may enforce `CMUX_SOCKET_CAPABILITY`.
- v2: one JSON line per request, `{"id","method","params"}` -> `{"id","ok","result"}`. Several
  requests on one connection work in sequence (tested 3). ~1 ms per call.
- v1 text commands still work on the same socket (`list_status --tab=<workspace id>` returns
  `key=value icon=... priority=...` lines). The server does **not** close the connection
  after replying: read until a short timeout.
- `cmux rpc <method> '<json>'` calls any v2 method from the shell; wrong params return a
  helpful error that names the required fields (that's how the reply schemas below were found).

## What the bridge reads

| Call | Gives |
|---|---|
| `extension.sidebar.snapshot` | ordered workspaces: id, title, directories, `latest_notification_text` ("Waiting for input", "Session done") |
| `workspace.status.get {workspace_id}` | `signals.any_agent_running`, `any_agent_needs_input` |
| v1 `list_status --tab=<id>` | the sidebar pill, e.g. `program_status=omp · Working`, `pi Running` |
| `feed.list {pending_only: true}` | pending decisions with `request_id`, `kind`, `tool_name`, **unredacted** `tool_input`, question options, plan text. Without `pending_only` it returns the whole 2000-item history (~220 KB). `status`/`limit` params are ignored. |
| `events.stream {categories, after_seq}` | live feed/agent/terminal/workspace/sidebar events. Used only as a "something changed" trigger plus `request_id -> workspace_id` mapping. |

The event stream redacts `tool_input` (only `tool_input_length`); `feed.list` doesn't. Feed
items carry `cwd` but no workspace id; the workspace comes from the hook event
(`agent.hook.PermissionRequest` has `workspace_id`), with `cwd` matched against workspace
directories as fallback.

## Replies

| Method | Params | Deck sends |
|---|---|---|
| `feed.permission.reply` | `request_id`, `mode` in `once\|always\|all\|bypass\|deny` | `once` / `deny` only |
| `feed.question.reply` | `request_id`, `selections: [string]`, one per question, in order | listed labels; multi-select joined with `", "` |
| `feed.exit_plan.reply` | `request_id`, `mode` in `ultraplan\|bypassPermissions\|autoAccept\|manual\|deny` | `manual` / `deny` only |

Verified end to end by piping a Claude Code `PermissionRequest` hook payload into
`cmux hooks feed --source claude` (exactly what the Claude wrapper does) and answering through
the bridge: the hook printed `{"hookSpecificOutput":{"decision":{"behavior":"deny",...}}}`
for deny, `allow` + `updatedInput.answers` for a question. Bridge refusals tested: `bypass`
mode, unknown request id, wrong kind, option not in the list.

Questions (2026-11-26): a Claude `AskUserQuestion` can hold several questions; `feed.list`
returns all of them in `questions[]` (`id`, `header`, `prompt`, `multi_select`, `options`),
while the top-level `question_prompt`/`question_options` only describe the first.
`selections` maps by position: `["CRT", "Rain"]` for two questions gave
`answers: {"Theme?": "CRT", "Extras?": "Rain"}`. Extra entries are not treated as more picks:
`["Rain", "Glitch"]` for one multi-select question produced `"Answer 2": "Glitch"`. A
multi-select answer is one string, `"Rain, Glitch"`, which is the format Claude's own UI sends.

## Context for the deck

`feed.list` (no params) is the Feed history, ~2000 items, ~220 KB, 60 ms. Per session it has
`userPrompt` (`text` = your prompt), `toolUse` (`tool_name`, unredacted `tool_input`) and
`stop` (`reason` = the agent's final reply, capped at 2000 chars, `reason_truncated`). The
bridge maps items to workspaces by `workstream_id` (= hook `session_id`, learned from
events) or `cwd`, and keeps the latest prompt, tool and reply per workspace. That works for
Pi too: its telemetry has no approvals, but it does have context. `extension.sidebar.snapshot`
`latest_conversation_message` / `latest_submitted_message` were `null` for every workspace
here, so they're only a fallback.

Pitfalls seen:
- Replying to an item whose hook process is gone still returns `{"delivered": true}` and marks
  it resolved; nothing reaches an agent. Items stay `pending` in `feed.list` after the hook
  dies until cmux's 120 s timeout. The bridge drops items older than 120 s
  (`created_at` is UTC: parse with `calendar.timegm`, not `mktime`).
- Items whose hook timed out stay in `feed.list` as `pending` for a while; a late reply still
  says `delivered: true`.

## Which agents can be answered

Only agents with a blocking Feed hook: Claude Code (wrapper), OpenCode (`cmux hooks opencode
install`; not installed here as of 2026-11-26), Gemini, Cursor, Copilot, Grok, Kiro (`--agent
cmux`), CodeBuddy, Factory, Qoder. **Pi and Codex** send non-blocking telemetry; **omp**,
Campfire and Rovo Dev are lifecycle-only. On this machine every Feed item so far came from Pi.
Approving omp/Pi tools from the deck would need our own extension that blocks on a reply.

Status works for everything: omp/pi set the sidebar pill and `program_status`
(working/idle/blocked/done/question per terminal, payload has no text).

## Model names (2026-11-26)

cmux reports the agent ("claude", "pi"), never the model: no `model` field in `feed.list`,
`events.stream`, `extension.sidebar.snapshot` or `~/.cmuxterm/*-hook-sessions.json`. The
bridge reads it from each agent's session log for the workspace's directory
(`host/models.py`):

| Agent | Log | Field |
|---|---|---|
| omp | `~/.omp/agent/sessions/-<cwd under ~, / -> ->/*.jsonl` | `model_change` line, `model` (`local/claude-opus-5.5`) |
| pi | `~/.pi/agent/sessions/--<abs cwd, / -> ->--/*.jsonl` | `model_change`, `provider` + `modelId`; only near the start of the file |
| Claude Code | `~/.claude/projects/<abs cwd, / and . -> ->/*.jsonl` | `message.model` per assistant turn (`<synthetic>` = injected, skip) |

First lookup ~12 ms (omp scans the file forward), then cached by file mtime (~0.2 ms). These
are private formats; a change makes the model vanish from the deck, nothing breaks.

## Live test on the board (2026-11-26)

Bridge + deck + a real `cmux hooks feed --source claude` PermissionRequest:
- A (deny): hook printed `behavior: deny` about 1 s after the press.
- B with `HOLD_MS = 600`: a quick tap sent nothing; holding sent `once`, hook printed
  `behavior: allow`. Before hold-to-allow, one request got `once` with no press the user
  remembered. A 30 s sample of GP12-15 at 1 kHz showed 0 edges with hands off, so it wasn't
  pin noise. [INFERENCE] an accidental touch.
- A request left alone timed out with `{}` after 120 s; the deck sent nothing by itself.

## OpenCode (2026-11-27)

- An OpenCode session in a test workspace sat at "Input needs response" (status pill
  `program_status=opencode · Input needs response`) and nothing reached the Feed: the cmux
  plugin wasn't installed (`~/.config/opencode/plugins/` had only the user's own plugin).
  `cmux hooks opencode install --yes` writes `cmux-feed.js` (permission.asked,
  question.asked -> `feed.push`) and `cmux-session.js`. OpenCode loads plugins at startup:
  a session started before the install never reports. `make cmux-setup` installs it.
- The deck showed that OpenCode session as "pi": the workspace's folder is `~`, and the
  bridge matched Feed history by folder, which held Pi sessions from Nov 6. Fixes: the
  status pill's agent wins over folder history from another agent, and history older than
  `CONTEXT_MAX_AGE_H` (6 h) is ignored.
- Model: OpenCode keeps sessions in SQLite, `~/.local/share/opencode/opencode.db`
  (`session.directory`, `message.data` JSON with `role`, `modelID`, `providerID`). One
  read-only query for the latest assistant message in a folder: ~2 ms.
- Agents in a container (`docker exec sh`) can't report at all: the hooks need the
  macOS `cmux` binary or the Mac's socket. Seen with one workspace: no hook events,
  `any_agent_running: false`.

## Status per tab and "your turn" (2026-11-27)

Measured on cmux with omp, pi and OpenCode tabs side by side in one workspace.

- The workspace sidebar status (`list_status --tab=<workspace>`) is one line for the whole
  workspace. With two agent tabs it showed whichever spoke last, so a finished tab could
  read "working". The bridge keeps state per surface (tab) from events instead
  (`host/tabs.py`): `program_status` reports (omp, Claude Code), `set_status` pills with
  `--panel=<surface>` (pi, OpenCode), and the hook-session lifecycle. The newest of the
  three wins.
- omp keeps re-reporting "working" while busy (last report 6 s old in a live check) and
  sends nothing when it stops. The bridge calls a tab done after `STALE_WORKING_S` (20 s)
  without a fresh report. Not yet tuned against long silent tool runs.
- OpenCode is different (event log, 2026-11-27): one `working` report per turn (records
  `""` and `ses_<id>`), then silence for minutes while it thinks and runs tools, then
  `clear` + `idle`, a `Stop` hook and an `opencode Idle` pill at the real end. The 20 s rule
  applied to every agent called OpenCode done ~21 s into each turn (09:21:23 -> 09:21:44,
  turn really ended 09:28:14), and on a late bridge connect showed busy OpenCode tabs as
  idle (one workspace: `working` at 09:26:15, nothing until 09:40:17). Fix: only "pulsing"
  tabs, whose latest report came with a `prompt_start` within 1 s (omp: 584 pairs on one
  tab, OpenCode: none), go stale. A live `working` also beats a newer idle pill / hook
  lifecycle; only a needs-input pill overrides it. Replaying the day's log: every turn
  ends at its `idle` report, both tabs read `working` on connect. Tests:
  `apps/agent-deck/host/test_tabs.py` (`make test-host`).
- OpenCode subagents (the `task` tool) send nothing until they finish: no session start, no
  `working`. A subagent running after the parent's turn ended (parent `Stop` 09:26:55,
  child `Stop` 09:27:17) shows as "your turn". The cmux OpenCode plugin
  (`~/.config/opencode/plugins/cmux/`) only forwards idle/stop, never busy; fixing this
  needs a plugin that reports `session.status` busy per session.
- The cmux socket refused a shell started by OpenCode inside cmux on 2026-11-27
  (`ERROR: Access denied - only processes started inside cmux can connect`), though a
  process from outside cmux connected on 2026-11-26. Cause: cmux hands the processes it
  starts `CMUX_SOCKET_CAPABILITY`, and with it set every request line must start with
  `_cmux_capability_v1 <token> ` (as cmux's zsh integration does). Per line, not per
  connection: a second unprefixed line on an authorised connection was refused again. The
  bridge prefixes every line when the variable is set (`bridge.wire`).
- `events.stream` replays retained history on connect. Stamping events with arrival time
  made an old "working" look fresh after every bridge restart. Use the event's
  `occurred_at` (ISO UTC, `.421Z` fraction; `calendar.timegm`).
- The snapshot carries `wid` / `wn` (workspace id / title), `ti` / `tn` (tab index / tab
  count) and `fin` (seconds since the tab finished, -1 = never), so the deck groups tabs
  under their workspace and can tell a fresh finish from one it saw before a reconnect.
- On the board (canned snapshots via `tools/dev.py shot --raw --setup`): run -> done jumps
  to that tab, shows the DONE card and turns the LED state green; a resend of the same
  snapshot doesn't fire again; a button press clears it.
- "Seen in cmux" (2026-11-27): cmux tracks whether you looked at a finished tab through its
  notifications, all with `surface_id` + `workspace_id`. `notification.created` comes with
  `is_read: true` when you're already in the tab (33 of 299 in the log), `notification.read`
  when you open it later (median ~4 s after creation, often < 1 s), `notification.removed` /
  `notification.cleared` when it's dismissed (cleared can be workspace-wide, no surface).
  The bridge records the last such time per tab (plus `surface.focused`), and a finish counts
  as seen when that is no older than the finish minus 5 s (the finish is stamped by the
  snapshot that noticed it, ~2 s after the Stop). The snapshot then carries `sn: 1` and the
  deck drops the tab's glow and green LED as if a button had been pressed. Replaying the
  day's log: 9 of 20 finishes were seen in cmux, the rest would still glow.
- Agents booting looked like finished tasks (2026-11-27): codex reports `working` for ~4 s
  on start / restart (10:20:37-10:20:42, 10:23:19-10:23:24) with no prompt, and the deck
  showed DONE. A run now ends in "your turn" only if a prompt came with it
  (`agent.hook.UserPromptSubmit`, or `workspace.prompt.submitted`: codex's often carry only
  a workspace id) or it ran at least `MIN_TASK_S` (8 s). Prompted turns can be 2 s long, so
  the prompt check is what matters. Replaying Nov 26-27: both codex boots and two 6 s
  unprompted blips end idle; every prompted turn still ends DONE.

## Completion acknowledgement follow-up (2026-11-27)

- Root cause of a green LED staying on after opening the tab: `Tabs._on_seen` handled
  notification reads and surface focus, but `bridge.EVENT_CATEGORIES` omitted both
  `notification` and `surface`. Unit tests fed events directly and missed the subscription
  boundary. Both categories are now subscribed; `host/test_bridge.py` tests that boundary.
- Verified the real socket accepted the expanded subscription and replayed two retained
  `notification.read` events into `Bridge.on_event`, setting a tab's `seen_t`. This verifies
  delivery from cmux, not a fresh human focus interaction.
- On the Pico, `tools/device/completion_test.py` returned `RESULT PASS`: two unread finishes
  light the LED; acknowledging one leaves it lit; acknowledging both commands RGB (0,0,0).
  Removing an unread tab clears its completion state and commands RGB (0,0,0). The test
  forwards every recorded RGB command to the real LED; physical light was not camera-verified.
- DONE card framebuffer checked with `make shot APP=agent-deck PAGE=Done
  SETUP="m.on_finished(['W7'])"`: workspace, distinct tab title and agent each occupy a fitted
  line. A distinct tab title is included even when it is the workspace's only agent tab.
- Default portrait controls are now bottom A/B navigation and top X/Y interaction; chrome
  follows `NAV_ON_TOP`. Older A/B approval measurements above describe the previous mapping.
- `tools/dev.py live` restored the board after testing; a serial read received `{"t":"hi"}`
  (with JSON whitespace), confirming the app loop was running before the bridge restart.

- Quitting an agent sends nothing (2026-11-27): codex quit in a workspace left its hook session at
  `runtimeStatus: running` and the deck showed "codex YOUR TURN". Each session in
  `~/.cmuxterm/<agent>-hook-sessions.json` records `pid` + `pidStartSeconds`; the bridge
  checks the newest session per tab with one `ps -o pid=,lstart=` per snapshot (start time
  within 2 s, so a reused pid doesn't count) and hides the tab once the process is gone.
  A later pill / program_status report (a new agent in that terminal) shows it again. On
  this machine 4 of 7 bound tabs had dead processes; every live one stayed.

## Socket password mode (2026-11-27)

- `automation.socketControlMode = "cmuxOnly"` (default) refuses processes not started inside
  cmux: the bridge run with a clean environment got `ERROR: Access denied - only processes
  started inside cmux can connect`. A menu bar app / LaunchAgent can't use that mode.
- Password mode (Settings > Automation; `cmux socket-status --json` shows
  `effective_mode: password`): every connection must first send the line `auth <password>`.
  Replies: `OK: Authenticated`, or `ERROR: Invalid password` (connection stays locked).
  Requests before auth get `{"code":"auth_required","message":"Authentication required.
  Send auth <password> first."}`. The capability token prefix alone is no longer accepted.
  Found by pointing `cmux --socket <fake> --password X ping` at a fake socket: the CLI writes
  `auth X\n` then `ping\n`. Auth holds for the whole connection (v2 requests and
  `events.stream` both work after it).
- The cmux CLI keeps working everywhere in password mode (`--password`, then
  `CMUX_SOCKET_PASSWORD`, `CMUX_SOCKET_PASSWORD_FILE`, then the password saved in Settings),
  so agent hooks keep reporting: after the switch OpenCode `agent.hook.Stop`,
  `AskUserQuestion` and Feed items still arrived.
- The bridge reads the password from `$CMUX_SOCKET_PASSWORD`, `$CMUX_SOCKET_PASSWORD_FILE`, or
  the macOS Keychain item service `agent-deck`, account `cmux-socket` (`security
  add-generic-password -U -s agent-deck -a cmux-socket -w` prompts for it, nothing in shell
  history). Verified live: bridge without capability token -> snapshots, X opens the tab.
  Failures are logged once and retried; a wrong password retries every 15 s.

## OpenCode activity on the deck (2026-11-28)

- OpenCode tabs showed no "you asked", "now:" or reply. Counted in `feed.list` (495 items):
  Pi and Codex send `userPrompt`, `toolUse` and `stop` with a `reason`; OpenCode (v2.3.2 with
  cmux's `plugins/cmux/`) sent 41 `userPrompt` until 2026-11-27 14:12 UTC and none in the 30 h
  after, never a `toolUse`, and its `stop` items have no reason. The plugin does attach
  `context.assistantPreamble` to `Stop` hook events, but cmux stores them with
  `redacted_fields: ["extra_fields"]`: 0 of 190 OpenCode Stop events in `events.jsonl` kept
  the text.
- Fix on our side: `opencode/reporter.js` also subscribes to `session.inbox.enqueued` (user
  prompt text), `session.tool.input.started` (tool name, keyed by call id: `session.tool.called`
  carries only the input) and `session.text.ended` (a finished block of reply text), and
  writes `activity` {prompt, tool, reply, at} per session into its report file (capped 400 /
  120 / 1,200 chars, files 0600). `tabs.activity_for()` takes the root session's prompt and the
  newest tool and reply across the tab's sessions; `Bridge._merge_activity` prefers it over
  the Feed's history when it is newer.
- Verified live: within ~20 s of switching OpenCode's plugin path the report file carried this
  session's running tool (`shell ...`) and its 182-character reply, and the bridge's snapshot
  showed both for the OpenCode tab. The prompt appears from the next prompt on (the reporter
  only sees prompts sent after it loads).

## Opening a tab from the deck (2026-11-27)

- cmux socket v2: `workspace.select {workspace_id}` returns the `window_id`;
  `surface.focus {surface_id}` focuses the tab; `window.focus {window_id}` focuses the
  window and `surface.trigger_flash {surface_id}` flashes the tab. Each needs its id param
  (`invalid_params` otherwise). Bringing the app over other apps needs
  `open -b com.cmuxterm.app`. Verified by hand on this tab's ids.
- The deck's X button sends `{"t":"go","id":...}`; the bridge only accepts ids from its last
  snapshot (`Bridge.shown`) and answers `{"t":"gone","ok":...,"m":...}`.

## USB serial link

### Linux host with cmux-tui (2026-11-29)

- Checked cmux-tui 0.1.0 (`7a0b00e`) on Arch Linux. `cmux --json session current snapshot`
  returned two workspaces and two terminal tabs. Join `tab.pane_id` → `pane.screen_id` →
  `screen.workspace_id` for grouping. The session socket is available as `$CMUX_TUI_SOCKET`.
- `cmux --json agent list` and `cmux --json attention list` both worked but were empty in
  the user's sessions (no agent had hooks loaded).
  The installed build documents per-terminal agent `status` (including unread `done`)
  and `cmux tab <selector> focus`; both were later verified on `deck-dev` (below).
  `cmux agent hook status` reported the OpenCode journal plugin absent.
- The Mac bridge's `feed.list` and `extension.sidebar.snapshot` probes via `cmux raw operation`
  both returned `validation.invalid`. No request-ID-based decision reply was found in CLI help.
- A MicroPython USB device (`2e8a:0005`) appeared at `/dev/ttyACM2` despite having no
  `/dev/serial/by-id` entry. Its tty was `0660 root:uucp`, with no user ACL and the current
  user outside `uucp`. Enumeration alone does not verify deck firmware or serial access.
- Raw protocol/2 (2026-11-29, isolated session `cmux server start --session deck-dev`): one
  JSON line per request, `{"protocol":"cmux.protocol/2","type":"request","id","operation",
  "params"}`, no auth on the 0600 socket. Every session operation needs `machine` and
  `session` ids (from `machine.list`, `session.list`); without them: `validation.invalid`
  "required selector is missing". Mutations need `idempotency_key`.
- `session.snapshot` returns workspaces, screens, panes, tabs, terminals, agents and
  notifications in one read. `agents[].state` is working | blocked | idle | done (= ended) |
  unknown; the CLI's `done` status is idle plus an unread notification on that terminal.
  `extra.agent` names the adapter ("claude"). `tab.focus {tab}` switched the focused
  workspace too; verified on a second workspace.
- Journal (`session.journal.subscribe`, `max_sensitivity: "sensitive"` over the local
  socket): `agent.turn.started`, `agent.state.changed`, `agent.approval.requested`
  (tool name only), `agent.turn.completed`, `notification.create/ack`. `prompt`,
  `tool_input` and `last_assistant_message` came back `[redacted]` even over the raw Unix
  socket, so context comes from agent-side hooks (host/agent_hook.py, opencode/deck.js).
- cmux-tui never answers approval requests (no reply operation among the 127 in
  `resource-operations-v2.json`). The bridge's own socket (host/approvals.py) does it:
  synthetic Claude events through `host/agent_hook.py` got `allow`, AskUserQuestion
  `updatedInput.answers`, ExitPlanMode `setMode default`; "always" was refused with
  `mode`. Not yet tested with a real Claude or OpenCode process, or with the board.
- "open" does nothing visible (2026-11-29, reported on the user's Arch Linux, then measured on
  `cmux server start --session deck-dev --ephemeral` with a real `cmux attach` client in a
  120x30 pty, screen rendered with pyte). `workspace.focus`, `tab.focus` and `pane.focus` all
  answered ok and flipped `workspaces[].focused` in the snapshot. The attached TUI client
  kept its sidebar selection and screen, and its `attached_terminal_ids` stayed on the old
  workspace. A new `workspace create` also only moved the session focus. The client-side
  operations (`client.*`: metadata, sizing, cell pixels, detach) have no view or focus
  setter, and `frontend_projection.put` needs the frontend's own id, window and generation.
  So the session focus is what the API's `current` selector uses, while each TUI client
  keeps its own view. Since then the cmux-tui backend sends `"go": 0` in its snapshots: the
  deck hides "open" (screenshot of the Idle screen with and without it, 2026-11-29) and the
  bridge refuses focus without calling cmux-tui.
  Same check on herdr 0.9.5 (`herdr --session deck-dev` attached the same way):
  `workspace focus` switched the attached client's view.
- `notification.ack` with our client id added it to `read_by`, but `unread` stayed true.
  The bridge doesn't ack; a tab stays "your turn" until you read it in cmux-tui.
- Tray on Arch Linux with Hyprland (2026-11-29): pystray's default was the X11 backend. With
  PyGObject in the venv and `PYSTRAY_BACKEND=appindicator`, an icon registered with the
  shell's `org.kde.StatusNotifierWatcher`. The system Python had no Tk (`libtk8.6.so`
  missing), so the setup guide window needs `pacman -S tk`.

- Byte-budget and answer-identity checks (2026-11-27): a bounded eight-tab snapshot with
  context and no decisions previously serialized to 9,210 bytes, beyond the 6,144-byte
  receiver. `host/snapshots.py` now budgets the encoded JSON plus newline, removing context
  before omitting whole decisions with an `om` count. Only transmitted decisions remain
  answerable in the bridge. Device framebuffer verified the "2 requests in cmux" notice.
- On-board `tools/device/reply_test.py` returned `RESULT PASS`: choosing the second of two
  identical display labels sends `oi: [[1]]`, not label text. Host tests preserve original
  accented/long labels and reject negative, duplicate, boolean, string and out-of-range
  indices, plus legacy label-based messages.
- Host events now enter a queue; only the main bridge thread mutates tabs and builds
  snapshots. Reply RPCs are never automatically replayed after a transport failure.
  Explicit `delivered: true` is required for success; false means failed and a missing
  delivery result means unknown. This does not fix cmux's previously observed ability to
  claim delivery after a hook process has disappeared.
- Device acknowledgement regression checks passed on 2026-11-27: SENDING before ACK,
  unrelated ACK ignored, negative ACK -> FAILED with selection reset, confirmed ACK -> SENT,
  missing ACK -> UNKNOWN without retry. The SENDING framebuffer was visually checked.

- The deck uses the REPL's USB CDC port: `sys.stdin`/`sys.stdout` while `main.py` runs.
  Messages are JSON lines. `json.dumps` escapes control characters, so Ctrl-C (0x03) never
  appears in a message, `kbd_intr` stays on, and mpremote can still break in for deploys.
- Device reads with `select.poll(sys.stdin)` + `sys.stdin.buffer.read(1)` into a 6 KB
  preallocated buffer, max 768 bytes per loop turn. Verified on the board (2026-11-26): the
  deck boots and sends `{"t": "hi"}` every 2 s until a snapshot arrives. A snapshot
  with 5 workspaces, context and a 2-question decision is ~1.9 KB, so it takes 3 loop turns.
- The bridge holds the port: stop `make deck` before `make deploy` / `make shot`.
- Snapshot size: ~600 B with 4 workspaces and 1 decision and no context, ~1.9 KB with
  context. The bridge resends every 3 s as a heartbeat; the deck shows "host lost" after 15 s
  without a line.
- `make repl` while the deck runs: Ctrl-C stops the deck's loop (kbd_intr is on). Never press
  Ctrl-D after the display is up (soft reset hangs the board, workflow.md).
- If the deck isn't running (board at a bare REPL, e.g. after a device script), the REPL
  echoes every snapshot back as `>>> {"t": "s", ...}`. The bridge logs that with `-v`; the
  screen stays on whatever was drawn last ("host lost" or the boot splash). Fix: `make reset`.
- `make deploy` copies files and then resets. Once the deck runs and holds a soft-reset-hostile
  display, a deploy can leave the board hung on the boot splash (seen 2026-11-26: board didn't
  answer USB until a replug). Park first: `make quiet`, then deploy, as for the dashboard.
- Security review of the approval socket (2026-11-29): the old fallback without
  `$XDG_RUNTIME_DIR` was `/tmp/agent-deck-<uid>/`, which another local user could create
  first. The hook and plugin connected without checking, so a planted socket could have read
  requests and answered them. The fallback is now `~/.local/state/agent-deck/run/`. Clients
  require a 0700 directory owned by the user, and on Linux both ends check `SO_PEERCRED`
  for the same uid. A second bridge refuses to start instead of deleting the first one's
  socket. Pending requests get "pass" as soon as the board goes away.
