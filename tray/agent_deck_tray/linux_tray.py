"""The Linux tray icon: a StatusNotifierItem of our own on the session bus, with its menu
over libdbusmenu. Used instead of pystray's AppIndicator backend, which
(docs/kb/tray-linux.md, measured 2026-11-30):

- re-registers the item with the panel on every menu change, and replaces the whole menu, so
  a submenu the user has open closes;
- doesn't say ItemIsMenu and ignores Activate, so a left click does nothing on Quickshell
  (Omarchy, Shibumi) and Waybar;
- points the panel at a temporary PNG it deletes and rewrites on each icon change.

Here the item registers once (and again only if the watcher restarts), the icon goes as
pixel data, a left click opens the menu, and a menu whose structure didn't change
(menu.structure) is updated item by item.

Every call from other threads is moved onto the GLib main loop. load() returns None when
PyGObject, Gio or Dbusmenu are missing; the app then uses pystray.
"""

import logging
import os
import threading

from agent_deck_tray import menu

log = logging.getLogger("agent-deck")

ITEM_ID = "agent-deck"
ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"
WATCHER = "org.kde.StatusNotifierWatcher"

ITEM_XML = """<node><interface name="org.kde.StatusNotifierItem">
<property name="Category" type="s" access="read"/>
<property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/>
<property name="Status" type="s" access="read"/>
<property name="WindowId" type="i" access="read"/>
<property name="IconName" type="s" access="read"/>
<property name="IconThemePath" type="s" access="read"/>
<property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="OverlayIconName" type="s" access="read"/>
<property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
<property name="AttentionIconName" type="s" access="read"/>
<property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
<property name="AttentionMovieName" type="s" access="read"/>
<property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/>
<property name="Menu" type="o" access="read"/>
<method name="ContextMenu">
<arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/>
</method>
<method name="Activate">
<arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/>
</method>
<method name="SecondaryActivate">
<arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/>
</method>
<method name="Scroll"><arg name="delta" type="i" direction="in"/>
<arg name="orientation" type="s" direction="in"/></method>
<signal name="NewTitle"/><signal name="NewIcon"/><signal name="NewToolTip"/>
<signal name="NewStatus"><arg name="status" type="s"/></signal>
</interface></node>"""

ICON_SIZES = (22, 44)  # panels pick the closest; Quickshell scales the larger one


def pixmap(img):
    """A PIL image as one SNI pixmap: (width, height, ARGB32 bytes, big-endian)."""
    img = img.convert("RGBA")
    r, g, b, a = img.split()
    from PIL import Image

    argb = Image.merge("RGBA", (a, r, g, b)).tobytes()
    return img.width, img.height, argb


_dot_cache = {}


def dot_png(level):
    """PNG bytes of a session row's status dot (dbusmenu icon-data), made once per level."""
    if level not in _dot_cache:
        import io

        from agent_deck_tray import icons

        b = io.BytesIO()
        icons.status_dot(level, 16).save(b, "png")
        _dot_cache[level] = b.getvalue()
    return _dot_cache[level]


def label(text):
    """dbusmenu labels take mnemonics: a single _ would vanish."""
    return text.replace("_", "__")


def load():
    """The Icon class, or None when the libraries for it are missing."""
    try:
        import gi

        gi.require_version("Dbusmenu", "0.4")
        from gi.repository import Dbusmenu, Gio, GLib  # noqa: F401
    except (ImportError, ValueError) as e:
        log.info("own tray item unavailable (%s): using pystray", e)
        return None
    return Icon


class Icon:
    """The tray item. Construct, then run(setup) on the main thread; the rest may be called
    from any thread."""

    def __init__(self, title, image_fn, bus=None):
        import gi

        gi.require_version("Dbusmenu", "0.4")
        from gi.repository import Dbusmenu, Gio, GLib

        self.Dbusmenu, self.Gio, self.GLib = Dbusmenu, Gio, GLib
        self.title = title
        self.image_fn = image_fn  # size -> PIL image, the current icon
        self.loop = None
        self._activate_logged = False
        self.bus = bus or Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.name = "org.kde.StatusNotifierItem-{}-1".format(os.getpid())
        info = Gio.DBusNodeInfo.new_for_xml(ITEM_XML)
        self._reg = self.bus.register_object(ITEM_PATH, info.interfaces[0], self._on_call,
                                             self._on_get, None)
        self.server = Dbusmenu.Server.new(MENU_PATH)
        self.tree = MenuTree(Dbusmenu, self.server.set_root)
        self._pixmaps = self._render()
        self._owner = Gio.bus_own_name_on_connection(self.bus, self.name,
                                                     Gio.BusNameOwnerFlags.NONE, None, None)
        self._watch = Gio.bus_watch_name_on_connection(
            self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self._on_watcher, None)

    # -- D-Bus --
    def _on_watcher(self, conn, name, owner):
        """The watcher appeared (at start, or after the panel restarted): register once."""
        conn.call(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem",
                  self.GLib.Variant("(s)", (self.name,)), None, self.Gio.DBusCallFlags.NONE,
                  -1, None, self._registered)

    def _registered(self, conn, result):
        try:
            conn.call_finish(result)
            log.info("tray item registered with the panel")
        except Exception as e:
            log.warning("could not register the tray item: %s", e)

    def _on_call(self, conn, sender, path, iface, method, params, invocation):
        if method == "Activate" and not self._activate_logged:
            # ItemIsMenu says the menu is all there is; a panel calling Activate ignored it
            self._activate_logged = True
            log.info("the panel sent Activate (it ignores ItemIsMenu); right click opens "
                     "the menu")
        invocation.return_value(None)

    def _on_get(self, conn, sender, path, iface, prop):
        V = self.GLib.Variant
        pix = V("a(iiay)", self._pixmaps)
        values = {
            "Category": V("s", "ApplicationStatus"), "Id": V("s", ITEM_ID),
            "Title": V("s", self.title), "Status": V("s", "Active"), "WindowId": V("i", 0),
            "IconName": V("s", ""), "IconThemePath": V("s", ""), "IconPixmap": pix,
            "OverlayIconName": V("s", ""), "OverlayIconPixmap": V("a(iiay)", []),
            "AttentionIconName": V("s", ""), "AttentionIconPixmap": V("a(iiay)", []),
            "AttentionMovieName": V("s", ""),
            "ToolTip": V("(sa(iiay)ss)", ("", [], self.title, "")),
            "ItemIsMenu": V("b", True), "Menu": V("o", MENU_PATH),
        }
        return values.get(prop)

    def _emit(self, signal, params=None):
        self.bus.emit_signal(None, ITEM_PATH, "org.kde.StatusNotifierItem", signal, params)

    def _render(self):
        return [pixmap(self.image_fn(s)) for s in ICON_SIZES]

    # -- main loop --
    def _idle(self, fn, *args):
        def once():
            try:
                fn(*args)
            except Exception:
                log.exception("tray update failed")
            return False
        self.GLib.idle_add(once)

    def run(self, setup=None):
        self.loop = self.GLib.MainLoop.new(None, False)
        if setup:
            threading.Thread(target=setup, args=(self,), daemon=True).start()
        self.loop.run()

    def stop(self):
        self._idle(self._stop_now)

    def _stop_now(self):
        self.Gio.bus_unown_name(self._owner)
        self.Gio.bus_unwatch_name(self._watch)
        self.bus.unregister_object(self._reg)
        if self.loop:
            self.loop.quit()

    # -- what the app changes --
    def set_icon(self, level=None, connected=True):
        """The image changed: image_fn now returns the new one."""
        self._idle(self._set_icon_now)

    def _set_icon_now(self):
        self._pixmaps = self._render()
        self._emit("NewIcon")

    def set_title(self, title):
        self._idle(self._set_title_now, title)

    def _set_title_now(self, title):
        if title != self.title:
            self.title = title
            self._emit("NewTitle")
            self._emit("NewToolTip")

    def set_menu(self, items):
        self._idle(self.tree.set, items)

    def notify(self, message, title="Agent Deck"):
        V = self.GLib.Variant
        self.bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                      "org.freedesktop.Notifications", "Notify",
                      V("(susssasa{sv}i)", ("Agent Deck", 0, "", title, message, [], {}, -1)),
                      None, self.Gio.DBusCallFlags.NONE, -1, None, None)


class MenuTree:
    """The menu as libdbusmenu items. set() rebuilds the tree when menu.structure changed
    and otherwise sets only the properties that differ, keeping every item's id, so the
    panel keeps an open submenu (it sees ItemsPropertiesUpdated, not LayoutUpdated)."""

    def __init__(self, Dbusmenu, set_root):
        self.D = Dbusmenu
        self.set_root = set_root
        self.root = None
        self.structure = None
        self.nodes = []  # (menu.Item, Dbusmenu.Menuitem), depth first
        self.actions = {}  # Menuitem id -> callable

    def set(self, items):
        items = menu.clean(items)
        key = menu.structure(items)
        if key == self.structure:
            self._update(items)
        else:
            self.structure = key
            self._rebuild(items)

    def _rebuild(self, items):
        D = self.D
        root = D.Menuitem.new()
        self.nodes, self.actions = [], {}

        def add(parent, items):
            for it in items:
                node = D.Menuitem.new()
                if it is menu.SEP:
                    node.property_set(D.MENUITEM_PROP_TYPE, "separator")
                else:
                    self._apply(node, it, None)
                    if it.submenu is not None:
                        node.property_set(D.MENUITEM_PROP_CHILD_DISPLAY,
                                          D.MENUITEM_CHILD_DISPLAY_SUBMENU)
                    else:
                        node.connect(D.MENUITEM_SIGNAL_ITEM_ACTIVATED, self._activated)
                self.nodes.append((it, node))
                self.actions[node.get_id()] = it.action
                parent.child_append(node)
                if it.submenu is not None:
                    add(node, it.submenu)

        add(root, items)
        self.root = root
        self.set_root(root)

    def _update(self, items):
        new = list(menu.flatten(items))
        for it, (old, node) in zip(new, self.nodes, strict=True):
            if it is not menu.SEP:
                self._apply(node, it, old)
            self.actions[node.get_id()] = it.action
        self.nodes = [(it, node) for it, (_, node) in zip(new, self.nodes, strict=True)]

    def _apply(self, node, it, old):
        D = self.D
        if old is None or old.text != it.text:
            node.property_set(D.MENUITEM_PROP_LABEL, label(it.text))
        if old is None or old.enabled != it.enabled:
            node.property_set_bool(D.MENUITEM_PROP_ENABLED, it.enabled)
        if (old is None and it.colour) or (old is not None and old.colour != it.colour):
            if it.colour:  # the session row's status dot; panels that ignore it show none
                node.property_set_byte_array(D.MENUITEM_PROP_ICON_DATA, dot_png(it.colour))
            else:
                node.property_remove(D.MENUITEM_PROP_ICON_DATA)
        if it.checked is not None:
            if old is None:
                node.property_set(D.MENUITEM_PROP_TOGGLE_TYPE,
                                  D.MENUITEM_TOGGLE_RADIO if it.radio else
                                  D.MENUITEM_TOGGLE_CHECK)
            if old is None or old.checked != it.checked:
                node.property_set_int(D.MENUITEM_PROP_TOGGLE_STATE,
                                      D.MENUITEM_TOGGLE_STATE_CHECKED if it.checked else
                                      D.MENUITEM_TOGGLE_STATE_UNCHECKED)

    def activate(self, node_id):
        """What a click on the item with this id does (the panel's "clicked" event)."""
        action = self.actions.get(node_id)
        if action:
            threading.Thread(target=_run_action, args=(action,), daemon=True).start()

    def _activated(self, node, timestamp):
        self.activate(node.get_id())


def _run_action(action):
    try:
        action()
    except Exception:
        log.exception("menu action failed")
