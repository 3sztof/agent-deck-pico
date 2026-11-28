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

## Where things come from

| On the deck | Source |
|---|---|
| Workspaces, tabs, titles | cmux's sidebar snapshot and `surface.list` |
| Working / your turn / needs you | agent hook events and status reports, per tab (`host/tabs.py`) |
| Requests and questions | cmux Feed (`feed.list`), answered with `feed.*.reply` |
| Your prompt, the tool now, the reply | Feed history (Pi, Codex, Claude Code); the [OpenCode reporter](../opencode/README.md) for OpenCode |
| Model names | the agents' own session logs (`host/models.py`) |
| A quit agent disappears | the agent's process id and start time, checked with `ps` |
