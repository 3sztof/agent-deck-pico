"""The settings windows on Linux, in GTK 3: the desktop's font, scaling and light or dark
theme. Same layout as the macOS window (settings_window.py); the options, values and saving
are settings_edit.Form."""

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from agent_deck_tray import autostart, guide_gtk, settings_edit  # noqa: E402

CSS = b"""
.opt-title { font-weight: bold; }
.section { font-weight: bold; font-size: larger; }
.dim { opacity: 0.6; font-size: smaller; }
.bad { color: @error_color; }
"""


def _label(text, *classes, wrap=True):
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.set_line_wrap(wrap)
    lbl.set_max_width_chars(80)
    for c in classes:
        lbl.get_style_context().add_class(c)
    return lbl


class GtkSettings:
    def __init__(self, which):
        GLib.set_prgname("agent-deck")
        GLib.set_application_name("Agent Deck")
        self._portal = guide_gtk._follow_color_scheme()
        from gi.repository import Gdk

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.which = which
        self.form = settings_edit.Form(which)
        title = settings_edit.TITLES[which]
        self.win = Gtk.Window(title=title)
        self.win.set_default_size(680, 760)
        self.win.connect("destroy", Gtk.main_quit)
        header = Gtk.HeaderBar(title=title, show_close_button=True)
        header.set_subtitle(settings_edit.short_path(which))
        self.win.set_titlebar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win.add(outer)
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=18)
        top.pack_start(_label(settings_edit.INTROS[which]), False, False, 0)
        if self.form.error:
            top.pack_start(_label("Your file doesn't load, so nothing can be changed here: "
                                  "{}. Fix it with Open file.".format(self.form.error), "bad"),
                           False, False, 0)
        outer.pack_start(top, False, False, 0)

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=18,
                       margin_end=18, margin_bottom=12)
        scroll.add(body)
        outer.pack_start(scroll, True, True, 0)

        self.fields = {}
        section, rows = None, None
        for opt in self.form.options:
            if opt.section != section:
                section = opt.section
                body.pack_start(_label((section or "general").capitalize(), "section"),
                                False, False, 8)
                rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
                rows.get_style_context().add_class("frame")
                body.pack_start(rows, False, False, 0)
            rows.add(self._row(opt))

        outer.pack_start(Gtk.Separator(), False, False, 0)
        self.note = _label("")
        self.note.set_margin_start(18)
        self.note.set_margin_end(18)
        self.note.set_margin_top(8)
        outer.pack_start(self.note, False, False, 0)
        bar = Gtk.Box(spacing=6, margin=12)
        outer.pack_start(bar, False, False, 0)
        b = Gtk.Button(label="Open file")
        b.connect("clicked", lambda _: self.open_file())
        bar.pack_start(b, False, False, 0)
        label, _ = settings_edit.APPLY[which]
        for text, fn, main in ((label, lambda: self.save(apply=True), True),
                               ("Save", self.save, False)):
            b = Gtk.Button(label=text, sensitive=not self.form.error)
            if main:
                b.get_style_context().add_class("suggested-action")
            b.connect("clicked", lambda _, fn=fn: fn())
            bar.pack_end(b, False, False, 0)

    def _row(self, opt):
        row = Gtk.ListBoxRow(activatable=False)
        grid = Gtk.Grid(column_spacing=12, row_spacing=4, margin=12)
        row.add(grid)
        grid.attach(_label(opt.label, "opt-title", wrap=False), 0, 0, 1, 1)
        y = 1
        if opt.help:
            grid.attach(_label(opt.help), 0, 1, 2, 1)
            y = 2
        grid.attach(_label(self.form.note(opt), "dim"), 0, y, 2, 1)
        value = self.form.value(opt)
        editable = self.form.editable(opt)
        if opt.kind == "bool":
            w = Gtk.Switch(active=bool(value), valign=Gtk.Align.CENTER)
            get = w.get_active
        elif opt.kind == "choice":
            w = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
            for c in opt.choices:
                w.append(str(c), str(c))
            w.set_active_id(str(value))
            get = w.get_active_id
        else:
            w = Gtk.Entry(text=settings_edit.to_text(opt, value), valign=Gtk.Align.CENTER)
            wide = isinstance(opt.default, (list, str)) or opt.default is None
            w.set_width_chars(24 if wide else 8)
            get = w.get_text
        w.set_sensitive(editable)
        w.set_halign(Gtk.Align.END)
        w.set_hexpand(True)
        grid.attach(w, 1, 0, 1, 1)
        if editable:
            self.fields[opt.name] = get
        return row

    def save(self, apply=False):
        ok, msg = self.form.save({name: get() for name, get in self.fields.items()})
        if ok and apply:
            msg = (msg if msg != "No changes." else "") + " " + settings_edit.apply(self.which)
        self.note.set_text(msg.strip())
        ctx = self.note.get_style_context()
        (ctx.remove_class if ok else ctx.add_class)("bad")

    def open_file(self):
        try:
            autostart.open_path(settings_edit.ensure_file(self.which), edit=True)
            self.note.set_text("Reopen this window after editing the file.")
        except OSError as e:
            self.note.set_text("Could not open it: {}".format(e))

    def run(self):
        self.win.show_all()
        self.win.present()
        Gtk.main()


def main(which, section=None):  # section: GTK opens at the top
    if which not in settings_edit.WHICH:
        print("which: board or bridge", file=sys.stderr)
        return 2
    GtkSettings(which).run()
    return 0
