"""The app's menu as plain data, and what decides between rebuilding it and changing it in
place. No UI imports, so it is tested on its own.

A menu is a list of Item and SEP. Its structure is which items exist, in which order, what
kind they are and, for items whose action depends on it (a mode, a session), their key. Tab
rows open whichever tab their slot shows when clicked, so agents changing order is not
structure either. Text,
enabled and checked are not structure: they change in place, so a menu the user has open
stays open (docs/kb/tray-linux.md). The renderers are linux_tray.py (Linux) and pystray
(macOS, and Linux when linux_tray can't load).
"""

from dataclasses import dataclass


@dataclass(eq=False)
class Item:
    text: str
    action: object = None  # called with no arguments; None for a label
    submenu: list = None
    checked: bool = None  # None: not checkable
    radio: bool = False
    enabled: bool = True
    key: str = ""  # what the action is about (a mode, a session), when that can change
    colour: str = None  # a status level: a dot in that colour before the text (session rows)


SEP = Item("-")


def clean(items):
    """Drop leading, trailing and repeated separators (pystray drops them too, so both
    renderers see the same list)."""
    out = []
    for i in items:
        if i is SEP and (not out or out[-1] is SEP):
            continue
        if i.submenu is not None:
            i.submenu = clean(i.submenu)
        out.append(i)
    while out and out[-1] is SEP:
        out.pop()
    return out


def structure(items):
    """A key that changes only when the menu must be rebuilt."""
    return tuple("-" if i is SEP else
                 (i.key, i.action is not None, i.checked is not None, i.radio,
                  None if i.submenu is None else structure(i.submenu))
                 for i in items)


def flatten(items):
    """Every item, depth first (a parent before its children)."""
    for i in items:
        yield i
        if i.submenu:
            yield from flatten(i.submenu)


def to_pystray(items, pystray):
    """pystray.MenuItem objects for the same menu."""
    Item_, Menu = pystray.MenuItem, pystray.Menu
    out = []
    for i in items:
        if i is SEP:
            out.append(Menu.SEPARATOR)
        elif i.submenu is not None:
            out.append(Item_(i.text, Menu(*to_pystray(i.submenu, pystray)), enabled=i.enabled))
        else:
            out.append(Item_(i.text, _call(i.action) if i.action else None,
                             checked=None if i.checked is None else _const(i.checked),
                             radio=i.radio, enabled=i.enabled))
    return out


def _call(action):
    def run(icon, item):  # pystray passes (icon, item) to a two-argument callable
        action()
    return run


def _const(value):
    def get(item):
        return value
    return get
