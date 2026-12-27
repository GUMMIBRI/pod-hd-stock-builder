"""Windows desktop editor for offline POD HD base amp assignments."""
from pathlib import Path
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from bank import Bank, NAMES, PRE, SOURCES, discover, write_new
from firmware import inspect_file
from stock import MODELS

BG, PANEL, ROW, EDGE = "#121a21", "#1b262e", "#202e38", "#344550"
INK, SOFT, AMBER, MINT = "#f4f2e9", "#b6c7cf", "#ffbf64", "#87dfca"
BLUE, DARK = "#325568", "#101920"
FONT = "Segoe UI"


def label(parent, text, color=INK, size=10, bold=False, **options):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=(FONT, size, "bold" if bold else "normal"), **options)


def button(parent, text, fn, accent=False):
    return tk.Button(parent, text=text, command=fn, bg=AMBER if accent else EDGE,
                     fg=DARK if accent else INK, relief="flat", bd=0, cursor="hand2",
                     activebackground=MINT, activeforeground=DARK, disabledforeground="#81939e",
                     font=(FONT, 10, "bold"), padx=12, pady=7, highlightthickness=0)


def tree(parent, columns, widths):
    wrap = tk.Frame(parent, bg=PANEL)
    wrap.pack(fill="both", expand=True)
    view = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse", height=10)
    for i, (col, width) in enumerate(zip(columns, widths)):
        view.heading(col, text=col, anchor="w")
        view.column(col, minwidth=42, width=width, stretch=(width > 120), anchor="w")
    scroll = ttk.Scrollbar(wrap, command=view.yview)
    view.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    view.pack(fill="both", expand=True)
    view.tag_configure("alt", background=ROW)
    view.tag_configure("edited", foreground=MINT)
    view.tag_configure("blocked", foreground="#9dabb1")
    return view


class Editor:
    def __init__(self, root, tools=None, folders=None):
        self.root, self.tools, self.folders = root, tools, folders
        self.paths = discover(folders)
        self.plans = {model: {} for model in MODELS}
        self.saved = {model: {} for model in MODELS}
        self.history = {model: [] for model in MODELS}
        self.banks = {}
        self.bank = None
        self.device = next((m for m in ("HD500X", "HD Pro X") if m in self.paths), "HD500X")
        self.suffix = ""
        self.slot = NAMES[5]
        self.drag = None
        self.query = tk.StringVar()
        self.fit = tk.BooleanVar(value=True)
        self.changed = tk.BooleanVar()
        root.title("Free HD   /   POD HD amp editor")
        root.configure(bg=BG)
        root.minsize(900, 600)
        root.geometry(f"{min(1150,root.winfo_screenwidth()-40)}x{min(790,root.winfo_screenheight()-90)}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=INK,
                        borderwidth=0, relief="flat", rowheight=32, font=(FONT, 10))
        style.map("Treeview", background=[("selected", BLUE)], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background="#263641", foreground=SOFT,
                        borderwidth=0, relief="flat", padding=(2, 7), font=(FONT, 9, "bold"))
        style.map("Treeview.Heading", background=[("active", EDGE)])
        style.configure("Vertical.TScrollbar", background=EDGE, troughcolor=BG,
                        arrowcolor=SOFT, borderwidth=0, arrowsize=13)

        top = tk.Frame(root, bg=BG, padx=18, pady=12)
        top.pack(fill="x")
        logo = tk.Canvas(top, width=43, height=36, bg=BG, highlightthickness=0)
        logo.pack(side="left")
        for x, height in enumerate((10, 23, 32, 16, 26, 12)):
            logo.create_line(4+6*x, 18-height/2, 4+6*x, 18+height/2, fill=AMBER, width=3)
        label(top, "Free HD", INK, 17, True).pack(side="left")
        self.open_btn = button(top, "Open firmware", self.open_firmware, True)
        self.open_btn.pack(side="left", padx=12)
        if tools:
            button(top, "Stock tools", self.open_tools).pack(side="right")
        button(top, "File details", self.files).pack(side="right", padx=6)
        self.devices = {}
        for model in MODELS:
            b = button(top, model, lambda m=model: self.select(m))
            b.pack(side="right", padx=2)
            self.devices[model] = b

        rail = tk.Frame(root, bg=PANEL, padx=18, pady=7)
        rail.pack(fill="x")
        self.info = label(rail, "", MINT)
        label(rail, "Offline research build   /   Do not flash", AMBER, 10, True).pack(side="right")
        self.info.pack(side="left", fill="x", expand=True)

        footer = tk.Frame(root, bg=BG, padx=18, pady=12)
        footer.pack(side="bottom", fill="x")
        self.build_btn = button(footer, "Build offline image", self.export, True)
        self.build_btn.pack(side="right")
        for title, fn in (("Save project", self.save), ("Open project", self.load), ("Undo", self.undo)):
            button(footer, title, fn).pack(side="right", padx=(0, 6))
        self.status = label(footer, "", SOFT, 10, wraplength=325, justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        detail = tk.Frame(root, bg=PANEL, padx=18, pady=9)
        detail.pack(side="bottom", fill="x", padx=18)
        self.assign_btn = button(detail, "Assign amp", self.assign, True)
        self.assign_btn.pack(side="right")
        self.revert_btn = button(detail, "Restore slot", self.restore)
        self.revert_btn.pack(side="right", padx=6)
        self.preview = label(detail, "", INK, 12, True)
        self.preview.pack(fill="x")
        self.capacity = label(detail, "", SOFT, 9)
        self.capacity.pack(fill="x")

        body = tk.Frame(root, bg=BG, padx=18, pady=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=5, uniform="col")
        body.columnconfigure(1, weight=4, uniform="col")
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=PANEL)
        right = tk.Frame(body, bg=PANEL)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        a = tk.Frame(left, bg=PANEL, padx=10, pady=9)
        a.pack(fill="x")
        label(a, "Slots", INK, 13, True).pack(side="left")
        self.modes = {}
        for suffix, title in [("", "Full"), (PRE, "Pre")]:
            b = button(a, title, lambda s=suffix: self.mode(s))
            b.pack(side="left", padx=(9 if not suffix else 2, 0))
            self.modes[suffix] = b
        self.check(a, "Changes only", self.changed, self.refresh)
        self.slots = tree(left, ("Slot", "In file", "Assigned amp", "Space"), (49, 169, 169, 66))
        self.slots.bind("<<TreeviewSelect>>", self.on_slot)

        b = tk.Frame(right, bg=PANEL, padx=10, pady=9)
        b.pack(fill="x")
        label(b, "Library", INK, 13, True).pack(side="left")
        self.check(b, "Fits", self.fit, self.library)
        self.search = tk.Entry(b, textvariable=self.query, bg=BG, fg=INK, insertbackground=INK,
                               font=(FONT, 10), width=10, relief="flat", highlightthickness=1,
                               highlightbackground=EDGE, highlightcolor=MINT)
        self.search.pack(side="left", fill="x", expand=True, ipady=7, padx=9)
        self.search.bind("<Escape>", lambda e: self.query.set(""))
        self.query.trace_add("write", lambda *_: self.library())
        self.donors = tree(right, ("Search by name", "Bytes", "DSP", "Fit"), (163, 61, 51, 78))
        self.donors.bind("<<TreeviewSelect>>", self.preview_amp)
        self.donors.bind("<Double-1>", self.double_click)
        self.donors.bind("<Return>", lambda e: self.assign())
        self.donors.bind("<ButtonPress-1>", self.drag_start)
        self.donors.bind("<B1-Motion>", self.drag_motion)
        self.donors.bind("<ButtonRelease-1>", self.drop)
        root.bind("<Control-z>", lambda e: self.undo())
        root.bind("<Control-s>", lambda e: self.save())
        root.bind("<Control-o>", lambda e: self.open_firmware())
        root.bind("<Control-f>", lambda e: self.search.focus_set())
        self.select(self.device)
        self.slots.yview_moveto(0)
        self.donors.yview_moveto(0)

    @staticmethod
    def check(parent, title, value, fn):
        tk.Checkbutton(parent, text=title, variable=value, command=fn, bg=PANEL, fg=SOFT,
                       selectcolor=BG, activebackground=PANEL, activeforeground=INK,
                       cursor="hand2", font=(FONT, 10)).pack(side="right")

    @property
    def plan(self):
        return self.plans[self.device]

    def notify(self, text, color=SOFT):
        self.status.config(text=text, fg=color)

    def select(self, model):
        self.drag = None
        self.slots.selection_remove(*self.slots.selection())
        self.device = model
        self.bank = self.banks.get(model)
        self.changed.set(False)
        self.query.set("")
        if not self.bank and model in self.paths:
            try:
                self.bank = self.banks[model] = Bank(model, self.paths[model])
            except (ValueError, OSError) as exc:
                messagebox.showerror("Firmware", str(exc), parent=self.root)
        if self.bank:
            kind = "Verified stock" if self.bank.is_stock else "Custom HD"
            editable = sum(not e.shared for e in self.bank.entries.values())
            self.info.config(text=f"{kind}   •   {editable} editable / {len(self.bank.inventory)} records   •   {self.bank.source.name}", fg=MINT)
        else:
            self.info.config(text="Open firmware to load a stock or custom HD image.", fg=AMBER)
        self.mode(self.suffix)

    def mode(self, suffix):
        self.slots.selection_remove(*self.slots.selection())
        self.suffix = suffix
        self.query.set("")
        self.refresh()

    def refresh(self):
        for group, key in ((self.devices, self.device), (self.modes, self.suffix)):
            for item, widget in group.items():
                widget.config(bg=MINT if item == key else EDGE, fg=DARK if item == key else INK)
        self.slots.delete(*self.slots.get_children())
        if self.bank:
            for i, name in enumerate(NAMES):
                target = name + self.suffix
                if target not in self.bank.entries or (self.changed.get() and target not in self.plan):
                    continue
                tags = ("alt",) if i%2 else ()
                if target in self.plan:
                    tags += ("edited",)
                entry = self.bank.entries[target]
                assigned = self.bank.label(self.plan.get(target, target))
                self.slots.insert("", "end", iid=name, values=(f" {i+1:02}", entry.name, assigned,
                                  "Shared" if entry.shared else f"{entry.capacity:,}"), tags=tags)
        rows = self.slots.get_children()
        if rows:
            if self.slot not in rows:
                self.slot = rows[0]
            self.slots.selection_set(self.slot)
            self.slots.focus(self.slot)
            self.slots.see(self.slot)
        self.build_btn.config(state="normal" if self.bank and self.plan else "disabled")
        dirty = "   •   Unsaved" if self.plan != self.saved[self.device] else ""
        count = len(self.plan)
        self.notify(f"{count} change{'s' if count != 1 else ''}{dirty}    |    Drag an amp onto a slot.")
        self.library()

    def on_slot(self, event=None):
        selection = self.slots.selection()
        if selection and selection[0] != self.slot:
            self.slot = selection[0]
            self.library()

    def library(self):
        old = self.donors.selection()
        self.donors.delete(*self.donors.get_children())
        if self.bank and self.slots.selection() and self.slot+self.suffix in self.bank.entries:
            target = self.slot + self.suffix
            for i, name in enumerate(NAMES):
                source = name + self.suffix
                if source not in self.bank.entries:
                    continue
                entry = self.bank.entries[source]
                display = f"{i+1:02}  {entry.name}"
                if self.query.get().casefold().strip() not in display.casefold():
                    continue
                excess = entry.size - self.bank.entries[target].capacity
                problem = self.bank.issue(target, source)
                if self.fit.get() and problem:
                    continue
                cost = (f"{self.bank.costs[source]:.1f}" if self.device == "HD500X"
                        and source in self.bank.costs else "—")
                fit = (f"+{excess:,} B" if excess > 0 else "Blocked" if problem else
                       "Current" if self.plan.get(target,target)==source else "Fits")
                tags = ("alt",) if i%2 else ()
                self.donors.insert("", "end", iid=name, values=(display, f"{entry.size:,}", cost, fit),
                                   tags=tags + (("blocked",) if problem else ()))
            rows = self.donors.get_children()
            if rows:
                current = self.plan.get(target, target).removesuffix(PRE)
                choice = old[0] if old and old[0] in rows else (current if current in rows else rows[0])
                self.donors.selection_set(choice)
                self.donors.focus(choice)
                self.donors.see(choice)
        self.preview_amp()

    def preview_amp(self, event=None):
        selected = self.donors.selection()
        target = self.slot + self.suffix
        self.revert_btn.config(state="normal" if self.slots.selection() and target in self.plan else "disabled")
        self.assign_btn.config(state="disabled")
        if not selected or not self.slots.selection():
            hint = "Clear the search or turn off Fits." if self.slots.selection() else "Turn off Changes only to see all slots."
            if not self.bank:
                hint = "Click Open firmware and choose an HD image."
            elif target not in self.bank.entries:
                hint = "No compatible slots in this view. Try the other tab or File details."
            elif self.bank.entries[target].shared:
                hint = "Other slots share this record. Choose another destination."
            self.preview.config(text="No matching amps" if self.bank else "Firmware required")
            self.capacity.config(text=hint)
            return
        source = selected[0] + self.suffix
        free = self.bank.entries[target].capacity - self.bank.entries[source].size
        problem = self.bank.issue(target, source)
        fit = problem or f"{free:,} bytes spare"
        costs = self.bank.costs
        dsp = (f"HD500X reference DSP  {costs[target]:.1f} → {costs[source]:.1f} / 88.4"
               if self.device == "HD500X" and target in costs and source in costs else "DSP estimate unavailable")
        self.preview.config(text=f"{self.bank.label(target)}   →   {self.bank.label(source)}")
        self.capacity.config(text=f"{fit}     •     {dsp}", fg=AMBER if problem else SOFT)
        if not problem and source != self.plan.get(target, target):
            self.assign_btn.config(state="normal")

    def drag_start(self, event):
        self.drag = self.donors.identify_row(event.y)

    def drag_motion(self, event):
        if self.drag:
            self.donors.config(cursor="hand2")
            return "break"

    def drop(self, event):
        self.donors.config(cursor="")
        source, self.drag = self.drag, None
        x = event.x_root - self.slots.winfo_rootx()
        y = event.y_root - self.slots.winfo_rooty()
        if source and 0 <= x < self.slots.winfo_width() and 0 <= y < self.slots.winfo_height():
            row = self.slots.identify_row(y)
            if row:
                self.put(row, source)

    def double_click(self, event):
        self.drag = None
        name = self.donors.identify_row(event.y)
        if name:
            self.put(self.slot, name)
        return "break"

    def assign(self):
        if self.donors.selection() and self.slots.selection():
            self.put(self.slot, self.donors.selection()[0])

    def restore(self):
        self.put(self.slot, self.slot)

    def put(self, slot, donor):
        target, source = slot + self.suffix, donor + self.suffix
        reason = self.bank.issue(target, source)
        if reason:
            self.notify(reason, AMBER)
            return
        if self.plan.get(target, target) == source:
            return
        self.history[self.device].append(self.plan.copy())
        if slot == donor:
            self.plan.pop(target, None)
        else:
            self.plan[target] = source
        self.slot = slot
        self.refresh()

    def undo(self):
        if self.history[self.device]:
            self.plans[self.device] = self.history[self.device].pop()
            self.refresh()

    def open_tools(self):
        win = tk.Toplevel(self.root)
        app = self.tools(win)
        app.select(self.device)
        if self.bank and self.bank.is_stock:
            app.attach(self.bank.source)

    def open_firmware(self):
        name = filedialog.askopenfilename(parent=self.root, title="Open firmware or project",
                filetypes=[("Firmware and projects", "*.phf *.offline *.free *.tmf *.json"),
                           ("All files", "*")])
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() == ".json":
            return self.load(path)
        try:
            bank = Bank(None, path)
        except ValueError as exc:
            try:
                lines = inspect_file(path)
            except (OSError, ValueError) as error:
                return messagebox.showerror("Open firmware", str(error), parent=self.root)
            if str(exc) not in lines:
                lines.append(str(exc))
            lines.insert(0,"The editor behind this window still has your previous selection.\n")
            return self.inspect(lines, "Experimental • Read only")
        except OSError as exc:
            return messagebox.showerror("Open firmware", str(exc), parent=self.root)
        model = bank.device
        old = self.banks.get(model)
        if not old or old.digest != bank.digest:
            if self.plans[model] != self.saved[model] and not messagebox.askyesno(
                    "Unsaved changes", f"Discard unsaved edits for {model} and open {path.name}?",
                    parent=self.root):
                return
            self.plans[model], self.saved[model], self.history[model] = {}, {}, []
        self.paths[model] = path
        self.banks[model] = bank
        self.drag = None
        self.select(model)
        self.notify("Loaded the amps in this file. Restore resets to this version.", MINT)

    def inspect(self, lines, title):
        win = tk.Toplevel(self.root, bg=BG, padx=16, pady=14)
        win.title(title)
        win.transient(self.root)
        label(win, title, AMBER, 14, True).pack(fill="x", pady=(0,8))
        text = tk.Text(win, bg=PANEL, fg=INK, font=(FONT, 10), relief="flat",
                       wrap="word", height=min(22,len(lines)+3), width=82, padx=10, pady=8)
        scroll = ttk.Scrollbar(win, command=text.yview)
        text.config(yscrollcommand=scroll.set)
        button(win, "Close", win.destroy).pack(side="bottom", pady=(8,0))
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.config(state="disabled")
        return win

    def inventory(self):
        lines = [self.bank.source.name, "Directory order  •  Name in file  •  Editing status", ""]
        for i, code, name, key in self.bank.inventory:
            status = "Preserved" if key is None else ("Shared" if self.bank.entries[key].shared else "Editable")
            lines.append(f"{i:03}     {name}    •    {status}")
        self.inspect(lines, "All records in this file")

    def files(self):
        win = tk.Toplevel(self.root, bg=BG, padx=18, pady=14)
        win.title("Firmware files")
        win.transient(self.root)
        label(win, "Local firmware", INK, 16, True).pack(fill="x")
        label(win, "Rescan finds missing files. Use Open firmware to switch images.", SOFT).pack(fill="x", pady=6)
        def reload_files():
            self.paths = {**discover(self.folders), **{m:b.source for m,b in self.banks.items()}}
            self.select(self.device)
            win.destroy()
        def browse():
            win.destroy()
            self.open_firmware()
        for name in (*MODELS, *SOURCES):
            if name == next(iter(SOURCES)):
                label(win, "Reference files only", AMBER, 12, True).pack(fill="x", pady=(12, 2))
                label(win, "Firehawk and AMPLIFi conversion is unverified. These models cannot be assigned.", SOFT, 9).pack(fill="x")
            label(win, name, INK, 10, True).pack(fill="x", pady=(6, 0))
            path = self.paths.get(name)
            label(win, str(path) if path else "Missing or unsupported version", MINT if path else SOFT,
                  9, wraplength=610, justify="left").pack(fill="x")
        button(win, "Rescan", reload_files, True).pack(side="left", pady=(15, 0))
        button(win, "Open firmware", browse).pack(side="left", padx=6, pady=(15, 0))
        if self.bank:
            button(win, "All records", self.inventory).pack(side="left", pady=(15,0))

    def save(self):
        if not self.bank:
            return self.files()
        name = filedialog.asksaveasfilename(parent=self.root, title="Save a new project", defaultextension=".json",
                                            initialfile=MODELS[self.device][0]+"-amps.json",
                                            filetypes=[("Amp project", "*.json")], confirmoverwrite=False)
        if name:
            try:
                if Path(name).suffix.lower() != ".json":
                    raise ValueError("Choose a .json project filename.")
                write_new(Path(name), json.dumps(self.bank.project(self.plan), indent=2).encode())
                self.saved[self.device] = self.plan.copy()
                self.notify("Project saved to " + Path(name).name, MINT)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Save project", str(exc), parent=self.root)

    def load(self, path=None):
        if not self.bank:
            return self.notify("Open the project's source firmware first.", AMBER)
        name = path or filedialog.askopenfilename(parent=self.root, title="Open a project or build report",
                                          filetypes=[("Amp project", "*.json")])
        if name:
            try:
                plan = self.bank.load(Path(name))
                self.history[self.device].append(self.plan.copy())
                self.plans[self.device] = plan
                self.saved[self.device] = plan.copy()
                self.changed.set(False)
                self.query.set("")
                if plan:
                    first = next(iter(plan))
                    self.slot = first.removesuffix(PRE)
                    self.suffix = PRE if first.endswith(PRE) else ""
                self.refresh()
            except (ValueError, OSError) as exc:
                messagebox.showerror("Open project", str(exc), parent=self.root)

    def export(self):
        name = filedialog.asksaveasfilename(parent=self.root, title="Create a new offline image",
                        initialfile=MODELS[self.device][0]+"-research.phf.offline",
                        defaultextension=".offline", filetypes=[("Offline image", "*.phf.offline")],
                        confirmoverwrite=False)
        if name:
            try:
                self.bank.export(self.plan, Path(name))
                self.saved[self.device] = self.plan.copy()
                self.notify("Image and project report saved. Offline checks passed.", MINT)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Build offline image", str(exc), parent=self.root)

    def close(self):
        pending = [name for name in MODELS if self.plans[name] != self.saved[name]]
        if pending and not messagebox.askyesno("Unsaved changes", "Discard changes for " + ", ".join(pending) + "?",
                                              parent=self.root):
            return
        self.root.destroy()
