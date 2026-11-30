# Proposal

## Why

T3 Code is a popular way to run Claude Code, Codex, OpenCode and others behind one local
server, with desktop, web and phone clients. People who run their agents there get nothing on
the deck today. Its MCP endpoint and events feed give status, turns, approvals and questions,
so the deck can follow T3 Code threads without a terminal multiplexer.

## What Changes

- A new backend, `t3code`, that reads T3 Code threads over its MCP endpoint
  (`https://<host>/mcp`, or localhost) with **Read only** access: one deck screen per thread
  with its status, task title, agent, model, your prompt and the last reply.
- Pending questions with listed options can be answered from the deck through
  `t3_pending_request` (respond), if T3 Code allows that at read-only access (to be checked
  against a running server first; see design.md).
- Permission approvals show as "needs you" on the deck and are answered in T3 Code or its
  phone app. The deck does not approve them: no MCP tool can, and the client API that can
  (`runtime-request.respond`) needs a session scope that also allows running commands.
- The app gets a "T3 Code" mode, a setup-guide step that walks through approving Agent Deck
  once in T3 Code (OAuth with a pairing code), and `agent-deck mode t3code`.
- The feature matrix in docs/setup.md moves T3 Code from "planned" to its real column.

## Capabilities

### New Capabilities

- `t3code-backend`: following T3 Code threads (status, activity, questions) over its MCP
  endpoint with read-only access, and the sign-in that grants it.

### Modified Capabilities

- `bridge`: a fifth backend in the automatic choice and the backend list.
- `tray-app`: the T3 Code mode and its setup-guide step.

## Impact

- New `host/t3code.py` (MCP client over HTTP, SSE or polling for events), its tests with a
  fake MCP server.
- `host/bridge.py` backend selection; `tray/agent_deck_tray/mode.py`, `setup_checks.py`,
  `guide.py`.
- A stored OAuth token for T3 Code's `/mcp`, kept like the cmux socket password (Keychain on
  macOS, a 0600 file on Linux), never logged.
- No new runtime dependency if the MCP client is written on the standard library;
  otherwise one, decided in design.md.
