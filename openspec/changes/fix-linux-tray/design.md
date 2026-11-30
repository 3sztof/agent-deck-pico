# Design

## Context

Findings from Omarchy (Quickshell 0.3.2, libayatana-appindicator 0.6.1, pystray 0.19.5,
uv's CPython 3.12.16), 2026-11-30:

- **The menu closes because it is replaced.** `TrayApp.refresh()` calls
  `icon.update_menu()` on every refresh: each bridge state change and every 5 s from the
  housekeeping loop. pystray's AppIndicator backend builds a new `Gtk.Menu` each time and
  calls `set_menu`. `dbus-monitor` showed the running app sending `LayoutUpdated` and
  `RegisterStatusNotifierItem` to the watcher every 1 to 2 s. A probe indicator that calls
  `set_menu` every 1.5 s re-registered on every call; changing only the title or the icon
  did not. Quickshell's tray menu (`omarchy.tray`, `Tray.qml`) keeps the open submenu as a
  live opener on the old menu entries. When the layout is replaced, those entries are
  destroyed and the popup empties or closes.
- **Left click does nothing.** libayatana's item does not export `ItemIsMenu`, and its
  `Activate` method has no handler. Quickshell opens the menu on left click only when
  `onlyMenu` (`ItemIsMenu`) is true; otherwise it calls `Activate`. pystray's AppIndicator
  backend sets `HAS_DEFAULT_ACTION = False` and doesn't connect a left-click action.
- **Shibumi.** The Shibumi bar embeds `omarchy.tray` with its own settings (group `G3` in
  `shell.json`), so the pinned list from Omarchy's bar (`"agent-deck"`) does not apply and
  the icon lands in Shibumi's "Tray Apps" drawer. In that drawer a left click calls
  `activate()` unless `onlyMenu` is true, so it does nothing. The re-registering above also
  churns the drawer's list. Not checked with Shibumi's bar active: `[INFERENCE]` until
  task 4.2.
- **The guide's font.** uv's standalone CPython ships Tk 9.0 built without Xft. Under
  XWayland `tkinter.font.families()` returns one family, `fixed`, so every label is the
  X11 bitmap font. ttk's `clam`/`default` themes add the dated widgets. GTK 3 and PyGObject
  are already loaded by the tray on Linux.

## Goals / Non-Goals

**Goals:**
- An open menu survives refreshes.
- One tray item per run, registered once.
- macOS behaviour unchanged except for fewer menu rebuilds.

**Non-Goals:**
- Changing the menu's items or wording.
- Theming the Linux icon for light panels (improve-icon-ux covers it).
- A settings window (add-settings-menus).

## Decisions

- **Own StatusNotifierItem on Linux, not pystray.** `linux_tray.py` exports
  `org.kde.StatusNotifierItem` over `Gio.DBusConnection` and the menu with
  `Dbusmenu.Server` (libdbusmenu-glib, a dependency of libayatana-appindicator). It sets
  `ItemIsMenu = true`, sends the icon as `IconPixmap` (ARGB32 from the PIL image), and
  registers with `org.kde.StatusNotifierWatcher` once, again only when the watcher restarts.
  `Dbusmenu.Menuitem.property_set` changes a label or toggle in place, which reaches the
  panel as `ItemsPropertiesUpdated`. The layout stays the same.
  Alternatives: patch pystray's backend (still libayatana: no `ItemIsMenu`, no in-place
  updates through `set_menu`); pystray's GTK backend (XEmbed, no tray on Wayland panels).
- **One menu model, two renderers.** `tray.py` keeps describing the menu as a list of
  pystray-like items (text, action, submenu, checked, enabled). A structure key (item
  kinds, nesting and actions' identity, not text) decides between rebuilding and
  updating in place. On macOS `update_menu()` runs only when the key changes, and the
  open `NSMenu` is not replaced for text-only changes. Linux uses the same key against
  the Dbusmenu tree.
  Alternative: compare the full text too and skip all updates while the menu is open.
  There is no reliable "menu is open" signal on SNI.
- **Mode and Session rows** count toward the structure (available modes, live session
  names). They change rarely, so the Session list may rebuild the menu when a session
  appears.
- **Guide on GTK on Linux.** `guide.py` keeps the checks and the actions. A `GtkGuide` class
  lays out the same rows with `Gtk.Box`, `Gtk.Label` and `Gtk.Button`, a header bar, and
  `Gtk.Image` status icons from the icon theme (`emblem-ok-symbolic`,
  `dialog-error-symbolic`, with a ✓/✗ fallback). It refreshes every 3 s with
  `GLib.timeout_add_seconds`. It stays a separate process, so a GTK main loop in the guide
  never blocks the tray. `open_guide` checks for PyGObject instead of `_tkinter` on Linux.
  Alternative: system Python with Arch's Tk, which has Xft. It needs a second interpreter
  and still looks like Tk.

## Risks / Trade-offs

- [A panel that ignores `ItemIsMenu`] → right click still opens the menu. `Activate` opens
  nothing, but logs once so the KB can record which panel.
- [Writing our own SNI exporter] → about 200 lines. Tests use a fake `Gio` bus object and
  check the exported properties and the menu tree. A device-free manual check on Quickshell
  and Waybar goes in the KB.
- [`Dbusmenu` typelib missing on some distros] → fall back to pystray with a log line, so
  the app still runs with the old behaviour.
- [GTK guide and Tk guide drift] → both render the same `checks()` results and `BUTTONS`
  table; only the widgets differ.

## Migration Plan

Ships in the next app release. Nothing to migrate: the tray id stays `agent-deck`, so a
panel's existing pin keeps working. Rollback is the previous release.
