# Knowledge base

Findings from building agent-deck on real hardware. Each entry is something we **measured or
hit**, not general advice. Read the topic file before touching that area; add to it when you
learn something new (keep the "why" and the number).

agent-deck started inside a workshop repo next to a Wi-Fi dashboard app for the same board.
Some entries (heap fragmentation, the TLS reserve, `make test-fx`) were measured on that
dashboard. They are kept because the board, firmware and failure modes are the same; the
dashboard-only commands they mention don't exist in this repo.

| File | Read before |
|---|---|
| [cmux.md](cmux.md) | the bridge: cmux socket, events, Feed API, password mode, the USB serial link |
| [herdr-app.md](herdr-app.md) | the herdr app backend (`host/herdr_core.py`): herdr-core's socket and API, labels, "your turn", the window's commands |
| [herdr.md](herdr.md) | the herdr terminal multiplexer backend (`host/herdr.py`): socket API, ids, agent states |
| [hardware-display.md](hardware-display.md) | touching `lib/hardware.py`, screen speed, buttons, rotation |
| [graphics.md](graphics.md) | drawing, fonts, the pet, frame rate |
| [memory.md](memory.md) | caching data, large buffers, any `MemoryError` or lock-up |
| [networking.md](networking.md) | Wi-Fi on the deck: what the radio costs, heap fragmentation, TLS (`docs/ideas/wifi.md`) |
| [screen-lock.md](screen-lock.md) | the lock sync: reading the computer's lock state on macOS and Linux (`host/screenlock.py`) |
| [tray-linux.md](tray-linux.md) | the app's tray icon, menu and setup guide on Linux (`linux_tray.py`, `menu.py`, `guide_gtk.py`) |
| [workflow.md](workflow.md) | deploying, testing on the board, recovering a hung board |
| [practices.md](practices.md) | starting any task: how to profile, debug memory, verify visuals, scope |

Conventions:
- Device: Raspberry Pi Pico 2 W (RP2350), Pimoroni Pico Display Pack 2.0, Pimoroni MicroPython
  `pico2_w v1.29.0-2`. Numbers are from this exact setup.
- `[INFERENCE]` marks a claim we believe but have not measured.
- Dates are when the finding was verified.
- Use `docs/vendor/` (Pimoroni and MicroPython docs) as the API source of truth: old blog
  posts often target the pre-1.29 API.
