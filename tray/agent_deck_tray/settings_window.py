"""The settings windows on macOS, in Tk (`agent-deck settings board|bridge`, also from the
menu). A separate process, like the setup guide: Tk and the menu bar icon both need the main
thread. The options, values and saving are settings_edit.Form; this only lays them out.
settings_gtk.py is the same window on Linux."""

import sys

from agent_deck_tray import autostart, macos, settings_edit

WIDTH, HEIGHT = 720, 780
WRAP = WIDTH - 70


class TkSettings:
    def __init__(self, which, section=None):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk = tk, ttk
        self.which = which
        self.form = settings_edit.Form(which)
        self.root = tk.Tk(className="Agent Deck")
        macos.dock_identity()
        title = settings_edit.TITLES[which]
        self.root.title(title)
        self.root.geometry("{}x{}".format(WIDTH, HEIGHT))
        self.root.minsize(560, 400)

        top = ttk.Frame(self.root, padding=(16, 14, 16, 6))
        top.pack(fill="x")
        ttk.Label(top, text=title, font=("", 18, "bold")).pack(anchor="w")
        ttk.Label(top, text=settings_edit.INTROS[which], wraplength=WIDTH - 40,
                  justify="left").pack(anchor="w", pady=(4, 0))
        ttk.Label(top, text="Your file: " + settings_edit.short_path(which),
                  foreground="gray").pack(anchor="w", pady=(2, 0))
        if self.form.error:
            ttk.Label(top, text="Your file doesn't load, so nothing can be changed here: {}. "
                      "Fix it with Open file.".format(self.form.error), foreground="#d64545",
                      wraplength=WIDTH - 40, justify="left").pack(anchor="w", pady=(6, 0))

        bar = ttk.Frame(self.root, padding=(16, 8, 16, 14))
        bar.pack(side="bottom", fill="x")
        self.note = ttk.Label(self.root, text="", wraplength=WIDTH - 40, justify="left",
                              padding=(16, 0))
        self.note.pack(side="bottom", fill="x")
        ttk.Separator(self.root).pack(side="bottom", fill="x")
        ttk.Button(bar, text="Open file", command=self.open_file).pack(side="left")
        state = "disabled" if self.form.error else "normal"
        label, _ = settings_edit.APPLY[which]
        ttk.Button(bar, text=label, command=lambda: self.save(apply=True),
                   default="active", state=state).pack(side="right")
        ttk.Button(bar, text="Save", command=self.save, state=state).pack(side="right",
                                                                          padx=6)
        ttk.Button(bar, text="Close", command=self.root.destroy).pack(side="right")
        self.root.bind("<Escape>", lambda e: self.root.destroy())

        self.fields = {}
        self._scroll_area()
        current, heads = None, {}
        for opt in self.form.options:
            if opt.section != current:
                current = opt.section
                heads[current] = ttk.Label(self.body, text=(current or "general").capitalize(),
                                           font=("", 14, "bold"))
                heads[current].pack(anchor="w", pady=(14, 2))
                ttk.Separator(self.body).pack(fill="x", pady=(0, 4))
            self._row(opt)
        if section in heads:  # opened for one section (Settings > Virtual deck keys...)
            self.root.after(150, lambda: self._scroll_to(heads[section]))

    def _scroll_to(self, widget):
        self.root.update_idletasks()
        total = max(1, self.body.winfo_height())
        self.canvas.yview_moveto(max(0.0, (widget.winfo_y() - 8) / total))

    def _scroll_area(self):
        tk, ttk = self.tk, self.ttk
        holder = ttk.Frame(self.root)
        holder.pack(fill="both", expand=True)
        canvas = self.canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(canvas, padding=(16, 0, 16, 12))
        win = canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>",
                       lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def wheel(e):
            step = e.delta / 120 if abs(e.delta) >= 120 else e.delta
            canvas.yview_scroll(int(-step) or (-1 if e.delta > 0 else 1), "units")

        self.root.bind_all("<MouseWheel>", wheel)
        # match the canvas to the theme's window background (aqua light or dark)
        canvas.configure(background=ttk.Style().lookup("TFrame", "background") or None)

    def _row(self, opt):
        tk, ttk = self.tk, self.ttk
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=5)
        row.columnconfigure(0, weight=1)
        ttk.Label(row, text=opt.label, font=("", 13, "bold")).grid(row=0, column=0, sticky="w")
        below = 1
        if opt.help:  # its own row across the width, so the control never covers it
            ttk.Label(row, text=opt.help, wraplength=WRAP, justify="left",
                      font=("", 12)).grid(row=1, column=0, columnspan=2, sticky="w")
            below = 2
        ttk.Label(row, text=self.form.note(opt), foreground="gray",
                  font=("", 11)).grid(row=below, column=0, columnspan=2, sticky="w")
        value = self.form.value(opt)
        state = "normal" if self.form.editable(opt) else "disabled"
        if opt.kind == "bool":
            var = tk.BooleanVar(value=bool(value))
            w = ttk.Checkbutton(row, variable=var, state=state)
        elif opt.kind == "choice":
            var = tk.StringVar(value=str(value))
            w = ttk.Combobox(row, textvariable=var, values=[str(c) for c in opt.choices],
                             state="readonly" if state == "normal" else "disabled", width=18)
        else:
            var = tk.StringVar(value=settings_edit.to_text(opt, value))
            wide = isinstance(opt.default, (list, str)) or opt.default is None
            w = ttk.Entry(row, textvariable=var, width=24 if wide else 10, state=state)
        w.grid(row=0, column=1, sticky="e", padx=(12, 0))
        if state == "normal":
            self.fields[opt.name] = var

    def values(self):
        return {name: var.get() for name, var in self.fields.items()}

    def save(self, apply=False):
        ok, msg = self.form.save(self.values())
        if ok and apply:
            msg = (msg if msg != "No changes." else "") + " " + settings_edit.apply(self.which)
        self.note.configure(text=msg.strip(), foreground="" if ok else "#d64545")

    def open_file(self):
        try:
            autostart.open_path(settings_edit.ensure_file(self.which), edit=True)
            self.note.configure(text="Reopen this window after editing the file.",
                                foreground="")
        except OSError as e:
            self.note.configure(text="Could not open it: {}".format(e), foreground="#d64545")

    def run(self):
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(500, lambda: self.root.attributes("-topmost", False))
        self.root.mainloop()


def main(which, section=None):
    if which not in settings_edit.WHICH:
        print("which: board or bridge", file=sys.stderr)
        return 2
    TkSettings(which, section).run()
    return 0
