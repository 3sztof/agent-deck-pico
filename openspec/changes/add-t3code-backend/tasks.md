# Tasks

## 1. Measure a running T3 Code

- [ ] 1.1 Install the `t3` command (T3 Code: Settings > About > t3 command) and start the server; record its version, `/mcp` URL and `orchestrator_capabilities` in a new docs/kb/t3code.md
- [ ] 1.2 Sign in an MCP client with Read only access; record whether `t3_pending_request` respond is accepted for another thread's question at that level (decides the "Questions answered from the deck" requirement; update the spec if refused)
- [ ] 1.3 Record the JSON of `t3_thread_list`, `t3_thread_read` and one events-stream item for a working, a waiting and a settled thread (made-up names) in docs/kb/t3code.md; these become the test fixtures

## 2. Backend

- [ ] 2.1 `host/t3code.py`: MCP client (initialize, tools/call, events) on the standard library, with a fake MCP server in `host/test_t3code.py` built from the 1.3 fixtures; `make test` passes
- [ ] 2.2 Snapshot: one screen per thread grouped by project, states mapped as in the spec; tests for each state against the fixtures
- [ ] 2.3 Questions: deck answers become `t3_pending_request` respond with listed options only; a refused answer reports failure; tests for both
- [ ] 2.4 Approvals: shown as needs you with "answer in T3 Code", no allow/deny offered; a test that the snapshot carries no answerable decision for them
- [ ] 2.5 `bridge.backend()` / `create()` accept `t3code`, Automatic never picks it; test in `host/test_t3code.py`

## 3. App

- [ ] 3.1 Mode "T3 Code" in the menu and `agent-deck mode t3code`; test in `tray/tests/test_mode.py`
- [ ] 3.2 Sign-in: OAuth with T3 Code's pairing code from the setup guide, token in Keychain / 0600 file, never logged; tests with a fake token endpoint in `tray/tests/`
- [ ] 3.3 Setup-guide checks for T3 Code (server answers, signed in, board); tests in `tray/tests/test_setup_checks.py`

## 4. Verify and document

- [ ] 4.1 On this Mac with the board: a working thread, a question answered from the deck, an approval shown as needs you; `make shot` of each screen; record in docs/kb/t3code.md with the date
- [ ] 4.2 docs/setup.md feature matrix: T3 Code column from measured behaviour, "(planned)" removed; README multiplexer table gets a T3 Code row

## Status (triage 2026-12-03)

Not started, blocked on 1.1-1.3: a running T3 Code server to measure its MCP API and record fixtures. No code exists (`host/t3code.py` absent). Lowest priority of the open changes unless someone asks for T3 Code.
