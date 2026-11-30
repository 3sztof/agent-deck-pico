# Proposal

## Why

On Linux (checked on Omarchy, Quickshell tray, 2026-11-30) the app's tray menu is hard to
use. It closes while you are in a submenu such as Mode. A left click does nothing. Under the
Shibumi bar the icon doesn't show where you expect it. The setup guide is drawn in a bitmap
font with unstyled widgets. All four come from how the app talks to the panel and from the
Tk build it runs on, not from the panel.

## What Changes

- **Stable menu.** The menu is rebuilt only when its structure changes, for example when an
  agent tab appears or goes away or an update line shows. Changing text such as elapsed
  times, the summary or the board line updates the existing items in place. An open menu or
  submenu stays open across refreshes. Today the whole menu is replaced every time the
  housekeeping loop or the bridge reports state, which was measured at every 1 to 2 s.
- **Left click opens the menu on Linux.** The tray item tells the panel it is menu-only, and
  a left click opens the menu. On macOS both clicks already open it; that stays.
- **A setup guide that looks native on Linux.** The guide uses GTK 3 on Linux, which the
  tray already loads. It follows the desktop's font, scaling and dark or light theme. macOS
  keeps the Tk guide. On Linux the guide no longer needs Tk.
- **Shibumi bar.** The tray item is the same under Omarchy's bar and the Shibumi bar. The
  docs say where the icon goes under Shibumi and how to pin it there, because Shibumi keeps
  its own pinned list.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tray-app`: adds requirements for a menu that stays open across refreshes, opening the
  menu with either click, and a native-looking setup guide on Linux.

## Impact

- `tray/agent_deck_tray/tray.py`: menu refresh. New `tray/agent_deck_tray/linux_tray.py`
  for the Linux tray item. `guide.py`: the window code splits into a Tk part (macOS) and a
  new GTK part (Linux). The checks stay shared.
- Dependencies: none new. PyGObject and `libayatana-appindicator` are already required on
  Linux. `libdbusmenu-gtk3` is already installed with it. `tk` stops being a Linux
  requirement.
- Docs: `tray/README.md`, `README.md` (Linux requirements), `docs/setup.md`, and a new
  `docs/kb/tray-linux.md` with the measured findings.
- No device or bridge change.
