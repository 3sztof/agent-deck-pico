# Design

## Context

T3 Code (`pingdotgg/t3code`, read 2026-11-30) has no terminals for the deck to follow: a local
server owns provider processes and threads, and its desktop, web and phone apps are RPC
clients. Outside agents reach it over MCP at `/mcp` with PKCE OAuth; the user grants an access
level (Read only, Supervised ... Full access). Its MCP tools include `t3_thread_list`,
`t3_thread_read`, `t3_thread_wait` and `t3_pending_request` (list / read / respond for
questions; "cannot approve a permission request"). Events (`io.modelcontextprotocol/events`)
can be polled, streamed or delivered by webhook, buffering the latest 1,000 milestones (turn,
approval, guest, PR watch, workflow). The `t3` CLI on the host can also list and show threads
without OAuth, but it is a separate install the user may not have.

Existing backends (host/herdr_core.py, cmux_tui.py) share `cmux_tui.TuiBridge` for the
snapshot shape, decisions and replies; this one has no approval socket and no hooks.

## Goals / Non-Goals

**Goals:**
- Status and questions for every T3 Code agent, with no plugin per agent.
- Read-only access only.

**Non-Goals:**
- Approving permission requests (see proposal.md).
- Remote T3 Code servers over T3 Connect: localhost first.
- Opening a thread in the T3 Code window ("open" hidden at first).

## Decisions

- **MCP over the `t3` CLI.** MCP is the documented interface for outside agents and works
  with the desktop app alone; the CLI needs a separate install. Alternative: shell out to
  `t3 thread list --json` every few seconds. Kept as a fallback if MCP's OAuth turns out to
  need a browser every 30 days with no way around it.
- **Events by polling the MCP events stream, re-reading thread state on each event.** The
  same shape as herdr-core (wake on event, read the list). Webhooks need an HTTPS listener
  in the app and an allowlist on the server; polling needs neither.
- **Standard-library HTTP client.** The bridge has no HTTP dependency today, and MCP over
  Streamable HTTP is JSON-RPC over POST plus SSE. If SSE handling grows past ~150 lines, use
  `httpx` (already a common dependency) and record the decision here.
- **Token storage like the cmux password.** macOS Keychain (service `agent-deck`, account
  `t3code-mcp`), a 0600 file under the app's state dir on Linux.

## Risks / Trade-offs

- [Read-only clients may not answer other threads' questions] → Check against a running
  server first (task 1.2). If refused, ship status only and say so in the feature matrix;
  answering would need the Supervised level, which also lets the client launch threads.
- [T3 Code changes weekly] → Pin the tested T3 Code version in docs/kb/t3code.md and check
  `orchestrator_capabilities` at start; refuse with a clear message on an unknown shape.
- [Full access is the default, so few approvals reach the deck] → Say so in the setup guide.

## Open Questions

- Which T3 Code thread fields carry "seen" (for your turn vs idle), if any; otherwise
  "settled" stands in. Answerable from `t3_thread_read` on a running server without changing
  the plan.
