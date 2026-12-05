"""Widget Lab checks against a real Tk viewport and in-memory sample data."""

import tkinter as tk
import unittest
from unittest.mock import patch

from ui.command_icons import _coverage
from ui.dialogs import MessagePane
from ui.panel import Button, EditorButton, Flow, InstrumentPlate, PlateText
from ui.theme import ACCENTS, TEXT, tint
from widget_lab import WidgetLab


class WidgetLabTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        with patch("main.ConfigStore", side_effect=AssertionError("Lab must not open the live config")):
            self.lab = WidgetLab(self.root)
        self.root.update()

    def test_controls_wrap_at_minimum_width(self):
        self.root.geometry("760x540")
        self.root.update()
        flows = [widget for widget in self.lab.controls.body.winfo_children()
                 if isinstance(widget, Flow)]
        expected = (
            ["CONVERT", "VALIDATE", "RECOVER", "SAVE"],
            ["Red", "Orange", "Yellow", "Green", "Cyan", "Blue", "Purple", "Pink"],
        )
        viewport = self.lab.controls.canvas
        right = viewport.winfo_rootx() + viewport.winfo_width()
        self.assertEqual(len(flows), len(expected))
        for flow, captions in zip(flows, expected):
            self.assertEqual([button.caption for button in flow.items], captions)
            self.assertGreater(len({button.winfo_y() for button in flow.items}), 1)
            for button in flow.items:
                self.assertLessEqual(button.winfo_rootx() + button.winfo_width(), right)

    def test_long_unit_and_sidebar_labels_use_single_line_ellipses(self):
        category = self.lab.working["length"]
        category["label"] = "Long Category Display Label " * 3
        unit = category["units"][0]
        unit["label"] = "Long Unit Display Label " * 3
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        display = view.unit_displays[unit["id"]]
        lines = [display.itemcget(item, "text") for item in display.find_all() if display.type(item) == "text"]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith("…"))
        self.assertEqual(lines[1], unit["id"])
        category_button = next(child for child in view.category_widgets["length"].winfo_children()
                               if isinstance(child, Button) and child.kind == "category")
        item, = (item for item in category_button.find_all() if category_button.type(item) == "text")
        self.assertTrue(category_button.itemcget(item, "text").endswith("…"))
        self.assertEqual(int(category_button.itemcget(item, "width")), 0)

    def test_edit_and_validation_dialogs_centre_over_the_app(self):
        self.root.geometry("940x610+130+100")
        self.lab.select_workspace("CONFIGURE")
        self.root.update()

        def check_center(dialog):
            for start, length in (("winfo_rootx", "winfo_width"), ("winfo_rooty", "winfo_height")):
                actual = getattr(dialog, start)() + getattr(dialog, length)() / 2
                expected = getattr(self.root, start)() + getattr(self.root, length)() / 2
                self.assertAlmostEqual(actual, expected, delta=40)

        view = self.lab.view
        view._edit_category("length")
        edit = next(child for child in view.winfo_children() if isinstance(child, tk.Toplevel))
        self.root.update()
        check_center(edit)
        edit.destroy()
        self.lab.validate_config()
        self.root.update()
        check_center(self.lab.diagnostic_window)

    def test_edit_error_expands_to_keep_controls_visible(self):
        self.lab.select_workspace("CONFIGURE")
        view = self.lab.view
        message = "This display label could not be saved. " * 120

        def reject(*_args):
            raise ValueError(message)

        view._name_dialog("Edit Category", "length", "Length", reject)
        self.root.update()
        window = next(child for child in view.winfo_children() if isinstance(child, tk.Toplevel))
        height = window.winfo_height()
        apply = next(button for child in window.winfo_children() for button in child.winfo_children()
                     if button.winfo_class() == "TButton" and button.cget("text") == "Apply")
        apply.invoke()
        self.root.update()
        self.assertGreater(window.winfo_height(), height)
        self.assertLessEqual(apply.winfo_rooty() + apply.winfo_height(), window.winfo_rooty() + window.winfo_height())
        pane = next(child for child in window.winfo_children() if isinstance(child, MessagePane))
        self.assertEqual(pane.message.cget("text"), message)
        self.assertLess(pane.canvas.yview()[1], 1)
        window.destroy()

    def test_recover_reuses_the_single_live_sidebar(self):
        self.lab.select_workspace("CONFIGURE")
        original = self.lab.view.sidebar
        self.lab.working["length"]["label"] = "Edited length"
        with patch("widget_lab.dialogs.confirm", return_value=True):
            self.lab.recover_config()
        self.root.update()

        self.assertEqual(self.lab.working, self.lab.starting_data)
        self.assertEqual(self.lab.sidebar_host.winfo_children(), [original])
        self.assertTrue(original.winfo_ismapped())

    def test_shipped_materials_render_in_live_controls(self):
        body = self.lab.controls.body
        command_flow = next(widget for widget in body.winfo_children() if isinstance(widget, Flow))
        editors = [button for row in body.winfo_children() for button in row.winfo_children()
                   if isinstance(button, EditorButton)]
        self.assertEqual([button.name for button in editors], ["move", "edit", "remove"])
        for button in command_flow.items:
            icon, = button.find_withtag("command_icon")
            self.assertEqual(button.type(icon), "image")
            self.assertEqual(sum(button.type(item) == "image" for item in button.find_all() if item != icon), 2)
            self.assertTrue(any(0 < alpha < 255 for row in _coverage(button.icon) for alpha in row))
        for button in editors:
            self.assertTrue(any(button.type(item) == "image" for item in button.find_all()))

    def test_configure_uses_textures_and_wraps_all_eight_swatches(self):
        self.root.geometry("760x640")
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        for row in view.category_widgets.values():
            action_buttons = sorted((child for child in row.winfo_children() if isinstance(child, EditorButton)),
                                    key=lambda child: child.winfo_x())
            category = next(child for child in row.winfo_children()
                            if isinstance(child, Button) and child.kind == "category")
            self.assertTrue(row.surface.find_withtag("housing_edge"))
            self.assertEqual([child.name for child in action_buttons], ["move", "edit", "remove"])
            self.assertLessEqual(category.winfo_x() + category.winfo_width(), action_buttons[0].winfo_x())
            self.assertLess(action_buttons[-1].winfo_x()+action_buttons[-1].winfo_width(), row.winfo_width())
        sections = [widget for widget in view.page.body.winfo_children()
                    if isinstance(widget, InstrumentPlate)]
        self.assertEqual(len(sections), 4)
        self.assertTrue(all(section.material_tiles for section in sections))
        for section in sections:
            self.assertEqual((section.surface.winfo_x(), section.surface.winfo_y()), (0, 0))
            self.assertEqual(section.surface.winfo_width(), section.winfo_width())
            heading_parent = view.matrix.open_button.master if section is view.matrix.master else section
            heading = next(widget for widget in heading_parent.winfo_children() if isinstance(widget, PlateText))
            self.assertEqual(heading.itemcget("plate_backdrop", "image"),
                             section.surface.itemcget(section.material_tiles[0], "image"))
        swatches = next(widget for widget in sections[0].winfo_children()
                        if isinstance(widget, InstrumentPlate))
        buttons = [widget for widget in swatches.winfo_children() if isinstance(widget, Button)]
        self.assertEqual(len(buttons), 8)
        self.assertEqual(len({button.winfo_y() for button in buttons}), 2)
        for button in buttons:
            self.assertTrue(button.winfo_ismapped() and button.find_withtag("plate_backdrop"))
            self.assertLessEqual(button.winfo_x() + button.winfo_width(), swatches.winfo_width())
            self.assertGreater(button.winfo_width(), button.winfo_height())
            self.assertTrue(button.find_withtag("swatch_cap") and button.find_withtag("swatch_collar"))
            self.assertFalse(any(button.type(item) == "text" for item in button.find_all()))
            self.assertEqual(bool(button.find_withtag("swatch_glow")), button.caption == "Green")
            self.assertEqual(len(button.find_withtag("swatch_cross_rib")), 1)
            uprights = {button.coords(item)[0] for item in button.find_withtag("swatch_upright_rib")}
            self.assertEqual(len(uprights), 2)
            plastic = bytes.fromhex(tint(button.accent, .94 if button.selected else .29)[1:])
            shading = button.find_withtag("swatch_shading")
            self.assertTrue(shading)
            lifts = []
            for item in shading:
                fill = bytes.fromhex(button.itemcget(item, "fill")[1:])
                lift = [lit - base for lit, base in zip(fill, plastic)]
                self.assertTrue(all(0 <= channel <= (84 if button.selected else 23) for channel in lift))
                lifts.append(sum(lift))
            if button.selected:
                self.assertGreater(lifts[len(lifts)//2], max(lifts[0], lifts[-1]))
        self.root.geometry("1150x640")
        self.root.update()
        self.assertEqual(len({button.winfo_y() for button in buttons}), 1)
        pink = buttons[-1]
        pink.event_generate("<ButtonPress-1>", x=10, y=10)
        pink.event_generate("<ButtonRelease-1>", x=10, y=10)
        self.assertEqual(self.lab.working["length"]["color"], "pink")
        self.assertTrue(all(box.material_tiles for box in (*view.unit_boxes.values(), *view.group_boxes.values())))
        self.assertTrue(all(box.surface.find_withtag("housing_edge")
                            for box in (*view.unit_boxes.values(), *view.group_boxes.values())))

    def test_add_buttons_match_the_cards_they_create(self):
        self.root.geometry("1150x740")
        self.lab.working["length"]["groups"].append({
            "id": "short", "label": "Short association", "units": ["ft", "in"],
        })
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        unit = next(iter(view.unit_boxes.values()))
        group = view.group_boxes["short"]
        unit_add = unit.master.items[-1]
        group_add = next(widget for widget in group.master.winfo_children()
                         if isinstance(widget, Button) and widget.caption == "+ Add Association")
        member_flow = next(widget for widget in group.winfo_children()
                           if isinstance(widget, InstrumentPlate) and hasattr(widget, "items"))
        member, member_add = member_flow.items[0], member_flow.items[-1]

        def size(widget):
            return widget.winfo_width(), widget.winfo_height()

        self.assertEqual(size(unit_add), size(unit))
        self.assertEqual(size(member_add), size(member))
        self.assertEqual(size(group_add), size(group))

    def test_associations_separate_cards_and_print_members_on_the_housing(self):
        self.lab.working["length"]["groups"].append({
            "id": "extra", "label": "Extra association", "units": ["ft", "in"],
        })
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        first, second = view.group_boxes.values()
        gap = second.winfo_rooty() - (first.winfo_rooty() + first.winfo_height())
        self.assertGreaterEqual(gap, 16)
        for card in (first, second):
            header, members = [widget for widget in card.winfo_children()
                               if isinstance(widget, InstrumentPlate)]
            self.assertGreaterEqual(members.winfo_rooty() - header.winfo_rooty() - header.winfo_height(), 8)
            unit = members.items[0]
            label = next(widget for widget in unit.winfo_children() if isinstance(widget, PlateText))
            self.assertEqual(unit.cget("bg"), next(iter(view.unit_boxes.values())).cget("bg"))
            self.assertTrue(label.find_withtag("plate_backdrop"))
            self.assertGreater(label.winfo_x(), 3)
            self.assertGreater(label.winfo_y(), 2)

    def test_configure_clips_the_card_texture_to_its_bevel(self):
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        groups = list(view.group_boxes.values())
        members = [item for group in groups for child in group.winfo_children()
                   if hasattr(child, "items") for item in child.items if isinstance(item, InstrumentPlate)]
        cards = [*view.category_widgets.values(), *view.unit_boxes.values(), *groups, *members]
        for card in cards:
            with self.subTest(card=card):
                surface = card.surface
                image = surface._uuc_material_images[card.material_item]
                for x in (0, image.width()-1):
                    for y in (0, image.height()-1):
                        self.assertTrue(image.transparency_get(x, y))
                self.assertFalse(image.transparency_get(image.width()//2, image.height()//2))
                if isinstance(card.master, InstrumentPlate):
                    self.assertTrue(surface.find_withtag("plate_backdrop"))
                else:
                    self.assertEqual(surface.cget("bg"), card.master.cget("bg"))

    def test_unit_edit_selection_switches_the_capsule_before_the_dialog(self):
        self.lab.select_workspace("CONFIGURE")
        self.root.update()
        view = self.lab.view
        first, second, *_ = view.unit_displays
        second_display = view.unit_displays[second]
        edit = next(button for button in view.unit_boxes[first].winfo_children()
                    if isinstance(button, EditorButton) and button.name == "edit")

        def check_lamps(selected):
            lit = []
            for key, display in view.unit_displays.items():
                self.assertEqual(display.itemcget("unit_indicator", "capstyle"), "round")
                x1, y1, x2, y2 = display.coords("unit_indicator")
                self.assertEqual(x1, x2)
                self.assertGreater(y2 - y1, 9)
                if display.itemcget("unit_indicator", "fill") == display.accent:
                    lit.append(key)
            self.assertEqual(lit, [selected])

        check_lamps(first)
        for key, button in ((second, second_display), (first, edit)):
            with patch.object(view, "_name_dialog", side_effect=lambda *_args, **_kw: check_lamps(key)) as dialog:
                button.event_generate("<ButtonPress-1>", x=8, y=8)
                button.event_generate("<ButtonRelease-1>", x=8, y=8)
                dialog.assert_called_once()
            check_lamps(key)

    def test_editor_buttons_use_category_accent_and_moves_clear_on_release(self):
        self.lab.select_workspace("CONFIGURE")
        self.root.focus_force()
        self.root.update()
        view = self.lab.view
        for key, row in view.category_widgets.items():
            accent = ACCENTS[self.lab.working[key]["color"]]
            buttons = [button for button in row.winfo_children() if isinstance(button, EditorButton)]
            for button in buttons:
                self.assertEqual(button.accent, accent)
                button.event_generate("<ButtonPress-1>", x=8, y=8)
                self.assertEqual(button.itemcget("button_bevel", "outline"), accent)
                self.assertEqual(button.itemcget("editor_icon", "fill"), accent)
                if button.name == "move":
                    button.event_generate("<B1-Motion>", x=8, y=-60, rootx=0, rooty=0)
                # Release outside the original widget to cancel a move or click.
                button.event_generate("<ButtonRelease-1>", x=8, y=-60, rootx=0, rooty=0)
                self.assertEqual(button.itemcget("editor_icon", "fill"), TEXT)
                self.assertNotEqual(button.itemcget("button_bevel", "outline"), accent)
                self.assertIsNone(button.grab_current())
        self.root.update()
        for row in view.category_widgets.values():
            move = next(button for button in row.winfo_children()
                        if isinstance(button, EditorButton) and button.name == "move")
            self.assertNotEqual(move.itemcget("button_bevel", "outline"), move.accent)
