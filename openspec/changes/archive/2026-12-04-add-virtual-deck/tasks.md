# Tasks

## 1. The deck on CPython

- [x] 1.1 `tray/agent_deck_tray/virtual_hw/`: stand-ins for `picographics`, `pimoroni`,
  `machine`, `micropython`, `picovector`, plus `time.ticks_*`. Test in new
  `tray/tests/test_virtual_deck.py`: every `app.page` screen renders without errors.
- [x] 1.2 `device/gfx.py`: on CPython the viper blitter and row shift get 16-bit pixels and bytes. Verify `make check`, a
  board shot of a text screen unchanged (`make shot PAGE=Busy`), and the CPython test.

## 2. Bridge connection

- [x] 2.1 `host/deck_socket.py`: virtual-deck.sock in the bridge's private run directory; `Service` serves it alongside
  the serial port. Test in `host/test_bridge.py`: snapshots reach a socket deck, answers
  come back, it counts as a deck for approvals while connected.
- [x] 2.2 Lock sync and "first answer wins" across two decks: the same `serve()` and approval
  server serve both (covered by the existing lock and reply tests).

## 3. Window

- [x] 3.1 `virtual_deck.py`: Tk window (always on top), the framebuffer at 1x (2x by setting), drawn buttons
  and LED, q w / a s keys. Check by hand with a screenshot on macOS.
- [x] 3.2 Menu item Show / Hide virtual deck, remembered across restarts. Test in
  `tray/tests/test_menu.py`.

## 4. Docs

- [x] 4.1 README (try it without hardware), docs/using.md, docs/kb entry with the measured
  numbers.
