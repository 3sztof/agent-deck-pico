SHELL := /bin/bash

# Same pin and checksum as the app's Board > Flash firmware (tray/agent_deck_tray/firmware.py).
FW_VERSION  ?= v1.29.0-2
# pragma: allowlist nextline secret
FW_SHA256   ?= fbe9ad381f4aeaa185c2dbdc9f5a96e2c568d0c971182d9e33988f34cae8fd81
SHA256SUM   := $(or $(shell command -v sha256sum 2>/dev/null),shasum -a 256)
FW_FILE     := pico2_w-$(FW_VERSION)-pimoroni-micropython.uf2
FW_URL      := https://github.com/pimoroni/pimoroni-pico/releases/download/$(FW_VERSION)/$(FW_FILE)
BOOT_VOLUME ?= $(firstword $(wildcard /Volumes/RP2350 /run/media/$(USER)/RP2350 /media/$(USER)/RP2350) /Volumes/RP2350)
FONTS_VER   ?= v1.1.1
# Optional: PORT=/dev/cu.usbmodem101 (default: auto-detect first USB serial device)
PORT        ?= auto
export PORT

# The board's filesystem is lib/ (hardware, ui, pet, fonts, boot splash) plus device/, merged
# into build/stage with deck_version.py (host/deviceset.py) and copied to / on the board.
STAGE := build/stage

# Always `resume` (no soft reset): re-initialising PicoGraphics/PicoVector after a soft reset
# hangs the board (C++ objects live on the MicroPython heap via cppmem). Use hard resets only.
MPR := uv run --group dev mpremote connect $(PORT) resume
DEV := uv run --group dev python tools/dev.py

.PHONY: help setup firmware flash check stage deploy quiet live shot deck test-host test-tray \
	test cmux-setup cmux-check tui-check herdr-check herdr-app-check claude-hook run repl reset ls df fonts tray-install hooks scan demo demo-themes release case

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## Install host tooling (mpremote, mpy-cross, ruff, pytest, stubs) into .venv
	uv sync --group dev

hooks: ## Install the pre-commit secret / PII scans for this clone
	uv run --group dev pre-commit install --install-hooks

scan: ## Run the secret / PII scans over every file (what the commit hook runs on staged ones)
	uv run --group dev pre-commit run --all-files

release: ## Bump the app to VERSION, commit and sign tag vVERSION (push it to publish: docs/development.md)
	@test -n "$(VERSION)" || { echo "usage: make release VERSION=x.y.z"; exit 1; }
	@git diff --quiet HEAD || { echo "commit or stash your changes first"; exit 1; }
	@test "$$(git branch --show-current)" = main || { echo "release from main"; exit 1; }
	uv run python tools/release.py bump $(VERSION)
	git add tray/pyproject.toml tray/agent_deck_tray/__init__.py tray/uv.lock
	git commit -m "release: Agent Deck $(VERSION)"
	git tag -s v$(VERSION) -m "Agent Deck $(VERSION)"
	@echo "Tagged v$(VERSION). Publish: git push origin main v$(VERSION)"

firmware: firmware/$(FW_FILE) ## Download Pimoroni MicroPython for Pico 2 W

firmware/$(FW_FILE):
	mkdir -p firmware
	curl -fL -o $@.part $(FW_URL)
	@echo "$(FW_SHA256)  $@.part" | $(SHA256SUM) -c - || { rm -f $@.part; exit 1; }
	mv $@.part $@

flash: firmware ## Copy firmware to a Pico in BOOTSEL mode (hold BOOTSEL while plugging in)
	@test -d $(BOOT_VOLUME) || { echo "$(BOOT_VOLUME) not mounted: hold BOOTSEL and plug in USB"; exit 1; }
	cp firmware/$(FW_FILE) $(BOOT_VOLUME)/

# -march=armv7emsp: RP2350 (Cortex-M33 + FPU), so @micropython.viper/native code compiles too.
check: ## Lint everything + compile all device code (lib/, device/) with mpy-cross
	uv run --group dev ruff check .
	@rm -rf build/mpy && mkdir -p build/mpy
	@find lib device -name '*.py' -not -path '*/__pycache__/*' | while read f; do \
		mkdir -p build/mpy/$$(dirname $$f); \
		uv run --group dev mpy-cross -march=armv7emsp -o build/mpy/$${f%.py}.mpy $$f || exit 1; \
	done && echo "mpy-cross: ok"

stage: ## Merge lib/ + device/ into build/stage with deck_version.py (what lands on the board)
	@v=$$(uv run --group dev python host/deviceset.py lib device $(STAGE)) && echo "staged $(STAGE), version $$v"

# Parks the running deck first (quiet boot): copying over a running deck has hung it until a
# replug. docs/kb/workflow.md.
deploy: check stage ## Copy the deck to the board's flash and hard-reset into it
	$(DEV) quiet
	cd $(STAGE) && uv run --group dev mpremote connect $(PORT) resume cp -r $$(ls -A) : + reset

quiet: ## Hard-reset WITHOUT starting the deck (for device scripts / profiling)
	$(DEV) quiet

live: ## Hard-reset into the deck (after shots and device tests)
	$(DEV) live

shot: ## Screenshot a screen to build/shots/<PAGE>.png, e.g. make shot PAGE=Ask [SETUP='...']
	$(DEV) shot $(PAGE) $(if $(SETUP),--setup "$(SETUP)")

deck: ## Run the bridge in the foreground (cmux <-> board; holds the port; the menu bar app does the same)
	uv run --group dev python host/bridge.py $(if $(filter-out auto,$(PORT)),--port $(PORT))

test-host: ## Bridge + device state + reporter tests (no board needed)
	uv run --group dev pytest -q host tools
	node --test opencode/reporter.test.js opencode/deck.test.js

test-tray: ## Menu bar app tests (no board needed)
	cd tray && uv run --group dev pytest -q

test: test-host test-tray ## All host-side tests

# 3D-printed case (case/README.md). Needs OpenSCAD 2025+ (brew install --cask openscad@snapshot).
OPENSCAD ?= openscad
CASE_SCAD := case/agent_deck_case.scad
CASE_PARTS := front tab_test back back_snap stand stand_snap stand_plain stand_plain_snap cable_bar
# name:part:camera (translate x,y,z, rotate x,y,z, distance), all from the same SCAD file
CASE_VIEWS := assembly:assembly:0,0,0,62,0,28,0 \
	assembly-back:assembly:0,0,0,62,0,208,0 \
	assembly-snap:assembly_snap:0,0,0,62,0,28,0 \
	snap-detail:snap_detail:0,0,0,90,0,0,0 \
	assembly-cut:assembly_cut:0,0,0,90,0,90,0 \
	exploded:exploded:0,0,0,62,0,28,0 \
	inserts:inserts:0,0,0,50,0,0,0 \
	back:back:0,0,0,55,0,25,0 \
	section:section:0,0,0,90,0,90,0 \
	stand-under:stand_under:0,0,0,180,0,0,0 \
	cable-in:cable_in:0,0,0,150,0,20,0 \
	front:front_face:0,0,0,0,0,0,0

case: ## Render the case parts to case/stl/ and the views to case/img/, then check the meshes
	@mkdir -p case/stl case/img build
	@for p in $(CASE_PARTS); do \
		$(OPENSCAD) -q -D 'part="'$$p'"' -o case/stl/agent-deck-$$p.stl $(CASE_SCAD) || exit 1; \
		echo "  case/stl/agent-deck-$$p.stl"; \
	done
	@for v in $(CASE_VIEWS); do \
		n=$${v%%:*}; r=$${v#*:}; p=$${r%%:*}; c=$${r#*:}; \
		r=; case $$p in assembly_cut|section|snap_detail|tabs|front_face) r=--render;; esac; \
		$(OPENSCAD) -q $$r -D 'part="'$$p'"' -o case/img/$$n.png --imgsize=1200,900 \
			--colorscheme=Tomorrow --camera=$$c --viewall --autocenter --projection=p $(CASE_SCAD) || exit 1; \
		echo "  case/img/$$n.png"; \
	done
	@# the stand and the cable bar must not overlap: their intersection renders empty
	@$(OPENSCAD) -D 'part="stand_bar_overlap"' -o build/case-overlap.stl $(CASE_SCAD) 2>&1 \
		| grep -q "top level object is empty" && echo "  cable bar and stand: no overlap" \
		|| { echo "FAIL the cable bar overlaps the stand"; exit 1; }
	uv run --no-project --with trimesh --with numpy --with scipy --with networkx \
		--with shapely --with rtree python case/check_meshes.py case/stl

demo: ## README screenshots + GIF (docs/demo/) from the board on made-up data (bridge stopped)
	uv run --group dev python tools/demo.py

demo-themes: ## README theme gallery (docs/demo/themes/) from the board (bridge stopped)
	uv run --group dev python tools/demo.py --themes

tray-install: ## Install the menu bar app from this checkout (uv tool) and start it at login
	uv tool install --force ./tray
	"$$(uv tool dir --bin)/agent-deck" install
	@command -v agent-deck >/dev/null || echo "Add $$(uv tool dir --bin) to PATH for the agent-deck command: uv tool update-shell"

# cmux integration (docs: docs/setup.md). `cmux hooks <agent> install` is idempotent.
CMUX ?= $(or $(shell command -v cmux 2>/dev/null),/Applications/cmux.app/Contents/Resources/bin/cmux)
# Agents with a `cmux hooks <agent> install`. Claude Code and Pi are absent on purpose: cmux's
# wrappers inject their hooks when you start them in a cmux terminal.
CMUX_AGENTS ?= opencode omp codex gemini cursor copilot grok kiro amp codebuddy factory qoder

cmux-setup: ## Install cmux hooks for every agent on PATH, then show what the deck can do with each
	@test -x "$(CMUX)" || { echo "cmux CLI not found (install cmux.app, or CMUX=/path/to/cmux)"; exit 1; }
	@$(CMUX) rpc workspace.list '{}' >/dev/null 2>&1 || { echo "cmux app isn't running (or its socket isn't reachable)"; exit 1; }
	@for a in $(CMUX_AGENTS); do \
		bin=$$a; [ $$a = cursor ] && bin=cursor-agent; \
		if command -v $$bin >/dev/null 2>&1; then \
			printf '%-10s ' $$a; $(CMUX) hooks $$a install --yes 2>&1 | tail -1; \
		fi; \
	done
	@for a in claude pi; do command -v $$a >/dev/null 2>&1 && printf '%-10s %s\n' $$a "hooks come from the cmux wrapper (nothing to install)"; done; true
	@echo "Restart running agents: they load hooks at startup."
	@$(MAKE) --no-print-directory cmux-check

cmux-check: ## Show which agents have cmux hooks and whether the deck can approve their requests
	@printf '%-10s %-8s %-14s %s\n' agent on-PATH hooks deck
	@chk() { a=$$1; bin=$$2; file=$$3; deck=$$4; \
		p=no; command -v $$bin >/dev/null 2>&1 && p=yes; \
		h=missing; [ -z "$$file" ] && h=wrapper; [ -n "$$file" ] && [ -e "$$file" ] && h=installed; \
		[ $$p = no ] && [ $$h = missing ] && return 0; \
		printf '%-10s %-8s %-14s %s\n' $$a $$p $$h "$$deck"; }; \
	chk claude   claude   ""                                          "approve + status"; \
	chk opencode opencode ~/.config/opencode/plugins/cmux-feed.js     "approve + status"; \
	chk gemini   gemini   ~/.gemini/settings.json                     "approve + status"; \
	chk cursor   cursor-agent ~/.cursor/hooks.json                    "approve + status"; \
	chk copilot  copilot  ~/.copilot/hooks/cmux.json                  "approve + status"; \
	chk pi       pi       ""                                          "status + context (no approvals)"; \
	chk codex    codex    ~/.codex/hooks.json                         "status + context (no approvals)"; \
	chk omp      omp      ~/.omp/agent/extensions/cmux-omp-session.ts "status only (lifecycle hooks)"
	@echo "Agents in a container / VM / plain ssh can't reach cmux: they don't show on the deck."

# cmux-tui (Linux): its wrappers inject cmux's own Claude/Codex hooks. Approvals and context
# need the agent-deck hook (Claude) and plugin (OpenCode); docs/setup.md, "Linux".
TUI_SESSION ?= main

tui-check: ## cmux-tui: session socket, agents, hook providers and the deck's integrations
	@test -x "$(CMUX)" || { echo "cmux (cmux-tui) not on PATH"; exit 1; }
	@$(CMUX) --session $(TUI_SESSION) server status | grep -E '^(status|socket) '
	@$(CMUX) --session $(TUI_SESSION) agent list
	@$(CMUX) --json agent hook status | python3 -c 'import json,sys; [print("%-10s %s" % (p["provider"], p["state"])) for p in json.load(sys.stdin).get("providers", []) if p["state"] != "absent"]' 2>/dev/null || true
	@grep -qs 'agent_hook.py' ~/.claude/settings.json && echo "claude     agent-deck hook installed (approve + context)" || echo "claude     agent-deck hook missing: agent-deck connect claude"
	@{ test -f ~/.config/opencode/plugins/agent-deck/index.js || grep -qs 'agent-deck-pico/opencode\|opencode-agent-deck' ~/.config/opencode/opencode.json*; } && echo "opencode   agent-deck plugin installed (approve + context)" || echo "opencode   agent-deck plugin missing: agent-deck connect opencode"
	@ls -l /dev/ttyACM* 2>/dev/null; id -nG | grep -qw uucp || echo "serial: $$USER is not in uucp (docs/setup.md, Linux)"

# The herdr app (herdr-core): terminals, their status and the deck's integrations.
HC ?= $(or $(shell command -v herdr-core 2>/dev/null),$(HOME)/.local/bin/herdr-core)

herdr-app-check: ## herdr app: herdr-core's terminals with their status, and the deck's integrations
	@test -x "$(HC)" || { echo "herdr-core not found (install the Herdr app, or HC=/path/to/herdr-core)"; exit 1; }
	@"$(HC)" server status --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print("herdr-core", d["version"], "live terminals:", d["live"])'
	@"$(HC)" ls --json | python3 -c 'import json,sys; [print("%-5s %-10s %-8s %s" % (t["address"], t.get("agent") or "-", t.get("status") or "-", t.get("where") or "")) for t in json.load(sys.stdin)["terminals"]]'
	@grep -qs 'agent_hook.py' ~/.claude/settings.json && echo "claude     agent-deck hook installed (approve + context)" || echo "claude     agent-deck hook missing: agent-deck connect claude"
	@{ test -f ~/.config/opencode/plugins/agent-deck/index.js || grep -qs 'agent-deck-pico/opencode\|opencode-agent-deck' ~/.config/opencode/opencode.json*; } && echo "opencode   agent-deck plugin installed (approve + context)" || echo "opencode   agent-deck plugin missing: agent-deck connect opencode"

# herdr: same agent-deck hook and plugin as cmux-tui.
HERDR_SESSION ?= default

herdr-check: ## herdr: session, agents, herdr's own integrations and the deck's
	@command -v herdr >/dev/null || { echo "herdr not on PATH"; exit 1; }
	@herdr session list | awk -v s=$(HERDR_SESSION) 'NR==1 || $$1==s'
	@herdr --session $(HERDR_SESSION) agent list | python3 -c 'import json,sys; [print("%-8s %-10s %s" % (a["pane_id"], a.get("agent") or "?", a["agent_status"])) for a in json.load(sys.stdin)["result"]["agents"]] or print("no agents")'
	@herdr integration status | grep -E '^(claude|opencode|codex|pi|omp):' || true
	@grep -qs 'agent_hook.py' ~/.claude/settings.json && echo "claude     agent-deck hook installed (approve + context)" || echo "claude     agent-deck hook missing: agent-deck connect claude"
	@{ test -f ~/.config/opencode/plugins/agent-deck/index.js || grep -qs 'agent-deck-pico/opencode\|opencode-agent-deck' ~/.config/opencode/opencode.json*; } && echo "opencode   agent-deck plugin installed (approve + context)" || echo "opencode   agent-deck plugin missing: agent-deck connect opencode"
	@ls -l /dev/ttyACM* 2>/dev/null; id -nG | grep -qw uucp || echo "serial: $$USER is not in uucp (docs/setup.md, Linux)"

claude-hook: ## Print a Claude Code hook block pointing at this checkout (the app: agent-deck connect claude)
	@python3 -c 'import json,os; import shlex; c="python3 "+shlex.quote(os.path.abspath("host/agent_hook.py")); h=lambda t: [{"hooks":[{"type":"command","command":c,"timeout":t}]}]; print(json.dumps({"hooks":{"PermissionRequest":[dict(matcher="*",**h(120)[0])],"UserPromptSubmit":h(5),"PreToolUse":[dict(matcher="*",**h(5)[0])],"Stop":h(5)}},indent=2))'
	@echo "Merge this into ~/.claude/settings.json (keep your other hooks), then restart Claude." >&2

run: ## Hard-reset and attach to the deck's output
	$(MPR) reset
	@sleep 2
	$(MPR) repl

repl: ## Open the MicroPython REPL
	$(MPR) repl

reset: ## Hard reset the board
	$(MPR) reset

ls: ## List files on the board
	$(MPR) fs tree -s

df: ## Show the board's flash usage
	$(MPR) df

fonts: ## Download PicoVector Roboto .af fonts into lib/fonts (the boot splash uses them)
	mkdir -p build lib/fonts
	curl -fL -o build/roboto.zip https://github.com/pimoroni/picovector-fonts/releases/download/$(FONTS_VER)/Roboto_AlrightFont.zip
	unzip -o -j build/roboto.zip 'Roboto/Roboto-Regular.af' 'Roboto/Roboto-Bold.af' 'Roboto/OFL.txt' -d lib/fonts
