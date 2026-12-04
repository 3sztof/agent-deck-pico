# Tasks

## 1. The deck on CPython

- [ ] 1.1 `tray/agent_deck_tray/virtual_hw/`: stand-ins for `picographics`, `pimoroni`,
  `machine`, `micropython`, `picovector`, plus `time.ticks_*`. Test in new
  `host/test_virtual_deck.py`: every `app.page` screen renders without errors.
- [ ] 1.2 `device/gfx.py`: plain-Python blitter when viper isn't real. Verify `make check`, a
  board shot of a text screen unchanged (`make shot PAGE=Busy`), and the CPython test.

## 2. Bridge connection

- [ ] 2.1 A deck socket in the bridge's private run directory; `Service` serves it alongside
  the serial port. Test in `host/test_bridge.py`: snapshots reach a socket deck, answers
  come back, both decks get snapshots.
- [ ] 2.2 Lock sync and "first answer wins" across two decks. Test in `host/test_bridge.py`.

## 3. Window

- [ ] 3.1 `virtual_deck.py`: Tk window (always on top), 2x framebuffer image, drawn buttons
  and LED, X / Y / A / B keys. Check by hand with a screenshot on macOS.
- [ ] 3.2 Menu item Show / Hide virtual deck, remembered across restarts. Test in
  `tray/tests/test_menu.py`.

## 4. Docs

- [ ] 4.1 README (try it without hardware), docs/using.md, docs/kb entry with the measured
  numbers.
