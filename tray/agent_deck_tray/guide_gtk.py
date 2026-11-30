"""The setup guide on Linux, in GTK 3: the desktop's font, scaling and light or dark theme.
Same checks, buttons and notes as the macOS window (guide.py). A separate process from the
tray, so its main loop never blocks the tray's."""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from agent_deck_tray import board, guide, keychain, mode  # noqa: E402

CSS = b"""
.step-title { font-weight: bold; }
.step-ok { color: @success_color; }
.step-bad { color: @error_color; }
.dim { opacity: 0.7; }
"""
OK_ICON, BAD_ICON = "emblem-ok-symbolic", "dialog-error-symbolic"
REFRESH_S = 3


def _icon(ok):
    theme = Gtk.IconTheme.get_default()
    name = OK_ICON if ok else BAD_ICON
    if theme.has_icon(name):
        img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.LARGE_TOOLBAR)
    else:
        img = Gtk.Label(label="\u2713" if ok else "\u2717")
    img.get_style_context().add_class("step-ok" if ok else "step-bad")
    img.set_valign(Gtk.Align.START)
    return img


def _follow_color_scheme():
    """Dark when the desktop prefers dark. GTK 3 only reads the theme name (Omarchy sets
    Adwaita-dark), but GNOME and others keep Adwaita and set the freedesktop color-scheme
    instead (1 = prefer dark). Follows changes while the guide is open."""
    from gi.repository import Gio

    settings = Gtk.Settings.get_default()

    def apply(value):
        settings.props.gtk_application_prefer_dark_theme = value == 1

    try:
        portal = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
            "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Settings", None)
        value = portal.call_sync("ReadOne", GLib.Variant("(ss)", (
            "org.freedesktop.appearance", "color-scheme")), Gio.DBusCallFlags.NONE, 1000,
            None).unpack()[0]
    except GLib.Error:
        return None  # no portal: the theme name alone decides
    apply(value)

    def changed(proxy, sender, signal, params):
        ns, key, value = params.unpack()
        if signal == "SettingChanged" and (ns, key) == ("org.freedesktop.appearance",
                                                        "color-scheme"):
            apply(value)
    portal.connect("g-signal", changed)
    return portal  # keep a reference, or the signal stops


def _label(text, *classes, wrap=True):
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.set_line_wrap(wrap)
    lbl.set_max_width_chars(60)
    lbl.set_selectable(False)
    for c in classes:
        lbl.get_style_context().add_class(c)
    return lbl


class GtkGuide:
    def __init__(self):
        GLib.set_prgname("agent-deck")  # Wayland app id: the launcher entry's icon and name
        GLib.set_application_name("Agent Deck")
        self._portal = _follow_color_scheme()
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        from gi.repository import Gdk

        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.version = board.version()
        self.backend = mode.apply()
        self.cmux_app = self.backend == "cmux-app"
        self.last = None

        self.win = Gtk.Window(title="Agent Deck setup")
        self.win.set_default_size(620, -1)
        self.win.connect("destroy", Gtk.main_quit)
        header = Gtk.HeaderBar(title="Agent Deck setup", show_close_button=True)
        header.set_subtitle(mode.LABELS.get(self.backend, self.backend))
        again = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        again.set_tooltip_text("Check again")
        again.connect("clicked", lambda _: self.check())
        header.pack_end(again)
        self.win.set_titlebar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin=24)
        self.win.add(outer)
        intro = guide.INTRO if self.cmux_app else guide.INTRO_TUI.format(
            mode.LABELS.get(self.backend, self.backend))
        outer.pack_start(_label(intro), False, False, 0)

        self.rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.rows.get_style_context().add_class("frame")
        outer.pack_start(self.rows, False, False, 0)

        if self.cmux_app:
            pw = Gtk.Box(spacing=6)
            pw.pack_start(_label("Socket password (same as in cmux)", wrap=False),
                          False, False, 0)
            self.entry = Gtk.Entry(visibility=False, hexpand=True)
            self.entry.connect("activate", lambda _: self.save())
            pw.pack_start(self.entry, True, True, 0)
            for text, fn in (("Save", self.save), ("Forget password", self.forget)):
                b = Gtk.Button(label=text)
                b.connect("clicked", lambda _, fn=fn: fn())
                pw.pack_start(b, False, False, 0)
            outer.pack_start(pw, False, False, 0)

        self.note = _label("")
        outer.pack_start(self.note, False, False, 0)
        if self.cmux_app:
            outer.pack_end(_label(guide.REVERT, "dim"), False, False, 0)
        self.check()
        GLib.timeout_add_seconds(REFRESH_S, self._tick)

    def _tick(self):
        self.check(quiet=True)
        return True

    def check(self, quiet=False):
        results = guide.checks(self.version)
        shown = [(c.ok, c.title, guide.detail(c), guide.button(c)) for c in results]
        if shown != self.last:  # don't rebuild under the pointer every 3 s
            self.last = shown
            for child in self.rows.get_children():
                self.rows.remove(child)
            for i, c in enumerate(results, 1):
                self.rows.add(self._row(i, c))
            self.rows.show_all()
        if not quiet and all(c.ok for c in results):
            self.note.set_text(guide.ALL_SET)

    def _row(self, i, c):
        row = Gtk.ListBoxRow(activatable=False)
        box = Gtk.Box(spacing=12, margin=12)
        row.add(box)
        box.pack_start(_icon(c.ok), False, False, 0)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        body.pack_start(_label("{}. {}".format(i, c.title), "step-title"), False, False, 0)
        if guide.detail(c):
            body.pack_start(_label(guide.detail(c), "dim"), False, False, 0)
        box.pack_start(body, True, True, 0)
        if guide.button(c):
            b = Gtk.Button(label=guide.button(c), valign=Gtk.Align.START)
            if not c.ok:
                b.get_style_context().add_class("suggested-action")
            b.connect("clicked", lambda _, a=c.action: self.act(a))
            box.pack_end(b, False, False, 0)
        return row

    def act(self, action):
        note = guide.act(action)
        if note:
            self.note.set_text(note)
        self.last = None
        self.check(quiet=True)

    def save(self):
        pw = self.entry.get_text()
        self.entry.set_text("")
        self.note.set_text(guide.save_password(pw))
        self.check(quiet=True)

    def forget(self):
        keychain.delete()
        self.note.set_text("Removed the password from the Keychain.")
        self.check(quiet=True)

    def run(self):
        self.win.show_all()
        self.win.present()
        Gtk.main()
