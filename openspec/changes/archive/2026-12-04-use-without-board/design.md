# Design

## Context

`Service.run()` (host/bridge.py) looks for a board every 3 s and only calls `serve()`, the
one place that builds snapshots, while a port is open. The app's menu reads
`state["snapshot"]`, which therefore stays empty (or stale from the last board session)
without a board.

## Decisions

### Snapshots without a board: in the wait loop

While no port is found, the wait loop builds a snapshot every RESEND_S (or at once on
`bridge.wake`) and publishes it, the same way `serve()` does, but writes nothing. `serve()`
is unchanged. Alternative: a separate "watcher" thread. Rejected: two threads would call
the backend's `snapshot()` at once, and it isn't written for that.

### The dot: an image per menu item, not text

`menu.Item` gets `colour` (a status level or None). macOS: `NSMenuItem.setImage_` with a
12 pt dot from `icons.status_dot(level)`, set after pystray builds the menu and in
`update_menu` (pystray has no image support). Linux: dbusmenu `icon-data` (PNG bytes) on the
item. `colour` is part of what `_apply` updates in place, not structure. Emoji were the
fallback, and rejected for looks (their orange isn't our amber).

### Idle rows get a grey dot

Every row gets a dot so the text lines up; idle and "no status" are grey.

### Wording

`status.board_line` says "not connected (optional)". The setup guide's board check becomes
optional: it still lists the step, but it no longer counts as unfinished. `level()` no longer
returns "noboard" when there is a snapshot (it already doesn't), and now there always is one.

## Risks / Trade-offs

- [Linux panels that ignore `icon-data`] -> the row shows without a dot; nothing else
  breaks. Tested on Omarchy later (no Linux machine here).
- [pystray rebuilds the NSMenu on structure changes] -> the images are set again after every
  rebuild, in the same call that sets the menu.
- [The backend is polled with no deck to show it to] -> at RESEND_S (3 s), the same cost
  as with a board.
