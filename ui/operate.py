"""The CONVERT and DISTRIBUTE workspaces."""

import tkinter as tk
from decimal import Decimal
from tkinter import font

from conversion import convert_row
from distribution import association_scales, transfer
from numeric import format_number, parse_number
from ui.dialogs import dialog_area
from ui.panel import (Button, CommandBar, Flow, InstrumentPlate, MODE_DISPLAY, ModeDeck, PlateText,
                      RecessedTube, ScrollPane, TransferStack,
                      instrument_face, instrument_window)
from ui.theme import ACCENTS, BG, DISPLAY_FONT, MUTED, NUMERIC_FONT, PANEL, RECESS, TEXT, ellipsize, label, tint


class QuantityField(InstrumentPlate):
    width = 200

    def __init__(self, parent, unit, accent, value, activate):
        super().__init__(parent, None, width=self.width, height=84, bg=parent.cget("bg"),
                         inherit_texture=True)
        self.pack_propagate(False)
        self.accent = accent
        self.unit_label = unit["label"]
        self.active = self.invalid = False
        self.label_font = font.Font(root=self, font=DISPLAY_FONT)
        self.face = self.surface
        self.entry = tk.Entry(self, font=NUMERIC_FONT, justify="right", relief="flat",
                              background=RECESS, foreground=TEXT, insertbackground=TEXT,
                              selectbackground="#365767", highlightthickness=0)
        self.entry.place(x=15, y=30, relwidth=1, width=-32, height=31)
        self.tube = RecessedTube(self, accent)
        self.tube.configure(bg=RECESS, cursor="hand2")
        self.tube.place(x=14, y=63, relwidth=1, width=-28, height=10)

        def select_field(_event):
            self.entry.focus_set()
            activate()
            return "break"

        self.entry.bind("<FocusIn>", lambda _event: activate())
        self.face.bind("<Button-1>", select_field)
        self.tube.bind("<Button-1>", select_field)
        self.set_value(value)

    def _render_surface(self, _event=None):
        w, h = self.face.winfo_width(), self.face.winfo_height()
        if w < 40 or h < 74:
            return
        self.face.delete("all")
        if self.inherit_texture:
            self.master.paint_backdrop(self.face)
        instrument_face(self.face, w, h, "#383a3a", material="graphite", flush=True, strength=27)
        title = self.unit_label
        if self.label_font.measure(title) > w - 28:
            while title and self.label_font.measure(title + "…") > w - 28:
                title = title[:-1]
            title += "…"
        self.face.create_text(13, 16, anchor="w", text=title, font=self.label_font, fill=TEXT)
        rim = "#656760"
        if self.invalid:
            rim = "#ef6b70"
        elif self.active:
            rim = tint(self.accent, .48)
        instrument_window(self.face, 9, 26, w-10, h-8, RECESS, rim)

    def set_active(self, active):
        if self.active != active:
            self.active = active
            self.tube.set_active(active)
            self._render_surface()

    def _set_invalid(self, invalid):
        if self.invalid != invalid:
            self.invalid = invalid
            self._render_surface()

    def set_value(self, value):
        self.value = value
        self.rendered = format_number(value)
        self.entry.delete(0, "end")
        self.entry.insert(0, self.rendered)
        self._set_invalid(False)

    def pending(self):
        text = self.entry.get()
        try:
            value = self.value if text == self.rendered else parse_number(text)
        except ValueError:
            self._set_invalid(True)
            raise
        self._set_invalid(False)
        return value


class OperateView(tk.Frame):
    def __init__(self, parent, app, distribute=False, *, nav_parent=None):
        super().__init__(parent, bg=BG)
        self.app, self.distribute = app, distribute
        self.fields, self.transfer_buttons = [], []
        self.ghost = None
        self.mode = "all"
        self.key = None
        self.source = 0
        self.entries = {}
        self.nav = ScrollPane(nav_parent if nav_parent is not None else self, PANEL)
        self.nav.configure(width=236)
        self.nav.canvas.configure(width=218)
        if nav_parent is None:
            self.nav.pack(side="left", fill="y", padx=(0, 1))
        else:
            self.nav.pack(fill="both", expand=True)
        self.content = InstrumentPlate(self, "paint", bg="#282e30", strength=12, framed=False,
                                       takefocus=True)
        self.content.pack(side="left", fill="both", expand=True)
        self._build_navigation()

    def destroy(self):
        if self.nav.winfo_exists():
            self.nav.destroy()
        super().destroy()

    def _build_navigation(self):
        for child in self.nav.body.winfo_children():
            child.destroy()
        if self.nav.master is self:
            label(self.nav.body, "ASSOCIATIONS" if self.distribute else "CATEGORIES",
                  bg=PANEL, fg=MUTED, font=("Bahnschrift", 10, "bold"),
                  anchor="w").pack(fill="x", padx=12, pady=(12, 7))
        self.entries.clear()
        for category_id, category in self.app.active.items():
            if self.distribute:
                groups = category.get("groups", [])
                for group in groups:
                    self.entries[category_id, group["id"]] = (category, group)
            else:
                self.entries[category_id] = (category, None)

        old_key = self.key or self.app.selection[self.distribute]
        self.key = old_key if old_key in self.entries else next(iter(self.entries), None)
        last_heading = None
        heading_font = font.Font(root=self, font=DISPLAY_FONT)
        for key, (category, group) in self.entries.items():
            if self.distribute and key[0] != last_heading:
                last_heading = key[0]
                heading = label(self.nav.body, bg=PANEL, fg=MUTED, anchor="w", font=heading_font)
                heading.bind("<Configure>", lambda event, title=category["label"]: event.widget.configure(
                    text=ellipsize(title, heading_font, event.width - 4)))
                heading.pack(fill="x", padx=13, pady=(8, 2))
            Button(self.nav.body, group["label"] if group else category["label"],
                   lambda _event, target=key: self._select(target), kind="nav", width=207, height=43,
                   accent=ACCENTS[category["color"]], selected=key == self.key).pack(
                       fill="x", padx=7, pady=(0, 4))
        self._show_entry()

    def _select(self, key):
        if key == self.key:
            return
        self._remember()
        self.key = key
        self.source = 0
        if not self.distribute:
            self.app.convert_source = None
        self._build_navigation()

    def _remember(self):
        self.hide_ghost()
        if self.key is not None:
            self.app.selection[self.distribute] = self.key
            if self.distribute:
                self.app.quantities[self.key] = {unit["id"]: field.value
                                                for unit, field in zip(self.units, self.fields)}
            elif self.fields:
                self.app.convert_source = self.key, self.units[self.source]["id"]

    def _show_entry(self):
        self.hide_ghost()
        for child in self.content.winfo_children():
            if child is not self.content.surface:
                child.destroy()
        self.fields = []
        self.transfer_buttons = []
        self.mode_deck = None
        if self.key is None:
            PlateText(self.content, "No compound associations." if self.distribute else "No categories.",
                      ink=MUTED).pack(fill="x", padx=18, pady=22)
            return
        self.app.selection[self.distribute] = self.key
        category, group = self.entries[self.key]
        self.category = category
        self.accent = ACCENTS[category["color"]]
        units = category["units"]
        positions = {unit["id"]: index for index, unit in enumerate(units)}
        self.indices = [positions[id] for id in group["units"]] if group else list(range(len(units)))
        self.units = [units[i] for i in self.indices]
        if group:
            self.scales = association_scales(category, group["units"])
        heading = group["label"] if group else category["label"]
        PlateText(self.content, heading, height=35, font_spec=("Bahnschrift", 19, "bold")).pack(
            fill="x", padx=12, pady=(9, 6))
        if not self.units:
            PlateText(self.content, "This category has no units.", ink=MUTED).pack(fill="x", padx=12)
            return
        if self.distribute:
            self.mode_deck = ModeDeck(self.content, self.mode)
            self.mode_deck.pack(side="bottom", fill="x", padx=15, pady=(4, 9))
        else:
            CommandBar(self.content, [("CONVERT", "convert", ACCENTS["green"], self._convert)]).pack(
                side="bottom", fill="x")
        pane = ScrollPane(self.content, "#222728", material="paint", strength=10)
        pane.configure(highlightbackground="#363c3d", highlightthickness=1)
        pane.pack(fill="both", expand=True, padx=(15, 7))
        pane.canvas.bind("<Configure>", lambda _event: self.hide_ghost(), add="+")
        pane.canvas.bind("<Expose>", lambda _event: self.hide_ghost(), add="+")
        transfer_gap = 6
        item_width = QuantityField.width + (TransferStack.width + transfer_gap if self.distribute else 0)
        self.flow = Flow(pane.body, item_width)
        self.flow.pack(fill="x", padx=(9, 5), pady=(7, 4))
        self.flow.on_layout = self.hide_ghost
        saved = self.app.quantities.get(self.key, {}) if self.distribute else {}
        for index, unit in enumerate(self.units):
            item = InstrumentPlate(self.flow, None, bg=self.flow.cget("bg"), inherit_texture=True)
            self.flow.items.append(item)
            if self.distribute:
                if index:
                    pair = TransferStack(item,
                                         left=lambda event, i=index: self._transfer(event, i, i-1),
                                         right=lambda event, i=index: self._transfer(event, i-1, i))
                    for button in pair.buttons:
                        button.bind("<Enter>", lambda event, i=index: self._show_ghost(event.widget, i), add="+")
                        button.bind("<Leave>", self._schedule_hide, add="+")
                else:
                    pair = TransferStack(item)
                pair.pack(side="left", padx=(0, transfer_gap))
                self.transfer_buttons.extend(pair.buttons)
            field = QuantityField(item, unit, self.accent, saved.get(unit["id"], Decimal(0)),
                                  lambda i=index: self._select_source(i))
            field.pack(side="left")
            field.entry.bind("<Return>", lambda _event, i=index: self._enter(i))
            if self.distribute:
                field.entry.bind("<FocusOut>", lambda _event, i=index: self._commit_quantity(i))
            self.fields.append(field)
        saved_source = getattr(self.app, "convert_source", None)
        if not self.distribute and saved_source and saved_source[0] == self.key:
            self.source = positions.get(saved_source[1], 0)
        self._select_source(min(self.source, len(self.fields)-1))
        if self.distribute:
            self.set_mode(self.mode)
        self.flow.layout()

    def _select_source(self, index):
        self.source = index
        for position, field in enumerate(self.fields):
            field.set_active(position == index)

    def _commit_quantity(self, index):
        field = self.fields[index]
        if field.entry.get() == field.rendered:
            return True
        try:
            field.set_value(field.pending())
        except ValueError as error:
            self.app.set_status(f"{field.unit_label}: {error}")
            return False
        self.app.set_status("Quantity updated.")
        return True

    def _enter(self, index):
        if self.distribute:
            if self._commit_quantity(index):
                self.content.focus_set()
        else:
            self._convert()
        return "break"

    def _convert(self):
        field = self.fields[self.source]
        try:
            value = field.pending()
            values = convert_row(self.category, self.source, value)
        except (ValueError, ArithmeticError) as error:
            self.app.set_status(f"Conversion failed. {error}")
            return
        for widget, result in zip(self.fields, values):
            widget.set_value(result)
        self.content.focus_set()
        self.app.set_status(f"Converted from {self.units[self.source]['label']}.")

    def _transfer(self, event, src, dst):
        source, destination = self.fields[src], self.fields[dst]
        try:
            factor = self.scales[self.units[src]["id"]] / self.scales[self.units[dst]["id"]]
            mode = self.app.transfer_mode(event)
            a, b = transfer(source.pending(), destination.pending(), factor, mode)
        except (ValueError, ArithmeticError) as error:
            self.app.set_status(f"Transfer failed. {error}")
            return
        source.set_value(a)
        destination.set_value(b)
        if self.ghost is not None and self.ghost_index in (src, dst):
            self.ghost_value.configure(text=self.fields[self.ghost_index].rendered)
        self.app.set_status(f"{MODE_DISPLAY[mode].label} transfer: {source.unit_label} → {destination.unit_label}")

    def set_mode(self, mode):
        self.mode = mode
        for button in self.transfer_buttons:
            button.mode = mode
            button.draw()
        if self.mode_deck is not None:
            self.mode_deck.set_mode(mode)

    def reset_buttons(self):
        for button in self.transfer_buttons:
            button.reset()
        self.hide_ghost()

    def _show_ghost(self, button, index):
        if not self.flow.columns or index % self.flow.columns:
            return
        if self.ghost is not None and self.ghost_index == index - 1:
            return
        self.hide_ghost()
        self.ghost_index = index - 1
        field = self.fields[self.ghost_index]
        self.ghost = ghost = tk.Toplevel(self, bg=RECESS)
        ghost.withdraw()
        ghost.overrideredirect(True)
        ghost.transient(self.winfo_toplevel())
        ghost.attributes("-alpha", .84)
        if ghost.tk.call("tk", "windowingsystem") == "win32":
            ghost.attributes("-toolwindow", True)
        tk.Frame(ghost, bg=self.accent, height=2).pack(fill="x")
        label(ghost, field.unit_label, bg=PANEL, fg=MUTED, padx=6, wraplength=230).pack(fill="x")
        self.ghost_value = label(ghost, field.rendered, bg=RECESS, font=NUMERIC_FONT, padx=6, pady=4)
        self.ghost_value.pack(fill="both", expand=True)
        ghost.update_idletasks()
        width, height = max(164, ghost.winfo_reqwidth()), max(63, ghost.winfo_reqheight())
        left, top, right, bottom = dialog_area(self.winfo_toplevel())
        pair = button.master
        x = max(left, min(pair.winfo_rootx() - width - 5, right - width))
        y = max(top, min(pair.winfo_rooty() + 4, bottom - height))
        ghost.geometry(f"{width}x{height}+{x}+{y}")
        ghost.deiconify()

    def _schedule_hide(self, event):
        shown = self.ghost
        if shown is None:
            return
        pair = event.widget.master

        def hide_when_outside_pair():
            if shown is self.ghost and pair.winfo_exists():
                x, y = pair.winfo_pointerxy()
                left, top = pair.winfo_rootx(), pair.winfo_rooty()
                if not (left <= x < left + pair.winfo_width() and top <= y < top + pair.winfo_height()):
                    self.hide_ghost()

        self.after_idle(hide_when_outside_pair)

    def hide_ghost(self):
        if self.ghost is not None:
            self.ghost.destroy()
            self.ghost = None
