"""Signed, quantity-conserving transfers between compatible units."""

from decimal import Decimal, DecimalException
from fractions import Fraction

from conversion import MAX_RATIONAL_BITS, proportional_factor
from numeric import NumericError, as_decimal

MODES = ("all", "whole", "incremental", "fractional")


def _exact(value):
    if not isinstance(value, Fraction):
        value = Fraction(as_decimal(value))
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_RATIONAL_BITS:
        raise NumericError("Transfer exceeds the supported numerical precision.")
    return value


def association_scales(category, unit_ids):
    """Return each unit's exact size in one shared largest-reference unit.

    Using a single reference keeps repeated transfers coherent even when the
    validated JSON stores separately rounded factors in its directed cells.
    """
    ids = [unit["id"] for unit in category["units"]]
    if len(unit_ids) < 2 or len(unit_ids) != len(set(unit_ids)):
        raise ValueError("An association needs at least two distinct units.")
    try:
        indices = [ids.index(unit_id) for unit_id in unit_ids]
    except ValueError as error:
        raise ValueError("The association refers to an unknown unit.") from error
    matrix = category["matrix"]
    factors = {}
    for source in indices:
        for destination in indices:
            factor = proportional_factor(matrix[source][destination])
            if factor is None:
                raise ValueError("Every association conversion must be positive and proportional.")
            factors[source, destination] = factor
    largest = min(indices, key=lambda index: factors[indices[0], index])
    return {
        unit_id: 1 / factors[largest, index]
        for unit_id, index in zip(unit_ids, indices)
    }


def transfer(source, destination, source_to_dest_factor, mode):
    """Return the new source and destination values as exact fractions.

    A larger-unit step moves the same physical quantity in either arrow
    direction. All, Whole and Fractional move the source's signed quantity.
    Incremental follows the arrow even at zero or with a negative source.
    """
    if mode not in MODES:
        raise ValueError(f"Unknown transfer mode: {mode}")
    source = _exact(source)
    destination = _exact(destination)
    factor = _exact(source_to_dest_factor)
    if factor <= 0:
        raise ValueError("A transfer needs a positive proportional factor.")

    source_step = max(Fraction(1), 1 / factor)
    if mode == "incremental":
        amount = source_step
    elif mode == "all":
        amount = source
    else:
        magnitude = abs(source)
        whole = (magnitude // source_step) * source_step
        part = whole if mode == "whole" else magnitude - whole
        amount = -part if source < 0 else part

    result = _exact(source - amount), _exact(destination + amount * factor)
    try:
        for quantity in result:
            as_decimal(quantity)
    except DecimalException as error:
        raise NumericError("Transfer result is outside the supported numerical range.") from error
    return result
