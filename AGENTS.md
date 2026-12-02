# Agent notes

agent-deck: a USB status screen with approval buttons for coding agents running in cmux.
Target: Raspberry Pi Pico 2 W + Pimoroni Pico Display Pack 2.0, Pimoroni MicroPython v1.29.0.
Device code is in `device/` plus the device library `lib/`; the Mac side is `host/` (the
bridge), `tray/` (menu bar app) and `opencode/` (optional reporter plugin).

Read the `pico-display-micropython` skill before touching `lib/` or `device/`:
`.agents/skills/pico-display-micropython/SKILL.md` (OpenCode: the `skill` tool). It covers pins,
PicoGraphics/PicoVector APIs, RAM limits, v1.29 breaking changes, and the workflow.
Read the matching file in `docs/kb/` (index: `docs/kb/README.md`) before changing that area.
It records measured findings from this hardware and from cmux: display speed, memory, API
quirks, recovery steps, the cmux socket and Feed API.

- Device code is MicroPython, not CPython. Verify with `make check` (ruff + mpy-cross).
- Host code: `make test` (bridge, device state on CPython, reporter, menu bar app). In a
  sandbox with a long `$TMPDIR`, use `TMPDIR=/tmp make test` (Unix socket path limit).
- Two flows: users install the app and do everything from it (README, `tray/`); developers
  use `make` from a checkout (`docs/development.md`). A user-facing step must work from the
  app; keep the `make` target working too.
- Features are planned in OpenSpec: `openspec/specs/` says how things work now,
  `openspec/changes/<name>/` holds each planned change (proposal, specs, design, tasks).
  Start new features with the openspec-propose skill; check `openspec list` for open work.
  The OpenSpec skills are not committed: if they are missing, ask the user to run
  `openspec init --tools <agent>` (docs/development.md).
- Use `docs/vendor/` as the API source of truth. Old blog posts often target the pre-1.29 API.
- No board attached: say so; never claim on-device behaviour you did not observe.
- Board attached: verify visuals with `make shot PAGE=<name>` (exact framebuffer PNG; look at
  it) and logic with the device scripts in `tools/deck-device/` (end with `RESULT PASS`).
  Extend `tools/dev.py` instead of writing throwaway harnesses (`docs/kb/workflow.md`).
- The bridge (`make deck` or the menu bar app) holds the serial port: stop it before deploy,
  shots or device scripts. Shots and device scripts leave a still frame: `make live` after.
- Never soft-reset the board: always `mpremote connect ... resume` and hard `reset`.
- Learned something new (a number, a failure mode, a workaround)? Add it to the right
  `docs/kb/*.md` in the same change, with the measurement and the date.
- Commits run gitleaks, detect-secrets and a PII check (`.pre-commit-config.yaml`). Never put
  real workspace names, home paths, emails or tokens in code, tests, fixtures or docs; use
  made-up names in sample data.
