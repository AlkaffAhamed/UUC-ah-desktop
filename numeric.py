"""Quantity input, working precision and presentation."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext
from fractions import Fraction
import re

PRECISION = 50
MAX_INPUT_DIGITS = 256
MAX_ADJUSTED_EXPONENT = 1000
WORK_CONTEXT = Context(
    prec=PRECISION, rounding=ROUND_HALF_EVEN,
    Emin=-MAX_ADJUSTED_EXPONENT, Emax=MAX_ADJUSTED_EXPONENT,
)
WORK_CONTEXT.traps[Underflow] = True

_INTEGER = r"(?:[0-9]+|[0-9]{1,3}(?: [0-9]{3})+)"
_NUMBER = re.compile(
    rf"[+-]?(?:{_INTEGER}(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]+))?",
    re.ASCII,
)
_DISPLAY_QUANTUM = Decimal("1e-8")
_SCIENTIFIC_HIGH = Decimal("1e12")


class NumericError(ValueError):
    """A user-editable numerical quantity is invalid or out of range."""


def checked_decimal(value):
    """Require a finite Decimal within the supported working range."""
    if not value.is_finite():
        raise NumericError("Enter a finite number.")
    if not value.is_zero() and abs(value.adjusted()) > MAX_ADJUSTED_EXPONENT:
        raise NumericError("Number is outside the supported magnitude range.")
    # Decimal permits extremely small exponents even on zero, but converting
    # such values to ratios or formatting the full expansion can be costly.
    return Decimal(0) if value.is_zero() else value


def parse_number(text):
    """Parse a complete decimal input, including valid space digit grouping."""
    text = text.strip()
    if len(text) > MAX_INPUT_DIGITS * 2:
        raise NumericError("Number is too long.")
    match = _NUMBER.fullmatch(text)
    if match is None:
        raise NumericError("Enter a number, such as 1 234.5 or 2e-6.")
    compact = text.replace(" ", "")
    mantissa = re.split("[eE]", compact, maxsplit=1)[0]
    if sum(ch.isdecimal() for ch in mantissa) > MAX_INPUT_DIGITS:
        raise NumericError(f"Use at most {MAX_INPUT_DIGITS} digits.")
    exponent = match.group(1)
    if exponent is not None and abs(int(exponent)) > MAX_ADJUSTED_EXPONENT:
        raise NumericError(f"Use an exponent between -{MAX_ADJUSTED_EXPONENT} and {MAX_ADJUSTED_EXPONENT}.")
    return checked_decimal(Decimal(compact))


def as_decimal(value):
    if isinstance(value, Decimal):
        return checked_decimal(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return checked_decimal(Decimal(value))
    if isinstance(value, Fraction):
        with localcontext(WORK_CONTEXT):
            return checked_decimal(Decimal(value.numerator) / Decimal(value.denominator))
    raise NumericError("Expected a decimal number.")


def _decimal_text(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_number(value):
    """Format a quantity without changing the caller's full-precision value."""
    value = as_decimal(value)
    if value.is_zero():
        return "0"

    magnitude = value.copy_abs()
    with localcontext(WORK_CONTEXT) as context:
        # Allow rounding at the upper bound to normalize a mantissa of 10.
        context.Emax += 1
        if magnitude < _DISPLAY_QUANTUM or magnitude >= _SCIENTIFIC_HIGH:
            exponent = magnitude.adjusted()
            mantissa = value.scaleb(-exponent).quantize(_DISPLAY_QUANTUM)
            if mantissa.copy_abs() == 10:
                mantissa /= 10
                exponent += 1
            if exponent != -8 or magnitude >= _SCIENTIFIC_HIGH:
                return f"{_decimal_text(mantissa)}e{exponent}"
        rounded = value.quantize(_DISPLAY_QUANTUM)
        if rounded.copy_abs() >= _SCIENTIFIC_HIGH:
            return f"{'-' if rounded.is_signed() else ''}1e12"
        integer, dot, decimal = _decimal_text(rounded).partition(".")
        grouped = f"{int(integer):,}".replace(",", " ")
        return grouped + dot + decimal
