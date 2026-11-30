# OpenCode plugin

On the herdr app, herdr and cmux-tui the plugin also answers OpenCode's permission prompts
and choice questions from the deck (`deck.js`): none of them can answer these themselves. It
replies "once" or "reject", never "always", and only with listed options. Forms with free
text, numbers, booleans, links or conditional fields stay in OpenCode. Reports there carry the
herdr app terminal (`$HC_TERMINAL_ID`), the cmux-tui terminal id (`$CMUX_TUI_TERMINAL_ID`) or
the herdr pane id (`$HERDR_PANE_ID`), so sessions map to tabs and panes without cmux's
bindings.

Two things cmux's own OpenCode plugin doesn't give the deck:

- **Real execution state for parent and child sessions.** Any busy subagent keeps its tab
  WORKING after the main turn ends; only a successful execution produces DONE; a failed one
  shows FAILED. Sessions are matched to cmux tabs through cmux's session bindings, never by
  directory (another terminal may share it).
- **What OpenCode is doing.** Your last prompt ("you asked"), the tool running now ("now:
  bash make test") and the last block of its reply, as the deck shows them for Pi and Codex.
  cmux's plugin sends OpenCode's prompts only sometimes and never its tools or replies to the
  Feed (measured 2026-11-28: no prompt for 30 hours, 0 of 190 stop events with reply text;
  `docs/kb/cmux.md`).

## What it writes

One JSON file per OpenCode server under `~/.cmuxterm/agent-deck/` (directory `0700`, files
`0600`: only your user can read them), replaced atomically on every change and renewed every
5 seconds. The bridge ignores files older than 30 seconds; losing a busy reporter shows NO
STATUS rather than declaring the task finished. The plugin's cleanup deletes its file.

Per session: session and parent ids, execution state and timestamps, and `activity`:

| Field | Content | Limit |
|---|---|---|
| `prompt` | your last prompt (`session.inbox.enqueued`, user items only) | 400 characters |
| `tool` | the running tool: its name plus the first line of its command, file path or URL (`session.tool.input.started` + `session.tool.called`) | 120 characters |
| `reply` | the last finished block of the assistant's text (`session.text.ended`) | 1,200 characters |

A new prompt clears the old tool and reply. Nothing else: no tool output, file contents,
reasoning, credentials or database reads. The bridge sends this to the deck only with its
`CONTEXT` setting on (the default), as it does for every other agent's Feed text.

Prompts and replies can contain anything you typed or the agent wrote. They stay on this Mac,
in files only your user can read, and on the deck's screen. If that's not acceptable, don't
load the plugin (or set the bridge's `CONTEXT = False`, which hides all agents' text).

## Load

With the app: **Connect OpenCode** in the setup guide (or `agent-deck connect opencode`). It
copies this plugin to `~/.config/opencode/plugins/agent-deck/`, which OpenCode loads by
itself, and refreshes it on app updates. **Disconnect** removes it. On the cmux app the guide
doesn't ask for it, because cmux's own plugin answers requests; connect it anyway to get the
prompt, tool and reply on the deck.

From a checkout (development), add the absolute path to this directory to `plugins` in
OpenCode's `opencode.json(c)` instead. Don't do both: OpenCode would load the plugin twice
(the setup guide warns about that).

```jsonc
{
  "plugins": [
    "/absolute/path/to/agent-deck-pico/opencode"
  ]
}
```

Preserve your other plugin entries. OpenCode V2 reloads configuration automatically; `/reload`
can force a reload. The cmux integration (`cmux hooks opencode install`) must also be loaded
so root sessions have terminal bindings. The reporter runs in the local server; a remote
server's files are not visible to the local bridge. Remove the plugin entry to uninstall.

Test without loading OpenCode: `node --test opencode/reporter.test.js opencode/deck.test.js`. No package
installation is needed for these tests; OpenCode supplies `@opencode/plugin` when it loads the
plugin.

API references:
- https://opencode.ai/docs/build/plugins
- https://opencode.ai/docs/build/plugins/server
- https://opencode.ai/docs/openapi.json (`session.execution.*`, `session.inbox.enqueued`,
  `session.tool.input.started`, `session.tool.called`, `session.text.ended`, `Session.Info`)
