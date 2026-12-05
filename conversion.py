"""Safe conversion cells and direct row evaluation."""

import ast
from decimal import Decimal, DecimalException, DivisionByZero, InvalidOperation, localcontext
from fractions import Fraction
from functools import lru_cache
import operator
import re

from numeric import NumericError, WORK_CONTEXT, as_decimal, checked_decimal, parse_number

MAX_EXPRESSION_LENGTH = 512
MAX_EXPRESSION_DEPTH = 32
MAX_POWER = 1000
MAX_RATIONAL_BITS = 8192
_CHARACTERS = re.compile(r"[0-9eEx+*/().\- \t]+")
_OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow,
}


class ConversionError(ValueError):
    """An invalid conversion relationship."""


class DomainError(ConversionError):
    """A relationship has no supported result for the given quantity."""


def _parse_node(source, node, depth):
    if depth > MAX_EXPRESSION_DEPTH:
        raise ConversionError("Formula is nested too deeply.")
    if isinstance(node, ast.Name) and node.id == "x":
        return ("x",)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = parse_number(source[node.col_offset:node.end_col_offset])
        return ("literal", value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operation = "negative" if isinstance(node.op, ast.USub) else "positive"
        return (operation, _parse_node(source, node.operand, depth + 1))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        return (
            _OPERATORS[type(node.op)],
            _parse_node(source, node.left, depth + 1),
            _parse_node(source, node.right, depth + 1),
        )
    raise ConversionError("Use only x, decimal numbers, parentheses and + - * / **.")


@lru_cache(maxsize=512)
def _parse(source):
    if len(source) > MAX_EXPRESSION_LENGTH:
        raise ConversionError("Formula is too long.")
    source = source.strip()
    if not _CHARACTERS.fullmatch(source):
        raise ConversionError("Use only x, decimal numbers, parentheses and + - * / **.")
    try:
        tree = ast.parse(source, mode="eval")
        if not any(isinstance(node, ast.Name) and node.id == "x" for node in ast.walk(tree)):
            raise ConversionError("A formula has to contain x.")
        return _parse_node(source, tree.body, 0)
    except SyntaxError as error:
        raise ConversionError("Enter a complete formula.") from error
    except NumericError as error:
        raise ConversionError(str(error)) from error


def _numeric_cell(cell):
    if not isinstance(cell, (int, Decimal)) or isinstance(cell, bool):
        raise ConversionError("Enter a numerical multiplier or a formula using x.")
    try:
        return as_decimal(cell)
    except NumericError as error:
        raise ConversionError(str(error)) from error


def validate_cell(cell):
    """Validate cell syntax and type without assuming a particular input domain."""
    if isinstance(cell, str):
        _parse(cell)
    else:
        _numeric_cell(cell)


def _decimal_expression(node, value):
    operation, *arguments = node
    if operation == "x":
        return value
    if operation == "literal":
        return arguments[0]
    left = _decimal_expression(arguments[0], value)
    if operation == "positive":
        return left
    if operation == "negative":
        return left.copy_negate()
    right = _decimal_expression(arguments[1], value)
    if operation is operator.pow and right.copy_abs() > MAX_POWER:
        raise DomainError(f"Power exponent must be between -{MAX_POWER} and {MAX_POWER}.")
    if operation is operator.truediv and not right:
        raise DomainError("Division by zero for this input.")
    return checked_decimal(operation(left, right))


def evaluate(cell, x):
    """Evaluate one numeric multiplier or a restricted formula."""
    expression = _parse(cell) if isinstance(cell, str) else None
    factor = None if expression else _numeric_cell(cell)
    try:
        with localcontext(WORK_CONTEXT):
            value = as_decimal(x)
            if expression is None:
                return checked_decimal(factor * value)
            return checked_decimal(_decimal_expression(expression, value))
    except DivisionByZero as error:
        raise DomainError("Division by zero for this input.") from error
    except InvalidOperation as error:
        raise DomainError("Formula is undefined for this input.") from error
    except (DecimalException, NumericError) as error:
        raise DomainError("Result is outside the supported numerical range.") from error


def _bounded(value):
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_RATIONAL_BITS:
        raise ArithmeticError("Proportionality proof exceeds the rational size limit.")
    return value


def _affine(node):
    """Prove a form a*x + b, using exact coefficients and conservative rules."""
    operation, *arguments = node
    if operation == "x":
        return Fraction(1), Fraction(0)
    if operation == "literal":
        return Fraction(0), _bounded(Fraction(arguments[0]))
    a, b = _affine(arguments[0])
    if operation == "positive":
        return a, b
    if operation == "negative":
        return -a, -b
    c, d = _affine(arguments[1])
    if operation in (operator.add, operator.sub):
        return _bounded(operation(a, c)), _bounded(operation(b, d))
    if operation is operator.mul and not (a and c):
        return _bounded(a * d + b * c), _bounded(b * d)
    if operation is operator.truediv and not c and d:
        return _bounded(a / d), _bounded(b / d)
    if operation is operator.pow and not c:
        if d == 1:
            return a, b
        if not a and d.denominator == 1 and abs(d) <= MAX_POWER:
            exponent = d.numerator
            bits = max(b.numerator.bit_length(), b.denominator.bit_length())
            if bits * abs(exponent) <= MAX_RATIONAL_BITS and (b or exponent > 0):
                return Fraction(0), _bounded(b ** exponent)
    raise ArithmeticError("Expression is not provably affine.")


def linear_factor(cell):
    """Return the exact factor of a provably offset-free linear expression."""
    try:
        if isinstance(cell, str):
            slope, intercept = _affine(_parse(cell))
            return None if intercept else slope
        return _bounded(Fraction(_numeric_cell(cell)))
    except (ArithmeticError, ConversionError):
        return None


def proportional_factor(cell):
    """Return a positive exact factor, or None if the relationship is ineligible."""
    factor = linear_factor(cell)
    return factor if factor is not None and factor > 0 else None


def convert_row(category, source_index, value):
    """Calculate all result fields before allowing caller state to change."""
    return [
        as_decimal(value) if index == source_index else evaluate(cell, value)
        for index, cell in enumerate(category["matrix"][source_index])
    ]
