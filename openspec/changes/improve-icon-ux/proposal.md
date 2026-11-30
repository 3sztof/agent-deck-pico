# Proposal

## Why

The app's icons were improved once (a native template image in the menu bar, an app icon on
macOS's grid, the setup guide named "Agent Deck" in the Dock), but they were only checked as
rendered images, never in the real menu bar, Dock, Launchpad or a Linux panel. The setup
guide's Dock name relies on a Tk process renaming itself, which may not hold. The icon UX
needs a proper pass: checked in place, consistent across macOS and Linux, and documented.

## What Changes

- Check each icon in place on macOS (light and dark menu bars, highlighted, Dock, Launchpad,
  Spotlight, Finder) and on one Linux panel (Waybar or KDE), with screenshots in
  docs/demo/ and findings in docs/kb/.
- Fix what the check finds. Known candidates:
  - the setup guide may still show "Python" in the Dock: if renaming the Tk process doesn't
    hold, run the guide from the app bundle's own executable so macOS names it from the
    bundle;
  - the Linux tray icon is a flat white PNG on every panel: draw it for the panel's
    light/dark theme, or ship a symbolic SVG icon theme entry;
  - the no-board look (hollow deck) and the status dot may be too small to tell apart at
    18 pt: adjust sizes from the in-place check.
- One icon source: the app icon, the menu bar shape and the docs/demo/menubar-icons.png sheet
  are drawn from the same functions, so they can't drift.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tray-app`: the "Native look" requirement grows to cover the Dock name for every app
  window, Launchpad/Spotlight, and Linux panels.

## Impact

- `tray/agent_deck_tray/icons.py`, `macos.py`, `guide.py`, `autostart.py`;
  `tools/icon_sheet.py` (docs sheet).
- Possibly the app bundle's launcher (to run the guide from the bundle).
- No device or bridge change.
