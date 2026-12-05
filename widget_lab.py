"""Run the real Tkinter controls against a disposable in-memory configuration."""

import tkinter as tk
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from tkinter import ttk

from integrity import has_errors, validate
from main import APP_ROOT, WORKSPACES, App
from ui import dialogs
from ui.configure import action_button
from ui.panel import Banner, Button, Flow, MODE_DISPLAY, ModeDeck, ScrollPane, TransferStack
from ui.theme import ACCENTS, BG, install, label


def _unit(identifier, name):
    return {"id": identifier, "label": name}


def _matrix_factor(ratio):
    number = Decimal(ratio.numerator) / Decimal(ratio.denominator)
    if Fraction(number) == ratio:
        return number
    return f"x * {ratio.numerator} / {ratio.denominator}"


def _category(label_text, color, units, group_label, group_ids):
    matrix = []
    for _, _, source in units:
        matrix.append([_matrix_factor(Fraction(source) / Fraction(destination))
                       for _, _, destination in units])
    return {
        "label": label_text,
        "color": color,
        "units": [_unit(identifier, name) for identifier, name, _ in units],
        "matrix": matrix,
        "groups": [{"id": "sample", "label": group_label, "units": group_ids}],
    }


def samples():
    length = [
        ("ft", "Foot (ft)", Decimal(".3048")),
        ("in", "Inch (in)", Decimal(".0254")),
        ("m", "Metre (m)", 1),
        ("cm", "Centimetre (cm)", Decimal(".01")),
        ("mm", "Millimetre (mm)", Decimal(".001")),
    ]
    storage = [(suffix, suffix, 1024 ** i) for i, suffix in enumerate(
        ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB", "ZiB", "YiB"))]
    return {
        "length": _category("Length", "green", length, "Mixed length", ["ft", "in", "m", "cm", "mm"]),
        "temperature": {
            "label": "Temperature", "color": "orange",
            "units": [_unit("C", "Celsius (°C)"), _unit("F", "Fahrenheit (°F)")],
            "matrix": [[1, "x * 9 / 5 + 32"], ["(x - 32) * 5 / 9", 1]],
            "groups": [],
        },
        "binary_storage": _category("Binary storage", "cyan", storage, "Binary bytes",
                                    ["GiB", "MiB", "KiB", "B"]),
    }


class ControlBench(ScrollPane):
    """Preview button states together using the same controls as the app."""

    def __init__(self, parent, status):
        super().__init__(parent)
        self.status = status
        self.transfer_buttons = []

        self._heading("Command buttons")
        commands = Flow(self.body, item_width=150, gap=7)
        commands.pack(fill="x", padx=16)
        for caption, icon, accent in (
            ("CONVERT", "convert", "#45C46D"), ("VALIDATE", "validate", "#38BDE2"),
            ("RECOVER", "recover", "#F2A166"), ("SAVE", "save", "#45C46D"),
        ):
            commands.items.append(
                Button(commands, caption, lambda _event, name=caption: self.status(f"{name} activated."),
                       icon=icon, accent=accent)
            )
        commands.layout()

        self._heading("Editor buttons")
        actions = tk.Frame(self.body, bg=BG)
        actions.pack(fill="x", padx=16)
        for action in ("move", "edit", "remove"):
            action_button(actions, action, lambda name=action: self.status(f"{name.title()} activated.")).pack(
                side="left", padx=(0, 6))
            label(actions, action.title(), bg=BG).pack(side="left", padx=(0, 12))

        self._heading("Transfer modes")
        mode_choices = tk.Frame(self.body, bg=BG)
        mode_choices.pack(fill="x", padx=16)
        for mode, style in MODE_DISPLAY.items():
            ttk.Button(mode_choices, text=style.label, command=lambda key=mode: self.set_mode(key)).pack(
                side="left", padx=(0, 7))
        self.mode_deck = ModeDeck(self.body)
        self.mode_deck.pack(fill="x", padx=16, pady=(6, 0))
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", padx=16, pady=6)
        for dormant, caption in ((True, "Dormant pair"), (False, "Functional pair")):
            pair = tk.Frame(row, bg=BG)
            pair.pack(side="left", padx=(0, 24))
            label(pair, caption).pack()
            action = None if dormant else lambda _event: self.status("Functional transfer activated.")
            stack = TransferStack(pair, left=action, right=action)
            stack.pack()
            self.transfer_buttons.extend(stack.buttons)

        self._heading("Navigation lamps")
        palette = Flow(self.body, item_width=144, gap=6)
        palette.pack(fill="x", padx=16, pady=(0, 10))
        self.lamps = []
        for index, (name, accent) in enumerate(ACCENTS.items()):
            button = Button(palette, name.title(), lambda _event, i=index: self.select_lamp(i),
                            kind="nav", accent=accent, width=144)
            self.lamps.append(button)
            palette.items.append(button)
        palette.layout()
        self.select_lamp(4)

    def _heading(self, text):
        label(self.body, text, font=("Bahnschrift", 15, "bold"), anchor="w").pack(
            fill="x", padx=16, pady=(11, 5))

    def set_mode(self, mode):
        self.mode_deck.set_mode(mode)
        for button in self.transfer_buttons:
            button.mode = mode
            button.draw()

    def select_lamp(self, selected):
        for index, button in enumerate(self.lamps):
            button.selected = index == selected
            button.draw()


class WidgetLab(App):
    """Reuse the workspace widgets and route publication to memory only."""

    def __init__(self, root):
        self.root = root
        self.starting_data = samples()
        self.active = deepcopy(self.starting_data)
        self.working = deepcopy(self.starting_data)
        self.can_operate = True
        self.selection = {False: None, True: None}
        self.quantities = {}
        self.modifiers = set()
        self.workspace = None
        self.view = None
        self.config_view = None
        self.controls = None
        self.diagnostic_window = None
        root.title("U...UC-ah! Widget Laboratory")
        root.configure(bg=BG)
        root.geometry("1100x740")
        root.minsize(760, 470)
        install(root)
        try:
            root.iconbitmap(default=str(APP_ROOT / "assets" / "uuc.ico"))
        except tk.TclError:
            pass
        self._build_file_menu()
        Banner(root, APP_ROOT / "assets" / "banner.png").pack(fill="x")
        self.status = label(root, "Laboratory changes only affect this session.", anchor="w",
                            padx=12, pady=4)
        self.status.pack(side="bottom", fill="x")
        self._build_workspace_shell(("CONTROLS", *WORKSPACES))
        root.bind_all("<MouseWheel>", self._wheel, add="+")
        root.bind_all("<KeyPress>", self._modifier, add="+")
        root.bind_all("<KeyRelease>", self._modifier, add="+")
        root.bind("<FocusOut>", self._focus_out, add="+")
        self.select_workspace("CONTROLS")

    def select_workspace(self, name):
        if name != "CONTROLS":
            return super().select_workspace(name)
        if self.workspace == name:
            return
        if self.config_view is not None and getattr(self.config_view, "editor_window", None):
            popup = self.config_view.editor_window
            if popup.winfo_exists():
                popup.lift()
                return
        self._leave_workspace()
        if self.controls is None:
            self.controls = ControlBench(self.body, self.set_status)
        self.view = self.controls
        self.view.pack(fill="both", expand=True)
        self.workspace = name
        self.sidebar_heading.configure(text="CONTROLS")
        for tab, button in self.tabs.items():
            button.selected = tab == name
            button.draw()

    def save_config(self):
        if not self._commit_pending():
            return
        issues = validate(self.working)
        if has_errors(issues):
            self._report("Laboratory validation", issues)
            return
        if issues and not dialogs.confirm(
            self.root, "Laboratory validation", "Publish the sample configuration with warnings?", "Publish"
        ):
            return
        self.active = deepcopy(self.working)
        self.quantities.clear()
        self.set_status("Sample published to the laboratory workspace.")

    def recover_config(self):
        if not self._commit_pending():
            return
        if dialogs.confirm(
            self.root, "Restore sample", "Restore the original laboratory working copy?", "Recover"
        ):
            self.working = deepcopy(self.starting_data)
            if self.config_view is not None:
                self.config_view.refresh()
            self.set_status("Original laboratory sample restored.")

    def close(self):
        self.root.destroy()


def main():
    root = tk.Tk()
    WidgetLab(root)
    root.mainloop()


if __name__ == "__main__":
    main()
