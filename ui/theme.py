"""Shared colours and native Tk styles for the instrument panel."""

import tkinter as tk
from tkinter import ttk

BG = "#17191b"
PANEL = "#24282c"
RECESS = "#101316"
TEXT = "#eeebe3"
MUTED = "#a7aaad"
EDGE = "#3d4348"
AMBER = "#efc483"
ACCENTS = {
    "red": "#EC454B", "orange": "#F18B40", "yellow": "#E6DA45",
    "green": "#45C46D", "cyan": "#38BDE2",
    "blue": "#5789E5", "purple": "#B274D9", "pink": "#EC6CB1",
}
UI_FONT = ("Segoe UI", 10)
DISPLAY_FONT = ("Bahnschrift", 10)
NUMERIC_FONT = ("Consolas", 15)


def tint(color, amount, base=RECESS):
    rgb = [
        round(int(base[i:i + 2], 16) * (1 - amount)
              + int(color[i:i + 2], 16) * amount)
        for i in (1, 3, 5)
    ]
    return "#" + "".join(f"{channel:02x}" for channel in rgb)


def ellipsize(text, face, width):
    text = " ".join(text.splitlines())
    if face.measure(text) <= width:
        return text
    if face.measure("…") > width:
        return ""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if face.measure(text[:mid] + "…") <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "…"


def install(root):
    root.option_add("*Font", UI_FONT)
    root.option_add("*insertBackground", TEXT)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, font=UI_FONT)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("TButton", background=PANEL, foreground=TEXT, bordercolor=EDGE,
                    darkcolor=RECESS, lightcolor=EDGE, focusthickness=1, padding=(9, 5))
    style.map("TButton", background=[("pressed", RECESS), ("active", "#353b3f")],
              foreground=[("disabled", "#71777d")])
    style.configure("TEntry", fieldbackground=RECESS, bordercolor=EDGE,
                    foreground=TEXT, insertcolor=TEXT, selectbackground="#356277", selectforeground=TEXT)
    style.configure("TScrollbar", background="#444b51", troughcolor=RECESS,
                    bordercolor=BG, darkcolor=PANEL, lightcolor="#575e64", arrowsize=12)
    style.map("TScrollbar", background=[("active", "#606972")])
    style.configure("Treeview", background=RECESS, fieldbackground=RECESS,
                    foreground=TEXT, bordercolor=EDGE, rowheight=25)
    style.configure("Treeview.Heading", background=PANEL, foreground=TEXT, bordercolor=EDGE,
                    darkcolor=RECESS, lightcolor=EDGE)
    style.map("Treeview.Heading", background=[("pressed", RECESS), ("active", "#353b3f")])
    style.map("Treeview", background=[("selected", "#35454f")])


def label(parent, text="", **options):
    props = {"background": BG, "foreground": TEXT, "font": UI_FONT}
    return tk.Label(parent, text=text, **(props | options))
