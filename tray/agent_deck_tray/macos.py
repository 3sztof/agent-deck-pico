"""macOS-only touches pystray and Tk don't do. Every function is a no-op elsewhere, or when
AppKit can't be imported, so callers don't need to check.

- set_status_image: the menu bar icon as a template NSImage (macOS tints it to match the
  menu bar and the highlight, like system icons) with the status colour filling its screen
  in its own colour. pystray only sets a flat PNG, which looked off next to native icons.
- dock_identity: a window from this Python process (the setup guide) shows in the Dock as
  "Agent Deck" with the app's icon, not as "Python 3.14" with a generic one.
"""

import io
import sys

MAC = sys.platform == "darwin"


def _nsimage(pil, points):
    from AppKit import NSImage
    from Foundation import NSData

    b = io.BytesIO()
    pil.save(b, "png")
    img = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(b.getvalue(),
                                                                       len(b.getvalue())))
    img.setSize_((points, points))
    return img


def status_image(level, board):
    """An NSImage for the status item: the template shape, plus the dot when there is one.
    A template image may not carry colour, so with a dot the shape is drawn in the menu
    bar's own label colour into a non-template image."""
    from AppKit import (
        NSColor,
        NSCompositingOperationSourceAtop,
        NSImage,
        NSRectFillUsingOperation,
    )

    from agent_deck_tray import icons

    pt = icons.MENU_PT
    shape = _nsimage(icons.tray_template(2 * pt, board, level), pt)
    dot = icons.tray_dot(level, 2 * pt, board)
    if dot is None:
        shape.setTemplate_(True)
        return shape

    def draw(rect):
        shape.drawInRect_(rect)
        NSColor.labelColor().set()  # follows light / dark menu bars
        NSRectFillUsingOperation(rect, NSCompositingOperationSourceAtop)
        _nsimage(dot, pt).drawInRect_(rect)
        return True

    return NSImage.imageWithSize_flipped_drawingHandler_((pt, pt), False, draw)


def set_status_image(icon, level, board):
    """Put status_image on a running pystray darwin Icon. False when it can't (not macOS,
    pystray changed): the caller keeps pystray's own image then."""
    if not MAC:
        return False
    try:
        item = icon._status_item  # pystray's NSStatusItem (pystray 0.19)
        item.button().setImage_(status_image(level, board))
        return True
    except Exception:
        return False


def update_menu(icon, items):
    """Change titles, enabled and checkmarks of a running pystray darwin Icon's NSMenu in
    place (items: menu.Item rows with the structure the menu was built from), so an open
    menu stays open. False when it can't (not macOS, pystray changed): the caller rebuilds
    the menu then."""
    if not MAC:
        return False
    try:
        from AppKit import NSOffState, NSOnState

        nsmenu = icon._menu_handle[0]  # pystray 0.19: (NSMenu, callbacks)

        def walk(nsmenu, items):
            for ns, it in zip(nsmenu.itemArray(), items, strict=False):
                if ns.isSeparatorItem():
                    continue
                if ns.title() != it.text:
                    ns.setTitle_(it.text)
                _set_dot(ns, it.colour)
                ns.setEnabled_(it.enabled)
                if it.checked is not None:
                    ns.setState_(NSOnState if it.checked else NSOffState)
                if it.submenu is not None and ns.submenu() is not None:
                    walk(ns.submenu(), it.submenu)

        walk(nsmenu, items)
        return True
    except Exception:
        return False


def activate():
    """Bring this process's windows to the front with keyboard focus (Tk's focus_force alone
    doesn't take focus from another app on macOS)."""
    if not MAC:
        return
    try:
        from AppKit import NSApplication

        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        pass


_dots = {}  # status level -> NSImage (12 pt), made once


def _set_dot(ns, level):
    """A session row's coloured status dot as the menu item's image (None: no image)."""
    if level is None:
        if ns.image() is not None:
            ns.setImage_(None)
        return
    if level not in _dots:
        from agent_deck_tray import icons

        _dots[level] = _nsimage(icons.status_dot(level, 24), 12)
    if ns.image() is not _dots[level]:
        ns.setImage_(_dots[level])


def set_menu_dots(icon, items):
    """After pystray (re)built the NSMenu: the dots on the session rows. False when it
    can't (not macOS, pystray changed)."""
    if not MAC:
        return False
    try:
        nsmenu = icon._menu_handle[0]
        for ns, it in zip(nsmenu.itemArray(), items, strict=False):
            if not ns.isSeparatorItem():
                _set_dot(ns, it.colour)
        return True
    except Exception:
        return False


def dock_identity(name="Agent Deck"):
    """Name and icon of this process in the Dock and the app switcher."""
    if not MAC:
        return
    try:
        from AppKit import NSApplication, NSBundle

        from agent_deck_tray import icons

        info = NSBundle.mainBundle().infoDictionary()
        if info is not None:
            info["CFBundleName"] = name
        NSApplication.sharedApplication().setApplicationIconImage_(
            _nsimage(icons.app_icon(512), 512))
    except Exception:
        pass
