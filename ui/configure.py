"""Configuration workspace for categories, units, matrices and associations."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import configuration as model
from ui import dialogs
from ui.matrix_editor import MatrixSection
from ui.panel import Button, CommandBar, EditorButton, InstrumentPlate, PlateText, ScrollPane
from ui.theme import ACCENTS, AMBER, BG, DISPLAY_FONT, EDGE, MUTED, PANEL, RECESS, TEXT, tint


UNIT_HOUSING = "#444b4d"
ASSOCIATION_HOUSING = "#353e42"
UNIT_CARD_SIZE = (253, 53)
MEMBER_CARD_SIZE = (191, 45)
ASSOCIATION_HEADER_HEIGHT = 33
ASSOCIATION_PADDING = 11
MEMBER_TOP_GAP = 10
# A new association occupies the space of a card with one row of members.
ASSOCIATION_CARD_HEIGHT = (
    2 * ASSOCIATION_PADDING + ASSOCIATION_HEADER_HEIGHT + MEMBER_TOP_GAP + 1 + MEMBER_CARD_SIZE[1] + 5
)


def caption(parent, text, *, bg=PANEL, fg=TEXT, **options):
    return tk.Label(parent, text=text, bg=bg, fg=fg, anchor="w", **options)


def compact(parent, text, command=None, **options):
    style = dict(bg="#32383e", fg=TEXT, activebackground="#414851",
                 activeforeground=TEXT, relief="raised", overrelief="raised",
                 bd=1, padx=4, pady=3, highlightthickness=1, highlightbackground=EDGE,
                 highlightcolor=AMBER, font=("Segoe UI Symbol", 10))
    style.update(options)
    return tk.Button(parent, text=text, command=command, **style)


def action_button(parent, action, command=None, *, accent=AMBER):
    return EditorButton(parent, action, command, accent=accent)


def below(widget, ancestor):
    while widget is not None:
        if widget is ancestor:
            return True
        widget = getattr(widget, "master", None)
    return False


class Flow(InstrumentPlate):
    def __init__(self, parent, item_width):
        super().__init__(parent, bg=parent.cget("bg"), inherit_texture=True)
        self.items = []
        self.columns = 0
        self.item_width = item_width
        self.bind("<Configure>", self._layout)

    def _layout(self, event):
        columns = max(1, event.width // self.item_width)
        if columns != self.columns:
            self.columns = columns
            for i, item in enumerate(self.items):
                item.grid(row=i // columns, column=i % columns, sticky="nw",
                          padx=(0, 6), pady=(0, 5))


class DragOrder:
    """Preview a provisional insertion boundary and commit on valid release."""

    def __init__(self, host, pane, items, reorder, accent, *, flow=False):
        self.host, self.pane, self.items = host, pane, items
        self.reorder, self.accent, self.flow = reorder, accent, flow
        self.origin = self.control = self.ghost = self.marker = self.timer = None
        self.start_at = self.point = self.destination = self.escape_binding = None
        self.root = host.winfo_toplevel()

    def bind(self, control, index, label):
        control.configure(cursor="fleur")
        control.bind("<ButtonPress-1>", lambda event: self._start(event, index, label))
        control.bind("<B1-Motion>", self._motion)
        control.bind("<ButtonRelease-1>", self._release)
        control.bind("<FocusOut>", self._lost, add="+")
        control.bind("<Destroy>", self._lost)

    def _start(self, event, index, text):
        self._clean()
        self.origin, self.control, self.text = index, event.widget, text
        self.active_accent = self.control.accent
        self.start_at = self.point = event.x_root, event.y_root
        self.control.press_pointer()
        self.control.grab_set()
        self.escape_binding = self.root.bind("<Escape>", self._cancel_key, add="+")
        self.timer = self.host.after(55, self._autoscroll)
        return "break"

    def _motion(self, event):
        if self.control is not None and len(self.items) > 1:
            self.point = event.x_root, event.y_root
            if self.ghost is None and max(abs(a - b) for a, b in zip(self.point, self.start_at)) >= 4:
                self.ghost = tk.Toplevel(self.host)
                self.ghost.overrideredirect(True)
                self.ghost.attributes("-topmost", True)
                self.ghost.attributes("-alpha", 0.8)
                caption(self.ghost, self.text, fg=self.active_accent, padx=10, pady=4).pack()
                self.marker = tk.Frame(self.host, bg=self.active_accent)
            if self.ghost is not None:
                self._preview()
        return "break"

    def _boundary(self, x, y):
        if self.flow:
            tops = {item.winfo_rooty() for item in self.items}
            top = min(tops, key=lambda value: abs(y - value - 16))
            row = [(i, item) for i, item in enumerate(self.items) if item.winfo_rooty() == top]
            for index, item in row:
                if x < item.winfo_rootx() + item.winfo_width() / 2:
                    return index, item.winfo_rootx(), top, item.winfo_height()
            index, last = row[-1]
            return index + 1, last.winfo_rootx() + last.winfo_width(), top, last.winfo_height()
        for index, item in enumerate(self.items):
            if y < item.winfo_rooty() + item.winfo_height() / 2:
                return index, 0, item.winfo_rooty(), 3
        last = self.items[-1]
        return len(self.items), 0, last.winfo_rooty() + last.winfo_height(), 3

    def _preview(self):
        x, y = self.point
        self.ghost.geometry(f"+{max(0, x + 12)}+{max(0, y + 17)}")
        canvas = self.pane.canvas
        visible = (canvas.winfo_rootx() <= x < canvas.winfo_rootx() + canvas.winfo_width()
                   and canvas.winfo_rooty() <= y < canvas.winfo_rooty() + canvas.winfo_height()
                   and self.host.winfo_rootx() - 5 <= x < self.host.winfo_rootx() + self.host.winfo_width() + 5
                   and self.host.winfo_rooty() - 6 <= y < self.host.winfo_rooty() + self.host.winfo_height() + 6)
        if not visible:
            self.destination = None
            self.marker.place_forget()
            return
        index, left, top, height = self._boundary(x, y)
        if self.flow:
            self.marker.place(x=max(0, left - self.host.winfo_rootx() - 2),
                              y=top - self.host.winfo_rooty(), width=3, height=height)
        else:
            self.marker.place(x=0, y=max(0, top - self.host.winfo_rooty() - 2), relwidth=1, height=3)
        self.marker.lift()
        self.destination = index - (index > self.origin)

    def _autoscroll(self):
        self.timer = None
        if self.control is None or self.control.grab_current() is not self.control:
            self._clean()
            return
        if self.ghost is not None:
            canvas = self.pane.canvas
            x, y = self.point
            top = canvas.winfo_rooty()
            bottom = top + canvas.winfo_height()
            start, end = canvas.yview()
            if canvas.winfo_rootx() <= x <= canvas.winfo_rootx() + canvas.winfo_width():
                direction = (1 if bottom - 24 < y <= bottom and end < 1
                             else -1 if top <= y < top + 24 and start > 0 else 0)
                if direction:
                    canvas.yview_scroll(direction, "units")
                    canvas.update_idletasks()
                    self._preview()
        self.timer = self.host.after(55, self._autoscroll)

    def _lost(self, event):
        if event.widget is self.control:
            self._clean()

    def _cancel_key(self, event):
        self._clean()
        return "break"

    def _release(self, event):
        if self.ghost is not None:
            self.point = event.x_root, event.y_root
            self._preview()
        source, target = self.origin, self.destination
        self._clean()
        if target is not None and target != source:
            self.reorder(source, target)
        return "break"

    def _clean(self):
        control, self.control = self.control, None
        if control is None:
            return
        if self.timer is not None:
            self.host.after_cancel(self.timer)
            self.timer = None
        if control.winfo_exists():
            if control.grab_current() is control:
                control.grab_release()
            control.reset()
        if self.escape_binding:
            self.root.unbind("<Escape>", self.escape_binding)
            self.escape_binding = None
        for widget in (self.ghost, self.marker):
            if widget is not None:
                widget.destroy()
        self.ghost = self.marker = None
        self.origin = self.destination = None


class ConfigureView(tk.Frame):
    """Edit the working copy while application callbacks own persistence."""

    def __init__(self, parent, app, *, nav_parent=None):
        super().__init__(parent, bg=BG)
        self.app = app
        self.selected_category = self.selected_unit = self.selected_group = self.matrix = None
        self.issues = []
        self.unit_boxes = {}
        self.unit_displays = {}
        self.group_boxes = {}
        self.group_displays = {}
        self.category_widgets = {}
        self.issue_labels = {}

        self.sidebar = ScrollPane(nav_parent if nav_parent is not None else self, PANEL)
        self.sidebar.configure(width=258)
        if nav_parent is None:
            self.sidebar.pack(side="left", fill="y", padx=(0, 1))
        else:
            self.sidebar.pack(fill="both", expand=True)
        self.sidebar.pack_propagate(False)
        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        CommandBar(main, [
            ("VALIDATE", "validate", "#72c7ec", lambda: self._run_command(app.validate_config)),
            ("RECOVER", "recover", "#f2a166", lambda: self._run_command(app.recover_config)),
            ("SAVE", "save", "#83d591", lambda: self._run_command(app.save_config)),
        ]).pack(fill="x", side="bottom")
        self.page = ScrollPane(main)
        self.page.pack(fill="both", expand=True)
        self.page.canvas.bind("<Configure>", self._resize_matrix, add="+")
        self.refresh()

    @property
    def dirty(self):
        return bool(self.matrix and self.matrix.dirty)

    @property
    def editor_window(self):
        return self.matrix.popup if self.matrix else None

    def commit_pending(self):
        if self.matrix is None or self.matrix.commit():
            return True
        self.app.set_status("Finish or revert the current matrix edit.")
        return False

    def _run_command(self, action):
        if self.commit_pending():
            action()

    def wheel(self, event):
        if below(event.widget, self.sidebar):
            return self.sidebar.wheel(event.delta)
        if below(event.widget, self.page):
            return self.page.wheel(event.delta)
        return None

    def _change(self, action, *, after=None):
        if not self.commit_pending():
            return
        try:
            result = action()
        except (KeyError, ValueError) as exc:
            self.app.set_status(str(exc))
            dialogs.show_message(self, "Configuration", str(exc))
            return
        if after:
            after(result)
        self._changed()
        self.refresh(preserve_scroll=True)

    def _changed(self):
        if self.issues:
            self.set_diagnostics([])
        self.app.set_status("Working configuration updated. Save to publish changes.")

    def refresh(self, *, preserve_scroll=False):
        side_at = self.sidebar.canvas.yview()[0] if preserve_scroll else 0
        page_at = self.page.canvas.yview()[0] if preserve_scroll else 0
        if self.selected_category not in self.app.working:
            self.selected_category = next(iter(self.app.working), None)
            self.selected_unit = self.selected_group = None
        for pane in (self.sidebar, self.page):
            for widget in pane.body.winfo_children():
                widget.destroy()
        self.category_widgets.clear()
        self.unit_boxes.clear()
        self.unit_displays.clear()
        self.group_boxes.clear()
        self.group_displays.clear()
        self.issue_labels.clear()
        self.matrix = None
        self._render_sidebar()
        if self.selected_category is None:
            caption(self.page.body, "Add a category to configure units and conversions.", bg=BG,
                    fg=MUTED, padx=15, pady=18).pack(anchor="w")
        else:
            self._render_category()
        self.set_diagnostics(self.issues)
        self.update_idletasks()
        self._resize_matrix()
        self.sidebar.canvas.yview_moveto(side_at)
        self.page.canvas.yview_moveto(page_at)

    def _render_sidebar(self):
        body = self.sidebar.body
        if self.sidebar.master is self:
            caption(body, "CATEGORIES", font=("Bahnschrift", 11, "bold"), padx=10,
                    pady=9).pack(fill="x")
        items = []
        order = DragOrder(body, self.sidebar, items,
                          lambda a, b: self._change(lambda: model.reorder_categories(self.app.working, a, b)),
                          AMBER)
        for index, (id_, entry) in enumerate(self.app.working.items()):
            color = entry.get("color") if isinstance(entry, dict) else None
            accent = ACCENTS.get(str(color), AMBER)
            name = self._category_label(id_, entry)
            selected = self.selected_category == id_
            row = InstrumentPlate(body, "paint", bg="#384143" if selected else "#303638",
                                   strength=13, padx=5, pady=3, raised=True)
            row.bezel_accent = accent if selected else None
            row.pack(fill="x", padx=5, pady=3)
            items.append(row)
            self.category_widgets[id_] = row
            self._issue_badge(row, (id_, None, None))
            self._actions(row, order, index, name,
                          (lambda key=id_: self._edit_category(key)) if isinstance(entry, dict) else None,
                          lambda key=id_: self._delete_category(key), accent=accent)
            title = Button(row, name, lambda _event, key=id_: self._choose_category(key),
                           kind="category", accent=accent, width=137, height=34, selected=selected)
            title.pack(side="left", fill="both", expand=True)
        ttk.Button(body, text="+ Add Category", command=lambda: self._change(
            lambda: model.add_category(self.app.working), after=self._new_category)).pack(fill="x", padx=6, pady=8)

    @staticmethod
    def _category_label(id_, data):
        label = data.get("label") if isinstance(data, dict) else None
        return label if isinstance(label, str) and label.strip() else id_

    def _choose_category(self, category):
        if category != self.selected_category and self.commit_pending():
            self._new_category(category)
            self.refresh()

    def _new_category(self, id_):
        self.selected_category, self.selected_unit, self.selected_group = id_, None, None
        self.after_idle(lambda: self._reveal(self.sidebar, self.category_widgets.get(id_)))

    def _edit_category(self, id_):
        category = self.app.working[id_]
        self._name_dialog("Edit Category", id_, self._category_label(id_, category),
                          lambda key, name: model.rename_category(self.app.working, id_, key, name),
                          after=lambda key: self._retarget_category(id_, key))

    def _retarget_category(self, old, new):
        if self.selected_category == old:
            self.selected_category = new
        self._notify_rename("record_category_rename", old, new)

    def _notify_rename(self, method, *ids):
        callback = getattr(self.app, method, None)
        if callback and ids[-2] != ids[-1]:
            callback(*ids)

    def _delete_category(self, id_):
        data = self.app.working[id_]
        counts = []
        if isinstance(data, dict):
            for key, name in (("units", "unit(s)"), ("groups", "association(s)")):
                value = data.get(key)
                if isinstance(value, list):
                    counts.append(f"{len(value)} {name}")
        extra = " with " + " and ".join(counts) if counts else ""
        if dialogs.confirm(self, "Delete Category", f"Delete {self._category_label(id_, data)}{extra}?", "Delete"):
            self._change(lambda: model.delete_category(self.app.working, id_))

    def _render_category(self):
        category = self.app.working[self.selected_category]
        body = self.page.body
        caption(body, self._category_label(self.selected_category, category), bg=BG, padx=12, pady=6,
                font=("Bahnschrift", 15, "bold")).pack(anchor="w")
        if not self._editable(category):
            caption(body, "This category has damaged data. Use Validate or Recover to inspect it.",
                    bg=BG, fg=MUTED, padx=12).pack(anchor="w")
            return
        units = category["units"]
        groups = category.get("groups", [])
        if self.selected_unit not in {unit["id"] for unit in units}:
            self.selected_unit = units[0]["id"] if units else None
        if self.selected_group not in {group["id"] for group in groups}:
            self.selected_group = groups[0]["id"] if groups else None
        accent = ACCENTS.get(str(category.get("color")), AMBER)
        self._colors(self._section("Category Colour"), category)
        self._units(self._section("Unit Editor"), category, accent)
        self.matrix = MatrixSection(self._section(), category, accent, self._changed)
        self.matrix.pack(fill="x")
        self.matrix.bind("<<MatrixClosed>>", lambda event: self._resize_matrix())
        self._groups(self._section("Compound Associations"), category, accent)

    @staticmethod
    def _editable(category):
        if not isinstance(category, dict):
            return False
        units, matrix, groups = category.get("units"), category.get("matrix"), category.get("groups", [])
        return (isinstance(units, list) and
                all(isinstance(unit, dict) and isinstance(unit.get("id"), str)
                    and isinstance(unit.get("label"), str) for unit in units) and
                isinstance(matrix, list) and len(matrix) == len(units) and
                all(isinstance(row, list) and len(row) == len(units) for row in matrix) and
                isinstance(groups, list) and all(
                    isinstance(group, dict) and isinstance(group.get("id"), str)
                    and isinstance(group.get("label"), str) and isinstance(group.get("units"), list)
                    and all(isinstance(member, str) for member in group["units"]) for group in groups))

    def _section(self, name=None):
        panel = InstrumentPlate(self.page.body, "graphite", strength=18, padx=9, pady=8,
                                highlightthickness=1, highlightbackground=EDGE)
        panel.pack(fill="x", padx=10, pady=(0, 8))
        if name is not None:
            PlateText(panel, name, ink=AMBER, font_spec=("Bahnschrift", 11, "bold")).pack(
                fill="x", pady=(0, 7))
        return panel

    def _colors(self, parent, category):
        width = 68
        controls = Flow(parent, width + 8)
        controls.pack(fill="x")
        for name, color in ACCENTS.items():
            button = Button(
                controls, name.title(),
                lambda _event, key=name: self._change(lambda: category.__setitem__("color", key)),
                width=width, height=39, kind="swatch", accent=color, selected=category.get("color") == name,
            )
            controls.items.append(button)

    def _units(self, parent, category, accent):
        width, height = UNIT_CARD_SIZE
        flow = Flow(parent, width+11)
        flow.pack(fill="x")
        items = []
        order = DragOrder(flow, self.page, items,
                          lambda a, b: self._change(lambda: model.reorder_units(category, a, b)),
                          accent, flow=True)
        for index, unit in enumerate(category["units"]):
            id_, title = unit["id"], unit["label"]
            card = InstrumentPlate(flow, "graphite", width=width, height=height, bg=UNIT_HOUSING,
                                   strength=17, padx=1, pady=1, raised=True)
            card.bezel_accent = accent if self.selected_unit == id_ else None
            card.pack_propagate(False)
            items.append(card)
            flow.items.append(card)
            self.unit_boxes[id_] = card
            self._issue_badge(card, (self.selected_category, id_, None))
            self._actions(card, order, index, title,
                          lambda item=unit: self._edit_unit(category, item),
                          lambda item=unit: self._delete_unit(category, item))
            display = Button(
                card, f"{title}\n{id_}", lambda _event, item=unit: self._edit_unit(category, item),
                width=150, height=40, kind="unit_display", accent=accent, selected=self.selected_unit == id_,
            )
            display.pack(side="left", fill="both", expand=True, padx=(5, 3), pady=4)
            self.unit_displays[id_] = display
        flow.items.append(Button(flow, "+ Add Unit", lambda _event: self._change(
            lambda: model.add_unit(category), after=self._new_unit
        ), kind="action", width=width, height=height))

    def _new_unit(self, id_):
        self.selected_unit = id_
        self._select_card(id_, self.unit_displays, self.unit_boxes)

    def _edit_unit(self, category, unit):
        old_id = unit["id"]
        self._new_unit(old_id)
        self._name_dialog("Edit Unit", old_id, unit["label"],
                          lambda key, name: model.rename_unit(category, unit["id"], key, name),
                          after=lambda key: self._retarget_unit(old_id, key))

    def _retarget_unit(self, old, new):
        self._new_unit(new)
        self._notify_rename("record_unit_rename", self.selected_category, old, new)

    def _delete_unit(self, category, unit):
        memberships = [group["label"] for group in category.get("groups", [])
                       if unit["id"] in group["units"]]
        summary = f"Delete {unit['label']} and its matrix row and column?"
        if memberships:
            summary += "\n\nThis also removes its references from " + ", ".join(memberships) + "."
        if dialogs.confirm(self, "Delete Unit", summary, "Delete"):
            self._change(lambda: model.delete_unit(category, unit["id"]))

    def _groups(self, parent, category, accent):
        items = []
        order = DragOrder(parent, self.page, items,
                          lambda a, b: self._change(lambda: model.reorder_groups(category, a, b)), accent)
        labels = {unit["id"]: unit["label"] for unit in category["units"]}
        for index, group in enumerate(category.get("groups", [])):
            self._group_card(parent, category, group, index, labels, items, order, accent)
        Button(parent, "+ Add Association", lambda _event: self._change(
            lambda: model.add_group(category), after=self._new_group
        ), kind="action", height=ASSOCIATION_CARD_HEIGHT).pack(fill="x", padx=4, pady=(4, 7))

    def _group_card(self, parent, category, group, index, labels, items, order, accent):
        id_, name = group["id"], group["label"]
        card = InstrumentPlate(parent, "graphite", bg=ASSOCIATION_HOUSING, strength=16,
                               padx=12, pady=ASSOCIATION_PADDING, raised=True)
        card.bezel_accent = accent if id_ == self.selected_group else None
        card.pack(fill="x", padx=4, pady=(4, 14))
        items.append(card)
        self.group_boxes[id_] = card
        header = InstrumentPlate(card, bg=ASSOCIATION_HOUSING, inherit_texture=True)
        header.pack(fill="x")
        self._issue_badge(header, (self.selected_category, None, id_))
        self._actions(header, order, index, name,
                      lambda: self._name_dialog("Edit Association", id_, name,
                                                lambda key, title: model.rename_group(category, id_, key, title),
                                                after=lambda key: self._retarget_group(id_, key)),
                      lambda: self._delete_group(category, group))
        display = Button(header, f"{name}  ·  {id_}", lambda _event: self._new_group(id_),
                         kind="display", height=ASSOCIATION_HEADER_HEIGHT, accent=accent,
                         selected=id_ == self.selected_group)
        display.pack(side="left", fill="x", expand=True)
        self.group_displays[id_] = display
        width, height = MEMBER_CARD_SIZE
        flow = Flow(card, width+10)
        flow.pack(fill="x", pady=(MEMBER_TOP_GAP, 1))
        members = []
        member_order = DragOrder(flow, self.page, members, lambda a, b: self._change(
            lambda: model.reorder_members(category, id_, a, b)), accent, flow=True)
        for member_index, unit_id in enumerate(group["units"]):
            member = InstrumentPlate(flow, "graphite", width=width, height=height, bg=UNIT_HOUSING,
                                     strength=17, padx=5, pady=4, raised=True)
            member.pack_propagate(False)
            members.append(member)
            flow.items.append(member)
            title = labels.get(unit_id, f"Missing: {unit_id}")
            self._actions(member, member_order, member_index, title, None,
                          lambda key=unit_id: self._change(lambda: model.remove_member(category, id_, key)))
            PlateText(member, title, secondary=unit_id).pack(side="left", fill="both", expand=True)
        button = Button(flow, "+ Add Unit ▾", lambda _event: self._selector(button, category, group, accent),
                        kind="action", width=width, height=height)
        flow.items.append(button)

    def _new_group(self, id_):
        self.selected_group = id_
        self._select_card(id_, self.group_displays, self.group_boxes)

    def _select_card(self, id_, displays, boxes):
        for key, display in displays.items():
            selected = key == id_
            if display.selected != selected:
                display.selected = selected
                box = boxes[key]
                box.bezel_accent = display.accent if selected else None
                box._render_surface()
        self.after_idle(lambda: self._reveal(self.page, boxes.get(id_)))

    def _retarget_group(self, old, new):
        self._new_group(new)
        self._notify_rename("record_group_rename", self.selected_category, old, new)

    def _delete_group(self, category, group):
        if dialogs.confirm(self, "Delete Association", f"Delete {group['label']}? Its category units will be kept.",
                           "Delete"):
            self._change(lambda: model.delete_group(category, group["id"]))

    @staticmethod
    def _actions(parent, order, index, title, edit, delete, *, accent=None):
        accent = accent or order.accent
        action_button(parent, "remove", delete, accent=accent).pack(side="right")
        if edit is not None:
            action_button(parent, "edit", edit, accent=accent).pack(side="right")
        move = action_button(parent, "move", accent=accent)
        move.pack(side="right")
        order.bind(move, index, title)

    def _name_dialog(self, title, id_, label, mutation, *, after=None):
        if not self.commit_pending():
            return
        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title(title)
        dialog.configure(bg=PANEL)
        dialog.resizable(True, False)
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(2, weight=1)
        variables = tk.StringVar(dialog, id_), tk.StringVar(dialog, label)
        fields = []
        for row, (text, var) in enumerate(zip(("ID", "Display label"), variables)):
            caption(dialog, text).grid(row=row, column=0, sticky="w", padx=10, pady=6)
            field = ttk.Entry(dialog, textvariable=var, width=32)
            field.grid(row=row, column=1, sticky="ew", padx=10, pady=6)
            fields.append(field)
        error = dialogs.MessagePane(dialog, width=280, max_height=94, ink="#ff7970")
        controls = tk.Frame(dialog, bg=PANEL)
        controls.grid(row=3, column=0, columnspan=2, sticky="e", padx=10, pady=8)

        def apply(event=None):
            try:
                key = mutation(*(value.get() for value in variables))
            except (KeyError, ValueError) as exc:
                error.set_message(str(exc))
                error.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=10, pady=(4, 0))
                dialogs.fit_dialog(dialog, self.winfo_toplevel())
                return
            dialog.destroy()
            if after:
                after(key)
            self._changed()
            self.refresh(preserve_scroll=True)

        ttk.Button(controls, text="Apply", command=apply).pack(side="right")
        ttk.Button(controls, text="Cancel", command=dialog.destroy).pack(side="right", padx=5)
        dialog.bind("<Return>", apply)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialogs.show_centered_dialog(dialog, self.winfo_toplevel())
        dialog.wait_visibility()
        dialog.grab_set()
        fields[0].focus_set()
        fields[0].selection_range(0, "end")

    def _selector(self, anchor, category, group, accent):
        if not self.commit_pending():
            return
        options = [(unit, model.member_disabled_reason(category, group["id"], unit["id"]))
                   for unit in category["units"]]
        available = sum(reason is None for _, reason in options)
        if not options:
            guidance = "Add a category unit in Unit Editor first."
        elif all(unit["id"] in group["units"] for unit, _ in options):
            guidance = "All category units are already in this association. Create another in Unit Editor first."
        elif available == 0:
            guidance = "No compatible units to add. See the reason next to each unit."
        else:
            guidance = "Select a unit to add it to this association."
        self.app.set_status(guidance)

        popup = tk.Toplevel(self)
        popup.withdraw()
        popup.overrideredirect(True)
        owner = self.winfo_toplevel()
        popup.transient(owner)
        popup.configure(bg=EDGE, padx=1, pady=1)
        width = min(360, owner.winfo_width())
        summary = caption(popup, guidance, bg=PANEL, wraplength=width-24, justify="left", padx=10, pady=7)
        summary.pack(fill="x")
        pane = ScrollPane(popup, RECESS)
        selectable = []

        def dismiss(_event=None):
            popup.destroy()
            if anchor.winfo_exists() and anchor.winfo_viewable():
                anchor.focus_set()
            return "break"

        def choose(unit_id):
            dismiss()
            self._change(lambda: model.add_member(category, group["id"], unit_id),
                         after=lambda _: self._new_group(group["id"]))

        for unit, reason in options:
            row = tk.Frame(pane.body, bg=RECESS)
            row.pack(fill="x", padx=1, pady=1)
            dot = caption(row, "●", bg=RECESS, fg="#596167", width=3)
            dot.pack(side="left", fill="y")
            if reason:
                caption(row, f"{unit['label']}  ·  {reason}", bg=RECESS, fg=MUTED,
                        wraplength=width-64, justify="left", pady=4).pack(fill="x")
                continue
            option = compact(row, unit["label"], lambda id_=unit["id"]: choose(id_), bg=RECESS, anchor="w",
                             activebackground="#26353a", relief="flat", font=DISPLAY_FONT, takefocus=True,
                             wraplength=width-64, justify="left")
            option.pack(fill="x")
            for sequence in ("<Enter>", "<FocusIn>"):
                option.bind(sequence, lambda event, led=dot: led.configure(fg=accent), add="+")
            for sequence in ("<Leave>", "<FocusOut>"):
                option.bind(sequence, lambda event, led=dot: led.configure(fg="#596167"), add="+")
            option.bind("<Return>", lambda event, id_=unit["id"]: choose(id_))
            selectable.append(option)
        if not available:
            close = ttk.Button(popup, text="Close", command=dismiss)
            close.pack(side="bottom", anchor="e", padx=5, pady=4)
        if options:
            pane.pack(fill="both", expand=True)

        def navigate(event, direction):
            if selectable:
                current = popup.focus_get()
                index = selectable.index(current) if current in selectable else (-1 if direction == 1 else 0)
                next_ = selectable[(index + direction) % len(selectable)]
                next_.focus_set()
                self._reveal(pane, next_)
            return "break"

        def outside(event):
            if not (popup.winfo_rootx() <= event.x_root < popup.winfo_rootx() + popup.winfo_width()
                    and popup.winfo_rooty() <= event.y_root < popup.winfo_rooty() + popup.winfo_height()):
                return dismiss()

        popup.bind("<ButtonPress-1>", outside)
        popup.bind("<Escape>", dismiss)
        popup.bind("<Up>", lambda event: navigate(event, -1))
        popup.bind("<Down>", lambda event: navigate(event, 1))
        popup.bind("<MouseWheel>", lambda event: pane.wheel(event.delta))
        popup.update_idletasks()
        rows_height = min(225, pane.body.winfo_reqheight()) if options else 0
        natural_height = summary.winfo_reqheight() + rows_height + 4
        if not available:
            natural_height += close.winfo_reqheight() + 8
        height = min(natural_height, owner.winfo_height())
        left, top = owner.winfo_rootx(), owner.winfo_rooty()
        right, bottom = left + owner.winfo_width(), top + owner.winfo_height()
        x = min(max(left, anchor.winfo_rootx()), right - width)
        below_anchor = anchor.winfo_rooty() + anchor.winfo_height()
        y = below_anchor if below_anchor + height <= bottom else anchor.winfo_rooty() - height
        popup.geometry(f"{width}x{height}+{max(left, x)}+{max(top, y)}")
        popup.deiconify()
        popup.wait_visibility()
        popup.lift()
        popup.grab_set()
        (selectable[0] if selectable else popup).focus_force()

    def _resize_matrix(self, event=None):
        if self.matrix is not None:
            self.matrix.resize(self.page.canvas.winfo_width() - 44, self.page.canvas.winfo_height())

    @staticmethod
    def _reveal(pane, widget):
        if widget is None or not widget.winfo_exists():
            return
        canvas = pane.canvas
        bounds = canvas.bbox(pane.window)
        if canvas.yview() == (0.0, 1.0) or bounds is None:
            return
        height = bounds[3] - bounds[1]
        widget_top = widget.winfo_rooty() - pane.body.winfo_rooty()
        widget_bottom = widget_top + widget.winfo_height()
        current = canvas.canvasy(0)
        if widget_top < current:
            canvas.yview_moveto(max(0, widget_top - 5) / height)
        elif widget_bottom > current + canvas.winfo_height():
            canvas.yview_moveto(max(0, widget_bottom - canvas.winfo_height() + 5) / height)

    def _issue_badge(self, parent, key):
        text = tk.StringVar(parent)
        badge = tk.Label(parent, textvariable=text, bg=parent.cget("bg"), fg="#ff7970",
                         font=("Segoe UI", 9, "bold"), padx=2)
        self.issue_labels[key] = badge, text

    def set_diagnostics(self, issues):
        self.issues = issues
        matrix = {}
        summaries = {}
        for issue in issues:
            if issue.category is not None:
                keys = [(issue.category, None, None)]
                if issue.unit is not None or issue.group is not None:
                    keys.append((issue.category, issue.unit, issue.group))
                for key in keys:
                    summaries.setdefault(key, set()).add(issue.severity)
            if issue.category == self.selected_category and issue.cell is not None:
                message = matrix.get(issue.cell)
                matrix[issue.cell] = issue.message if not message else f"{message}\n{issue.message}"
        for key, (widget, label) in self.issue_labels.items():
            states = summaries.get(key)
            if states is not None:
                error = "error" in states
                label.set("!" if error else "?")
                widget.configure(fg="#ff7970" if error else AMBER)
                widget.pack(side="right")
            else:
                widget.pack_forget()
        if self.matrix is not None:
            self.matrix.set_issues(matrix)

    def focus_diagnostic(self, issue):
        if issue.category in self.app.working:
            self._choose_category(issue.category)
            if self.selected_category != issue.category:
                return
            if issue.cell is not None and self.matrix is not None:
                self._reveal(self.page, self.matrix)
                self.matrix.focus_cell(issue.cell)
            elif issue.group is not None:
                self._new_group(issue.group)
            elif issue.unit is not None:
                self._new_unit(issue.unit)
            else:
                self._reveal(self.sidebar, self.category_widgets.get(issue.category))
