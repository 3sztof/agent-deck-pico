# Optional OpenCode V2 execution reporter

Reports real execution boundaries for parent and child sessions. The bridge groups them
through cmux's existing session-to-surface bindings. Any busy child keeps its tab working;
only a successful execution produces DONE. No directory-based terminal guesses.

The plugin writes atomic, metadata-only JSON files under `~/.cmuxterm/agent-deck/`.
Files contain session/parent IDs, execution state and timestamps, renewed every 5 seconds.
The bridge expires them after 30 seconds. Losing a busy reporter shows "status unavailable"
rather than declaring the task finished. No prompts, answers, credentials or database reads.

## Load

Add the absolute path to this directory to `plugins` in OpenCode's `opencode.json(c)`:

```jsonc
{
  "plugins": [
    "/absolute/path/to/this/repo/opencode"
  ]
}
```

Preserve your other plugin entries. OpenCode V2 reloads configuration automatically; `/reload`
can force a reload. The existing cmux integration must also be loaded so root sessions have
terminal bindings. The reporter runs in the local server; a remote server's files are not
visible to the local bridge. Remove the plugin entry to uninstall; cleanup removes its file.

Test without loading OpenCode: `node --test opencode/reporter.test.js`.
No package installation is needed for these tests. OpenCode supplies `@opencode/plugin`
when loading this local plugin.

API references:
- https://opencode.ai/docs/build/plugins
- https://opencode.ai/docs/build/plugins/server
- https://opencode.ai/docs/openapi.json (`session.execution.*`, `Session.Info`)
