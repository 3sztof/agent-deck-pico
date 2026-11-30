# The tray app on Linux

Measured on Omarchy (Hyprland, Quickshell 0.3.2 as the panel, libayatana-appindicator 0.6.1,
pystray 0.19.5). Code: `tray/agent_deck_tray/linux_tray.py`, `menu.py`, `guide_gtk.py`.

## pystray's AppIndicator backend closed open menus (2026-11-30)

- The app called `icon.update_menu()` on every refresh (each bridge state change and every
  5 s). pystray then builds a new `Gtk.Menu` and calls `set_menu`. `dbus-monitor` on the
  running app showed `LayoutUpdated` plus `RegisterStatusNotifierItem` to the watcher every
  1 to 2 s.
- A probe indicator (`AyatanaAppIndicator3`) that called `set_menu` every 1.5 s
  re-registered with the watcher on every call. `set_title` and `set_icon` did not.
- Quickshell's tray menu (`omarchy.tray`) shows an open submenu from the old menu's entries.
  When the layout is replaced, they are destroyed and the submenu empties or closes. That
  was the "menu disappears when I go to Mode" bug.
- libayatana doesn't export `ItemIsMenu`, and nothing handles `Activate`. Quickshell opens
  the menu on left click only for `onlyMenu` items, so left click did nothing.
- pystray points `IconName` at a temp PNG (`/tmp/tmpXXXX`) that it deletes and rewrites on
  each icon change.

## The app's own StatusNotifierItem (2026-11-30)

`linux_tray.Icon` exports `org.kde.StatusNotifierItem` on `Gio` with `ItemIsMenu = true`
and `IconPixmap` (ARGB32, big-endian, 22 and 44 px). The menu is served by libdbusmenu-glib
(`Dbusmenu.Server`, a dependency of libayatana-appindicator on Arch). It registers once, and
again only when the watcher's name gets a new owner (the panel restarted).

`menu.structure()` decides between rebuilding and updating in place. Elapsed times, the
summary, the board line and checkmarks change with `property_set` on the existing items. The
panel sees `ItemsPropertiesUpdated` and keeps the open submenu.

Measured with the app running and two agents working: in 20 s it sent no `LayoutUpdated`
and no re-registration, 6 `ItemsPropertiesUpdated`, and `NewIcon`/`NewTitle` only when the
state changed. The watcher listed the item once. To repeat:

```sh
N=$(busctl --user get-property org.kde.StatusNotifierWatcher /StatusNotifierWatcher \
    org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems \
    | grep -o 'org.kde.StatusNotifierItem-[0-9]*-1')
timeout 20 dbus-monitor --session "sender=$N" | grep -o 'member=[A-Za-z]*' | sort | uniq -c
busctl --user call $N /MenuBar com.canonical.dbusmenu GetLayout iias 0 1 0   # the menu
```

When `Dbusmenu` or `Gio` can't load, the app logs "own tray item unavailable" and falls back
to pystray (the old behaviour).

Not yet observed by hand: left click opening the menu, and Mode staying open for 30 s. The
D-Bus side above is measured; the clicks need a person at the panel.

## Shibumi bar (2026-11-30)

The Shibumi bar embeds `omarchy.tray` with its own settings (group `G3` in
`~/.config/omarchy/shell.json`). The pins from Omarchy's own bar don't apply there, so the
icon starts in Shibumi's "Tray Apps" drawer until you pin it. In that drawer a left click
calls `activate()` unless the item is `onlyMenu`, which is now the case. `[INFERENCE]` until
checked with the Shibumi bar active.

## The setup guide's look (2026-11-30)

uv's standalone CPython ships Tk 9.0 without Xft. Under XWayland,
`tkinter.font.families()` returned one family, `fixed`, so the Tk guide used the X11 bitmap
font. On Linux the guide is now GTK 3 (`guide_gtk.py`), which uses the desktop font
(Adwaita Sans 11 here) and the GTK theme.

Dark mode: GTK 3 only reads the theme name. Omarchy's theme script sets both `gtk-theme`
(`Adwaita-dark`) and `color-scheme` (`prefer-dark`). GNOME keeps the name `Adwaita` and sets
only `color-scheme`. The guide also reads `org.freedesktop.appearance color-scheme` from the
settings portal (1 = dark) and sets `gtk-application-prefer-dark-theme`, following changes
while it is open. Checked: with the theme name forced to `Adwaita` and the portal at 1, the
guide drew dark.
