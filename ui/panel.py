"""Physical panel controls, scroll containers and responsive layout."""

import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import font, ttk

from ui.command_icons import command_icon
from ui.materials import draw_material, draw_material_area
from ui.theme import ACCENTS, AMBER, BG, DISPLAY_FONT, EDGE, MUTED, PANEL, RECESS, TEXT, ellipsize, tint


class Banner(tk.Canvas):
    def __init__(self, parent, path: Path):
        self.banner_height = 176
        super().__init__(parent, height=self.banner_height, bg="#262626", highlightthickness=0)
        try:
            image = tk.PhotoImage(file=path, master=self)
            width, height = image.width(), image.height()
            middle = height // 2
            self.art = tk.PhotoImage(master=self)
            self.art.tk.call(self.art, "copy", image, "-from", 0, middle - self.banner_height,
                             width, middle + self.banner_height, "-subsample", 2, 2)
            self.side = tk.PhotoImage(master=self)
            self.side.tk.call(self.side, "copy", self.art, "-from", 0, 0, 100, self.banner_height)
            self.bind("<Configure>", self._paint)
        except tk.TclError:
            self.create_text(18, 60, anchor="w", text="U...UC-ah!",
                             font=("Georgia", 34, "italic"), fill=AMBER)
            self.create_text(20, 110, anchor="w", text="Universal Unit Converter",
                             font=DISPLAY_FONT, fill=TEXT)

    def _paint(self, event):
        self.delete("banner")
        for x in range(0, event.width, self.side.width()):
            self.create_image(x, 0, anchor="nw", image=self.side, tags="banner")
        self.create_image(event.width / 2, 0, anchor="n", image=self.art, tags="banner")
        bottom = self.banner_height - 1
        self.create_line(0, bottom, event.width, bottom, fill="#6e5a3e", tags="banner")


class ScrollPane(tk.Frame):
    def __init__(self, parent, background=BG, *, material=None, strength=10):
        super().__init__(parent, bg=background)
        self.material, self.strength = material, strength
        self.canvas = tk.Canvas(self, bg=background, highlightthickness=0, yscrollincrement=20)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.bar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=self.bar.set)
        if material:
            self.body = InstrumentPlate(self.canvas, material, bg=background,
                                        strength=strength, framed=False, sheen=0)
        else:
            self.body = tk.Frame(self.canvas, bg=background)
        self.window = self.canvas.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self._update_region)
        self.canvas.bind("<Configure>", self._resize)

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)
        if self.material:
            self.canvas.delete("viewport_material")
            for item in draw_material_area(self.canvas, self.material, event.width, event.height,
                                           self.cget("bg"), strength=self.strength):
                self.canvas.addtag_withtag("viewport_material", item)
                self.canvas.tag_lower(item, self.window)
        self._update_region()

    def _update_region(self, _event=None):
        bounds = self.canvas.bbox(self.window)
        if bounds:
            self.canvas.configure(scrollregion=bounds)

    def wheel(self, delta):
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(-1 if delta > 0 else 1, "units")
            return "break"
        return None


def _chamfer(left, top, right, bottom, corner):
    return (left + corner, top, right - corner, top, right, top + corner,
            right, bottom - corner, right - corner, bottom, left + corner,
            bottom, left, bottom - corner, left, top + corner)


def instrument_face(canvas, width, height, face, *, material="graphite", pressed=False,
                    focus_accent=None, flush=False, strength=15):
    """Draw the shape, brushed surface and metal lip behind a control's markings."""
    w, h = width, height
    if not flush:
        canvas.create_polygon(*_chamfer(0, 1, w-1, h-1, 5), fill="#080a0c", outline="#25282a")
    canvas.create_polygon(*_chamfer(2, 2, w-3, h-4, 4), fill=face,
                          outline=focus_accent or "#555450", tags="button_bevel")
    draw_material(canvas, material, 4, 5, w-8, h-11, face,
                  strength=strength, sheen=-6 if pressed else 8)
    bright, dark = ("#262b2e", "#666563") if pressed else ("#85837a", "#101215")
    canvas.create_line(6, 3, w-8, 3, fill=bright)
    canvas.create_line(6, h-5, w-8, h-5, fill=dark)


def instrument_window(canvas, left, top, right, bottom, face, rim):
    """Set a glass display behind a bevel with shadow on the recessed lip."""
    canvas.create_polygon(*_chamfer(left, top, right, bottom, 3), fill=face, outline="#090b0d")
    draw_material(canvas, "glass", left+2, top+2, right-left-3, bottom-top-3,
                  face, strength=8, sheen=4)
    canvas.create_line(left+3, top+1, right-3, top+1, fill=rim)
    canvas.create_line(left+3, bottom-1, right-3, bottom-1, fill="#090b0d")


class InstrumentPlate(tk.Frame):
    """A material-backed frame whose content remains native Tk widgets."""

    def __init__(self, parent, material="paint", *, bg=PANEL, strength=8, sheen=4,
                 inherit_texture=False, framed=True, raised=False, **options):
        super().__init__(parent, bg=bg, **options)
        self.material, self.strength, self.sheen = material, strength, sheen
        self.framed = framed
        self.raised = raised
        self.bezel_accent = None
        self.inherit_texture = inherit_texture and isinstance(parent, InstrumentPlate)
        self.material_item = None
        self.material_tiles = []
        self.surface = tk.Canvas(self, bg=parent.cget("bg") if raised else bg, highlightthickness=0)
        self.surface.place(x=0, y=0, relwidth=1, relheight=1, bordermode="ignore")
        self.surface.tk.call("lower", self.surface._w)
        self.surface.bind("<Configure>", self._render_surface)
        if raised and isinstance(parent, InstrumentPlate):
            self.bind("<Configure>", self._move_surface, add="+")

    def _move_surface(self, event):
        # Reflow can move a card without resizing its canvas.
        if (event.width, event.height) == (self.surface.winfo_width(), self.surface.winfo_height()):
            self._render_surface()

    def _render_surface(self, _event=None):
        self.surface.delete("all")
        self.material_tiles.clear()
        self.material_item = None
        if self.inherit_texture:
            self.material_tiles = self.master.paint_backdrop(self.surface)
        elif self.material:
            self._draw_material()
        for child in self.winfo_children():
            if isinstance(child, (Button, PlateText)):
                child.draw()
            elif isinstance(child, InstrumentPlate) and (child.inherit_texture or child.raised):
                child._render_surface()

    def _draw_material(self):
        width, height = self.surface.winfo_width(), self.surface.winfo_height()
        if self.raised:
            if min(width, height) <= 12:
                return
            if isinstance(self.master, InstrumentPlate):
                self.material_tiles = self.master.paint_backdrop(self.surface)
        face = self.cget("bg")
        tiles = draw_material_area(self.surface, self.material, width, height, face,
                                   strength=self.strength, sheen=self.sheen, corner=5 if self.raised else 0)
        self.material_tiles.extend(tiles)
        self.material_item = tiles[0] if len(tiles) == 1 else None
        if self.raised:
            edge = tint(self.bezel_accent, .58) if self.bezel_accent else "#777d7c"
            self.surface.create_polygon(*_chamfer(1, 1, width-2, height-2, 5),
                                        fill="" if tiles else face, outline=edge, tags="housing_edge")
            self.surface.create_line(6, height-3, width-7, height-3, fill="#0c1112", width=2)
            self.surface.create_line(7, 2, width-8, 2, fill="#95968b" if not self.bezel_accent else edge)
        elif self.framed:
            self.surface.create_line(1, 0, width-2, 0, fill="#585550")
            self.surface.create_line(1, height-1, width-2, height-1, fill="#101316")

    def paint_backdrop(self, control):
        # Canvas windows are opaque. Reuse the actual plate pixels in the gaps
        # around each bevel, including when the plate is tiled.
        x_offset = self.surface.winfo_rootx() - control.winfo_rootx()
        y_offset = self.surface.winfo_rooty() - control.winfo_rooty()
        items = []
        for tile in self.material_tiles:
            bounds = self.surface.bbox(tile)
            if bounds and bounds[1] + y_offset < control.winfo_height() and bounds[3] + y_offset > 0:
                x, y = self.surface.coords(tile)
                item = control.create_image(x+x_offset, y+y_offset, anchor="nw",
                                            image=self.surface.itemcget(tile, "image"),
                                            tags="plate_backdrop")
                items.append(item)
        return items


class Flow(InstrumentPlate):
    def __init__(self, parent, item_width, gap=8):
        super().__init__(parent, None, bg=parent.cget("bg"), inherit_texture=True)
        self.item_width = item_width
        self.gap = gap
        self.items = []
        self.columns = 0
        self.on_layout = None
        self.bind("<Configure>", lambda event: self.layout(event.width))

    def layout(self, width=None):
        if width is None:
            width = self.winfo_width()
        columns = max(1, (width + self.gap) // (self.item_width + self.gap))
        if columns == self.columns:
            return
        self.columns = columns
        for index, item in enumerate(self.items):
            item.grid(row=index // columns, column=index % columns,
                      sticky="nw", padx=(0, self.gap), pady=(0, self.gap))
        if self.on_layout:
            self.on_layout()


class PlateText(tk.Canvas):
    """Print a heading or unit label over the actual parent plate grain."""

    def __init__(self, parent, text, *, secondary=None, ink=TEXT, font_spec=DISPLAY_FONT,
                 height=None, wrap=False):
        super().__init__(parent, width=1, height=height or (39 if secondary is not None else 24),
                         bg=parent.cget("bg"), highlightthickness=0)
        self.text, self.secondary, self.ink, self.wrap = text, secondary, ink, wrap
        self.face_font = font.Font(root=self, font=font_spec)
        self.detail_font = font.Font(root=self, font=("Bahnschrift", 9))
        self.bind("<Configure>", self.draw)
        if isinstance(text, tk.StringVar):
            callback = text.trace_add("write", self.draw)
            self.bind("<Destroy>", lambda _event: text.trace_remove("write", callback), add="+")

    def draw(self, *_args):
        width, height = self.winfo_width(), self.winfo_height()
        if width < 15 or (height < 12 and not self.wrap):
            return
        self.delete("all")
        self.master.paint_backdrop(self)
        text = self.text.get() if isinstance(self.text, tk.StringVar) else self.text
        baseline = height / 2
        if self.wrap:
            line = self.create_text(7, 3, anchor="nw", width=width - 14, text=text,
                                    font=self.face_font, fill=self.ink, tags="plate_text")
            bounds = self.bbox(line)
            needed = bounds[3] + 4 if bounds and text else 6
            if needed != self.winfo_reqheight():
                self.configure(height=needed)
        elif self.secondary is None:
            self._line(text, baseline, width, self.face_font, self.ink)
        else:
            self._line(text, baseline-8, width, self.face_font, self.ink)
            self._line(self.secondary, baseline+8, width, self.detail_font, MUTED)

    def _line(self, text, y, width, face, color):
        text = ellipsize(text, face, width - 11)
        self.create_text(7, y, anchor="w", text=text, font=face, fill=color, tags="plate_text")


class Button(tk.Canvas):
    """A drawn, keyboard-accessible control with separate press and activation."""

    def __init__(self, parent, text, action, *, width=150, height=42,
                 kind="command", accent=AMBER, icon="", selected=False, enabled=True):
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"),
                         highlightthickness=0, takefocus=enabled)
        self.caption, self.action, self.kind = text, action, kind
        if kind in {"category", "nav", "unit_display"}:
            self.caption_font = font.Font(root=self, font=DISPLAY_FONT)
        self.accent, self.icon, self.selected, self.enabled = accent, icon, selected, enabled
        self.hover, self.down = False, False
        self.bind("<Configure>", self.draw)
        self.bind("<Enter>", lambda _event: self._state(hover=True))
        self.bind("<Leave>", lambda _event: self._state(hover=False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        for key in ("space", "Return"):
            self.bind(f"<KeyPress-{key}>", self._press)
            self.bind(f"<KeyRelease-{key}>", self._release)
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", lambda _event: self._state(down=False))

    def _state(self, **values):
        self.__dict__.update(values)
        self.draw()

    def reset(self):
        if self.down:
            self._state(down=False)

    def set_selected(self, selected):
        self._state(selected=selected)

    def _press(self, _event):
        if self.enabled and not self.down:
            self._state(down=True)
        return "break"

    def _release(self, event):
        inside = (event.type == tk.EventType.KeyRelease or
                  0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height())
        fire = self.down and self.enabled and inside
        self._state(down=False)
        if fire and self.action:
            self.action(event)
        return "break"

    def draw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self.delete("all")
        if isinstance(self.master, InstrumentPlate):
            self.master.paint_backdrop(self)
        focus = self.focus_get() == self
        pressed = self.down or (self.selected and self.kind == "tab")
        outer = "#3a3c3d" if self.hover and self.enabled else "#2c2e30"
        if pressed:
            outer = "#232627"
        if self.kind not in {"category", "swatch"}:
            instrument_face(self, w, h, outer,
                            material="paint" if self.kind == "nav" else "graphite",
                            pressed=pressed, focus_accent=AMBER if focus else None,
                            flush=self.kind in {"nav", "tab", "display", "unit_display", "action"})
        if self.kind in ("nav", "category"):
            color = self.accent if self.selected else tint(self.accent, .29)
            y = h / 2
            if self.kind == "category" and (focus or self.hover):
                self.create_line(25, h-3, w-3, h-3, fill=self.accent if focus else "#777d7c")
            instrument_window(self, 9, y-7, 22, y+7, RECESS, "#6d6860")
            self.create_rectangle(12, y-4, 19, y+4, fill=color, outline="")
            if self.kind == "nav":
                self.create_polygon(w-21, y-7, w-21, y+7, w-9, y, fill=RECESS, outline="#73706a")
                self.create_polygon(w-19, y-4, w-19, y+4, w-12, y, fill=color)
            if self.selected:
                lens = tint(self.accent, .55, base="#ffffff")
                self.create_line(13, y-3, 18, y-3, fill=lens)
                if self.kind == "nav":
                    self.create_line(w-18, y-3, w-14, y-1, fill=lens)
            limit = w - (32 if self.kind == "category" else 51)
            self.create_text(26, h/2, anchor="w", text=ellipsize(self.caption, self.caption_font, limit),
                             font=self.caption_font, fill=TEXT)
        elif self.kind == "swatch":
            self._swatch(w, h, focus)
        elif self.kind in ("display", "unit_display"):
            rim = self.accent if self.selected else "#616561"
            instrument_window(self, 4, 4, w-5, h-6, "#171c1e", rim)
            color = self.accent if self.selected else tint(self.accent, .30)
            if self.kind == "unit_display":
                y = h / 2 - 1
                self.create_line(13, y-6, 13, y+6, fill=RECESS, width=9, capstyle="round")
                self.create_line(13, y-6, 13, y+6, fill=color, width=6, capstyle="round",
                                 tags="unit_indicator")
                if self.selected:
                    self.create_line(12, y-6, 12, y+4, fill=tint(self.accent, .56, base="#ffffff"),
                                     capstyle="round")
                title, _, identifier = self.caption.rpartition("\n")
                half_line = self.caption_font.metrics("linespace") / 2
                for line, offset in ((title, -half_line), (identifier, half_line)):
                    self.create_text(23, y+offset, anchor="w", text=ellipsize(line, self.caption_font, w-30),
                                     font=self.caption_font, fill=TEXT)
            else:
                self.create_oval(9, h/2-3, 15, h/2+3, outline="", fill=color)
                self.create_text(20, h/2-1, anchor="w", width=max(1, w-26),
                                 text=self.caption, font=("Bahnschrift", 10), fill=TEXT)
        elif self.kind == "action":
            self.create_text(w/2, h/2-1+int(pressed), text=self.caption,
                             font=("Bahnschrift", 11, "bold"), fill=TEXT if self.hover else "#d9d8cf")
        elif self.kind == "tab":
            color = AMBER if self.selected else MUTED
            if self.selected:
                instrument_window(self, 5, 5, w-6, h-7, "#1b1a18", tint(AMBER, .54))
            self.create_text(w/2, h/2-1, text=self.caption, font=("Bahnschrift", 11, "bold"),
                             fill=color if self.enabled else "#62676b")
            for x in (11, w-19):
                self.create_line(x-1, h-9, x+7, h-9, fill="#080a0b", width=4, capstyle="round")
                self.create_line(x, h-9, x+6, h-9, fill=color if self.selected else "#3b3b36",
                                 width=2, capstyle="round")
        else:
            color = self.accent if self.enabled else "#62676b"
            glass = tint(color, .24 if self.down else .27 if self.hover else .19)
            instrument_window(self, 7, 7, 39, h-9, glass, tint(color, .62))
            x, y = 23, h / 2 - 1 + int(self.down)
            image = command_icon(self, self.icon, color)
            if image is not None:
                self.create_image(x, y, image=image, tags="command_icon")
            label_x = (40+w-7)/2
            font = ("Bahnschrift", 11, "bold")
            self.create_text(label_x, y+1, text=self.caption, font=font, fill="#0a0c0d")
            self.create_text(label_x, y, text=self.caption, font=font, fill=color)

    def _swatch(self, w, h, focus):
        color = self.accent
        self.create_polygon(*_chamfer(2, 3, w-3, h-3, 7), fill="#343638", outline="#141617")
        self.create_polygon(*_chamfer(3, 4, w-4, h-5, 6), fill="#292b2d",
                            outline=color if focus else "#75726a", tags="swatch_collar")
        self.create_line(10, 4, w-11, 4, fill="#99968e" if not focus else color)
        self.create_polygon(*_chamfer(6, 6, w-7, h-6, 5), fill="#0b0d0e", outline="#484744")
        if self.selected:
            self.create_polygon(*_chamfer(5, 6, w-6, h-7, 4), fill=tint(color, .46),
                                tags="swatch_glow")
        travel = 2 if self.down else 0
        top = 7 + travel
        bottom = h - 8
        level = .94 if self.selected else .37 if self.hover else .29
        plastic = tint(color, level)
        shade = tint(color, level * .55)
        self.create_polygon(*_chamfer(7, top, w-8, bottom, 5), fill=shade, outline="#101214",
                            tags="swatch_cap")
        face_bottom = bottom - 2
        self.create_polygon(*_chamfer(8, top+1, w-9, face_bottom, 5), fill=plastic)
        middle = (top + face_bottom) // 2
        risers = (8 + (w - 17) // 3, w - 9 - (w - 17) // 3)
        for y in range(top+2, face_bottom):
            inset = 9 + max(0, top+5-y, y-face_bottom+4)
            position = (y - top) / (face_bottom - top)
            light = .09 * (1 - position)
            if self.selected:
                light += .28 * (4 * position * (1 - position)) ** 2
            fill = tint("#ffffff", light, base=plastic)
            rib = tint(shade, .28, base=fill)
            self.create_line(inset, y, w-inset-1, y, fill=fill, tags="swatch_shading")
            # Inner ribs cast a shallow shadow through the tinted face.
            if y == middle:
                self.create_line(inset+1, y, w-inset-2, y, fill=rib, tags="swatch_cross_rib")
            elif top+3 <= y <= face_bottom-2:
                for x in risers:
                    self.create_line(x, y, x+2, y, fill=rib, tags="swatch_upright_rib")


class CommandBar(InstrumentPlate):
    """The shared full-width rail for bottom-row commands."""

    def __init__(self, parent, commands):
        super().__init__(parent, "graphite")
        for column, (name, icon, accent, action) in enumerate(commands):
            self.columnconfigure(column, weight=1, uniform="command")
            Button(self, name, lambda _event, run=action: run(), icon=icon, accent=accent).grid(
                row=0, column=column, pady=8)


class EditorButton(Button):
    """The shared compact Move, Edit and Remove switches."""

    def __init__(self, parent, name, command=None, *, accent=AMBER):
        self.name = name
        self._pointer_focus = False
        super().__init__(parent, "", (lambda _event: command()) if command else None,
                         width=28, height=32, accent=accent)
        self.bind("<FocusOut>", lambda _event: self._state(down=False, _pointer_focus=False))

    def _press(self, event):
        if event.type == tk.EventType.ButtonPress:
            self.press_pointer()
            return "break"
        return super()._press(event)

    def press_pointer(self):
        self._state(down=True, _pointer_focus=True)
        self.focus_set()

    def draw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self.delete("all")
        if isinstance(self.master, InstrumentPlate):
            self.master.paint_backdrop(self)
        face = "#202324" if self.down else "#3a3f42" if self.hover else "#303439"
        keyboard_focus = self.focus_get() == self and not self._pointer_focus
        instrument_face(self, w, h, face, material="paint", pressed=self.down,
                        focus_accent=self.accent if self.down or keyboard_focus else None,
                        flush=True)
        x, y = w // 2, h // 2 - 1 + int(self.down)
        color = self.accent if self.down else TEXT
        if self.name == "move":
            self.create_line(x-7, y, x+7, y, fill=color, arrow="both", arrowshape=(3, 3, 2), tags="editor_icon")
            self.create_line(x, y-7, x, y+7, fill=color, arrow="both", arrowshape=(3, 3, 2), tags="editor_icon")
        elif self.name == "edit":
            self.create_polygon(x-7, y+7, x-5, y+2, x+4, y-7, x+7, y-4,
                                x-2, y+5, fill=color, tags="editor_icon")
            self.create_line(x+2, y-5, x+5, y-2, fill=RECESS)
        else:
            self.create_polygon(x-5, y-3, x+5, y-3, x+4, y+7, x-4, y+7,
                                outline=color, fill="")
            self.create_line(x-6, y-5, x+6, y-5, fill=color, tags="editor_icon")
            self.create_line(x-2, y-7, x+2, y-7, fill=color)
            for offset in (-2, 2):
                self.create_line(x+offset, y-1, x+offset, y+5, fill=color)


class RecessedTube(tk.Canvas):
    def __init__(self, parent, accent, *, vertical=False):
        super().__init__(parent, bg=PANEL, highlightthickness=0,
                         **({"width": 10} if vertical else {"height": 10}))
        self.accent, self.vertical, self.active = accent, vertical, False
        self.bind("<Configure>", self._draw)

    def set_active(self, active):
        self.active = active
        self._draw()

    def _draw(self, _event=None):
        self.delete("all")
        length = self.winfo_height() if self.vertical else self.winfo_width()
        if length < 15:
            return

        def coords(start, across, end, bottom):
            return (across, start, bottom, end) if self.vertical else (start, across, end, bottom)

        self.create_rectangle(*coords(0, 1, length-1, 9), fill=RECESS, outline=EDGE)
        color = self.accent if self.active else tint(self.accent, .18)
        self.create_line(*coords(5, 5, length-5, 5), fill=color, width=3,
                         capstyle="round", tags="tube")
        if self.active:
            self.create_line(*coords(7, 4, length-7, 4), fill=tint(self.accent, .6, base="#ffffff"))


SHIFT_MASK = 0x01
CTRL_MASK = 0x04


@dataclass(frozen=True)
class TransferMode:
    label: str
    glyph: str
    accent: str
    description: str
    modifiers: int


MODE_DISPLAY = {
    "all": TransferMode("All", "A", ACCENTS["green"], "Move the entire quantity.", 0),
    "fractional": TransferMode("Fractional", "F", ACCENTS["orange"],
                               "Move the fraction of a larger unit.", CTRL_MASK),
    "whole": TransferMode("Whole", "W", ACCENTS["blue"], "Move whole larger units.", SHIFT_MASK),
    "incremental": TransferMode("Incremental", "I", ACCENTS["pink"],
                                "Move one larger unit.", SHIFT_MASK | CTRL_MASK),
}
MODE_BY_MODIFIERS = {style.modifiers: mode for mode, style in MODE_DISPLAY.items()}

_DOTS = {
    "left": ("0001000", "0010000", "0100000", "1111111", "0100000", "0010000", "0001000"),
    "right": ("0001000", "0000100", "0000010", "1111111", "0000010", "0000100", "0001000"),
    "W": ("1000001", "1000001", "1000001", "1001001", "1001001", "1010101", "0100010"),
    "I": ("0011100", "0001000", "0001000", "0001000", "0001000", "0001000", "0011100"),
    "F": ("0111110", "0100000", "0100000", "0111100", "0100000", "0100000", "0100000"),
}


class TransferButton(Button):
    width = 30
    height = 40

    def __init__(self, parent, direction, action=None):
        self.direction, self.mode = direction, "all"
        super().__init__(parent, "", action, width=self.width, height=self.height, kind="transfer")

    def draw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self.delete("all")
        if isinstance(self.master, InstrumentPlate):
            self.master.paint_backdrop(self)
        dormant = self.action is None
        housing = "#242729" if self.down else "#3b3d3d" if self.hover else "#323435"
        if dormant and not self.hover and not self.down:
            housing = "#3d3e35"
        instrument_face(self, w, h, housing, material="paint", pressed=self.down,
                        focus_accent=AMBER if self.focus_get() == self else None)
        style = MODE_DISPLAY[self.mode]
        if dormant:
            color = "#858E72"
            pattern = ("1111111",) * 7 if self.down else ("0000000",) * 7
        else:
            color = style.accent
            pattern = _DOTS[self.direction if self.mode == "all" else style.glyph]
        instrument_window(self, 4, 4, w-5, 26, RECESS, "#545752")
        for row, line in enumerate(pattern):
            for column, active in enumerate(line):
                x, y = w / 2 + (column - 3) * 2.7, 14.5 + (row - 3) * 2.7
                self.create_oval(x-1, y-1, x+1, y+1, fill=color if active == "1" else "#272c2e", outline="")
        instrument_window(self, 4, 27, w-5, h-5,
                          tint(color, .33) if dormant and self.down else RECESS, "#4e524f")
        if not dormant:
            x, y = w / 2, (28 + h - 4) / 2
            if self.mode == "all":
                self.create_line(x-3, y, x+3, y, fill=color)
            else:
                self.create_line(x-5, y, x+5, y, fill=color,
                                 arrow="first" if self.direction == "left" else "last",
                                 arrowshape=(4, 4, 3))


class TransferStack(InstrumentPlate):
    """A fixed-width pair that fits alongside one quantity field."""

    width = TransferButton.width

    def __init__(self, parent, left=None, right=None):
        super().__init__(parent, None, bg=parent.cget("bg"), inherit_texture=True)
        self.buttons = (TransferButton(self, "left", left), TransferButton(self, "right", right))
        self.buttons[0].pack(pady=(0, 4))
        self.buttons[1].pack()


class ModeDeck(InstrumentPlate):
    """Read-only mode guide with a single illuminated panel."""

    def __init__(self, parent, mode="all"):
        super().__init__(parent, None, bg=parent.cget("bg"), inherit_texture=True)
        self.cards = {}
        for column, name in enumerate(MODE_DISPLAY):
            position = column * 2
            self.columnconfigure(position, weight=1, uniform="mode")
            if column:
                self.columnconfigure(position-1, minsize=12)
            card = _ModeCard(self, name)
            card.grid(row=0, column=position, sticky="nsew")
            self.cards[name] = card
        self.set_mode(mode)

    def set_mode(self, mode):
        for name, card in self.cards.items():
            card.set_active(name == mode)


class _ModeCard(InstrumentPlate):
    def __init__(self, parent, mode):
        super().__init__(parent, "graphite", bg="#3c4244", strength=17, width=1, height=110,
                         raised=True)
        self.pack_propagate(False)
        style = MODE_DISPLAY[mode]
        self.name = style.label
        self.accent = style.accent
        self.description = style.description
        self.keys = tuple(name for flag, name in ((SHIFT_MASK, "SHIFT"), (CTRL_MASK, "CTRL"))
                          if style.modifiers & flag)
        self.lamp = RecessedTube(self, self.accent, vertical=True)
        self.lamp.configure(bg="#222728")
        self.lamp.pack(side="left", fill="y", padx=(6, 4), pady=7)

    def _render_surface(self, event=None):
        super()._render_surface(event)
        surface = self.surface
        width, height = surface.winfo_width(), surface.winfo_height()
        if width < 32 or height < 80:
            return
        x, y = 24, height - 22
        surface.create_text(x, 8, anchor="nw", text=self.name, fill=self.accent,
                            font=("Bahnschrift", -14, "bold"), tags="mode_title")
        surface.create_text(x, 30, anchor="nw", text=self.description, fill=TEXT,
                            width=width - x - 7, font=("Segoe UI", -12), tags="mode_description")
        if not self.keys:
            surface.create_text(x, y+8, anchor="w", text="Default", fill=self.accent,
                                font=("Segoe UI", -12, "bold"), tags="mode_key")
        for index, key in enumerate(self.keys):
            if index:
                surface.create_text(x+6, y+8, text="+", fill=self.accent,
                                    font=("Segoe UI", -11, "bold"), tags="mode_key")
                x += 12
            key_width = 33 if key == "CTRL" else 36
            right = x + key_width - 1
            surface.create_polygon(x, y+4, x, y, x+4, y, right-4, y, right, y, right, y+4,
                                   right, y+12, right, y+16, right-4, y+16, x+4, y+16,
                                   x, y+16, x, y+12, smooth=True,
                                   fill=RECESS, outline=tint(self.accent, .6))
            surface.create_text(x+key_width/2, y+8, text=key, font=("Segoe UI", -10, "bold"),
                                fill=self.accent, tags="mode_key")
            x += key_width

    def set_active(self, active):
        if getattr(self, "active", None) == active:
            return
        self.active = active
        self.bezel_accent = self.accent if active else None
        self.lamp.set_active(active)
        self._render_surface()
