"""Application lifecycle checks on a real Tk instance and isolated config files."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from configuration import rename_category, rename_group, rename_unit
from integrity import Diagnostic
from main import APP_ROOT, HELP_URL, App
from storage import loads
from ui.dialogs import MessagePane


class AppTests(unittest.TestCase):
    def instantiate(self, raw):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        config = directory / "config"
        config.mkdir()
        (config / "config_full.json").write_bytes(b"this file must not be loaded or changed")
        if raw is not None:
            (config / "config.json").write_bytes(raw)
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk desktop unavailable: {error}")
        root.withdraw()
        self.addCleanup(root.destroy)
        app = App(root, directory)
        root.update_idletasks()
        return app, config

    def test_configuration_edits_publish_only_on_save(self):
        shipped = (APP_ROOT / "config" / "config.json").read_bytes()
        app, config = self.instantiate(shipped)
        self.assertEqual(app.workspace, "CONVERT")
        original = app.active["length"]["label"]
        app.select_workspace("CONFIGURE")
        app.working["length"]["label"] = "Length changed in working copy"
        app.select_workspace("CONVERT")
        self.assertEqual(app.active["length"]["label"], original)
        self.assertEqual(loads((config / "config.json").read_bytes())["length"]["label"], original)
        app.select_workspace("CONFIGURE")
        self.assertTrue(app.save_config())
        self.assertEqual(app.active["length"]["label"], "Length changed in working copy")
        self.assertEqual((config / "config_full.json").read_bytes(),
                         b"this file must not be loaded or changed")

    def test_startup_damage_keeps_conversion_disabled_without_backup(self):
        app, config = self.instantiate(b'{"damaged":')
        self.assertFalse(app.can_operate)
        self.assertEqual(app.workspace, "CONFIGURE")
        app.select_workspace("DISTRIBUTE")
        self.assertEqual(app.workspace, "CONFIGURE")
        with patch("main.dialogs.show_message"):
            app.recover_config()
        self.assertEqual((config / "config.json").read_bytes(), b'{"damaged":')

    def test_invalid_matrix_cannot_be_saved(self):
        shipped = (APP_ROOT / "config" / "config.json").read_bytes()
        app, config = self.instantiate(shipped)
        app.select_workspace("CONFIGURE")
        app.working["length"]["matrix"][0][1] = None
        self.assertFalse(app.save_config())
        self.assertEqual((config / "config.json").read_bytes(), shipped)

    def test_file_menu_opens_project_help_and_uses_the_normal_close_flow(self):
        app, _ = self.instantiate((APP_ROOT / "config" / "config.json").read_bytes())
        menu = app.file_menu
        self.assertEqual([menu.entrycget(index, "label") for index in (0, 1)], ["Help", "Exit"])
        with patch("main.webbrowser.open_new_tab", return_value=True) as browser:
            menu.invoke(0)
        browser.assert_called_once_with(HELP_URL)
        app.working["length"]["label"] = "Unsaved length"
        with patch("main.dialogs.confirm_close", return_value=None) as close:
            menu.invoke(1)
        close.assert_called_once()
        self.assertTrue(app.root.winfo_exists())

    def test_validation_report_keeps_buttons_visible_with_long_findings(self):
        app, _ = self.instantiate((APP_ROOT / "config" / "config.json").read_bytes())
        app.root.deiconify()
        app.root.update()
        message = "The reported conversion is inconsistent with the alternate path. " * 80
        app._report("Validation report", [Diagnostic("error", message, category="length")] * 15)
        app.root.update()
        window = app.diagnostic_window
        detail = next(child for child in window.winfo_children() if isinstance(child, MessagePane))
        self.assertIn(message, detail.message.cget("text"))
        self.assertLess(detail.canvas.yview()[1], 1)
        detail.canvas.yview_moveto(1)
        self.assertEqual(detail.canvas.yview()[1], 1)
        buttons = [child for pane in window.winfo_children() for child in pane.winfo_children()
                   if child.winfo_class() == "TButton"]
        self.assertEqual({child.cget("text") for child in buttons}, {"Close", "Go to issue"})
        for button in buttons:
            self.assertTrue(button.winfo_ismapped())
            self.assertLessEqual(button.winfo_rooty() + button.winfo_height(),
                                 window.winfo_rooty() + window.winfo_height())

    def test_saved_ids_follow_active_selection(self):
        shipped = (APP_ROOT / "config" / "config.json").read_bytes()
        app, _ = self.instantiate(shipped)
        app.view._select_source(2)
        app.select_workspace("DISTRIBUTE")
        app.select_workspace("CONFIGURE")
        self.assertEqual(app.selection[True], ("length", "mixed"))
        self.assertEqual(app.convert_source, ("length", "ft"))
        rename_category(app.working, "length", "distance", "Distance")
        app.record_category_rename("length", "distance")
        rename_group(app.working["distance"], "mixed", "custom", "Custom")
        app.record_group_rename("distance", "mixed", "custom")
        rename_unit(app.working["distance"], "ft", "foot", "Foot")
        app.record_unit_rename("distance", "ft", "foot")
        self.assertEqual(app.selection[True], ("length", "mixed"))
        self.assertTrue(app.save_config())
        self.assertEqual(app.selection[True], ("distance", "custom"))
        app.select_workspace("CONVERT")
        self.assertEqual(app.view.units[app.view.source]["id"], "foot")

    def test_compact_tabs_leave_sidebar_at_top(self):
        shipped = (APP_ROOT / "config" / "config.json").read_bytes()
        app, _ = self.instantiate(shipped)
        app.root.deiconify()
        app.root.geometry("1250x650")
        app.root.update()
        for mode in ("CONVERT", "DISTRIBUTE", "CONFIGURE", "CONVERT"):
            app.select_workspace(mode)
            app.root.update()
            tab = app.tabs[mode]
            sidebar = app.view.sidebar if mode == "CONFIGURE" else app.view.nav
            self.assertEqual(sidebar.master, app.sidebar_host)
            self.assertEqual(sum(child.winfo_ismapped() for child in app.sidebar_host.winfo_children()), 1)
            heading = app.sidebar_heading.master
            rail = tab.master
            self.assertEqual(heading.winfo_rooty(), rail.winfo_rooty())
            self.assertEqual(heading.winfo_height(), rail.winfo_height())
            self.assertEqual(tab.itemcget("plate_backdrop", "image"),
                             rail.surface.itemcget(rail.material_item, "image"))
            self.assertEqual(tab.coords("plate_backdrop"),
                             [rail.surface.winfo_x() - tab.winfo_x(),
                              rail.surface.winfo_y() - tab.winfo_y()])
            self.assertEqual(sidebar.winfo_rooty(), app.body.winfo_rooty() + 1)
            self.assertEqual(app.sidebar_heading.cget("text"),
                             "ASSOCIATIONS" if mode == "DISTRIBUTE" else "CATEGORIES")
            self.assertLess(sidebar.winfo_rootx() + sidebar.winfo_width(), tab.winfo_rootx())
            self.assertLess(tab.winfo_width(), 160)

    def test_modifier_key_events_follow_the_transfer_panels(self):
        shipped = (APP_ROOT / "config" / "config.json").read_bytes()
        app, _ = self.instantiate(shipped)
        app.select_workspace("DISTRIBUTE")
        transitions = (
            ("Control_R", tk.EventType.KeyPress, "fractional"),
            ("Shift_L", tk.EventType.KeyPress, "incremental"),
            ("Control_R", tk.EventType.KeyRelease, "whole"),
            ("Shift_L", tk.EventType.KeyRelease, "all"),
        )
        for key, event_type, mode in transitions:
            with self.subTest(key=key, event_type=event_type):
                app._modifier(SimpleNamespace(keysym=key, type=event_type))
                self.assertEqual(app.transfer_mode(), mode)
                self.assertEqual(app.view.mode, mode)
                self.assertEqual([key for key, card in app.view.mode_deck.cards.items() if card.active], [mode])


if __name__ == "__main__":
    unittest.main()
