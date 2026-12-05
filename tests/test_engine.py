from decimal import Decimal
from fractions import Fraction
import random
import unittest

from conversion import (
    ConversionError, DomainError, convert_row, evaluate, proportional_factor,
    validate_cell,
)
from distribution import MODES, association_scales, transfer
from numeric import NumericError, format_number, parse_number


class NumericTests(unittest.TestCase):
    def test_complete_inputs(self):
        cases = {
            "1 234 567.89": "1234567.89",
            "-2.5": "-2.5",
            "4.5E15": "4.5e15",
            "1e-10": "1e-10",
            "+.5": ".5",
            "  2 000.  ": "2000",
            "1.00000000000000000000000000000000001": "1.00000000000000000000000000000000001",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_number(text), Decimal(expected))

    def test_invalid_inputs(self):
        for text in (
            "", "-", "1e-", "NaN", "Infinity", "1 23", "1  234", "1\t000",
            "2e 9", "1 + 2", "1e1001", "1" * 257,
        ):
            with self.subTest(text=text), self.assertRaises(NumericError):
                parse_number(text)

    def test_display_and_thresholds(self):
        cases = {
            "1234567.123456789": "1 234 567.12345679",
            "-12345.1": "-12 345.1",
            "1.5000": "1.5",
            "-0.00": "0",
            "1.23e-10": "1.23e-10",
            "1.234567891e14": "1.23456789e14",
            "999999999999.999999999": "1e12",
            "9.9999999999e-9": "0.00000001",
            "1.000000005": "1",
            "1.000000015": "1.00000002",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(format_number(Decimal(text)), expected)
        self.assertEqual(format_number(Fraction(1, 3)), "0.33333333")


class ConversionTests(unittest.TestCase):
    def test_formulas_and_numeric_literals(self):
        self.assertEqual(evaluate("x * 9 / 5 + 32", Decimal(-40)), -40)
        self.assertEqual(evaluate("(x - 32) * 5 / 9", Decimal(32)), 0)
        self.assertEqual(evaluate("100 / x", Decimal(25)), 4)
        precise = "1.00000000000000000000000000000000001"
        self.assertEqual(evaluate(f"x * {precise}", Decimal(1)), Decimal(precise))
        self.assertEqual(evaluate("x * 1e300", Decimal("1e-300")), 1)
        self.assertEqual(evaluate("x ** (-2)", Decimal(2)), Decimal(".25"))
        self.assertEqual(evaluate("x ** .5", Decimal(4)), 2)

    def test_unsafe_or_malformed_formulas(self):
        for formula in (
            True, float("inf"), None, "1", "x.real", "x[0]", "x % 3", "x // 3",
            "x + y", "x + 1_000", "__import__('os')", "x()", "(x,1)",
            "x # comment", "x + ", "x+" * 50 + "x",
        ):
            with self.subTest(formula=formula), self.assertRaises(ConversionError):
                validate_cell(formula)

    def test_domain_errors(self):
        for expression, value in (
            ("100 / x", "0"), ("x ** .5", "-1"), ("x ** 1001", "2"),
            ("x ** 1000", "100"), ("x * 1e-600", "1e-600"), ("x ** -1", "0"),
        ):
            with self.subTest(expression=expression), self.assertRaises(DomainError):
                evaluate(expression, Decimal(value))

    def test_proportionality_proof(self):
        accepted = [
            (Decimal("0.3048"), Fraction(381, 1250)),
            ("x / 3", Fraction(1, 3)),
            ("(x + 4) * 2 - 8", Fraction(2)),
            ("x * (10 ** -3)", Fraction(1, 1000)),
            ("(2 * x) ** 1 / 3", Fraction(2, 3)),
        ]
        for formula, factor in accepted:
            with self.subTest(formula=formula):
                self.assertEqual(proportional_factor(formula), factor)
        for formula in (0, -1, "x + 1", "1 / x", "x / x", "x ** 2", "x*(x-x+x)", "x/0"):
            with self.subTest(formula=formula):
                self.assertIsNone(proportional_factor(formula))

    def test_direct_row_and_failure(self):
        category = {
            "matrix": [[1, 100, "x / .3048"], [Decimal(".01"), 1, "x / 30.48"], [0, 0, 1]],
        }
        value = Decimal("1.00000000000000000000000000001")
        actual = convert_row(category, 0, value)
        self.assertEqual(actual[0], value)
        self.assertEqual(actual[1], Decimal("100.000000000000000000000000001"))
        self.assertEqual(actual[2], evaluate("x / .3048", value))
        with self.assertRaises(DomainError):
            convert_row({"matrix": [[1, 2, "1 / x"]]}, 0, Decimal(0))


class DistributionTests(unittest.TestCase):
    def test_foot_inch_examples(self):
        forward = [(0, 30), (Fraction(1, 2), 24), (Fraction(3, 2), 12), (2, 6)]
        reverse = [(0, Fraction(5, 2)), (6, 2), (18, 1), (24, Fraction(1, 2))]
        for mode, right, left in zip(MODES, forward, reverse):
            self.assertEqual(transfer(Decimal("2.5"), 0, 12, mode), right)
            self.assertEqual(transfer(30, 0, Fraction(1, 12), mode), left)

    def test_signed_offsets_and_fixed_direction(self):
        self.assertEqual(transfer(Decimal("-2.5"), 0, 12, "whole"), (Fraction(-1, 2), -24))
        self.assertEqual(transfer(Decimal("-0.5"), 8, 12, "fractional"), (0, 2))
        self.assertEqual(transfer(Decimal("-1"), 10, 12, "all"), (0, -2))
        self.assertEqual(transfer(0, 0, 12, "incremental"), (-1, 12))
        first = transfer(Decimal("0.7"), 0, 12, "incremental")
        self.assertEqual(first, (Fraction(-3, 10), 12))
        self.assertEqual(transfer(*first, 12, "incremental"), (Fraction(-13, 10), 24))
        self.assertEqual(transfer(4, Decimal("-0.2"), Fraction(1, 12), "incremental"), (-8, Fraction(4, 5)))

    def test_association_uses_one_quantity_reference(self):
        category = {
            "units": [{"id": "in"}, {"id": "ft"}, {"id": "yd"}],
            "matrix": [
                [1, Decimal(".08333333333333"), "x / 36"],
                [12, 1, "x / 3"],
                [36, 3, 1],
            ],
        }
        scales = association_scales(category, ["in", "yd", "ft"])
        self.assertEqual(scales, {"in": Fraction(1, 36), "yd": 1, "ft": Fraction(1, 3)})
        self.assertEqual(transfer(24, 0, scales["in"] / scales["ft"], "whole"), (0, 2))

    def test_exact_conservation_with_non_integer_ratios(self):
        rng = random.Random(1204)
        for _ in range(80):
            factor = Fraction(rng.randrange(1, 20), rng.randrange(1, 20))
            source = Fraction(rng.randrange(-30, 31), rng.randrange(1, 11))
            destination = Fraction(rng.randrange(-30, 31), rng.randrange(1, 11))
            for mode in MODES:
                remaining, resulting = transfer(source, destination, factor, mode)
                self.assertEqual(remaining * factor + resulting, source * factor + destination)


if __name__ == "__main__":
    unittest.main()
