from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace
import tkinter as tk
import unittest

from main import App
from ui import dialogs
from ui.matrix_editor import MatrixEditor, MatrixSection
from ui.operate import OperateView
from ui.panel import Button, CommandBar, InstrumentPlate, ScrollPane, TransferButton
from ui.theme import ACCENTS, BG, install


LENGTH = {
    "label": "Length",
    "color": "green",
    "units": [{"id": "ft", "label": "Foot"}, {"id": "in", "label": "Inch"}],
    "matrix": [[1, 12], ["x / 12", 1]],
    "groups": [{"id": "customary", "label": "US customary", "units": ["ft", "in"]}],
}


class TkWidgetTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.root.geometry("1070x670")
        install(self.root)
        self.addCleanup(self.root.destroy)

    def tearDown(self):
        self.assertEqual(self.errors, [], "An event callback raised an exception")

    def _click(self, widget, state=0):
        widget.event_generate("<ButtonPress-1>", x=8, y=8, state=state)
        widget.event_generate("<ButtonRelease-1>", x=8, y=8, state=state)
        self.root.update()

    def _operate(self, distribute=False):
        status = []
        app = SimpleNamespace(
            active={"length": deepcopy(LENGTH)}, selection={False: None, True: None},
            quantities={}, set_status=status.append,
        )
        app.transfer_mode = lambda event: App.transfer_mode(app, event)
        view = OperateView(self.root, app, distribute)
        view.pack(fill="both", expand=True)
        self.root.update()
        return view, status

    def test_dormant_button_can_be_pressed_without_activation(self):
        calls = []
        command = Button(self.root, "SAVE", lambda _event: calls.append(True))
        dormant = TransferButton(self.root, "left")
        command.pack()
        dormant.pack()
        self.root.update()
        self._click(command)
        dormant.event_generate("<ButtonPress-1>", x=8, y=8)
        self.assertTrue(dormant.down)
        self.assertEqual(sum(dormant.itemcget(item, "fill") == "#858E72"
                             for item in dormant.find_all() if dormant.type(item) == "oval"), 49)
        dormant.event_generate("<ButtonRelease-1>", x=8, y=8)
        self.assertFalse(dormant.down)
        self.assertEqual(calls, [True])

    def test_convert_preserves_hidden_precision_and_reflows(self):
        view, status = self._operate()
        bar = next(child for child in view.content.winfo_children() if isinstance(child, CommandBar))
        pane = next(child for child in view.content.winfo_children() if isinstance(child, ScrollPane))
        self.assertEqual(bar.winfo_width(), view.content.winfo_width())
        self.assertTrue(pane.canvas.find_withtag("viewport_material"))
        self.assertGreaterEqual(view.flow.winfo_x(), 9)
        source, result = view.fields
        exact = Decimal("0.12345678901234567890123456789")
        source.set_value(exact)
        self.assertEqual(source.entry.get(), "0.12345679")
        self.assertEqual(source.pending(), exact)
        view._convert()
        self.assertEqual(result.value, Decimal("1.48148146814814814681481481468"))
        self.root.geometry("490x550")
        self.root.update()
        self.assertEqual(view.flow.columns, 1)
        self.assertTrue(source.active)
        self.assertEqual(source.value, exact)
        self.assertIn("Converted", status[-1])

    def test_control_moves_the_fraction_and_both_keys_increment_through_zero(self):
        view, status = self._operate(distribute=True)
        source, result = view.fields
        arrow = view.transfer_buttons[3]
        source.set_value(Decimal("1.5"))
        self._click(arrow, state=4)
        self.assertEqual((source.value, result.value), (1, 6))
        self.assertIn("Fractional", status[-1])

        source.set_value(Decimal("0.7"))
        result.set_value(0)
        self._click(arrow, state=5)
        self.assertEqual((source.value, result.value), (Fraction(-3, 10), 12))
        self._click(arrow, state=5)
        self.assertEqual(source.value, Fraction(-13, 10))
        self.assertEqual(result.value, Fraction(24))
        self.assertIn("Incremental", status[-1])

    def test_quantity_lamp_click_selects_the_field_in_both_workspaces(self):
        for distribute in (False, True):
            with self.subTest(distribute=distribute):
                view, _ = self._operate(distribute=distribute)
                first, second = view.fields
                self.root.focus_force()
                first.entry.focus_set()
                self.root.update()
                self.assertTrue(first.tube.active)
                if distribute:
                    first.entry.delete(0, "end")
                    first.entry.insert(0, "0.7")
                self._click(second.tube)
                self.assertEqual(view.source, 1)
                self.assertIs(self.root.focus_get(), second.entry)
                self.assertFalse(first.tube.active)
                self.assertTrue(second.tube.active)
                if distribute:
                    self.assertEqual(first.value, Fraction(7, 10))
                self._click(first.entry)
                self.assertEqual(view.source, 0)
                self.assertTrue(first.tube.active)
                self.assertFalse(second.tube.active)
                view.destroy()

    def test_distribute_stacks_controls_and_keeps_one_row_of_mode_cards(self):
        view, _ = self._operate(distribute=True)
        self.root.geometry("760x590")
        self.root.update()
        pane = next(child for child in view.content.winfo_children() if isinstance(child, ScrollPane))
        self.assertTrue(pane.body.material_tiles and pane.canvas.find_withtag("viewport_material"))
        top, bottom = view.transfer_buttons[2:]
        self.assertEqual((top.direction, bottom.direction), ("left", "right"))
        self.assertEqual(top.winfo_rootx(), bottom.winfo_rootx())
        self.assertLess(top.winfo_rooty(), bottom.winfo_rooty())
        self.assertEqual(top.master.winfo_height(), view.fields[1].winfo_height())

        cards = list(view.mode_deck.cards.values())
        self.assertEqual(len({card.winfo_rooty() for card in cards}), 1)
        widths = [card.winfo_width() for card in cards]
        self.assertLessEqual(max(widths)-min(widths), 1)
        for left, right in zip(cards, cards[1:]):
            self.assertGreaterEqual(right.winfo_x()-left.winfo_x()-left.winfo_width(), 12)
            self.assertTrue(left.surface.find_withtag("housing_edge"))
        styles = [
            ("All", "green", ["Default"]),
            ("Fractional", "orange", ["CTRL"]),
            ("Whole", "blue", ["SHIFT"]),
            ("Incremental", "pink", ["SHIFT", "+", "CTRL"]),
        ]
        for card, (title, accent, expected) in zip(cards, styles):
            surface = card.surface
            keys = surface.find_withtag("mode_key")
            self.assertEqual(surface.itemcget("mode_title", "text"), title)
            self.assertEqual(card.accent, ACCENTS[accent])
            self.assertEqual([surface.itemcget(key, "text") for key in keys], expected)
            self.assertTrue(card.material_tiles)
            self.assertTrue(surface.find_withtag("plate_backdrop"))
            skin = surface._uuc_material_images[card.material_item]
            self.assertTrue(skin.transparency_get(0, 0))
            self.assertTrue(skin.transparency_get(skin.width()-1, skin.height()-1))
            for key in keys:
                self.assertIn("bold", surface.itemcget(key, "font"))
                self.assertEqual(surface.itemcget(key, "fill"), card.accent)
            self.assertLess(surface.bbox("mode_description")[3], surface.bbox("mode_key")[1])
            self.assertLessEqual(surface.bbox("mode_title")[2], surface.winfo_width())
            self.assertLessEqual(surface.bbox("mode_key")[2], surface.winfo_width())
        self.assertLessEqual(cards[-1].winfo_rootx() + cards[-1].winfo_width(),
                             view.content.winfo_rootx() + view.content.winfo_width())
        for mode in view.mode_deck.cards:
            view.set_mode(mode)
            self.assertEqual([name for name, card in view.mode_deck.cards.items() if card.active], [mode])
            for name, card in view.mode_deck.cards.items():
                self.assertEqual(card.surface.itemcget("mode_title", "fill"), card.accent)
                lamp = card.lamp.itemcget("tube", "fill")
                self.assertEqual(lamp == card.accent, name == mode)

    def test_wrapped_context_ghost_is_removed_on_reset(self):
        view, _ = self._operate(distribute=True)
        self.root.geometry("590x610")
        self.root.update()
        self.assertEqual(view.flow.columns, 1)
        arrow = view.transfer_buttons[3]
        arrow.event_generate("<Enter>", x=6, y=6)
        self.root.update()
        self.assertIsNotNone(view.ghost)
        self.assertEqual(view.ghost_value.cget("text"), "0")
        view.reset_buttons()
        self.assertIsNone(view.ghost)

    def test_matrix_switch_preserves_invalid_draft(self):
        category = deepcopy(LENGTH)
        section = MatrixSection(self.root, category, ACCENTS["green"], lambda: None)
        section.pack(fill="both", expand=True)
        width, height = MatrixEditor.dimensions(2)
        section.resize(width + 20, height + 150)
        self.root.update()
        editor = section.editor
        self.assertTrue(editor.footer.material_tiles)
        self.assertFalse(editor.canvas.find_withtag("lamp_lit"))
        self.assertEqual(len(editor.canvas.find_withtag("lamp_dormant")), 4)
        editor.select(0, 1)
        self.root.update_idletasks()
        for axis in ("row_lamp", "column_lamp"):
            lights = [item for item in editor.canvas.find_withtag(axis)
                      if "lamp_lit" in editor.canvas.gettags(item)]
            self.assertEqual(len(lights), 1)
            self.assertEqual(editor.canvas.itemcget(lights[0], "capstyle"), "round")
        editor.text.set("x / ")
        self.assertFalse(editor.commit())
        section.resize(100, height + 150)
        self.root.update()
        self.assertFalse(section.inline)
        self.assertFalse(section.open_button.winfo_ismapped())
        self.assertTrue(section.dirty)
        section.resize(width + 20, height + 150)
        self.root.update()
        editor = section.editor
        self.assertEqual(editor.selection, (0, 1))
        self.assertEqual(editor.text.get(), "x / ")
        editor.revert()
        editor.text.set("13")
        self.assertTrue(editor.commit())
        self.assertEqual(category["matrix"], [[1, Decimal(13)], ["x / 12", 1]])
        editor.select(0, 0)
        self.assertEqual(str(editor.entry.cget("state")), "disabled")

    def test_large_matrix_popup_draws_rails_and_discards_cancelled_edit(self):
        count = 9
        category = {
            "units": [{"id": str(i), "label": f"Unit {i+1}"} for i in range(count)],
            "matrix": [[1] * count for _ in range(count)],
        }
        section = MatrixSection(self.root, category, ACCENTS["cyan"], lambda: None)
        section.pack(fill="both", expand=True)
        section.resize(2000, 2000)
        self.root.update()
        self.assertFalse(section.inline)
        section.open((7, 8))
        self.root.update()
        popup = section.popup
        self.assertFalse(popup.transient())
        self.assertEqual(popup.resizable(), (1, 1))
        if popup.tk.call("tk", "windowingsystem") == "win32":
            popup.state("zoomed")
            self.root.update()
            self.assertEqual(popup.state(), "zoomed")
            popup.state("normal")
            self.root.update()
        editor = section.popup_editor
        self.assertTrue(editor.footer.material_tiles)
        self.assertEqual(editor.selection, (7, 8))
        self.assertTrue(editor.rail_peaks)
        self.assertIsNotNone(editor.timer)
        editor.text.set("x / 3")
        self.assertTrue(editor.commit())
        section._end_popup(False)
        self.root.update()
        self.assertEqual(category["matrix"][7][8], 1)
        self.assertIsNone(section.popup)
        self.assertIsNone(editor.timer)

    def test_long_confirmation_scrolls_and_restores_the_owners_grab(self):
        owner = tk.Toplevel(self.root, bg=BG)
        self.root.update()
        owner.grab_set()
        message = "Restore the backed-up conversion for this unit.\n" * 150

        def check_prompt():
            popup = next(child for child in owner.winfo_children() if isinstance(child, tk.Toplevel))
            try:
                popup.update_idletasks()
                self.assertEqual(popup.cget("bg"), BG)
                self.assertIs(popup.grab_current(), popup)
                pane = next(child for child in popup.winfo_children() if isinstance(child, dialogs.MessagePane))
                self.assertEqual(pane.message.cget("text"), message)
                self.assertLess(pane.canvas.yview()[1], 1)
                cancel = next(child for frame in popup.winfo_children() for child in frame.winfo_children()
                              if child.winfo_class() == "TButton" and child.cget("text") == "Cancel")
                self.assertTrue(cancel.winfo_ismapped())
                self.assertLessEqual(cancel.winfo_rooty() + cancel.winfo_height(),
                                     popup.winfo_rooty() + popup.winfo_height())
                cancel.invoke()
            finally:
                if popup.winfo_exists():
                    popup.destroy()

        self.root.after(100, check_prompt)
        self.assertFalse(dialogs.confirm(owner, "Recovery preview", message, "Recover"))
        self.assertIs(owner.grab_current(), owner)
        owner.destroy()

    def test_inline_matrix_can_open_in_a_window_without_losing_its_draft(self):
        self.root.geometry("+105+74")
        category = deepcopy(LENGTH)
        section = MatrixSection(self.root, category, ACCENTS["green"], lambda: None)
        section.pack(fill="both", expand=True)
        width, height = MatrixEditor.dimensions(2)
        section.resize(width + 20, height + 150)
        section.bind("<<MatrixClosed>>", lambda _event: section.resize(width + 20, height + 150))
        self.root.update()
        editor = section.editor
        editor.select(0, 1)
        editor.text.set("x / ")
        self.assertTrue(section.open_button.winfo_ismapped())
        self.assertEqual(section.open_button.caption, "Open in Window")
        self.assertLess(section.open_button.winfo_rooty(), editor.winfo_rooty())
        self._click(section.open_button)
        self.assertIsNotNone(section.popup)
        popup = section.popup
        self.assertAlmostEqual(popup.winfo_rootx() + popup.winfo_width() / 2,
                               self.root.winfo_rootx() + self.root.winfo_width() / 2, delta=40)
        self.assertAlmostEqual(popup.winfo_rooty() + popup.winfo_height() / 2,
                               self.root.winfo_rooty() + self.root.winfo_height() / 2, delta=40)
        self.assertIsNone(section.editor)
        self.assertEqual(section.popup_editor.selection, (0, 1))
        self.assertEqual(section.popup_editor.text.get(), "x / ")
        section.popup_editor.text.set("13")
        section._end_popup(False)
        self.root.update()
        self.assertEqual(section.editor.selection, (0, 1))
        self.assertEqual(section.editor.text.get(), "x / ")
        self.assertEqual(category["matrix"], LENGTH["matrix"])

    def test_clicking_away_clears_matrix_lights_and_formula(self):
        category = deepcopy(LENGTH)
        section = MatrixSection(self.root, category, ACCENTS["green"], lambda: None)
        section.pack(fill="both", expand=True)
        outside = Button(self.root, "Outside", None, kind="action")
        outside.pack()
        section.resize(600, 500)
        self.root.update()

        def check_cleared(editor):
            self.assertIsNone(editor.selection)
            self.assertEqual((editor.text.get(), editor.detail.get(), editor.error.get()), ("", "", ""))
            self.assertEqual(str(editor.entry.cget("state")), "disabled")
            self.assertFalse(editor.canvas.find_withtag("lamp_lit"))
            self.assertFalse(editor.rail_peaks)
            self.assertIsNone(editor.timer)

        editor = section.editor
        editor.select(0, 1)
        self._click(editor.entry)
        self.assertEqual(editor.selection, (0, 1))
        editor.text.set("x / ")
        self._click(outside)
        self.assertEqual(editor.selection, (0, 1))
        self.assertTrue(editor.error.get())
        editor.text.set("13")
        self._click(outside)
        check_cleared(editor)
        self.assertEqual(category["matrix"][0][1], Decimal(13))

        section.open((1, 0))
        self.root.update()
        editor = section.popup_editor
        footer = next(widget for widget in section.popup.winfo_children() if isinstance(widget, InstrumentPlate)
                      and widget is not editor)
        self._click(footer.surface)
        check_cleared(editor)
        section._end_popup(False)


if __name__ == "__main__":
    unittest.main()
