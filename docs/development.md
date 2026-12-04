# Development

## Working from a checkout

Regular users install the app and do everything from it ([README](../README.md#get-started)).
From a checkout, the `make` targets do the same steps with your working tree, which is what
you want while changing the code. They need [uv](https://docs.astral.sh/uv/).

```sh
make setup                  # host tools into .venv
make firmware flash         # MicroPython on a board in BOOTSEL mode (BOOT_VOLUME=... if not found)
make deploy                 # lib/ + device/ (+ ~/.config/agent-deck/config.py) onto the board
make deck                   # the bridge in the foreground, instead of the app
make tray-install           # or: install the app from this checkout
make cmux-setup             # cmux hooks for every agent on PATH (cmux app), then cmux-check
make herdr-app-check        # herdr app: herdr-core's terminals, hook and plugin status
make herdr-check            # herdr / cmux-tui: session, agents, hook and plugin status
make tui-check
make claude-hook            # a Claude hook block pointing at this checkout's host/agent_hook.py
```

Run either the app or `make deck`, not both: they compete for the board's serial port. Stop
both before `make deploy`, `make shot` or `make repl` (the app's own board install pauses
itself). `make deck` reads `host/settings.py` and then `~/.config/agent-deck/settings.py`, the
same as the app, but ignores the app's **Mode** choice. Set `BACKEND` and `SESSION` in your
settings file, or run `make deck` inside the multiplexer. `make deck PORT=/dev/cu.usbmodem101`
picks a port.

On macOS, `make deck` started in a cmux terminal works with cmux's default socket mode
(**cmux processes only**). Started anywhere else it needs the socket password
([setup](setup.md#cmux-socket-access)); it reads `$CMUX_SOCKET_PASSWORD`, then the file named
by `$CMUX_SOCKET_PASSWORD_FILE`, then the Keychain item the setup guide saves.

Don't load the OpenCode plugin from the checkout and through the app (**Connect OpenCode**)
at the same time: OpenCode would load it twice.

## Planning with OpenSpec

Features are planned with [OpenSpec](https://openspec.dev) (`npm install -g
@fission-ai/openspec`). `openspec/specs/` describes how the deck, the bridge and the app
behave now; each planned change is a folder in `openspec/changes/` with a proposal, spec
changes, a design and a task list. `openspec list` shows open changes, `openspec validate
--all --strict` checks them. The agent skills (`openspec-propose`, `-apply-change`,
`-archive-change`, ...) are not in the repo: run `openspec init --tools <your agent>` once in
the checkout (for example `--tools opencode` or `--tools claude`) and OpenSpec writes them for
your agent version. `openspec update` refreshes them after an OpenSpec upgrade. They are
gitignored. The project's own skill, `pico-display-micropython`, is tracked in `.agents/skills/`.

## Commands

```sh
make setup                                             # host tools into .venv
make hooks                                             # secret / PII scans before every commit
make check                                             # ruff + mpy-cross for all device code
make test                                              # host tests: bridge, device state, reporter, tray
make shot PAGE=Ask                                     # build/shots/Ask.png (needs the board, bridge stopped)
uv run --group dev python tools/dev.py run \
    tools/deck-device/completion_test.py               # completion + LED regression checks
uv run --group dev python tools/dev.py shot Agents \
    --setup "app.page('Multi', theme_name='glitch_ghost')"   # any screen, any theme
make demo                                              # docs/demo/ stills + GIF, made-up data
uv run --group dev python tools/button_map.py         # docs/demo/buttons.png (after make demo)
uv run --project tray python tools/icon_sheet.py      # docs/demo/menubar-icons.png
make live                                              # restore the deck after shots/tests
```

Screens for `PAGE`: `Agents`, `Ask`, `Question`, `Multi`, `Plan`, `Busy`, `Done`, `Failed`, `Idle`, `Boot`, `NoHost`; sample data is in `tools/deck-device/app.py`. For service mode, use `--raw --setup "app.page('Agents'); m.service()"`.

## Devcontainer and commits

`.devcontainer/` is the plain `mcr.microsoft.com/devcontainers/base:debian-12` image with git,
for editing and committing. Tests, hooks, flashing, deploying, shots and the bridge run on the
Mac: Docker Desktop can't pass USB devices through.

Every commit runs `.pre-commit-config.yaml`: gitleaks and detect-secrets for credentials, and
`tools/pii_check.py` for personal data (home-directory paths, email addresses, and the words in
your local, gitignored `.pii-denylist`: put your workspace names, employer and aliases there).
`make hooks` installs them in a clone; `make scan` runs them
over every file. Use made-up names in sample data and tests.

Commits are GPG-signed. In the devcontainer, VS Code forwards your host's gpg-agent, so the
secret key never enters the container. To sign there, import your public key once:
`curl -fsSL https://github.com/<you>.gpg | gpg --import`.

| Path | Purpose |
|---|---|
| `device/main.py` | Screens, buttons, LED |
| `device/deck_state.py` | Completion, reply, button-hold, LED and "most urgent" logic; tested on the host (`host/test_device_state.py`) |
| `device/theme.py` | The seven themes: colour roles, pixel-art pet and moods, backdrops, boot / service / no-host screens |
| `device/gfx.py` | Raster drawing: sprites, text, bars, Matrix rain, synthwave grid, glitch effects |
| `device/glyphs.py` | Spleen 6x12 and 8x16 pixel fonts (BSD 2-Clause), generated by `tools/bdf2py.py` |
| `device/link.py` | USB serial JSON lines |
| `lib/` | Device library shared with the boot splash: hardware pins and orientation, UI helpers, the pet, fonts |
| `host/bridge.py` | cmux <-> board: snapshots, replies, open-in-cmux, socket password |
| `host/herdr_core.py`, `host/herdr.py`, `host/cmux_tui.py` | Backends for the herdr app (herdr-core), the herdr terminal multiplexer and cmux-tui |
| `host/tabs.py` | Per-tab state from cmux events, hook sessions and reporter files |
| `host/deviceset.py` | The board's file set and code version (shared by `make deploy` and the menu bar app); appends your `~/.config/agent-deck/config.py` |
| `host/userconfig.py` | Your settings files in `~/.config/agent-deck/` (bridge and board) |
| `tray/` | Menu bar app (its own uv package): setup guide, firmware flashing (`firmware.py`), agent hook / plugin install (`integrations.py`) |
| `tools/release.py` | The app's version in its three files; `make release` and the release workflow use it |
| `.github/workflows/` | CI (`ci.yml`) and releases (`release.yml`) |
| `opencode/` | Optional OpenCode execution reporter |
| `tools/dev.py`, `tools/device/`, `tools/deck-device/` | Device tooling: quiet boot, screenshots, device scripts |
| [`docs/kb/`](kb/README.md) | Measured findings (cmux, display, memory, workflow); read before changing an area |
| `docs/vendor/` | Pimoroni and MicroPython reference docs (API source of truth) |

## CI and releases

`.github/workflows/ci.yml` runs on every push to `main` and on pull requests:

| Job | Runs |
|---|---|
| check + test (Linux, Python 3.12 and 3.14) | `make check`, `make test` (host, tools, OpenCode plugin, tray), the version files agree |
| tray tests (macOS) | `make test-tray` on macOS, where the app uses AppKit and the Keychain |
| secret + PII scan | gitleaks over the whole history, then every pre-commit hook over every file (the PII check runs without your local `.pii-denylist`) |
| build the app package | `uv build` in `tray/`, checks that the wheel carries the bridge and the board's code; uploads both files as the `agent-deck-tray` artifact |

A release is a tag `v<version>`. The app's version lives in `tray/pyproject.toml`,
`tray/agent_deck_tray/__init__.py` and `tray/uv.lock`; `tools/release.py` keeps them equal.

```sh
make release VERSION=0.2.0        # bump all three, commit, signed tag v0.2.0 (on main, clean tree)
git push origin main v0.2.0       # publishes it
```

The tag starts `.github/workflows/release.yml`: it checks the tag against the version, runs
all of CI, then creates the GitHub release "Agent Deck 0.2.0" with the wheel, the sdist and
`SHA256SUMS`, marked latest. Installed apps find it within a day (or at once with **Check for
updates**) and install the tag with `uv tool install`. A tag that doesn't match the version
fails before anything is published; delete it (`git push origin :v0.2.0`), fix, tag again.

## Fonts

Text uses the [Spleen](https://github.com/fcambus/spleen) pixel fonts by Frederic Cambus
(BSD 2-Clause, notice in `device/glyphs.py`): 6x12 for labels and hints, 8x16 for anything
you read. `gfx.text` draws them with a viper blitter straight into the framebuffer, because
the firmware's own fonts are either small (bitmap6 / bitmap8) or blocky when scaled. Big
headings and cards (scale 3+) still use bitmap8 scaled up. To regenerate or change a size,
see the docstring in `tools/bdf2py.py`. Spleen is fixed-width ASCII; the bridge already folds
text to ASCII.

## 3D-printed case

`case/` holds the OpenSCAD source of the case and stand, the rendered views and a print guide
([`case/README.md`](../case/README.md)). `make case` renders every part and view and runs mesh
checks (one watertight solid per part, the front's back open, the cable bar clear of the
stand). It needs OpenSCAD 2025 or newer (`brew install --cask openscad@snapshot`).

The STLs are not tracked: CI renders and checks them on every push (job "case"), and each
release attaches them as `agent-deck-case-<version>.zip`.
