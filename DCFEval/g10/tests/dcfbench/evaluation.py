"""Combine native workbook observations with caller-supplied numeric targets.

No financial reference calculation, candidate code import, or reward-file write.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import json
import math
from pathlib import Path
import re
from typing import TYPE_CHECKING, Mapping

from openpyxl.worksheet.cell_range import CellRange

from .native_workbook import SubmissionError, inspect_submission, recalculate_submission
from .workbook_scoring import compare_value

if TYPE_CHECKING:
    from .task_interface import OutputField


@dataclass(frozen=True, slots=True)
class EvaluationScenario:
    id: str
    input_overrides: Mapping[str, Decimal]
    expected_inputs: Mapping[str, Decimal]
    expected_outputs: Mapping[str, Decimal]


def _finite(values: Mapping[str, Decimal], name: str) -> dict[str, Decimal]:
    if not isinstance(values, Mapping):
        raise ValueError(f"{name} must be a mapping")
    result = dict(values)
    if any(not isinstance(key, str) or not key for key in result):
        raise ValueError(f"{name} requires nonempty field names")
    if any(not isinstance(value, Decimal) or not value.is_finite() for value in result.values()):
        raise ValueError(f"{name} requires finite Decimal values")
    return result


def _double(value: Decimal) -> float:
    number = float(value)
    if not math.isfinite(number) or (value != 0 and number == 0):
        raise ValueError("Input cannot be represented as a finite non-underflowed spreadsheet number")
    return number


def _contract(fields, scenarios, deadline):
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline) or deadline <= 0:
        raise ValueError("per_scenario_deadline must be finite and positive")
    fields, scenarios = tuple(fields), tuple(scenarios)
    if not fields or not scenarios:
        raise ValueError("At least one output and a baseline scenario are required")
    ids, locations = set(), set()
    for item in fields:
        if not isinstance(item.field_id, str) or not item.field_id or item.field_id in ids:
            raise ValueError("Output field IDs must be nonempty and unique")
        ids.add(item.field_id)
        if not isinstance(item.unit, str) or not item.unit:
            raise ValueError("Each output requires its unit")
        _finite({"absolute": item.absolute_tolerance, "relative": item.relative_tolerance}, "tolerances")
        if item.absolute_tolerance < 0 or item.relative_tolerance < 0:
            raise ValueError("Output tolerances must be nonnegative")
        region = CellRange(item.cell)
        if (region.title is not None or any(value is None for value in region.bounds)
                or region.min_row != region.max_row or region.min_col != region.max_col
                or region.max_col > 16384 or region.max_row > 1048576):
            raise ValueError("Output locations must be individual XLSX cells")
        if not isinstance(item.sheet, str) or not item.sheet or len(item.sheet) > 31 or any(c in item.sheet for c in "[]:*?/\\"):
            raise ValueError("Invalid output worksheet name")
        location = (item.sheet.casefold(), region.coord)
        if location in locations:
            raise ValueError("Trusted output locations must be unique")
        locations.add(location)
    normalized, seen = [], set()
    base = _finite(scenarios[0].expected_inputs, "baseline expected_inputs")
    if not base or scenarios[0].input_overrides:
        raise ValueError("The first scenario must be the unmodified baseline with complete inputs")
    for value in base.values():
        _double(value)
    for item in scenarios:
        if not isinstance(item.id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", item.id) or item.id in seen:
            raise ValueError("Scenario IDs must be unique safe directory names")
        seen.add(item.id)
        inputs = _finite(item.expected_inputs, "expected_inputs")
        outputs = _finite(item.expected_outputs, "expected_outputs")
        edits = _finite(item.input_overrides, "input_overrides")
        if set(inputs) != set(base) or set(outputs) != ids or not set(edits) <= set(base):
            raise ValueError("Scenario input/output fields differ from the complete contract")
        for name, value in inputs.items():
            _double(value)
            if value != edits.get(name, base[name]):
                raise ValueError("Scenario expected inputs must equal baseline plus its declared overrides")
        normalized.append(EvaluationScenario(item.id, edits, inputs, outputs))
    return fields, tuple(normalized)


def _safe(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_safe(item) for item in value]
    return value


def _compare(observation: Mapping, expected: Decimal, *, unit: str, input_field=False, tolerances=None):
    number = observation.get("value")
    valid_type = observation.get("type") in {"VALUE", "FORMULA"}
    valid_formula_result = observation.get("type") != "FORMULA" or observation.get("formula_result_type") == 1
    if observation.get("state") != "number" or observation.get("error_code") != 0 or not valid_type or not valid_formula_result:
        return {"passed": False, "state": "numeric", "requires_review": False, "reason": "finite_numeric_cell_required"}
    return compare_value(number, expected, unit=unit, input_field=input_field, tolerances=tolerances)


def score_submission(
    xlsx: Path, bindings: Path | Mapping, fixed_outputs: tuple[OutputField, ...],
    scenarios: tuple[EvaluationScenario, ...], output_dir: Path,
    per_scenario_deadline: float = 60.0,
) -> dict:
    """Inspect once, recalculate fresh copies, and record complete-task success.

    Invalid private contracts raise ValueError before candidate evaluation.
    Candidate and engine failures are returned as separately classified records.
    """
    fields, planned = _contract(fixed_outputs, scenarios, per_scenario_deadline)
    directory = Path(output_dir).absolute()
    if directory.exists() or directory.is_symlink() or not directory.parent.is_dir() or any(p.is_symlink() for p in directory.parents):
        raise ValueError("Evaluation requires a new directory under an existing trusted parent")
    directory.mkdir()
    records = [{"id": item.id, "status": "not_run", "passed": False, "native_started": False, "failure_categories": [], "checks": [],
                "input_overrides": item.input_overrides, "expected_inputs": item.expected_inputs,
                "expected_outputs": item.expected_outputs} for item in planned]
    result = {"version": 1, "assessment": "not_passed", "binary_complete_task": 0,
              "per_scenario_deadline": per_scenario_deadline, "scenarios": records,
              "output_contract": [{name: getattr(item, name) for name in
                                   ("field_id", "label", "sheet", "cell", "unit", "absolute_tolerance", "relative_tolerance")} for item in fields],
              "failure_categories": [], "interpretation": "Field checks and scenarios are observations within one task, not independent task samples."}

    def finish():
        result["passed"] = all(item["passed"] for item in records)
        result["assessment"] = "passed" if result["passed"] else "not_passed"
        result["binary_complete_task"] = int(result["passed"])
        result["failure_categories"] = sorted(set(result["failure_categories"]).union(*(set(item["failure_categories"]) for item in records)))
        result["counts"] = {"planned": len(records), "attempted": sum(item["status"] != "not_run" for item in records),
                            "native_started": sum(item["native_started"] for item in records),
                            "passed": sum(item["passed"] for item in records), "not_run": sum(item["status"] == "not_run" for item in records)}
        safe = _safe(result)
        (directory / "evaluation.json").write_text(json.dumps(safe, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return safe

    outputs = {item.field_id: {"sheet": item.sheet, "cell": item.cell} for item in fields}
    try:
        submission = inspect_submission(xlsx, bindings, set(planned[0].expected_inputs), outputs)
    except SubmissionError as exc:
        result["failure_categories"].append("invalid_submission")
        result["inspection"] = {"passed": False, "code": exc.code, "message": str(exc)}
        return finish()
    except Exception as exc:
        result["failure_categories"].append("inspection_engine_failure")
        result["inspection"] = {"passed": False, "code": type(exc).__name__, "message": str(exc)}
        return finish()
    result["inspection"] = {"passed": True, "source_sha256": submission.source_sha256,
                            "input_bindings": submission.input_bindings, "output_bindings": submission.output_bindings}
    for item, row in zip(planned, records, strict=True):
        edits = {name: _double(value) for name, value in item.input_overrides.items()}
        row["spreadsheet_overrides"] = edits
        try:
            native = recalculate_submission(submission, edits, directory / item.id, deadline_sec=per_scenario_deadline)
        except Exception as exc:
            category = "source_integrity_failure" if isinstance(exc, SubmissionError) and exc.code in {"source_changed", "copy_changed", "missing_file", "not_regular_file", "linked_parent"} else "engine_failure"
            row.update(status=category, failure_categories=[category], error={"type": type(exc).__name__, "message": str(exc)})
            if category == "source_integrity_failure":
                break
            continue
        row["native"] = native
        row["native_started"] = isinstance(native.get("worker_pid"), int)
        if (not native.get("source_unchanged") or native.get("source_sha256") != submission.source_sha256
                or native.get("working_copy_sha256") != submission.source_sha256):
            row.update(status="source_integrity_failure", failure_categories=["source_integrity_failure"])
            break
        if native.get("status") != "success":
            category = {"timeout": "timeout", "scenario_setup_failure": "scenario_setup_failure"}.get(native.get("status"), "engine_failure")
            row.update(status=category, failure_categories=[category])
            continue
        worker = native.get("worker", {})
        groups = (("inputs_before", planned[0].expected_inputs, submission.input_bindings),
                  ("inputs_after", item.expected_inputs, submission.input_bindings),
                  ("outputs", item.expected_outputs, submission.output_bindings))
        if (any(not isinstance(worker.get(group), dict) or set(worker[group]) != set(expected)
                or any(not isinstance(value, dict) for value in worker[group].values()) for group, expected, _ in groups)
                or not isinstance(native.get("output_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", native["output_sha256"])):
            row.update(status="observation_schema_failure", failure_categories=["observation_schema_failure"])
            continue
        changes = worker.get("overrides", [])
        change_fields = [change.get("field") for change in changes if isinstance(change, dict)] if isinstance(changes, list) else []
        if (not isinstance(changes, list) or len(change_fields) != len(changes) or len(change_fields) != len(edits)
                or set(change_fields) != set(edits) or any(change.get("verified") is not True for change in changes)):
            row.update(status="scenario_setup_failure", failure_categories=["scenario_setup_failure"])
            continue
        by_id = {field.field_id: field for field in fields}
        for group, expected, locations in groups:
            for field_id, expected_value in expected.items():
                observation = worker[group][field_id]
                field = by_id.get(field_id) if group == "outputs" else None
                unit = field.unit if field else "input representation"
                tolerances = {unit: (field.absolute_tolerance, field.relative_tolerance)} if field else None
                comparison = _compare(observation, expected_value, unit=unit, input_field=field is None, tolerances=tolerances)
                row["checks"].append({"group": group, "field": field_id, **locations[field_id], "unit": unit,
                                      "actual": observation, "expected": expected_value, **comparison})
        for group, category in (("inputs_before", "input_mismatch"), ("inputs_after", "input_mismatch"), ("outputs", "numerical_failure")):
            if any(check["group"] == group and not check["passed"] for check in row["checks"]):
                row["failure_categories"].append(category)
        row["failure_categories"] = sorted(set(row["failure_categories"]))
        row["passed"] = not row["failure_categories"]
        row["status"] = "passed" if row["passed"] else "numeric_checks_failed"
    return finish()
