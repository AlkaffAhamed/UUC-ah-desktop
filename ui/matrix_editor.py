"""Adaptive conversion matrix and a shared inline / dedicated editor."""
from __future__ import annotations

import math
import tkinter as tk
from copy import deepcopy
from tkinter import ttk

from configuration import parse_cell
from ui import dialogs
from ui.materials import draw_material
from ui.panel import Button, InstrumentPlate, PlateText
from ui.theme import AMBER, MUTED, PANEL, RECESS, TEXT, tint as blend


HEADER_W = 138
HEADER_H = 50
CELL_W = 105
CELL_H = 49
GAP = 7
ERROR = "#ff7970"


def tint(color, amount):
    return "#" + "".join(
        f"{round(int(color[i:i + 2], 16) * amount):02x}" for i in (1, 3, 5)
    )


class MatrixEditor(InstrumentPlate):
    """Keep editing in one full-width field, drawing matrix cells on a canvas."""

    def __init__(self, master, matrix, units, accent, *, scroll=False, changed=None, opener=None):
        super().__init__(master, "graphite", strength=18, inherit_texture=True)
        self.matrix = matrix
        self.labels = [unit["label"] for unit in units]
        self.accent = accent
        self.changed = changed
        self.opener = opener
        self.selection = None
        self.issues = {}
        self.initial = ""
        self.phase = 0
        self.rail_peaks = []
        self.timer = None
        self.render_job = None
        self.text = tk.StringVar(self)
        self.detail = tk.StringVar(self)
        self.error = tk.StringVar(self)
        width, height = self.dimensions(len(units))
        self.canvas = tk.Canvas(
            self, background=RECESS, highlightthickness=1,
            highlightbackground="#43494f", highlightcolor=accent,
            width=min(width, 890) if scroll else width,
            height=min(height, 450) if scroll else height, takefocus=True,
            scrollregion=(0, 0, width, height),
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        if scroll:
            xbar = ttk.Scrollbar(self, orient="horizontal", command=self._xview)
            ybar = ttk.Scrollbar(self, orient="vertical", command=self._yview)
            self.canvas.configure(xscrollcommand=xbar.set, yscrollcommand=ybar.set)
            xbar.grid(row=1, column=0, sticky="ew")
            ybar.grid(row=0, column=1, sticky="ns")
            self.canvas.bind("<MouseWheel>", self._wheel)
            self.canvas.bind("<Shift-MouseWheel>", lambda event: self._wheel(event, horizontal=True))
        self.scroll = scroll

        field = self.footer = InstrumentPlate(self, inherit_texture=True)
        field.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        field.columnconfigure(0, weight=1)
        self._feedback(field, self.detail, 0, MUTED, (3, 3))
        self.entry = tk.Entry(
            field, textvariable=self.text, bg=RECESS, fg=TEXT,
            disabledbackground=RECESS, disabledforeground=MUTED, insertbackground=TEXT,
            font=("Consolas", 11), relief="flat", highlightthickness=1,
            highlightbackground="#56606a", highlightcolor=accent, state="disabled",
        )
        self.entry.grid(row=1, column=0, sticky="ew", ipady=5)
        Button(field, "Apply Cell", lambda _event: self.commit(), kind="action",
               width=90, height=32).grid(row=1, column=1, padx=(7, 0))
        Button(field, "Revert Cell", lambda _event: self.revert(), kind="action",
               width=95, height=32).grid(row=1, column=2, padx=(5, 0))
        self._feedback(field, self.error, 2, ERROR, (3, 0))
        self.canvas.bind("<Configure>", self._schedule_render)
        self.canvas.bind("<Map>", self._mapped)
        self.canvas.bind("<Unmap>", self._unmapped)
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-Button-1>", self._edit_click)
        self.canvas.bind("<Return>", self._start_edit)
        self.canvas.bind("<KeyPress>", self._type_to_edit)
        for key, delta in {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}.items():
            self.canvas.bind(f"<{key}>", lambda event, offset=delta: self._move(*offset))
        for widget in (self.canvas, self.entry):
            widget.bind("<Tab>", lambda event: self._tab(1))
            widget.bind("<Shift-Tab>", lambda event: self._tab(-1))
        self.entry.bind("<Return>", self._commit_from_key)
        self.entry.bind("<Escape>", self._escape)
        # Run before widget bindings so buttons that consume clicks also deselect.
        self._window = self.winfo_toplevel()
        self._click_tag = f"matrix-outside:{self}"
        self._tagged = set()
        self._click_binding = self.bind_class(self._click_tag, "<Button-1>", self._outside_click)
        self._map_binding = self._window.bind("<Map>", lambda event: self._watch_clicks(event.widget), add="+")
        self._watch_clicks(self._window)
        self.bind("<Destroy>", self._destroyed, add="+")
        self._schedule_render()

    @staticmethod
    def dimensions(n):
        return HEADER_W + n * CELL_W + 3, HEADER_H + n * CELL_H + 3

    def _feedback(self, field, value, row, ink, padding):
        layout = dict(row=row, column=0, columnspan=3, sticky="ew", pady=padding)
        if not self.scroll:
            PlateText(field, value, ink=ink, wrap=True).grid(**layout)
            return
        pane = dialogs.MessagePane(field, width=240, max_height=68, ink=ink)

        def refresh(*_args):
            text = value.get()
            if text:
                pane.set_message(text)
                pane.grid(**layout)
            else:
                pane.grid_remove()

        token = value.trace_add("write", refresh)
        pane.bind("<Destroy>", lambda _event: value.trace_remove("write", token))

    @property
    def dirty(self):
        return self.selection is not None and self.text.get() != self.initial

    def commit(self):
        if not self.dirty:
            return True
        try:
            value = parse_cell(self.text.get())
        except ValueError as exc:
            self.error.set(str(exc))
            self.entry.configure(highlightbackground=ERROR, highlightcolor=ERROR)
            return False
        row, column = self.selection
        if row != column:
            self.matrix[row][column] = value
            if self.changed:
                self.changed()
        self._load_value()
        self._schedule_render()
        return True

    def revert(self):
        if self.selection is not None:
            self._load_value()

    def _watch_clicks(self, widget):
        if not isinstance(widget, tk.Misc) or widget.winfo_toplevel() is not self._window or widget in self._tagged:
            return
        widget.bindtags((self._click_tag, *widget.bindtags()))
        self._tagged.add(widget)
        for child in widget.winfo_children():
            self._watch_clicks(child)

    def _outside_click(self, event):
        if not self.canvas.winfo_ismapped() or self.selection is None or event.widget is self.opener:
            return
        widget = event.widget
        while widget is not None:
            if widget is self:
                return
            widget = widget.master
        self._clear_selection()

    def _clear_selection(self):
        if self.selection is None or not self.commit():
            return
        self.selection = None
        self.initial = ""
        self.text.set("")
        self.detail.set("")
        self.error.set("")
        self.entry.configure(state="disabled", highlightbackground="#56606a", highlightcolor=self.accent)
        if self.focus_get() in (self.canvas, self.entry):
            self.focus_set()
        self._stop_animation()
        self._schedule_render()

    def _escape(self, event):
        self.revert()
        self.canvas.focus_set()
        return "break"

    def _commit_from_key(self, event):
        if self.commit():
            self.canvas.focus_set()
        return "break"

    def _load_value(self):
        row, column = self.selection
        value = self.matrix[row][column]
        self.initial = "" if value is None else str(value)
        self.text.set(self.initial)
        self.error.set(self.issues.get((row, column), ""))
        self.entry.configure(state="normal" if row != column else "disabled",
                             highlightbackground="#56606a", highlightcolor=self.accent)
        inverse = self.matrix[column][row]
        inverse_text = "missing" if inverse is None else str(inverse)
        description = f"{self.labels[row]} → {self.labels[column]}"
        if row == column:
            description += "  ·  locked identity"
        else:
            if len(inverse_text) > 72:
                inverse_text = inverse_text[:69] + "..."
            description += f"  ·  inverse: {inverse_text}"
        self.detail.set(description)

    def capture(self):
        return self.selection, self.text.get() if self.dirty else None

    def restore(self, state):
        if state and state[0] is not None:
            row, column = state[0]
            if self.select(row, column) and state[1] is not None:
                self.text.set(state[1])
                try:
                    parse_cell(state[1])
                except ValueError as exc:
                    self.error.set(str(exc))
                    self.entry.configure(highlightbackground=ERROR, highlightcolor=ERROR)

    def set_issues(self, issues):
        self.issues = issues
        if self.selection is not None and not self.dirty:
            self.error.set(issues.get(self.selection, ""))
        self._schedule_render()

    def select(self, row, column):
        if not (0 <= row < len(self.labels) and 0 <= column < len(self.labels)):
            return False
        if self.selection != (row, column):
            if not self.commit():
                self.entry.focus_set()
                return False
            self.selection = row, column
            self._load_value()
        self._reveal(row, column)
        self._schedule_render()
        return True

    def _move(self, rows, columns):
        row, column = self.selection or (0, 0)
        self.select(row + rows, column + columns)
        return "break"

    def _tab(self, direction):
        n = len(self.labels)
        if n < 2:
            return None
        if self.selection is None:
            index = -1 if direction == 1 else n * n
        else:
            row, column = self.selection
            index = row * n + column
        index += direction
        if 0 <= index < n * n and index // n == index % n:
            index += direction
        if not 0 <= index < n * n:
            return None if self.commit() else "break"
        self.select(*divmod(index, n))
        return "break"

    def _cell_at(self, event):
        if event.x <= HEADER_W or event.y <= HEADER_H:
            return None
        row, y = divmod(self.canvas.canvasy(event.y) - HEADER_H, CELL_H)
        column, x = divmod(self.canvas.canvasx(event.x) - HEADER_W, CELL_W)
        if (0 <= row < len(self.labels) and 0 <= column < len(self.labels)
                and GAP <= x <= CELL_W - GAP and GAP <= y <= CELL_H - GAP):
            return int(row), int(column)
        return None

    def _click(self, event):
        cell = self._cell_at(event)
        if cell is None:
            self._clear_selection()
        else:
            self.canvas.focus_set()
            self.select(*cell)

    def _edit_click(self, event):
        cell = self._cell_at(event)
        if cell is None:
            self._clear_selection()
        elif self.select(*cell):
            return self._start_edit(event)
        return None

    def _start_edit(self, event):
        if self.selection is not None and self.selection[0] != self.selection[1]:
            self.entry.focus_set()
            self.entry.selection_range(0, "end")
        return "break"

    def _type_to_edit(self, event):
        if event.char and event.char.isprintable() and not event.state & 0x4:
            if self.selection is not None and self.selection[0] != self.selection[1]:
                self.text.set(event.char)
                self.entry.focus_set()
                self.entry.icursor("end")
                return "break"
        return None

    def _reveal(self, row, column):
        if not self.scroll or not self.canvas.winfo_ismapped():
            return
        for index, head, size, measure, read, move in (
            (column, HEADER_W, CELL_W, self.canvas.winfo_width, self.canvas.canvasx, self._xview),
            (row, HEADER_H, CELL_H, self.canvas.winfo_height, self.canvas.canvasy, self._yview),
        ):
            offset = read(0)
            end = head + (index + 1) * size
            start = end - size
            total = head + len(self.labels) * size + 3
            if end > offset + measure():
                move("moveto", max(0, end - measure() + 3) / total)
            elif start < offset + head:
                move("moveto", max(0, start - head) / total)

    def _xview(self, *args):
        self.canvas.xview(*args)
        self._schedule_render()

    def _yview(self, *args):
        self.canvas.yview(*args)
        self._schedule_render()

    def _wheel(self, event, horizontal=False):
        move = self._xview if horizontal else self._yview
        move("scroll", -1 if event.delta > 0 else 1, "units")
        return "break"

    def _schedule_render(self, event=None):
        if self.render_job is None:
            self.render_job = self.after_idle(self._render)

    def _mapped(self, event):
        self._schedule_render()
        self._animate()

    def _unmapped(self, event):
        self._stop_animation()

    def _destroyed(self, event):
        if event.widget is self:
            self._window.unbind("<Map>", self._map_binding)
            self.unbind_class(self._click_tag, "<Button-1>")
            self._root().deletecommand(self._click_binding)
            for widget in self._tagged:
                if widget.winfo_exists():
                    widget.bindtags(tuple(tag for tag in widget.bindtags() if tag != self._click_tag))
            self._stop_animation()
            if self.render_job is not None:
                self.after_cancel(self.render_job)
                self.render_job = None

    def _stop_animation(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None

    def _animate(self):
        self.timer = None
        if not self.canvas.winfo_ismapped() or not self.rail_peaks:
            return
        self.phase += 2
        for item, distance in self.rail_peaks:
            pulse = max(0, math.cos((distance - self.phase) / 13)) ** 3
            self.canvas.itemconfigure(item, fill=tint(self.accent, 0.26 + 0.63 * pulse))
        self.timer = self.after(40, self._animate)

    def _render(self):
        self.render_job = None
        canvas = self.canvas
        canvas.delete("all")
        self.rail_peaks.clear()
        left, top = canvas.canvasx(0), canvas.canvasy(0)
        right = left + canvas.winfo_width()
        bottom = top + canvas.winfo_height()
        columns = range(max(0, int(left // CELL_W)),
                        min(len(self.labels), math.ceil((right - HEADER_W) / CELL_W)))
        rows = range(max(0, int(top // CELL_H)),
                     min(len(self.labels), math.ceil((bottom - HEADER_H) / CELL_H)))
        transpose = self.selection[::-1] if self.selection else None
        for row in rows:
            for column in columns:
                x = HEADER_W + column * CELL_W
                y = HEADER_H + row * CELL_H
                self._cell(row, column, x, y, transpose)
        if self.selection is not None and self.selection[0] != self.selection[1]:
            self._rails(left, top, right, bottom)
        self._headers(left, top, right, bottom, rows, columns)
        if self.timer is None:
            self._animate()

    def _cell(self, row, column, x, y, transpose):
        canvas = self.canvas
        cell = row, column
        fill, edge, foreground = "#272c32", "#41494e", TEXT
        if row == column:
            fill, foreground = "#292b2e", "#a0a5a8"
        if cell == self.selection:
            fill, edge = tint(self.accent, 0.25), self.accent
        elif cell == transpose and row != column:
            fill, edge = tint(self.accent, 0.16), tint(self.accent, 0.60)
        canvas.create_rectangle(x + GAP, y + GAP, x + CELL_W - GAP, y + CELL_H - GAP,
                                fill=fill, outline=edge, width=2 if cell == self.selection else 1)
        value = self.matrix[row][column]
        display = "Missing" if value is None else str(value)
        if len(display) > 12:
            display = display[:10] + "…"
        canvas.create_text(x + CELL_W / 2, y + CELL_H / 2, text=display,
                           font=("Consolas", 10), fill=foreground)
        if cell in self.issues or value is None:
            canvas.create_text(x + CELL_W - 12, y + 12, text="!", fill=ERROR, font=("Segoe UI", 9, "bold"))

    def _rails(self, left, top, right, bottom):
        row, column = self.selection
        x = HEADER_W + column * CELL_W
        y = HEADER_H + row * CELL_H
        pitch = 10
        start_x = HEADER_W + 5
        start_y = y + CELL_H // 2
        first_x = max(start_x, start_x + math.ceil((left + HEADER_W - start_x) / pitch) * pitch)
        first_y = min(start_y, start_y - math.ceil((start_y - bottom) / pitch) * pitch)
        for index in range(int(first_x), int(min(right + 3, x + CELL_W // 2)), pitch):
            for rail in (y + 3, y + CELL_H - 3):
                if top + HEADER_H <= rail <= bottom:
                    item = self.canvas.create_line(index - 3, rail - 2, index, rail, index - 3, rail + 2,
                                                   fill=tint(self.accent, 0.40), width=2)
                    self.rail_peaks.append((item, index - start_x))
        for index in range(int(first_y), int(top + HEADER_H + 2), -pitch):
            for rail in (x + 3, x + CELL_W - 3):
                if left + HEADER_W <= rail <= right:
                    item = self.canvas.create_line(rail - 2, index + 3, rail, index, rail + 2, index + 3,
                                                   fill=tint(self.accent, 0.40), width=2)
                    self.rail_peaks.append((item, start_y - index + x - HEADER_W))

    def _headers(self, left, top, right, bottom, rows, columns):
        canvas = self.canvas
        face = "#2d3133"
        band_bottom = top + HEADER_H
        band_right = left + HEADER_W
        canvas.create_rectangle(left, top, right, band_bottom, fill=face, outline="")
        canvas.create_rectangle(left, band_bottom, band_right, bottom, fill=face, outline="")
        for offset in range(0, int(right-left), 1200):
            draw_material(canvas, "graphite", left+offset, top, min(1200, right-left-offset),
                          HEADER_H, face, strength=15, origin=(offset, 0))
        for offset in range(HEADER_H, int(bottom-top), 700):
            draw_material(canvas, "graphite", left, top+offset, HEADER_W,
                          min(700, bottom-top-offset), face, strength=15, origin=(0, offset))
        canvas.create_line(band_right, band_bottom, right, band_bottom, fill="#15191b")
        canvas.create_line(band_right, band_bottom, band_right, bottom, fill="#15191b")
        row, column = self.selection if self.selection else (-1, -1)
        for index in columns:
            x = HEADER_W + index * CELL_W
            xleft = max(x + 3, band_right)
            xright = min(x + CELL_W - 3, right)
            if xright - xleft < 18:
                continue
            label = self._clip_label(self.labels[index], max(1, int((xright - xleft - 5) / 7)))
            self._heading_lamp(xleft+5, band_bottom-9, xright-5, band_bottom-9,
                               index == column, "column_lamp")
            canvas.create_text((xleft + xright) / 2, top + 21, text=label, fill=TEXT,
                               font=("Bahnschrift", 9))
        for index in rows:
            y = HEADER_H + index * CELL_H
            ytop = max(y + 3, band_bottom)
            ybottom = min(y + CELL_H - 3, bottom)
            if ybottom - ytop < 18:
                continue
            self._heading_lamp(band_right-10, ytop+4, band_right-10, ybottom-4,
                               index == row, "row_lamp")
            canvas.create_text(left + 8, (ytop + ybottom) / 2, anchor="w",
                               text=self._clip_label(self.labels[index], 17), fill=TEXT,
                               font=("Bahnschrift", 9))
        canvas.create_text(left + 8, top + 22, anchor="w", text="SOURCE / TARGET",
                           font=("Bahnschrift", 8, "bold"), fill=MUTED)

    def _heading_lamp(self, x1, y1, x2, y2, active, axis):
        canvas = self.canvas
        dx, dy = (1, 0) if x1 == x2 else (0, 1)
        canvas.create_line(x1+dx, y1+dy, x2+dx, y2+dy, fill="#6a685e", width=8, capstyle="round")
        canvas.create_line(x1, y1, x2, y2, fill="#0c1012", width=8, capstyle="round")
        halo = blend(self.accent, .44) if active else "#263032"
        canvas.create_line(x1, y1, x2, y2, fill=halo, width=6, capstyle="round")
        lens = self.accent if active else blend(self.accent, .20, base="#272d30")
        canvas.create_line(x1, y1, x2, y2, fill=lens, width=3, capstyle="round",
                           tags=(axis, "lamp_lit" if active else "lamp_dormant"))
        reflection = blend(self.accent, .43, base="#ffffff") if active else "#41494a"
        canvas.create_line(x1-dx, y1-dy, x2-dx, y2-dy, fill=reflection, capstyle="round")

    @staticmethod
    def _clip_label(label, chars):
        return label if len(label) <= chars else label[:max(0, chars - 1)] + "…"


class MatrixSection(InstrumentPlate):
    """Move editor state between the inline surface and a modal working copy."""

    def __init__(self, master, category, accent, changed):
        super().__init__(master, "graphite", strength=18, inherit_texture=True)
        self.category = category
        self.accent = accent
        self.changed = changed
        self.editor = None
        self.popup = None
        self.popup_editor = None
        self.state = None
        self.issues = {}
        self.inline = None
        header = InstrumentPlate(self, inherit_texture=True)
        header.pack(fill="x", pady=(0, 7))
        header.columnconfigure(0, weight=1)
        PlateText(header, "Matrix Editor", ink=AMBER, font_spec=("Bahnschrift", 11, "bold")).grid(
            row=0, column=0, sticky="ew")
        self.open_button = Button(header, "Open in Window", lambda _event: self.open(), kind="action",
                                  width=144, height=32)
        self.body = InstrumentPlate(self, inherit_texture=True)
        self.body.pack(fill="both", expand=True)
        self._render(False)

    @property
    def dirty(self):
        return bool(self.editor and self.editor.dirty or self.state and self.state[1] is not None
                    or self.popup_editor and (self.popup_editor.dirty or
                                              self.popup_editor.matrix != self.category["matrix"]))

    def resize(self, width, height):
        n = len(self.category["units"])
        matrix_w, matrix_h = MatrixEditor.dimensions(n)
        edit_height = self.winfo_toplevel().winfo_fpixels("1i") * 0.9
        fits = bool(0 < n <= 5 and matrix_w + 6 <= width and matrix_h + edit_height <= height)
        if fits != self.inline and self.popup is None:
            self._render(fits)

    def commit(self):
        if self.editor is not None:
            return self.editor.commit()
        if self.popup_editor is not None:
            return False
        if self.state and self.state[1] is not None:
            (row, column), text = self.state
            try:
                value = parse_cell(text)
            except ValueError:
                self.open()
                if self.popup_editor:
                    self.popup_editor.entry.focus_set()
                return False
            self.category["matrix"][row][column] = value
            self.state = (row, column), None
            self.changed()
        return True

    def _render(self, inline):
        if self.editor is not None:
            self.editor.commit()
            self.state = self.editor.capture()
        for child in self.body.winfo_children():
            if child is not self.body.surface:
                child.destroy()
        self.editor = None
        self.inline = inline
        if inline:
            self.open_button.grid(row=0, column=1)
        else:
            self.open_button.grid_remove()
        units = self.category["units"]
        n = len(units)
        if n and inline:
            self.editor = MatrixEditor(self.body, self.category["matrix"], units, self.accent,
                                       changed=self.changed, opener=self.open_button)
            self.editor.pack(fill="x")
            self.editor.set_issues(self.issues)
            self.editor.restore(self.state)
            self.state = None
        elif n:
            Button(self.body, "Edit Matrix", lambda _event: self.open(), kind="action",
                   width=120, height=34).pack(side="left")
            PlateText(self.body, f"{n} × {n}  ·  {n * (n - 1)} editable relations", ink=MUTED).pack(
                side="left", fill="x", expand=True, padx=7)
        else:
            PlateText(self.body, "Add a unit to create a matrix.", ink=MUTED).pack(fill="x")

    def open(self, cell=None):
        if self.popup is not None:
            self.popup.lift()
            if cell is not None:
                self.popup_editor.select(*cell)
            return
        if not self.category["units"]:
            return
        if self.editor is not None:
            self._render(False)
        popup = tk.Toplevel(self)
        popup.withdraw()
        self.popup = popup
        popup.title("Edit Matrix")
        popup.configure(bg=PANEL)
        popup.minsize(475, 300)
        popup.resizable(True, True)
        editor = MatrixEditor(popup, deepcopy(self.category["matrix"]), self.category["units"],
                              self.accent, scroll=True)
        self.popup_editor = editor
        editor.set_issues(self.issues)
        footer = InstrumentPlate(popup, "graphite", strength=18, padx=6, pady=4)
        footer.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        Button(footer, "Apply", lambda _event: self._end_popup(True), kind="action",
               width=95, height=34).pack(side="right")
        Button(footer, "Cancel", lambda _event: self._end_popup(False), kind="action",
               width=95, height=34).pack(side="right", padx=6)
        editor.pack(fill="both", expand=True, padx=12, pady=12)
        popup.protocol("WM_DELETE_WINDOW", self._close_popup)
        editor.restore(self.state)
        if cell is not None:
            editor.select(*cell)
        dialogs.show_centered_dialog(popup, self.winfo_toplevel(), maximizable=True)
        popup.wait_visibility()
        popup.grab_set()
        popup.update_idletasks()
        if editor.selection is not None:
            editor._reveal(*editor.selection)
        editor.canvas.focus_set()

    def _close_popup(self):
        if self.dirty:
            apply = dialogs.confirm_close(self.popup, "Matrix edits", "Apply edits before closing?", "Apply")
            if apply is None:
                return
        else:
            apply = False
        self._end_popup(apply)

    def _end_popup(self, apply):
        editor = self.popup_editor
        if apply and not editor.commit():
            editor.entry.focus_set()
            return
        if apply or not (self.state and self.state[1] is not None):
            self.state = editor.selection, None
        if apply:
            self.category["matrix"][:] = editor.matrix
            self.changed()
        self.popup.grab_release()
        self.popup.destroy()
        self.popup = None
        self.popup_editor = None
        self.event_generate("<<MatrixClosed>>", when="tail")

    def set_issues(self, issues):
        self.issues = issues
        for editor in (self.editor, self.popup_editor):
            if editor is not None:
                editor.set_issues(issues)

    def focus_cell(self, cell):
        if self.editor is not None:
            self.editor.select(*cell)
            self.editor.canvas.focus_set()
        else:
            self.open(cell)
