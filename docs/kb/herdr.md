# herdr

[herdr](https://herdr.dev) is a terminal multiplexer for coding agents (Linux, macOS); its
server runs as `herdr server`. The bridge's backend is `host/herdr.py`. Measured on
herdr 0.9.5 (protocol 22) on Arch Linux (Hyprland), 2026-11-29, against an isolated test session
(`herdr --session deck-dev server`). The user's default session was only read, never written.

## Socket API

- Sockets: `~/.config/herdr/herdr.sock` for the default session,
  `~/.config/herdr/sessions/<name>/herdr.sock` for a named one, both 0600. Inside a pane:
  `$HERDR_SOCKET_PATH`. `herdr session list` prints them.
- Newline JSON, `{"id","method","params"}` -> `{"id","result"}` or
  `{"id","error":{"code","message"}}`. **One request per connection**: a second write on the
  same connection got `BrokenPipeError`. No auth.
- `herdr api schema --json` prints the full schema (272 KB, 128 method/event names).
- `session.snapshot` -> `{snapshot: {workspaces, tabs, panes, layouts, agents,
  focused_workspace_id, focused_tab_id, focused_pane_id}}`. Ids look like `w1`, `w1:t2`,
  `w1:p3`; terminals `term_<hex>`. Tab labels default to the number ("1").

## Ids move, terminals don't

- `pane.move` of `w2:p1` into tab `w1:t2` gave it the id `w1:p3`; its `terminal_id` stayed.
  The process inside kept `HERDR_PANE_ID=w2:p1` in its environment.
- `pane.get {pane_id: "w2:p1"}` still returned the moved pane (`w1:p3`), also after a new
  workspace was created. Workspace numbers (`w2`) and pane numbers were not reused after a
  close (next pane in `w1` was `w1:p4`).
- So the bridge keys screens by `terminal_id` and resolves a hook's pane id once with
  `pane.get` (cached; a miss is retried after 30 s).
- Pane env: `HERDR_ENV=1`, `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`,
  `HERDR_SESSION`, `HERDR_SOCKET_PATH`, `TERM_PROGRAM=herdr`.

## Agent states and events

- `agent_status`: idle | working | blocked | done | unknown. Reporting `idle` after
  `working` (`pane.report_agent`) showed up as `done` with `completion_seq` set; `agent.focus`
  (or `pane.focus`) turned it into `idle`. So `done` = finished and not seen yet.
- `blocked` = herdr recognized an approval or question UI. herdr has no method to answer
  one (only `agent.send_keys` / `agent.prompt`, which the deck doesn't use), so approvals go
  through the bridge's socket as on cmux-tui (host/approvals.py).
- `pane.release_agent` removed the agent from `agents`.
- `events.subscribe {subscriptions:[{type}...]}` streams on its connection:
  `{"event": "...", "data": {...}}`. Global types (`pane.created`, `tab.focused`, ...) need no
  params; `pane.agent_status_changed` and `pane.output_matched` require a `pane_id`. Status
  changes produced **no** global event (`pane.updated`, `workspace.updated` stayed silent),
  so the bridge subscribes per pane and resubscribes when panes come and go.
- Event names differ by kind: status events come as `pane.agent_status_changed`, layout and
  focus events as `pane_created`, `tab_focused` (`data.type` has the underscore form).
- `tab.focus`, `pane.focus`, `workspace.focus` all switched the focused workspace too.
- `workspace focus` also moves an attached client's view (2026-11-29, `herdr --session
  deck-dev` in a 120x30 pty rendered with pyte: the pane prompt changed to the focused
  workspace's cwd). cmux-tui 0.1.0 does not do this ([cmux.md](cmux.md)).

## End to end (2026-11-29, no board)

- `bridge.py --dump` with `HERDR_SOCKET_PATH` of the test session: working (with run time)
  -> "your turn" within one event; an empty workspace showed as one idle screen.
- The real `host/agent_hook.py` with `HERDR_ENV=1 HERDR_PANE_ID=w2:p1` (a pane moved to
  `w1:p3`): the permission request landed on that pane's screen, "always" was refused with
  `mode`, "once" returned `{"behavior": "allow"}` to the hook. The deck's "open" focused
  `w1:p3`. Not yet tested with a real Claude or OpenCode process, or with the board.
- On this machine the agent's own shell ran inside cmux-tui (`$CMUX_TUI_SOCKET` set), so
  auto-detection picked cmux-tui: the multiplexer the bridge runs in wins.

## Tray mode (2026-11-29)

- With both the herdr default socket and cmux-tui's runtime directory present, a tray started
  from a cmux-tui terminal inherited `$CMUX_TUI_SOCKET` and chose cmux-tui ("automatic").
  The tray's **Mode** menu (`<state dir>/mode.json`) sets the backend explicitly. Choosing
  herdr over the dbusmenu `Event` restarted the app in about 1 s with `mode: herdr`.
