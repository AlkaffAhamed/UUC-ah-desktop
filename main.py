"""Launch the U...UC-ah! Windows desktop application."""

import os
import sys
import tkinter as tk
import webbrowser
from copy import deepcopy
from pathlib import Path
from tkinter import ttk

from integrity import has_errors, migration_plan, plan_recovery, validate
from storage import ConfigStore, ExternalChangeError, StorageError
from ui import dialogs
from ui.configure import ConfigureView
from ui.operate import OperateView
from ui.panel import (CTRL_MASK, MODE_BY_MODIFIERS, SHIFT_MASK, Banner, Button, InstrumentPlate,
                      ScrollPane)
from ui.theme import AMBER, BG, EDGE, MUTED, PANEL, RECESS, TEXT, install, label

APP_ROOT = Path(__file__).resolve().parent
WORKSPACES = ("CONVERT", "DISTRIBUTE", "CONFIGURE")
HELP_URL = "https://github.com/AlkaffAhamed/UUC-ah-desktop"


class App:
    def __init__(self, root, app_root=APP_ROOT, *, config_root=None, store=None):
        self.root = root
        self.store = store if store is not None else ConfigStore(app_root if config_root is None else config_root)
        loaded = self.store.load()
        self.active = loaded.active if loaded.active is not None else {}
        self.can_operate = loaded.active is not None
        self.working = loaded.working
        self.partial_config = loaded.partial
        self.damaged_startup = loaded.damaged
        self.saved_working = deepcopy(self.working)
        self.selection = {False: None, True: None}
        self.convert_source = None
        self.selection_renames = []
        self.quantities = {}
        self.modifiers = set()
        self.workspace = None
        self.view = None
        self.config_view = None
        self.diagnostic_window = None
        root.title("U...UC-ah!  ·  Universal Unit Converter")
        root.configure(bg=BG)
        root.minsize(760, 470)
        root.geometry(f"{min(1150, root.winfo_screenwidth()-40)}x{min(745, root.winfo_screenheight()-80)}")
        install(root)
        try:
            root.iconbitmap(default=str(app_root / "assets" / "uuc.ico"))
        except tk.TclError:
            pass
        self._build_file_menu()
        Banner(root, app_root / "assets" / "banner.png").pack(fill="x")
        status_frame = tk.Frame(root, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        status_frame.pack(side="bottom", fill="x")
        self.status = label(status_frame, "", bg=PANEL, fg=MUTED, anchor="w", padx=13, pady=3)
        self.status.pack(fill="x")
        self.status.bind("<Configure>", lambda event: self.status.configure(wraplength=max(100, event.width-28)))
        self._build_workspace_shell(WORKSPACES)
        root.bind_all("<MouseWheel>", self._wheel, add="+")
        root.bind_all("<KeyPress>", self._modifier, add="+")
        root.bind_all("<KeyRelease>", self._modifier, add="+")
        root.bind("<FocusOut>", self._focus_out, add="+")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.select_workspace("CONFIGURE" if loaded.damaged or not self.can_operate else "CONVERT")
        self.set_status(" ".join(loaded.notices) if loaded.notices else
                        "Ready." if not loaded.damaged and self.can_operate else
                        "Configuration needs attention. Inspect the report or choose Recover.")
        if loaded.damaged and loaded.diagnostics:
            root.after_idle(lambda: self._report("Configuration at startup", loaded.diagnostics))

    def set_status(self, text):
        self.status.configure(text=text)

    def _build_file_menu(self):
        bar = tk.Frame(self.root, bg=PANEL)
        bar.pack(fill="x")
        file_button = tk.Menubutton(bar, text="File", underline=0, bg=PANEL, fg=TEXT,
                                    activebackground=EDGE, activeforeground=TEXT,
                                    highlightthickness=1, highlightbackground=PANEL, highlightcolor=AMBER,
                                    padx=10, pady=2, takefocus=True)
        file_button.pack(side="left", padx=3, pady=2)
        self.file_menu = tk.Menu(file_button, tearoff=False, bg=RECESS, fg=TEXT,
                                 activebackground=EDGE, activeforeground=TEXT, borderwidth=1)
        self.file_menu.add_command(label="Help", command=self._open_help)
        self.file_menu.add_command(label="Exit", command=self.close)
        file_button.configure(menu=self.file_menu)

    def _open_help(self):
        if not webbrowser.open_new_tab(HELP_URL):
            dialogs.show_message(self.root, "Help", f"The browser could not be opened.\n\n{HELP_URL}")

    def _build_workspace_shell(self, names):
        shell = tk.Frame(self.root, bg=BG)
        shell.pack(fill="both", expand=True)
        shell.grid_columnconfigure(0, minsize=259)
        shell.grid_columnconfigure(1, weight=1)
        shell.grid_rowconfigure(1, weight=1)
        heading_panel = InstrumentPlate(shell, "graphite", highlightbackground=EDGE, highlightthickness=1)
        heading_panel.grid(row=0, column=0, sticky="nsew")
        self.sidebar_heading = label(heading_panel, bg="#1b1f22", fg=MUTED, anchor="w", padx=9,
                                     font=("Bahnschrift", 11, "bold"), relief="sunken", borderwidth=1)
        self.sidebar_heading.pack(fill="both", expand=True, padx=8, pady=7)
        self.sidebar_host = tk.Frame(shell, bg=PANEL, width=259,
                                     highlightbackground=EDGE, highlightthickness=1)
        self.sidebar_host.grid(row=1, column=0, sticky="nsew")
        self.sidebar_host.pack_propagate(False)
        rail = InstrumentPlate(shell, "graphite", highlightbackground=EDGE, highlightthickness=1)
        rail.grid(row=0, column=1, sticky="nsew")
        self.tabs = {}
        for index, name in enumerate(names):
            button = Button(rail, name, lambda _e, tab=name: self.select_workspace(tab),
                            kind="tab", width=128 if len(names) == 3 else 109, height=36,
                            enabled=name == "CONFIGURE" or self.can_operate)
            button.pack(side="left", padx=(15 if index == 0 else 0, 4), pady=8)
            self.tabs[name] = button
        self.body = tk.Frame(shell, bg=BG)
        self.body.grid(row=1, column=1, sticky="nsew")

    def record_category_rename(self, old, new):
        if old != new and hasattr(self, "selection_renames"):
            self.selection_renames.append(("category", None, old, new))

    def record_group_rename(self, category, old, new):
        if old != new and hasattr(self, "selection_renames"):
            self.selection_renames.append(("group", category, old, new))

    def record_unit_rename(self, category, old, new):
        if old != new and hasattr(self, "selection_renames"):
            self.selection_renames.append(("unit", category, old, new))

    def _publish_selection_renames(self):
        for kind, category, old, new in self.selection_renames:
            if kind == "category" and self.selection[False] == old:
                self.selection[False] = new
            if self.convert_source is not None:
                selected_category, selected_unit = self.convert_source
                if kind == "category" and selected_category == old:
                    self.convert_source = new, selected_unit
                elif kind == "unit" and category == selected_category and selected_unit == old:
                    self.convert_source = selected_category, new
            if self.selection[True] is not None:
                selected_category, selected_group = self.selection[True]
                if kind == "category" and selected_category == old:
                    self.selection[True] = new, selected_group
                elif kind == "group" and category == selected_category and selected_group == old:
                    self.selection[True] = selected_category, new
        self.selection_renames.clear()

    def select_workspace(self, name):
        if name == self.workspace or (name != "CONFIGURE" and not self.can_operate):
            return
        if self.config_view is not None and getattr(self.config_view, "editor_window", None):
            popup = self.config_view.editor_window
            if popup.winfo_exists():
                popup.lift()
                return
        self._leave_workspace()
        self.workspace = name
        self.sidebar_heading.configure(text="ASSOCIATIONS" if name == "DISTRIBUTE" else "CATEGORIES")
        for tab, button in self.tabs.items():
            button.configure(takefocus=tab == "CONFIGURE" or self.can_operate)
            button.enabled = tab == "CONFIGURE" or self.can_operate
            button.selected = tab == name
            button.draw()
        if name == "CONFIGURE":
            if self.config_view is None:
                self.config_view = ConfigureView(self.body, self, nav_parent=self.sidebar_host)
            self.view = self.config_view
            self.view.sidebar.pack(fill="both", expand=True)
        else:
            self.view = OperateView(self.body, self, distribute=name == "DISTRIBUTE",
                                    nav_parent=self.sidebar_host)
            self.view.set_mode(self.transfer_mode())
        self.view.pack(fill="both", expand=True)

    def _leave_workspace(self):
        if isinstance(self.view, OperateView):
            self.view._remember()
            self.view.destroy()
        elif self.view is not None:
            if self.view is self.config_view:
                self.config_view.sidebar.pack_forget()
            self.view.pack_forget()

    def _wheel(self, event):
        if self.workspace == "CONFIGURE" and hasattr(self.config_view, "wheel"):
            return self.config_view.wheel(event)
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except tk.TclError:
            return None
        while widget is not None:
            if isinstance(widget, ScrollPane):
                if isinstance(self.view, OperateView):
                    self.view.hide_ghost()
                return widget.wheel(event.delta)
            widget = getattr(widget, "master", None)
        return None

    def _modifier(self, event):
        if event.keysym in ("Shift_L", "Shift_R", "Control_L", "Control_R"):
            if event.type == tk.EventType.KeyPress:
                self.modifiers.add(event.keysym)
            else:
                self.modifiers.discard(event.keysym)
            if isinstance(self.view, OperateView):
                self.view.set_mode(self.transfer_mode())

    def _focus_out(self, _event):
        self.root.after_idle(self._reset_if_inactive)

    def _reset_if_inactive(self):
        focus = self.root.focus_displayof()
        if focus is None or focus.winfo_toplevel() is not self.root:
            self.modifiers.clear()
            if isinstance(self.view, OperateView):
                self.view.reset_buttons()
                self.view.set_mode("all")

    def transfer_mode(self, event=None):
        if event is not None:
            state = event.state
        else:
            state = 0
            if self.modifiers & {"Shift_L", "Shift_R"}:
                state |= SHIFT_MASK
            if self.modifiers & {"Control_L", "Control_R"}:
                state |= CTRL_MASK
        return MODE_BY_MODIFIERS[state & (SHIFT_MASK | CTRL_MASK)]

    def _commit_pending(self):
        return self.config_view is None or self.config_view.commit_pending()

    def validate_config(self):
        if not self._commit_pending():
            return
        issues = validate(self.working)
        self._report("Validate configuration", issues)
        self.set_status(f"Validation found {len(issues)} issue(s)." if issues else "Validation passed.")

    def _report(self, title, issues):
        if self.config_view is not None:
            self.config_view.set_diagnostics(issues)
        if self.diagnostic_window is not None and self.diagnostic_window.winfo_exists():
            self.diagnostic_window.destroy()
        window = self.diagnostic_window = tk.Toplevel(self.root)
        window.withdraw()
        window.title(title)
        window.configure(bg=BG)
        window.minsize(450, 135)
        bottom = InstrumentPlate(window, "graphite", padx=10, pady=8)
        bottom.pack(side="bottom", fill="x")
        ttk.Button(bottom, text="Close", command=window.destroy).pack(side="right")
        window.bind("<Escape>", lambda _event: window.destroy())
        errors = sum(issue.severity == "error" for issue in issues)
        warning_count = sum(issue.severity == "warning" for issue in issues)
        text = f"{errors} errors   ·   {warning_count} warnings" if issues else "PASS   ·   Configuration validated"
        label(window, text, anchor="w", padx=14, pady=12).pack(fill="x")
        if issues:
            self._report_findings(window, bottom, issues)
        dialogs.show_centered_dialog(window, self.root)

    def _report_findings(self, window, bottom, issues):
        detail = dialogs.MessagePane(window, min_height=106, max_height=106, ink=MUTED)
        detail.pack(side="bottom", fill="x", padx=12, pady=(8, 10))
        details = tk.Frame(window, bg=BG)
        details.pack(fill="both", expand=True, padx=12)
        tree = ttk.Treeview(details, columns=("level", "location", "summary"), show="headings",
                            selectmode="browse", height=max(3, min(len(issues), 9)))
        for column, heading, width in (("level", "Level", 77), ("location", "Location", 170),
                                       ("summary", "Finding", 450)):
            tree.heading(column, text=heading)
            tree.column(column, width=width, stretch=column == "summary")
        scrollbar = ttk.Scrollbar(details, orient="vertical", command=tree.yview)
        scrollbar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        for index, issue in enumerate(issues):
            tree.insert("", "end", iid=str(index),
                        values=(issue.severity.upper(), issue.location, issue.message))

        def show_detail(_event=None):
            selected = tree.selection()
            issue = issues[int(selected[0])] if selected else None
            detail.set_message(f"{issue.location}\n{issue.message}" if issue else "")
            go_to.state(("!disabled",) if issue and issue.category else ("disabled",))

        def navigate(_event=None):
            selected = tree.selection()
            if selected:
                issue = issues[int(selected[0])]
                if issue.category:
                    window.destroy()
                    self.select_workspace("CONFIGURE")
                    self.config_view.focus_diagnostic(issue)

        tree.bind("<<TreeviewSelect>>", show_detail)
        tree.bind("<Double-1>", navigate)
        tree.bind("<Return>", navigate)
        go_to = ttk.Button(bottom, text="Go to issue", command=navigate)
        go_to.pack(side="right", padx=5)
        tree.selection_set("0")
        tree.focus("0")
        show_detail()

    def recover_config(self):
        if not self._commit_pending():
            return
        try:
            sources = self.store.recover_sources()
        except StorageError as error:
            dialogs.show_message(self.root, "Recovery failed", str(error))
            return
        migration = migration_plan(self.working) if not self.partial_config else None
        candidates = [migration] if migration is not None else []
        for label_text, backup in sources:
            plan = plan_recovery(self.working, backup, label_text, whole=self.partial_config)
            if plan is not None:
                candidates.append(plan)
                if not plan.whole:
                    break
        if not candidates and self.damaged_startup and sources:
            label_text, backup = sources[0]
            plan = plan_recovery(self.working, backup, label_text, whole=True)
            if plan is not None:
                candidates.append(plan)
        if not candidates:
            if self.partial_config:
                dialogs.show_message(self.root, "Recover", "No validated backup is available. Put a known-good "
                                     "library at config/config.json and restart, or complete the working configuration.")
                return
            dialogs.show_message(self.root, "Recover",
                                 "No validated backup can repair the current working configuration.")
            return
        plan = min(candidates, key=lambda item: item.whole)
        preview = f"Source: {plan.source}\n\n" + "\n".join(str(change) for change in plan.changes)
        title = "Preview whole configuration restore" if plan.whole else "Preview targeted recovery"
        if not dialogs.confirm(self.root, title, preview + "\n\nApply this preview to the working copy?", "Recover"):
            return
        self.working = deepcopy(plan.candidate)
        self.partial_config = False
        if plan.whole:
            self.selection_renames.clear()
        if self.config_view is not None:
            self.config_view.refresh()
            self.config_view.set_diagnostics(plan.diagnostics)
        self.set_status("Recovery applied to working copy. Save to publish it.")

    def save_config(self):
        if not self._commit_pending():
            return False
        issues = validate(self.working)
        if has_errors(issues):
            self._report("Save blocked", issues)
            self.set_status("Save blocked by validation errors.")
            return False
        if self.partial_config and not dialogs.confirm(
                self.root,
                "Save reconstructed configuration",
                "The original could not be loaded in full. Save only the categories shown in the working "
                "configuration? The original bytes, when readable, will be archived.",
                "Save"):
            return False
        warnings = [issue for issue in issues if issue.severity == "warning"]
        if warnings and not dialogs.confirm(
                self.root, "Save with warnings",
                "\n".join(issue.message for issue in warnings[:8]) + "\n\nSave this configuration?", "Save"):
            return False
        try:
            try:
                saved = self.store.save(self.working, acknowledge_warnings=bool(warnings))
            except ExternalChangeError as error:
                if not dialogs.confirm(self.root, "Configuration changed on disk",
                                       f"{error}\n\nOverwrite the current file with your working copy?", "Overwrite"):
                    return False
                saved = self.store.save(self.working, acknowledge_warnings=bool(warnings), overwrite=True)
        except StorageError as error:
            dialogs.show_message(self.root, "Save failed", str(error))
            self.set_status("Save failed.")
            return False
        for key in list(self.quantities):
            category_id, _ = key
            if self.active.get(category_id) != saved.active.get(category_id):
                self.quantities.pop(key)
        self.active = saved.active
        self._publish_selection_renames()
        self.partial_config = False
        self.damaged_startup = False
        self.saved_working = deepcopy(self.working)
        if self.config_view is not None:
            self.config_view.set_diagnostics(saved.diagnostics)
        self.can_operate = True
        for tab, button in self.tabs.items():
            button.enabled = True
            button.configure(takefocus=True)
            button.draw()
        notice = " ".join(map(str, saved.notices))
        if notice:
            dialogs.show_message(self.root, "Configuration saved with notices", notice)
        self.set_status("Configuration saved. " + notice if notice else "Configuration saved.")
        return True

    def close(self):
        dirty = self.working != self.saved_working or bool(getattr(self.config_view, "dirty", False))
        if dirty:
            decision = dialogs.confirm_close(self.root, "Unsaved configuration",
                                             "Save configuration changes before closing?", "Save")
            if decision is None or (decision and not self.save_config()):
                return
        self.root.destroy()


def main(*, config_root=None):
    root = tk.Tk()
    store = None
    if getattr(sys, "frozen", False):
        try:
            local_app_data = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
            store = ConfigStore.for_executable(sys.executable, Path(local_app_data) / "UUC-ah")
            store.seed_library(APP_ROOT / "config" / "config.json")
        except (OSError, StorageError) as error:
            install(root)
            dialogs.show_message(root, "Configuration folder unavailable", str(error))
            root.destroy()
            return
    App(root, config_root=config_root, store=store)
    root.mainloop()


if __name__ == "__main__":
    main()
