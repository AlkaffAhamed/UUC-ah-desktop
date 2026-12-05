"""Ordered editable configuration model and entity operations."""

from fractions import Fraction

from conversion import ConversionError, proportional_factor, validate_cell
from numeric import parse_number


ACCENTS = ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink")
RELATIVE_TOLERANCE = Fraction(1, 10**10)


class ModelError(ValueError):
    """An editing operation was rejected before modifying the model."""


def _identity(id_, label, existing, old=None):
    if not isinstance(id_, str) or not id_.strip():
        raise ModelError("Enter a non-empty ID.")
    if not isinstance(label, str) or not label.strip():
        raise ModelError("Enter a non-empty label.")
    if id_ != old and id_ in existing:
        raise ModelError(f"The ID {id_!r} is already in use.")
    return {"id": id_, "label": label}


def _default_identity(kind, existing):
    index = 1
    while f"new_{kind}_{index}" in existing:
        index += 1
    return _identity(f"new_{kind}_{index}", f"New {kind.title()} {index}", existing)


def _ids(records):
    return [record["id"] for record in records]


def _record_index(records, id_):
    try:
        return _ids(records).index(id_)
    except ValueError as error:
        raise ModelError(f"The ID {id_!r} was not found.") from error


def _reordered(items, source, destination):
    if not 0 <= source < len(items) or not 0 <= destination < len(items):
        raise ModelError("The insertion position is out of range.")
    order = list(items)
    order.insert(destination, order.pop(source))
    return order


def add_category(config):
    record = _default_identity("category", config)
    config[record["id"]] = {
        "label": record["label"], "color": ACCENTS[0],
        "units": [], "matrix": [], "groups": [],
    }
    return record["id"]


def _category(config, id_):
    if id_ not in config:
        raise ModelError(f"The category {id_!r} was not found.")
    return config[id_]


def rename_category(config, id_, new_id, label):
    category = _category(config, id_)
    _identity(new_id, label, config, id_)
    updated = {
        (new_id if key == id_ else key): ({**category, "label": label} if key == id_ else value)
        for key, value in config.items()
    }
    config.clear()
    config.update(updated)
    return new_id


def delete_category(config, id_):
    _category(config, id_)
    del config[id_]


def reorder_categories(config, source, destination):
    ordered = _reordered(config.items(), source, destination)
    config.clear()
    config.update(ordered)


def _unit_permutation(category, order):
    units, matrix = category["units"], category["matrix"]
    return {
        "units": [units[index] for index in order],
        "matrix": [[matrix[row][col] for col in order] for row in order],
    }


def add_unit(category):
    units, matrix = category["units"], category["matrix"]
    record = _default_identity("unit", _ids(units))
    expanded = [row + [None] for row in matrix] + [[None] * len(units) + [1]]
    category.update(units=[*units, record], matrix=expanded)
    return record["id"]


def rename_unit(category, id_, new_id, label):
    units = category["units"]
    index = _record_index(units, id_)
    record = _identity(new_id, label, _ids(units), id_)
    updated_units = units.copy()
    updated_units[index] = {**units[index], **record}
    groups = [
        {**group, "units": [new_id if member == id_ else member for member in group["units"]]}
        for group in category.get("groups", [])
    ]
    category.update(units=updated_units, groups=groups)
    return new_id


def delete_unit(category, id_):
    index = _record_index(category["units"], id_)
    remaining = [i for i in range(len(category["units"])) if i != index]
    groups = [
        {**group, "units": [member for member in group["units"] if member != id_]}
        for group in category.get("groups", [])
    ]
    category.update(_unit_permutation(category, remaining), groups=groups)


def reorder_units(category, source, destination):
    order = _reordered(range(len(category["units"])), source, destination)
    category.update(_unit_permutation(category, order))


def add_group(category):
    groups = category.get("groups", [])
    record = _default_identity("association", _ids(groups))
    category["groups"] = [*groups, {**record, "units": []}]
    return record["id"]


def rename_group(category, id_, new_id, label):
    groups = category.get("groups", [])
    index = _record_index(groups, id_)
    record = _identity(new_id, label, _ids(groups), id_)
    groups[index] = {**groups[index], **record}
    return new_id


def delete_group(category, id_):
    groups = category.get("groups", [])
    del groups[_record_index(groups, id_)]


def reorder_groups(category, source, destination):
    category["groups"] = _reordered(category.get("groups", []), source, destination)


def _group(category, group_id):
    groups = category.get("groups", [])
    return groups[_record_index(groups, group_id)]


def proportional_close(left, right):
    """Compare factors relatively, including physically small relationships."""
    return abs(left - right) <= RELATIVE_TOLERANCE * max(abs(left), abs(right))


def member_disabled_reason(category, group_id, unit_id):
    group = _group(category, group_id)
    ids = _ids(category["units"])
    if unit_id not in ids:
        return "This unit is missing from the category."
    if unit_id in group["units"]:
        return "Already associated."
    matrix = category["matrix"]
    candidate = ids.index(unit_id)
    for member in group["units"]:
        if member not in ids:
            return f"Remove the missing member {member!r} before adding units."
        index = ids.index(member)
        forward = proportional_factor(matrix[candidate][index])
        inverse = proportional_factor(matrix[index][candidate])
        if forward is None or inverse is None:
            return f"Requires a positive proportional conversion both ways with {member!r}."
        if not proportional_close(forward * inverse, 1):
            return f"The conversions with {member!r} do not round-trip."
    for left in group["units"]:
        for right in group["units"]:
            i, j = ids.index(left), ids.index(right)
            a = proportional_factor(matrix[i][candidate])
            b = proportional_factor(matrix[candidate][j])
            direct = proportional_factor(matrix[i][j])
            if a is None or b is None or direct is None or not proportional_close(a * b, direct):
                return f"Conversion paths through this unit disagree for {left!r} and {right!r}."
    return None


def add_member(category, group_id, unit_id):
    reason = member_disabled_reason(category, group_id, unit_id)
    if reason:
        raise ModelError(reason)
    _group(category, group_id)["units"].append(unit_id)


def remove_member(category, group_id, unit_id):
    members = _group(category, group_id)["units"]
    if unit_id not in members:
        raise ModelError(f"The unit {unit_id!r} is not in this association.")
    members.remove(unit_id)


def reorder_members(category, group_id, source, destination):
    group = _group(category, group_id)
    group["units"] = _reordered(group["units"], source, destination)


def parse_cell(text):
    value = text.strip()
    if not value:
        return None
    try:
        value = parse_number(value)
    except ValueError:
        pass
    try:
        validate_cell(value)
    except ConversionError as error:
        raise ModelError(str(error)) from error
    return value
