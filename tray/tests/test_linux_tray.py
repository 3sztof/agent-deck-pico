"""The Linux tray item (linux_tray.py) with a fake session bus: what it exports, how often it
registers, and that a menu with the same structure keeps its items (docs/kb/tray-linux.md)."""

import sys

import pytest
from PIL import Image

from agent_deck_tray import linux_tray, menu

gi = pytest.importorskip("gi")
try:
    gi.require_version("Dbusmenu", "0.4")
    from gi.repository import Dbusmenu, GLib
except (ValueError, ImportError):
    pytest.skip("libdbusmenu-glib not installed", allow_module_level=True)


def test_pixmap_is_argb_big_endian():
    img = Image.new("RGBA", (2, 1), (10, 20, 30, 40))
    w, h, data = linux_tray.pixmap(img)
    assert (w, h) == (2, 1) and data == bytes([40, 10, 20, 30]) * 2


def test_labels_keep_underscores():
    assert linux_tray.label("my_tab") == "my__tab"


class FakeBus:
    def __init__(self):
        self.calls, self.signals, self.registered = [], [], []

    def register_object(self, path, iface, on_call, on_get, on_set):
        self.registered.append(path)
        self.on_call, self.on_get = on_call, on_get
        return 7

    def unregister_object(self, reg):
        self.registered.clear()

    def call(self, name, path, iface, method, params, *rest):
        self.calls.append((method, params.unpack() if params else None))

    def emit_signal(self, dest, path, iface, signal, params):
        self.signals.append(signal)


@pytest.fixture
def icon(monkeypatch):
    from gi.repository import Gio

    owned = []
    monkeypatch.setattr(Gio, "bus_own_name_on_connection",
                        lambda bus, name, *a: owned.append(name) or 1)
    monkeypatch.setattr(Gio, "bus_watch_name_on_connection", lambda *a: 2)
    bus = FakeBus()
    ic = linux_tray.Icon("Agent Deck", lambda s: Image.new("RGBA", (s, s), (255, 0, 0, 255)),
                         bus=bus)
    ic.owned = owned
    return ic


def test_exports_a_menu_only_item(icon):
    get = lambda p: icon.bus.on_get(None, None, None, None, p).unpack()  # noqa: E731
    assert icon.bus.registered == [linux_tray.ITEM_PATH]
    assert icon.owned and icon.owned[0].startswith("org.kde.StatusNotifierItem-")
    assert get("Id") == "agent-deck" and get("ItemIsMenu") is True
    assert get("Menu") == linux_tray.MENU_PATH and get("IconName") == ""
    sizes = [(w, h) for w, h, _ in get("IconPixmap")]
    assert sizes == [(s, s) for s in linux_tray.ICON_SIZES]
    assert get("ToolTip")[2] == "Agent Deck"


def test_registers_once_per_watcher(icon):
    icon._on_watcher(icon.bus, linux_tray.WATCHER, ":1.2")
    assert [c[0] for c in icon.bus.calls] == ["RegisterStatusNotifierItem"]
    icon.set_icon()
    icon.set_title("Agent Deck: 1 working")
    ctx = GLib.MainContext.default()
    while ctx.pending():
        ctx.iteration(False)
    assert [c[0] for c in icon.bus.calls] == ["RegisterStatusNotifierItem"]
    assert "NewIcon" in icon.bus.signals and "NewTitle" in icon.bus.signals
    icon._on_watcher(icon.bus, linux_tray.WATCHER, ":1.9")  # the panel restarted
    assert len(icon.bus.calls) == 2


def sample(elapsed="5s", tabs=1, checked=True):
    rows = [menu.Item("   tab %d - WORKING %s" % (i, elapsed), lambda: None, colour="run")
            for i in range(tabs)]
    return [menu.Item("1 working", enabled=False), *rows, menu.SEP,
            menu.Item("Mode: herdr", submenu=[
                menu.Item("Automatic", lambda: None, radio=True, checked=checked, key="auto"),
                menu.Item("herdr", lambda: None, radio=True, checked=not checked,
                          key="herdr")])]


def ids(tree):
    return [n.get_id() for _, n in tree.nodes]


def test_same_structure_keeps_item_ids():
    roots = []
    tree = linux_tray.MenuTree(Dbusmenu, roots.append)
    tree.set(sample("5s"))
    before = ids(tree)
    tree.set(sample("1m", checked=False))
    assert len(roots) == 1 and ids(tree) == before
    row = tree.nodes[1][1]
    assert row.property_get(Dbusmenu.MENUITEM_PROP_LABEL) == "   tab 0 - WORKING 1m"
    auto = tree.nodes[4][1]
    assert auto.property_get_int(Dbusmenu.MENUITEM_PROP_TOGGLE_STATE) == \
        Dbusmenu.MENUITEM_TOGGLE_STATE_UNCHECKED


def test_session_rows_carry_their_status_dot():
    tree = linux_tray.MenuTree(Dbusmenu, lambda r: None)
    tree.set(sample("5s"))
    row = tree.nodes[1][1]
    data = row.property_get_byte_array(Dbusmenu.MENUITEM_PROP_ICON_DATA)
    assert bytes(data[:8]) == b"\x89PNG\r\n\x1a\n"


def test_new_row_rebuilds():
    roots = []
    tree = linux_tray.MenuTree(Dbusmenu, roots.append)
    tree.set(sample(tabs=1))
    tree.set(sample(tabs=2))
    assert len(roots) == 2 and len(tree.root.get_children()) == 5


def test_click_runs_the_current_action():
    done = []
    tree = linux_tray.MenuTree(Dbusmenu, lambda r: None)
    tree.set([menu.Item("Quit", lambda: done.append("old"))])
    tree.set([menu.Item("Quit", lambda: done.append("new"))])
    linux_tray._run_action(tree.actions[tree.nodes[0][1].get_id()])
    assert done == ["new"]


def test_falls_back_to_pystray_without_dbusmenu(monkeypatch):
    import gi as real_gi

    def missing(name, version):
        if name == "Dbusmenu":
            raise ValueError("Namespace Dbusmenu not available")
    monkeypatch.setattr(real_gi, "require_version", missing)
    assert linux_tray.load() is None
    monkeypatch.setattr(sys, "platform", "linux")
    from agent_deck_tray import tray

    made = []
    monkeypatch.setattr(tray, "PystrayIcon", lambda title, fn: made.append(title) or "pystray")
    assert tray.make_icon("Agent Deck", None) == "pystray" and made == ["Agent Deck"]
