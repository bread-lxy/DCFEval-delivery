"""Compare recalculated workbook cells with named numeric and undefined targets."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

from .workbook_bindings import WorkbookBindings

DEFAULT_TOLERANCES = {
    'EUR million': (Decimal('1e-6'), Decimal('1e-8')),
    'EUR per share': (Decimal('1e-8'), Decimal('1e-8')),
    'decimal fraction': (Decimal('1e-10'), Decimal('1e-10')),
    'individual shares': (Decimal(0), Decimal(0)),
}


def compare_value(actual: object, expected: Decimal | None, *, unit: str,
                  input_field: bool = False, tolerances=None) -> dict:
    """Keep explicit unavailable states separate from missing or broken formulas.

    Custom text can express a valid financial state, but requires a semantic
    review. It is never accepted merely because a cell contains some text.
    """
    if expected is None:
        accepted = actual in ('#N/A', '#NUM!')
        needs_review = isinstance(actual, str) and not actual.startswith('#') and bool(actual.strip())
        return dict(passed=accepted, state='unavailable', requires_review=needs_review,
                    reason='explicit_unavailable' if accepted else 'unavailable_state_not_verified')
    if isinstance(actual, bool) or not isinstance(actual, (int, float, Decimal)):
        return dict(passed=False, state='numeric', requires_review=False, reason='numeric_value_required')
    try:
        number = Decimal(str(actual))
    except (InvalidOperation, ValueError):
        number = Decimal('NaN')
    if not number.is_finite():
        return dict(passed=False, state='numeric', requires_review=False, reason='finite_number_required')
    if input_field:
        # Given inputs can be represented by equivalent formulas. Allow only
        # floating-point representation error, not revised financial inputs.
        tolerance = max(Decimal('1e-12'), abs(expected) * Decimal('1e-13'))
    else:
        absolute, relative = (DEFAULT_TOLERANCES if tolerances is None else tolerances)[unit]
        tolerance = absolute + relative * max(abs(number), abs(expected))
    difference = abs(number - expected)
    return dict(passed=difference <= tolerance, state='numeric', requires_review=False,
                absolute_difference=str(difference), tolerance=str(tolerance))


def score_bound_workbook(path: Path, bindings: WorkbookBindings, *,
                         inputs: dict[str, Decimal | None],
                         outputs: dict[str, Decimal | None], output_units: dict[str, str],
                         tolerances=None) -> dict:
    # Normal loading permits efficient random access to candidate-selected
    # locations. This function never edits or saves the workbook.
    workbook = openpyxl.load_workbook(path, read_only=False, data_only=True)
    checks = []
    try:
        for group, expected_values, locations in (('inputs', inputs, bindings.inputs),
                                                  ('outputs', outputs, bindings.outputs)):
            for field, expected in expected_values.items():
                binding = locations[field]
                cell = binding.read(workbook)
                # A deliberately removed input is a blank, while an undefined
                # financial output must explicitly signal its unavailable state.
                if group == 'inputs' and expected is None:
                    comparison = dict(passed=cell.value is None, state='missing_input', requires_review=False)
                else:
                    comparison = compare_value(cell.value, expected,
                                               unit=output_units.get(field, 'EUR million'),
                                               input_field=group == 'inputs', tolerances=tolerances)
                checks.append(dict(group=group, field=field, sheet=binding.sheet, cell=binding.cell,
                                   actual=cell.value, expected=None if expected is None else str(expected),
                                   **comparison))
    finally:
        workbook.close()
    counts = Counter((check['group'], check['passed']) for check in checks)
    definite_failures = sum(not check['passed'] and not check['requires_review'] for check in checks)
    pending = sum(check['requires_review'] for check in checks)
    return dict(passed=all(check['passed'] for check in checks),
                requires_review=pending > 0, definite_failure_count=definite_failures,
                pending_review_count=pending,
                assessment='failed' if definite_failures else ('needs_review' if pending else 'passed'),
                groups={group: {'total': len(expected), 'passed': counts[group, True]}
                        for group, expected in (('inputs', inputs), ('outputs', outputs))}, checks=checks)
