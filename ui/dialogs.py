"""Dark application dialogs with scrollable messages and fixed action areas."""

import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import font, ttk

from ui.panel import InstrumentPlate, ScrollPane
from ui.theme import BG, EDGE, PANEL, RECESS, TEXT, UI_FONT, label


_MONITOR_DEFAULTTONEAREST = 2
_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def dialog_area(owner):
    """Available client bounds on the owner's display, with room for the frame."""
    left, top, right, bottom = 0, 0, owner.winfo_screenwidth(), owner.winfo_screenheight()
    if owner.tk.call("tk", "windowingsystem") == "win32":
        user = ctypes.windll.user32
        monitor_from_window = user.MonitorFromWindow
        monitor_from_window.argtypes = (wintypes.HWND, wintypes.DWORD)
        monitor_from_window.restype = wintypes.HANDLE
        get_monitor_info = user.GetMonitorInfoW
        get_monitor_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(_MonitorInfo))
        get_monitor_info.restype = wintypes.BOOL
        monitor = monitor_from_window(owner.winfo_id(), _MONITOR_DEFAULTTONEAREST)
        info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
        if monitor and get_monitor_info(monitor, ctypes.byref(info)):
            left, top, right, bottom = info.work.left, info.work.top, info.work.right, info.work.bottom
    return left + 12, top + 6, right - 16, bottom - 48


def _dark_caption(window):
    # Older DWM versions may decline the per-window caption colour attributes.
    hwnd = wintypes.HWND(int(window.wm_frame(), 0))
    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    except (OSError, AttributeError):
        return
    dark = wintypes.BOOL(True)
    set_attribute(hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark))
    for attribute, ink in ((_DWMWA_CAPTION_COLOR, PANEL), (_DWMWA_TEXT_COLOR, TEXT)):
        color = wintypes.DWORD(int.from_bytes(bytes.fromhex(ink[1:]), "little"))
        set_attribute(hwnd, attribute, ctypes.byref(color), ctypes.sizeof(color))


def fit_dialog(dialog, owner):
    """Fit the requested size to the owner's display and centre the window."""
    dialog.update_idletasks()
    left, top, right, bottom = dialog_area(owner)
    min_width, min_height = dialog.minsize()
    width = min(max(min_width, dialog.winfo_reqwidth()), right - left)
    height = min(max(min_height, dialog.winfo_reqheight()), bottom - top)
    x = owner.winfo_rootx() + (owner.winfo_width() - width) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - height) // 2
    x = max(left, min(x, right - width))
    y = max(top, min(y, bottom - height))
    dialog.geometry(f"{width}x{height}+{x}+{y}")


def show_centered_dialog(dialog, owner, *, maximizable=False):
    """Show a centred dialog, using a full window frame when it must maximize."""
    if not maximizable:
        dialog.transient(owner)
    if dialog.tk.call("tk", "windowingsystem") == "win32":
        dialog.bind("<Map>", lambda event: _dark_caption(dialog) if event.widget is dialog else None, add="+")
    fit_dialog(dialog, owner)
    dialog.deiconify()


class MessagePane(ScrollPane):
    """Wrap message text to the actual viewport and cap the visible height."""

    def __init__(self, parent, text="", *, width=540, min_height=1, max_height=150, ink=TEXT):
        super().__init__(parent, RECESS)
        self.min_height, self.max_height = min_height, max_height
        self.canvas.configure(width=width, highlightthickness=1, highlightbackground=EDGE,
                              yscrollcommand=self._scrollbar, takefocus=True)
        self.message = label(self.body, bg=RECESS, fg=ink, anchor="nw", justify="left", padx=10, pady=8)
        self.message.pack(fill="x")
        self.canvas.bind("<Configure>", lambda event: self._fit(event.width), add="+")
        for widget in (self.canvas, self.message):
            widget.bind("<MouseWheel>", lambda event: self.wheel(event.delta))
        self.canvas.bind("<Prior>", lambda _event: self.canvas.yview_scroll(-1, "pages"))
        self.canvas.bind("<Next>", lambda _event: self.canvas.yview_scroll(1, "pages"))
        self.set_message(text)

    def _scrollbar(self, first, last):
        self.bar.set(first, last)
        if self.canvas.winfo_height() <= 1:
            return
        can_scroll = float(first) > 0 or float(last) < 1
        managed = self.bar.winfo_manager() == "pack"
        if can_scroll and not managed:
            self.bar.pack(side="right", fill="y")
        elif managed and not can_scroll:
            self.bar.pack_forget()

    def _fit(self, width):
        self.message.configure(wraplength=max(1, width - 24))
        height = min(max(self.min_height, self.message.winfo_reqheight() + 2), self.max_height)
        if int(self.canvas.cget("height")) != height:
            self.canvas.configure(height=height)

    def set_message(self, text):
        self.message.configure(text=text)
        width = self.canvas.winfo_width()
        self._fit(width if width > 1 else int(self.canvas.cget("width")))
        self.canvas.yview_moveto(0)


def _prompt(owner, title, message, choices, *, cancel=None):
    owner = owner.winfo_toplevel()
    dialog = tk.Toplevel(owner, bg=BG)
    dialog.withdraw()
    dialog.title(title)
    result = cancel

    def finish(value):
        nonlocal result
        result = value
        dialog.destroy()

    footer = InstrumentPlate(dialog, "graphite", padx=10, pady=8)
    footer.pack(side="bottom", fill="x")
    for caption, value in reversed(choices):
        button = ttk.Button(footer, text=caption, command=lambda answer=value: finish(answer))
        button.pack(side="right", padx=(5, 0))
        button.bind("<Return>", lambda _event, control=button: control.invoke())
        if value is cancel:
            default = button

    left, top, right, bottom = dialog_area(owner)
    face = font.Font(root=dialog, font=UI_FONT)
    text_width = max((face.measure(line) for line in message.splitlines()), default=0)
    pane = MessagePane(dialog, message, width=min(max(350, text_width + 24), 640, right - left - 45),
                       max_height=min(430, max(50, bottom - top - 100)))
    pane.pack(fill="both", expand=True, padx=13, pady=13)
    dialog.minsize(300, 135)
    dialog.protocol("WM_DELETE_WINDOW", lambda: finish(cancel))
    dialog.bind("<Escape>", lambda _event: finish(cancel))
    prior_grab = owner.grab_current()
    prior_focus = owner.focus_get()
    show_centered_dialog(dialog, owner)
    dialog.wait_visibility()
    dialog.grab_set()
    default.focus_set()
    owner.wait_window(dialog)
    if prior_grab is not None and prior_grab.winfo_exists() and prior_grab.winfo_viewable():
        prior_grab.grab_set()
    if prior_focus is not None and prior_focus.winfo_exists() and prior_focus.winfo_viewable():
        prior_focus.focus_set()
    return result


def show_message(owner, title, text):
    _prompt(owner, title, text, (("OK", None),))


def confirm(owner, title, text, action):
    return _prompt(owner, title, text, ((action, True), ("Cancel", False)), cancel=False)


def confirm_close(owner, title, text, action):
    return _prompt(owner, title, text, ((action, True), ("Discard", False), ("Cancel", None)))
