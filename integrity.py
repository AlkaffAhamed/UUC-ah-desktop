"""Validate configuration structure, conversion integrity, and recovery candidates."""

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import product

from configuration import ACCENTS, proportional_close
from conversion import ConversionError, DomainError, evaluate, linear_factor, validate_cell


SAMPLES = tuple(map(Decimal, ("0", "1", "-1", "0.0001", "-0.0001", "1000", "-1000", "17.25", "-17.25")))
MAX_SAMPLED_PATHS_PER_CATEGORY = 2048
MAX_CANDIDATE_PATHS_PER_CATEGORY = 32768


@dataclass(frozen=True)
class Diagnostic:
    severity: str
    message: str
    category: str | None = None
    unit: str | None = None
    group: str | None = None
    cell: tuple[int, int] | None = None

    @property
    def location(self):
        parts = [self.category or "Configuration"]
        if self.unit is not None:
            parts.append(f"unit {self.unit}")
        if self.group is not None:
            parts.append(f"association {self.group}")
        if self.cell is not None:
            parts.append(f"cell {self.cell[0] + 1}, {self.cell[1] + 1}")
        return " / ".join(parts)


def has_errors(issues):
    return any(issue.severity == "error" for issue in issues)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _shape(matrix, size):
    return isinstance(matrix, list) and len(matrix) == size and all(
        isinstance(row, list) and len(row) == size for row in matrix
    )


def _decimal_close(left, right):
    with localcontext() as context:
        context.prec = 50
        return abs(left - right) <= max(
            Decimal("1e-20"), max(abs(left), abs(right)) * Decimal("1e-10"),
        )


def _unit_ids(records, report, *, group=False):
    ids = []
    for index, item in enumerate(records):
        kind = "Association" if group else "Unit"
        if not isinstance(item, dict):
            report(f"{kind} #{index + 1} must be an object.")
            ids.append(None)
            continue
        current = item.get("id")
        target = {"group" if group else "unit": current} if _text(current) else {}
        if not _text(current):
            report(f"{kind} #{index + 1} needs a non-empty ID.")
        elif current in ids:
            report(f"Duplicate {kind.lower()} ID {current!r}.", **target)
        if not _text(item.get("label")):
            report(f"{kind} #{index + 1} needs a non-empty display label.", **target)
        ids.append(current if _text(current) else None)
    return ids


def _validate_matrix(matrix, ids, report):
    size = len(ids)
    if not _shape(matrix, size):
        report(f"The matrix must have {size} rows and {size} columns in unit order.")
        return None
    factors = [[None] * size for _ in ids]
    valid_cells = set()
    for row, col in product(range(size), repeat=2):
        cell = matrix[row][col]
        try:
            if row == col and (isinstance(cell, (str, bool)) or cell != 1):
                raise ConversionError("The diagonal must be the number 1.")
            if cell is None:
                raise ConversionError("Enter a missing conversion factor or expression.")
            validate_cell(cell)
            factor = linear_factor(cell)
            if factor == 0:
                raise ConversionError("A zero relationship cannot round-trip.")
        except ConversionError as error:
            report(str(error), cell=(row, col))
        else:
            factors[row][col] = factor
            valid_cells.add((row, col))
    _check_consistency(matrix, ids, factors, valid_cells, report)
    return factors


def _check_consistency(matrix, ids, factors, valid, report):
    size = len(ids)
    paths = 0
    skipped = 0
    # Complete linear matrices have the same consistency condition for all
    # paths as checking each relationship through a single common reference.
    linear = all(factors[row][col] is not None for row, col in valid)
    # Cache direct samples per cell. A domain failure is local to its sample.
    sample_cache = {}

    def sampled(row, col):
        if (row, col) not in sample_cache:
            values = {}
            for sample in SAMPLES:
                try:
                    values[sample] = evaluate(matrix[row][col], sample)
                except DomainError:
                    continue
            sample_cache[row, col] = values
        return sample_cache[row, col]

    for row, col in sorted(valid):
        if row == col or factors[row][col] is not None:
            continue
        if not sampled(row, col):
            report("Expression has no valid values in the validation sample set.", cell=(row, col))

    def compare(row, via, col):
        nonlocal paths, skipped
        if any(edge not in valid for edge in ((row, via), (via, col), (row, col))):
            return True
        a, b, direct = factors[row][via], factors[via][col], factors[row][col]
        if a is not None and b is not None and direct is not None:
            if proportional_close(a * b, direct):
                return True
            detail = ""
        else:
            if paths >= MAX_SAMPLED_PATHS_PER_CATEGORY:
                skipped += 1
                return True
            paths += 1
            count = 0
            intermediate = sampled(row, via)
            for value, expected in sampled(row, col).items():
                if value not in intermediate:
                    continue
                try:
                    actual = evaluate(matrix[via][col], intermediate[value])
                except DomainError:
                    continue
                count += 1
                if not _decimal_close(actual, expected):
                    detail = f" at x = {value}"
                    break
            else:
                if count < 2:
                    report(
                        f"Insufficient shared-domain samples through {ids[via]!r} ({count} of {len(SAMPLES)}).",
                        severity="warning", cell=(row, col),
                    )
                return True
        if row == col:
            report(f"Conversions with {ids[via]!r} do not round-trip{detail}.", cell=(row, via))
        else:
            report(f"Direct and indirect conversion through {ids[via]!r} disagree{detail}.", cell=(row, col))
        return False

    for row in range(size):
        for via in range(size):
            if row != via:
                compare(row, via, row)
    if linear and len(valid) == size * size:
        for row, col in sorted(valid):
            if 0 not in (row, col) and row != col:
                compare(row, 0, col)
    else:
        candidates = 0
        for row, col in sorted(valid):
            if row == col:
                continue
            for via in range(size):
                if via in (row, col):
                    continue
                if candidates >= MAX_CANDIDATE_PATHS_PER_CATEGORY:
                    break
                candidates += 1
                if not compare(row, via, col):
                    break
            if candidates >= MAX_CANDIDATE_PATHS_PER_CATEGORY:
                report(
                    f"Checked up to {candidates} transitive path candidates. "
                    "Further paths were not checked and coverage is incomplete.",
                    severity="warning",
                )
                break
    if skipped:
        report(
            f"Sampled {paths} expression paths; {skipped} additional expression paths exceeded "
            "the validation limit. Coverage is incomplete.",
            severity="warning",
        )


def _validate_groups(groups, ids, factors, report):
    if not isinstance(groups, list):
        report("Associations must be an ordered list.")
        return
    group_ids = _unit_ids(groups, report, group=True)
    for group, group_id in zip(groups, group_ids):
        if not isinstance(group, dict):
            continue
        refs = group.get("units")
        if not isinstance(refs, list):
            report("Association members must be an ordered list.", group=group_id)
            continue
        if len(refs) < 2:
            report("An association needs at least two units.", group=group_id)
        indices = []
        for ref in refs:
            if not _text(ref) or ref not in ids:
                report(f"Unknown association member {ref!r}.", group=group_id)
                continue
            index = ids.index(ref)
            if index in indices:
                report(f"Duplicate association member {ref!r}.", group=group_id)
            else:
                indices.append(index)
        if factors is not None:
            for row, col in product(indices, repeat=2):
                factor = factors[row][col]
                if row != col and (factor is None or factor <= 0):
                    report(
                        f"Association conversion {ids[row]!r} to {ids[col]!r} must be positive proportional.",
                        group=group_id, cell=(row, col),
                    )


def validate(config):
    """Return structured diagnostics without changing the working configuration."""
    if not isinstance(config, dict):
        return [Diagnostic("error", "The configuration must be an object keyed by category ID.")]
    issues = []
    for key, category in config.items():
        def report(message, *, severity="error", unit=None, group=None, cell=None):
            issues.append(Diagnostic(severity, message, str(key), unit, group, cell))

        if not _text(key):
            report("The category needs a non-empty ID.")
        if not isinstance(category, dict):
            report("The category must be an object.")
            continue
        if not _text(category.get("label")):
            report("The category needs a non-empty display label.")
        if category.get("color") not in ACCENTS:
            report("Select one of the eight category colours.")
        units = category.get("units")
        if not isinstance(units, list) or not units:
            report("A saved category must contain at least one unit in an ordered list.")
            continue
        ids = _unit_ids(units, report)
        factors = _validate_matrix(category.get("matrix"), ids, report)
        _validate_groups(category.get("groups", []), ids, factors, report)
    return issues


@dataclass(frozen=True)
class RecoveryPlan:
    candidate: dict
    changes: list[str]
    source: str
    diagnostics: list[Diagnostic]
    whole: bool = False


def _partial_category(category, backup, issues):
    """Repair identifiable metadata or matrix cells while preserving local edits."""
    if not isinstance(category, dict):
        return None
    units = category.get("units")
    if not isinstance(units, list):
        return None
    candidate = deepcopy(category)
    descriptions = []
    if category.get("color") not in ACCENTS:
        before = category.get("color")
        accent = ACCENTS[0] if "color" not in category else backup["color"]
        candidate["color"] = accent
        descriptions.append(f"Colour: {before!r} → {accent!r}.")
    if not _text(category.get("label")):
        before = category.get("label")
        candidate["label"] = backup["label"]
        descriptions.append(f"Label: {before!r} → {backup['label']!r}.")
    if not has_errors(validate({"candidate": candidate})):
        return candidate, descriptions
    if not _shape(candidate.get("matrix"), len(units)):
        return None
    # Descriptive differences may signal that an ID was reused for a different
    # unit. For cell repair, require matching IDs and labels at both endpoints.
    backup_index = {(unit["id"], unit["label"]): i for i, unit in enumerate(backup["units"])}
    targets = set()
    for issue in issues:
        if issue.cell is None:
            continue
        row, col = issue.cell
        try:
            validate_cell(category["matrix"][row][col])
        except ConversionError:
            targets.add((row, col))
        if row == col and category["matrix"][row][col] != 1:
            targets.add((row, col))
    suspects = {issue.cell for issue in issues if issue.cell is not None}

    def replacement(row, col):
        left, right = units[row], units[col]
        if any(not isinstance(unit, dict) or not _text(unit.get("id")) or not _text(unit.get("label"))
               for unit in (left, right)):
            return None
        old_row = backup_index.get((left["id"], left["label"]))
        old_col = backup_index.get((right["id"], right["label"]))
        if old_row is None or old_col is None:
            return None
        return left["id"], right["id"], backup["matrix"][old_row][old_col]

    for row, col in sorted(targets):
        result = replacement(row, col)
        if result is None:
            return None
        left, right, after = result
        before = candidate["matrix"][row][col]
        candidate["matrix"][row][col] = after
        descriptions.append(f"{left} → {right}: {before!r} → {after!r}.")
    if targets and not has_errors(validate({"candidate": candidate})):
        return candidate, descriptions

    # A syntactically valid but inconsistent cell can be repaired if exactly
    # one targeted change restores consistency in the existing configuration.
    possible = []
    for row, col in sorted(suspects - targets):
        result = replacement(row, col)
        before = candidate["matrix"][row][col]
        if result is not None and result[2] != before:
            possible.append((row, col, before, *result))
    if len(possible) > 12:
        return None
    successful = []
    for row, col, before, left, right, after in possible:
        candidate["matrix"][row][col] = after
        if not has_errors(validate({"candidate": candidate})):
            successful.append((row, col, after, f"{left} → {right}: {before!r} → {after!r}."))
        candidate["matrix"][row][col] = before
    if len(successful) == 1:
        row, col, after, description = successful[0]
        candidate["matrix"][row][col] = after
        return candidate, [*descriptions, description]
    return None


def migration_plan(working):
    """Offer the documented first-preset migration for otherwise healthy data."""
    if not isinstance(working, dict):
        return None
    candidate = deepcopy(working)
    changes = []
    for key, category in candidate.items():
        if isinstance(category, dict) and "color" not in category:
            category["color"] = ACCENTS[0]
            changes.append(f"{key}: add the {ACCENTS[0]} accent.")
    diagnostics = validate(candidate)
    if not changes or has_errors(diagnostics):
        return None
    return RecoveryPlan(candidate, changes, "First-preset colour migration", diagnostics)


def plan_recovery(working, backup, source="Last-good backup", *, whole=False):
    """Build a preview from validated data, preserving healthy categories."""
    if not isinstance(backup, dict) or has_errors(validate(backup)):
        return None
    if whole:
        candidate = deepcopy(backup)
        removed = [str(key) for key in working if key not in candidate] if isinstance(working, dict) else []
        changes = [
            "Replace the complete working configuration.",
            "Restore categories: " + (", ".join(candidate) or "(empty configuration)"),
        ]
        if removed:
            changes.append("Remove working categories: " + ", ".join(removed))
        return RecoveryPlan(candidate, changes, source, validate(candidate), whole=True)
    if not isinstance(working, dict):
        return None
    errors = defaultdict(list)
    for issue in validate(working):
        if issue.severity == "error":
            errors[issue.category].append(issue)
    candidate = deepcopy(working)
    changes = []
    for key, issues in errors.items():
        if key not in working or key not in backup:
            continue
        partial = _partial_category(working[key], backup[key], issues)
        if partial and not has_errors(validate({key: partial[0]})):
            candidate[key], category_changes = partial
            changes.extend(f"{key}: {change}" for change in category_changes)
        else:
            before = working[key]
            unit_count = len(before["units"]) if isinstance(before, dict) and isinstance(before.get("units"), list) else 0
            candidate[key] = deepcopy(backup[key])
            changes.append(f"{key}: replace damaged category from the backup "
                           f"({unit_count} working units → {len(candidate[key]['units'])} backup units).")
    if not changes:
        return None
    healthy = [key for key in working if key not in errors]
    if healthy:
        changes.append("Preserve healthy categories: " + ", ".join(healthy))
    diagnostics = validate(candidate)
    if has_errors(diagnostics):
        return None
    return RecoveryPlan(candidate, changes, source, diagnostics)
