"""Exercise the association dropdown through its visible Tk controls."""

import tkinter as tk
import unittest
from types import SimpleNamespace

from ui.configure import ConfigureView
from ui.panel import Button
from ui.theme import install


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class AssociationSelectorTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.root.geometry("1050x680")
        install(self.root)
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.status = []
        self.group = {"id": "lengths", "label": "Lengths", "units": ["ft"]}
        self.category = {
            "label": "Length", "color": "green",
            "units": [{"id": "ft", "label": "Foot"}, {"id": "in", "label": "Inch"}],
            "matrix": [[1, 12], ["x / 12", 1]], "groups": [self.group],
        }
        app = SimpleNamespace(
            working={"length": self.category}, set_status=self.status.append,
            validate_config=lambda: None, save_config=lambda: None, recover_config=lambda: None,
        )
        self.view = ConfigureView(self.root, app)
        self.view.pack(fill="both", expand=True)
        self.root.update()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def click(self, widget):
        for sequence in ("<Enter>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            widget.event_generate(sequence, x=6, y=6)
        self.root.update()

    def open_popup(self):
        button = next(
            widget for widget in descendants(self.view)
            if isinstance(widget, Button) and widget.caption == "+ Add Unit ▾"
        )
        self.view._reveal(self.view.page, button)
        self.root.update()
        self.click(button)
        return next(child for child in self.view.winfo_children() if isinstance(child, tk.Toplevel))

    def test_existing_member_disabled_and_click_adds_one_available_unit(self):
        popup = self.open_popup()
        widgets = tuple(descendants(popup))
        self.assertTrue(any("Foot  ·  Already associated." == widget.cget("text")
                            for widget in widgets if isinstance(widget, tk.Label)))
        option = next(widget for widget in widgets
                      if isinstance(widget, tk.Button) and widget.cget("text") == "Inch")
        self.click(option)
        self.assertFalse(popup.winfo_exists())
        self.assertEqual(self.group["units"], ["ft", "in"])

    def test_all_members_already_present_has_explanation(self):
        self.group["units"].append("in")
        self.view.refresh()
        popup = self.open_popup()
        self.assertIn("All category units are already in this association.", self.status[-1])
        self.assertFalse(any(isinstance(widget, tk.Button) for widget in descendants(popup)))
        popup.focus_force()
        self.root.update()
        popup.event_generate("<Escape>")
        self.root.update()
        self.assertFalse(popup.winfo_exists())
        self.assertEqual(self.group["units"], ["ft", "in"])
