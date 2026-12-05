from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from configuration import (
    ModelError, add_category, add_group, add_member, add_unit, delete_unit,
    member_disabled_reason, rename_category, rename_unit, reorder_categories, reorder_units,
)
from integrity import has_errors, migration_plan, plan_recovery, validate
import storage


ROOT = Path(__file__).resolve().parents[1]


def fixture():
    return storage.loads("""{
      "length": {
        "label": "Length", "color": "green",
        "units": [{"id":"m","label":"Metre"},{"id":"cm","label":"Centimetre"},
                  {"id":"ft","label":"Foot"},{"id":"in","label":"Inch"}],
        "matrix": [[1,100,"x * 1250 / 381","x * 5000 / 127"],
                   [0.01,1,"x * 25 / 762","x * 50 / 127"],
                   [0.3048,30.48,1,12],[0.0254,2.54,"x / 12",1]],
        "groups": [{"id":"mixed","label":"Mixed length","units":["m","ft","cm","in"]}]
      },
      "temperature": {
        "label":"Temperature", "color":"orange",
        "units":[{"id":"C","label":"Celsius"},{"id":"F","label":"Fahrenheit"}],
        "matrix":[[1,"x * 9 / 5 + 32"],["(x - 32) * 5 / 9",1]],
        "groups":[]
      }
    }""")


class ConfigurationTests(unittest.TestCase):
    def test_rename_reorder_and_delete_are_reference_safe(self):
        config = fixture()
        model = config["length"]
        original = deepcopy(model)
        permitted = list(config)
        self.assertEqual(rename_category(config, "length", "dist", "Distance"), "dist")
        self.assertEqual(list(config), ["dist", *permitted[1:]])
        model = config["dist"]
        rename_unit(model, "ft", "feet", "Foot")
        self.assertFalse(any("ft" in group["units"] for group in model["groups"]))
        self.assertTrue(any("feet" in group["units"] for group in model["groups"]))
        before = deepcopy(model)
        reorder_units(model, 1, 3)
        self.assertEqual(model["matrix"], [[original["matrix"][i][j] for j in (0, 2, 3, 1)] for i in (0, 2, 3, 1)])
        self.assertEqual(model["groups"], before["groups"])
        delete_unit(model, "feet")
        self.assertFalse(any("feet" in group["units"] for group in model["groups"]))
        self.assertEqual(len(model["matrix"]), 3)
        reorder_categories(config, 0, len(config) - 1)
        self.assertEqual(list(config)[-1], "dist")

    def test_working_drafts_and_eligibility(self):
        config = fixture()
        new = add_category(config)
        draft = config[new]
        unit = add_unit(draft)
        another = add_unit(draft)
        self.assertEqual(draft["matrix"], [[1, None], [None, 1]])
        group = add_group(draft)
        add_member(draft, group, unit)
        with self.assertRaises(ModelError):
            add_member(draft, group, another)
        draft["matrix"][0][1] = 3
        draft["matrix"][1][0] = "x / 3"
        add_member(draft, group, another)
        self.assertIn("Already", member_disabled_reason(draft, group, another))
        self.assertFalse(has_errors(validate(config)))

    def test_both_bundled_datasets_validate(self):
        for name in ("config.json", "config_full.json"):
            with self.subTest(name=name):
                catalog = storage.loads((ROOT / "config" / name).read_bytes())
                self.assertEqual(validate(catalog), [])

    def test_non_mutating_validation_identifies_missing_bad_and_inconsistent_cells(self):
        config = fixture()
        matrix = config["length"]["matrix"]
        matrix[0][1] = 700
        matrix[1][2] = None
        matrix[2][3] = True
        before = deepcopy(config)
        issues = validate(config)
        self.assertTrue(has_errors(issues))
        self.assertEqual(config, before)
        cells = {issue.cell for issue in issues if issue.category == "length"}
        self.assertLessEqual({(0, 1), (1, 2), (2, 3)}, cells)

    def test_recovery_uses_ids_after_unit_reordering(self):
        original = fixture()
        working = deepcopy(original)
        reorder_units(working["length"], 0, 2)
        category = working["length"]
        old_factor = category["matrix"][0][2]
        category["matrix"][0][2] = None
        category["label"] = "My length"
        working["temperature"]["label"] = "My temperature"
        plan = plan_recovery(working, original)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.candidate["length"]["matrix"][0][2], old_factor)
        self.assertEqual(plan.candidate["length"]["label"], "My length")
        self.assertEqual(plan.candidate["temperature"], working["temperature"])
        self.assertIsNone(working["length"]["matrix"][0][2])
        self.assertIn("Preserve healthy categories", "\n".join(plan.changes))

    def test_recovery_repairs_single_inconsistent_numeric_factor(self):
        original = fixture()
        working = deepcopy(original)
        working["length"]["matrix"][2][3] = 17
        working["length"]["label"] = "Keep the locally edited label"
        plan = plan_recovery(working, original)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.candidate["length"]["matrix"], original["length"]["matrix"])
        self.assertEqual(plan.candidate["length"]["label"], working["length"]["label"])

    def test_colour_migration_is_explicit(self):
        working = fixture()
        del working["length"]["color"]
        plan = migration_plan(working)
        self.assertEqual(plan.candidate["length"]["color"], "red")
        self.assertNotIn("color", working["length"])


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = storage.ConfigStore(directory.name)
        self.store.path.parent.mkdir()
        self.source = storage.dumps(fixture())
        self.store.path.write_bytes(self.source)

    def test_order_and_decimal_literals_preserved(self):
        data = storage.loads(self.source)
        factor = Decimal("1.012345678901234567890123456789")
        data["length"]["matrix"][0][1] = factor
        decoded = storage.loads(storage.dumps(data))
        self.assertEqual(list(decoded), list(data))
        self.assertEqual(decoded["length"]["matrix"][0][1], factor)
        self.assertIsInstance(decoded["length"]["matrix"][0][1], Decimal)

    def test_standalone_package_seeds_one_library_and_preserves_edits(self):
        root = self.store.path.parent.parent
        installed = storage.ConfigStore.for_executable(root / "app" / "UUC-ah.exe", root / "profile")
        self.assertEqual(installed.path, root / "profile" / "config" / "config.json")
        installed.seed_library(self.store.path)
        self.assertEqual(installed.path.read_bytes(), self.source)

        edited = storage.loads(self.source)
        edited["length"]["label"] = "Edited Length"
        edited_bytes = storage.dumps(edited)
        installed.path.write_bytes(edited_bytes)
        installed.seed_library(self.store.path)
        self.assertEqual(installed.path.read_bytes(), edited_bytes)
        self.assertEqual(installed.load().active, edited)
        self.assertEqual(list(installed.path.parent.iterdir()), [installed.path])

        installed.path.unlink()
        installed.seed_library(self.store.path)
        self.assertFalse(installed.path.exists())
        self.assertEqual(installed.recover_sources()[0][1], edited)

    def test_portable_package_recovers_old_backups_and_writes_to_its_profile(self):
        root = self.store.path.parent.parent
        portable = root / "portable"
        profile = root / "profile"
        legacy = storage.ConfigStore(portable)
        legacy.backup_dir.mkdir(parents=True)
        legacy.lastgood.write_bytes(self.source)

        installed = storage.ConfigStore.for_executable(portable / "UUC-ah.exe", profile)
        self.assertEqual(installed.path, legacy.path)
        self.assertTrue(installed.backup_dir.is_relative_to(profile))
        installed.seed_library(self.store.path)
        self.assertFalse(installed.path.exists())
        self.assertEqual(installed.load().active, storage.loads(self.source))

        edited = storage.loads(self.source)
        edited["length"]["label"] = "Portable Length"
        installed.save(edited)
        self.assertEqual(installed.load().active, edited)
        self.assertEqual(installed.lastgood.read_bytes(), storage.dumps(edited))
        self.assertEqual(legacy.lastgood.read_bytes(), self.source)
        self.assertEqual(list(legacy.backup_dir.iterdir()), [legacy.lastgood])

    def test_duplicate_and_nonfinite_keys_are_rejected(self):
        with self.assertRaisesRegex(storage.StorageError, "Duplicate"):
            storage.loads(b'{"a": {"x": 1, "x": 2}}')
        with self.assertRaisesRegex(storage.StorageError, "Nonfinite"):
            storage.loads(b'{"a": Infinity}')

    def test_save_snapshots_previous_and_never_opens_alternate(self):
        alternate = self.store.path.with_name("config_full.json")
        alternate.write_bytes(b"Unrelated file contents")
        loaded = self.store.load()
        working = loaded.working
        working["length"]["label"] = "Saved length"
        result = self.store.save(working)
        self.assertNotEqual(loaded.active["length"]["label"], working["length"]["label"])
        self.assertEqual(result.active, working)
        self.assertEqual(alternate.read_bytes(), b"Unrelated file contents")
        backups = self.store.recover_sources()
        self.assertEqual(backups[0][1], working)
        self.assertEqual(backups[1][1], loaded.active)

    def test_corrupt_original_preserved_until_explicit_save(self):
        self.store.load()
        bad = self.source[:-3] + b',"broken": {'
        self.store.path.write_bytes(bad)
        loaded = self.store.load()
        self.assertTrue(loaded.damaged)
        self.assertTrue(loaded.partial)
        self.assertTrue(loaded.working)
        self.assertIsNotNone(loaded.active)
        self.assertEqual(self.store.path.read_bytes(), bad)
        plan = plan_recovery(loaded.working, loaded.active, whole=True)
        self.assertTrue(plan.whole)
        self.store.save(plan.candidate)
        archived = list(self.store.backup_dir.glob("config.damaged-*.json"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0].read_bytes(), bad)

    def test_legacy_lime_load_and_recovery_preserve_original_bytes(self):
        legacy = fixture()
        legacy["length"]["color"] = "lime"
        original = storage.dumps(legacy)
        self.store.path.write_bytes(original)

        loaded = self.store.load()
        self.assertFalse(loaded.damaged)
        self.assertEqual(loaded.active["length"]["color"], "pink")
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertEqual(self.store.lastgood.read_bytes(), original)

        bad = original[:-3] + b',"broken": {'
        self.store.path.write_bytes(bad)
        recovered = self.store.load()
        self.assertTrue(recovered.damaged)
        self.assertEqual(recovered.working["length"]["color"], "pink")
        self.assertEqual(recovered.active["length"]["color"], "pink")
        self.assertEqual(self.store.path.read_bytes(), bad)
        self.assertEqual(self.store.lastgood.read_bytes(), original)

        self.store.save(recovered.active)
        self.assertEqual(storage.loads(self.store.path.read_bytes())["length"]["color"], "pink")
        self.assertEqual(list(self.store.backup_dir.glob("config.damaged-*.json"))[0].read_bytes(), bad)

    def test_legacy_lime_active_is_archived_as_valid_on_explicit_save(self):
        legacy = fixture()
        legacy["length"]["color"] = "lime"
        original = storage.dumps(legacy)
        self.store.path.write_bytes(original)
        working = self.store.load().working
        self.store.save(working)
        archive, = self.store.backup_dir.glob("config.previous-*.json")
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual(self.store.recover_sources()[-1][1]["length"]["color"], "pink")

    def test_invalid_save_and_atomic_replace_failure_leave_active_intact(self):
        working = self.store.load().working
        working["length"]["matrix"][0][1] = None
        with self.assertRaises(storage.StorageError):
            self.store.save(working)
        self.assertEqual(self.store.path.read_bytes(), self.source)
        working = fixture()
        working["length"]["label"] = "New label"
        replace = storage.os.replace

        def fail_active(src, dst):
            if Path(dst) == self.store.path:
                raise OSError("Simulated storage failure")
            replace(src, dst)

        with patch.object(storage.os, "replace", side_effect=fail_active):
            with self.assertRaisesRegex(storage.StorageError, "Simulated storage failure"):
                self.store.save(working)
        self.assertEqual(self.store.path.read_bytes(), self.source)

    def test_external_changes_require_explicit_overwrite(self):
        working = self.store.load().working
        data = self.source + b"\n"
        self.store.path.write_bytes(data)
        with self.assertRaises(storage.ExternalChangeError):
            self.store.save(working)
        self.assertEqual(self.store.path.read_bytes(), data)
        self.assertEqual(self.store.save(working, overwrite=True).active, working)


if __name__ == "__main__":
    unittest.main()
