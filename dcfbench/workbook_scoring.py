"""Compare recalculated workbook cells with named numeric and undefined targets."""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping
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


def _unavailable_codes(value: Collection[str] | None) -> frozenset[str]:
    """Validate the error codes a caller has reviewed for one output."""
    if value is None:
        return frozenset()
    if isinstance(value, (str, bytes)):
        raise ValueError('Allowed unavailable codes must be a collection of strings')
    codes = frozenset(value)
    if any(not isinstance(code, str) or len(code) < 2 or not code.startswith('#') for code in codes):
        raise ValueError('Allowed unavailable codes must be nonempty spreadsheet error strings')
    return codes


def compare_value(actual: object, expected: Decimal | None, *, unit: str,
                  input_field: bool = False, tolerances=None,
                  allowed_unavailable_codes: Collection[str] | None = None) -> dict:
    """Keep explicit unavailable states separate from missing or broken formulas.

    Custom text can express a valid financial state, but requires a semantic
    review. It is never accepted merely because a cell contains some text.
    """
    if expected is None:
        allowed = _unavailable_codes(allowed_unavailable_codes)
        if isinstance(actual, str) and actual in allowed:
            return dict(passed=True, state='unavailable', requires_review=False,
                        reason='explicit_unavailable')
        if isinstance(actual, str) and actual.startswith('#'):
            return dict(passed=False, state='unavailable', requires_review=True,
                        reason='unavailable_code_requires_review')
        if isinstance(actual, str) and actual.strip():
            return dict(passed=False, state='unavailable', requires_review=True,
                        reason='unavailable_text_requires_review')
        return dict(passed=False, state='unavailable', requires_review=False,
                    reason='unavailable_state_not_verified')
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
                         tolerances=None,
                         allowed_unavailable_codes: Mapping[str, Collection[str]] | None = None) -> dict:
    # Normal loading permits efficient random access to candidate-selected
    # locations. This function never edits or saves the workbook.
    if allowed_unavailable_codes is None:
        allowed_codes = {}
    else:
        if not isinstance(allowed_unavailable_codes, Mapping):
            raise ValueError('Allowed unavailable codes must be a field-to-codes mapping')
        unknown = set(allowed_unavailable_codes) - set(outputs)
        if unknown:
            raise ValueError(f'Allowed unavailable codes name unknown outputs: {sorted(unknown)}')
        allowed_codes = {field: _unavailable_codes(codes)
                         for field, codes in allowed_unavailable_codes.items()}
        invalid_expected = {field for field in allowed_codes if outputs[field] is not None}
        if invalid_expected:
            raise ValueError('Allowed unavailable codes require an unavailable output expectation')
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
                                               input_field=group == 'inputs', tolerances=tolerances,
                                               allowed_unavailable_codes=allowed_codes.get(field))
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
