"""Checks against published unit definitions and the shipped JSON shape."""

import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from conversion import evaluate, proportional_factor
from integrity import validate
from storage import loads


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(__file__).resolve().parents[1] / "config"
        cls.dry = loads((directory / "config.json").read_bytes())
        cls.full = loads((directory / "config_full.json").read_bytes())

    def test_shipped_libraries(self):
        # The alternate library is the shipped reference even after a local swap.
        for catalog in (self.dry, self.full):
            with self.subTest(categories=len(catalog)):
                self.assertEqual(validate(catalog), [])
        self.assertNotIn("time", self.full)

    def cell(self, category, source, target):
        block = self.full[category]
        indices = {unit["id"]: index for index, unit in enumerate(block["units"])}
        return block["matrix"][indices[source]][indices[target]]

    def test_independent_linear_values(self):
        # NIST SP 811 footnotes, Handbook 44, BIPM SI Brochure, and IAU B2.
        cases = {
            ("length", "ft", "m"): "0.3048",
            ("length", "in", "ft"): "1/12",
            ("length", "au", "m"): "149597870700",
            ("mass", "lb", "kg"): "0.45359237",
            ("volume", "gal_US", "L"): "3.785411784",
            ("volume", "gal_UK", "L"): "4.54609",
            ("energy", "Btu_IT", "J"): "1055.05585262",
            ("energy", "eV", "J"): "1.602176634e-19",
            ("pressure", "atm", "Pa"): "101325",
            ("data_storage", "MiB", "B"): "1048576",
            ("data_storage", "MB", "B"): "1000000",
        }
        for keys, expected in cases.items():
            with self.subTest(keys=keys):
                self.assertEqual(proportional_factor(self.cell(*keys)), Fraction(expected))

    def test_affine_and_reciprocal_values(self):
        self.assertEqual(evaluate(self.cell("temperature", "C", "F"), 100), Decimal(212))
        self.assertEqual(evaluate(self.cell("temperature", "F", "C"), -40), Decimal(-40))
        self.assertEqual(evaluate(self.cell("fuel_economy", "km_L", "L_100km"), 10), Decimal(10))
        self.assertAlmostEqual(evaluate(self.cell("fuel_economy", "mpg_US", "L_100km"), 30),
                               Decimal("7.840486111111111111"), places=18)
