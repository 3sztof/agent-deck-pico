# Spec Delta

## ADDED Requirements

### Requirement: Menu stays open

An open menu or submenu SHALL stay open while the app refreshes it. Text that changes, such
as elapsed times, the summary and the board line, SHALL update in place. Only a change in
which items exist SHALL rebuild the menu.

#### Scenario: Choosing a mode while agents work

- **GIVEN** an agent is working, so its elapsed time changes every few seconds
- **WHEN** you open Mode and wait 30 s before choosing an item
- **THEN** the Mode submenu is still open and shows the same items

#### Scenario: A new agent tab

- **WHEN** a new agent tab appears while the menu is closed
- **THEN** the next time you open the menu it has a row for that tab

### Requirement: Either click opens the menu

A left click and a right click on the icon SHALL both open the menu, on macOS and on Linux
panels that use the StatusNotifierItem tray.

#### Scenario: Left click on Linux

- **WHEN** you left-click the tray icon on a Quickshell, Waybar or KDE panel
- **THEN** the app's menu opens, the same one a right click opens

### Requirement: The tray item is the same on every panel

On Linux the app SHALL register one tray item with a fixed id and keep it registered for the
life of the app. Its icon SHALL be sent as image data, so it never points to a file that has
been deleted.

#### Scenario: Running under the Shibumi bar

- **WHEN** the app runs under Omarchy with the Shibumi bar
- **THEN** the panel's tray lists one Agent Deck item, and it can be pinned there

#### Scenario: Status changes

- **WHEN** the icon's status dot changes
- **THEN** the panel shows the new icon without the item being removed and added again

### Requirement: Native setup guide on Linux

On Linux the setup guide SHALL use the desktop's font, scaling and light or dark theme, and
SHALL run without Tk.

#### Scenario: Opening the guide on Omarchy

- **WHEN** you open Settings > Setup guide on Omarchy
- **THEN** the guide's text uses the desktop's sans-serif font, not a bitmap font
- **AND** its colours follow the GTK theme
