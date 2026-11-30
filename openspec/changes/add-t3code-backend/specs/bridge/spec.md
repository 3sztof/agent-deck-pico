# Spec Delta

## MODIFIED Requirements

### Requirement: Backends

The bridge SHALL support five sources of agent state: the herdr app (herdr-core), herdr
(terminal), the cmux app (macOS), cmux-tui, and T3 Code.

#### Scenario: Automatic choice

- **WHEN** no backend is set
- **THEN** it uses the one it runs in, else the herdr app when herdr-core's default socket
  exists, else on Linux herdr then cmux-tui, else on macOS the cmux app (herdr when the cmux
  app isn't installed)
- **AND** Automatic never picks T3 Code; it is chosen by hand, because it needs a sign-in

#### Scenario: Chosen by hand

- **WHEN** BACKEND is set in settings, or a mode is chosen in the app
- **THEN** that backend is used; the app's choice wins over the settings file
