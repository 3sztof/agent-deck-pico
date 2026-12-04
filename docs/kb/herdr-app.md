# herdr app (herdr-core)

The Herdr desktop app (`Herdr.app`, `herdr-app` 0.1.18) runs its terminals in **herdr-core**
(`hc` 0.1.22), a separate process that keeps them alive when the window closes. It is not
the older `herdr` terminal multiplexer (`docs/kb/herdr.md`, `host/herdr.py`): different
socket, protocol and ids. The bridge's backend is `host/herdr_core.py` (mode `herdr-app`).
Measured on macOS, 2026-11-30, against the user's live core, read-only (`hello`,
`terminal.list`, `events.subscribe`, `herdr-app ls|status|commands`); nothing was written.

## Sockets

- herdr-core: `~/.local/state/herdr-core/<session>/<session>.sock` (`default/default.sock`),
  in a 0700 directory. Inside its terminals: `HC_TERMINAL_SOCKET` (that path), `HC_TERMINAL_ID`
  (`t1`), `HC_SCOPE`. No `HERDR_*` variables, so the herdr backend never matched: the bridge
  logged `herdr events: [Errno 2] No such file or directory` every 2 s, looking for
  `~/.config/herdr/herdr.sock`.
- The window: `~/.config/herdr-app/herdr-app.sock`, one JSON object per line, `{"ls": {}}`,
  `{"status": {}}`, `{"commands": {}}` or `{"do": "<command>", ...}`; anything else answers
  `expected { do }, { ls }, { commands } or { status }`. The bridge uses the CLI
  (`herdr-app do ...`) instead of this socket: its argument shape is documented there.
- Binaries: `~/.local/bin/herdr-core`, `~/.local/bin/herdr-app` (not on a login item's PATH:
  the bridge also looks in `~/.local/bin`).

## herdr-core API

- JSON-RPC 2.0, one message per line. `hello {generation: 1}` first (features include
  `events`, `status`, `framed`). `herdr-core schema` prints the OpenRPC document (74 KB, 38
  methods).
- `terminal.list` -> `{terminals: [...]}`. Per terminal: `address` (`t1`, stable for the
  core's life), `state` live | finished, `labels`, `status`, `status_ms`, `turn`, `title`,
  `foreground {name, argv, cwd, pid}`, `records` (sub-sessions by id), `parent`.
- Labels the app sets: `herdr.space` (space id), `herdr.tab` (tab id), `where`
  ("agent-deck-pico / 1": space name / tab name, the tab name is its number until renamed),
  `herdr.seen` (the `turn` you last looked at). Terminals without `herdr.space` are hidden
  workers (`hc run --bg`): the window doesn't show them, neither does the deck.
- `status` is the program's own OSC 7501 report: `{app, state, title, kind?, msg?}`, state
  idle | working | done | blocked | error; `kind` permission | question | auth when blocked.
  A plain shell has `status: null`. OpenCode 2.4.3 reported `app: "opencode"` with the
  session title. `turn` goes up each time the status leaves `working`.
- Seen 2026-11-30: a finished OpenCode turn showed `state: idle`, `turn: 6`, `herdr.seen: 6`
  after looking at it. So "your turn" = `turn > herdr.seen`; it clears when you look.
- `events.subscribe {}` on its own connection: the reply has a snapshot (`seq`, `terminals`),
  then `{"method": "event" | "heartbeat" | "missed", "params": ...}` notifications. Over 18 s
  with nothing changing only `heartbeat` came, every 15 s. The bridge only wakes on them and
  re-reads `terminal.list`.
- No method answers a request: `terminal.send` refuses a blocked terminal (unless `--force`),
  and `terminal.keys` would type into it. The deck answers through the agent-deck hook and
  plugin instead, as on herdr and cmux-tui (`host/approvals.py`), keyed by `HC_TERMINAL_ID`.

## The window

- `herdr-app ls`: spaces > tabs > terminals with pane ids, the space's display name (the
  folder name when unnamed), `status` and `app` per terminal.
- `herdr-app do agent.focus --terminal t1` is the window's own "go to this agent";
  `space.select --id <space>` for a space without agents. The deck's "open" button uses them.
  [INFERENCE: not run from the bridge yet; it would have switched the user's window.]

## Bridge check

- 2026-11-30, `settings.BACKEND = "herdr-app"`, `bridge.create().snapshot()` against the live
  core: four agent screens (t1 working with the plugin's current tool, t2, t3, t5 idle), space
  names from `where`, the plain shell `t4` left off.

## Fixes after the first test (2026-11-30)

- "open" (X) moved focus inside the Herdr window but left Herdr behind other apps. On macOS
  the bridge now also runs `open -b dev.herdr.app` after `agent.focus`, as it does for cmux.
  [INFERENCE: not pressed on the board yet.]
- Screens showed only the space name, which is the folder name ("agent-deck-pico") until you
  rename the space. The task is the agent's own status title (OpenCode: its session name),
  else the terminal title without OpenCode's `OC | ` prefix (`task_title`). The deck now shows
  the task as the overview row's name and a second header line, with the space after the
  chips. Checked with `make shot` on made-up data (`app.page('HerdrAgents', app.HERDR)`).

## OpenCode questions from the deck (OpenCode 2.4.4, 2026-12-04)

- A multiple-choice question answered on the deck failed with "reply failed: not delivered".
  The plugin's error (now forwarded in the hook's `done` as `m`, logged by the bridge):
  `undefined is not an object (evaluating 'ctx.session.form.reply')`.
- OpenCode 2.4.4's plugin context has **no form API**. Measured with a one-off probe that
  dumped the context's keys: `ctx.session` has hook, list, create, get, remove, switchAgent,
  switchModel, prompt, generate, command, compact, synthetic, interrupt, update, move, wait,
  context, instructions; `ctx.permission` has hook, list, get, reply, assert. The server has
  `POST /api/session/:id/form/:formID/reply`, but plugins get no client for it and the HTTP
  API needs auth.
- So `deck.js` now skips forms when `ctx.session.form.reply` is missing: OpenCode questions
  stay in OpenCode, permissions still work from the deck. The app shows a notification with
  a fix when an agent refuses an answer (`status.refused_hint`).
- OpenCode's `question` tool builds a form with keys `q0`, `q1`... , `options[].value` =
  label, `custom: true` (a "Type your own answer" choice). The deck's answer shape
  (`{"q0": "label", "q1": ["a", "b"]}`) is what its own validator accepts.
- The deck re-armed a request (ARM_MS, 700 ms of ignored presses) on every snapshot, so a
  press right after a resend did nothing: "next had to be pressed several times". Fixed: only
  a different request re-arms.
