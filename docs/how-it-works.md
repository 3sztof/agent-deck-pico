# How it works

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

cmux waits at most 120 s for an answer. After that the agent asks in its own terminal, and the deck shows the countdown. API details and measurements: [`docs/kb/cmux.md`](kb/cmux.md).

What the deck can send is fixed in the bridge on purpose: permission **once** or **deny**, plan **manual** (approve, edits still ask) or **deny**, and question answers from the listed options only. It never sends "always", "all tools", "bypass" or auto-accept modes. The bridge also checks that the request is still pending and the answer is one of the options.

## The herdr app, herdr and cmux-tui

The herdr app (herdr-core), herdr and cmux-tui know each agent's state (working, blocked,
idle or done) but can't answer a request. So the agents ask the bridge themselves, over a socket only your user can open:

```mermaid
flowchart LR
  A[Claude Code hook / OpenCode plugin] -->|ask: deck.sock| B[bridge.py]
  M[herdr app / herdr / cmux-tui] -->|socket: snapshot, events| B
  B -->|JSON lines over USB serial| D[agent-deck]
  D -->|button: allow / deny / answer| B
  B -->|answer| A
  D -->|button: open| B
  B -->|agent.focus / pane.focus| M
```

The same limits apply: once, deny, plan manual, listed options. Both ends check that the
other runs as your user. With no board connected, or after the timeout (110 s Claude,
120 s OpenCode), or when you answer in the terminal first, the agent asks in its terminal as
usual. Details: `host/herdr_core.py`, `host/herdr.py`, `host/cmux_tui.py`,
`host/approvals.py`, [`docs/kb/herdr-app.md`](kb/herdr-app.md), [`docs/kb/herdr.md`](kb/herdr.md).

## Where things come from

| On the deck | Source |
|---|---|
| Workspaces, tabs, titles | cmux's sidebar snapshot and `surface.list` |
| Working / your turn / needs you | agent hook events and status reports, per tab (`host/tabs.py`) |
| Requests and questions | cmux Feed (`feed.list`), answered with `feed.*.reply` |
| Your prompt, the tool now, the reply | Feed history (Pi, Codex, Claude Code); the [OpenCode reporter](../opencode/README.md) for OpenCode |
| Model names | the agents' own session logs (`host/models.py`) |
| A quit agent disappears | the agent's process id and start time, checked with `ps` |
| The lock screen | the computer's screen lock (`host/screenlock.py`): macOS's login session, logind's `LockedHint` on Linux. While locked the snapshot is only `{"lk": 1, "n": [requests, working, finished, failed]}` and the bridge refuses answers |
