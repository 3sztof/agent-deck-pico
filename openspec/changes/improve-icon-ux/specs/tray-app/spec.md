# Spec Delta

## MODIFIED Requirements

### Requirement: Native look

On macOS the menu bar icon SHALL be a template image tinted like system icons, with the
status dot in its own colour, and every window of the app SHALL show as "Agent Deck" with
the app's icon in the Dock and the app switcher. The app icon SHALL show in Launchpad,
Spotlight and Finder. On Linux the tray icon SHALL be readable on light and dark panels and
the launcher entry SHALL have the app icon.

#### Scenario: Dark menu bar

- **WHEN** the menu bar is dark
- **THEN** the deck shape is light, as other menu bar icons are, and the dot keeps its colour

#### Scenario: Setup guide in the Dock

- **WHEN** the setup guide is open
- **THEN** the Dock and the app switcher show "Agent Deck" with the app icon, not "Python"

#### Scenario: After an app update

- **WHEN** the app is reinstalled with a new icon
- **THEN** Launchpad, Spotlight and Finder show the new icon without logging out

#### Scenario: Light Linux panel

- **WHEN** the panel's theme is light
- **THEN** the tray icon is dark enough to read, and the status dot keeps its colour
