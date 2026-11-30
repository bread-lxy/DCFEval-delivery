"""Private Harbor entry point for predeclared complete numeric DCF checks."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import stat
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict

from .calibration import required_inputs
from .calibration_io import calibration_json_schema, loads_calibration
from .evaluation import EvaluationScenario, _contract, score_submission
from .interventions import complete_valuation
from .task_interface import OutputField


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class _Output(_Strict):
    field_id: str
    label: str
    sheet: str
    cell: str
    unit: str
    absolute_tolerance: str
    relative_tolerance: str


class _Scenario(_Strict):
    scenario_id: str
    overrides: dict[str, str]
    rationale: str


class _Verification(_Strict):
    version: Literal[1]
    task_id: str
    raw_inputs: dict[str, str]
    calibration_document: str | dict
    fixed_inputs: list[str]
    integer_inputs: list[str]
    outputs: list[_Output]
    scenarios: list[_Scenario]


@dataclass(frozen=True, slots=True)
class PreparedVerification:
    task_id: str
    outputs: tuple[OutputField, ...]
    scenarios: tuple[EvaluationScenario, ...]
    fixed_inputs: tuple[str, ...]
    integer_inputs: tuple[str, ...]
    rationales: dict[str, str]


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON member: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Nonstandard JSON constant: {value}")


def _json(text):
    return json.loads(text, object_pairs_hook=_unique, parse_float=Decimal, parse_constant=_reject_constant)


def _decimal(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Expected a finite Decimal string") from exc
    if not number.is_finite():
        raise ValueError("Expected a finite Decimal string")
    return number


def loads_verification(text: str | bytes) -> PreparedVerification:
    raw = _json(text)
    if not isinstance(raw, dict) or type(raw.get("version")) is not int:
        raise ValueError("Verification document requires an integer version")
    document = _Verification.model_validate(raw, strict=True, extra="forbid")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", document.task_id):
        raise ValueError("task_id must be a safe nonempty identifier")
    calibration = _json(document.calibration_document) if isinstance(document.calibration_document, str) else document.calibration_document
    # The serialization schema requires Decimal-bearing fields to use strings.
    # Validate before encoding an embedded object and invoking the existing loader.
    Draft202012Validator(calibration_json_schema()).validate(calibration)
    recipe = loads_calibration(json.dumps(calibration, allow_nan=False))
    inputs = {name: _decimal(value) for name, value in document.raw_inputs.items()}
    required = set(required_inputs(recipe))
    if set(inputs) != required:
        raise ValueError("raw_inputs must contain the complete required primitive field set")
    fixed, integers = set(document.fixed_inputs), set(document.integer_inputs)
    if len(fixed) != len(document.fixed_inputs) or len(integers) != len(document.integer_inputs):
        raise ValueError("fixed_inputs and integer_inputs cannot contain duplicates")
    if not fixed <= required or not integers <= required:
        raise ValueError("Fixed and integer fields must belong to raw_inputs")
    if any(inputs[name] != inputs[name].to_integral_value() for name in integers):
        raise ValueError("Declared integer inputs must have integral baseline values")
    fields = tuple(OutputField(item.field_id, item.label, item.sheet, item.cell, item.unit,
                               _decimal(item.absolute_tolerance), _decimal(item.relative_tolerance)) for item in document.outputs)
    scenarios, rationales, changed = [], {}, set()
    for item in document.scenarios:
        if not item.rationale.strip():
            raise ValueError("Every declared scenario requires its rationale")
        overrides = {name: _decimal(value) for name, value in item.overrides.items()}
        if not set(overrides) <= required or set(overrides) & fixed:
            raise ValueError("Scenario overrides must refer only to declared editable inputs")
        full = inputs | overrides
        if any(full[name] != full[name].to_integral_value() for name in integers):
            raise ValueError("Integer inputs must remain integral in every scenario")
        # Only evaluate the supplied condition; never choose or generate another.
        expected = complete_valuation(full, recipe).outputs()
        scenarios.append(EvaluationScenario(item.scenario_id, overrides, full, expected))
        rationales[item.scenario_id] = item.rationale
        changed.update(name for name, value in overrides.items() if float(value) != float(inputs[name]))
    fields, scenarios = _contract(fields, tuple(scenarios), 60.0)
    if changed != required - fixed:
        raise ValueError("Every nonfixed primitive must have a predeclared valid change distinguishable in double precision")
    return PreparedVerification(document.task_id, fields, scenarios, tuple(document.fixed_inputs), tuple(document.integer_inputs), rationales)


def _write(directory: Path, report: dict, reward: int) -> None:
    (directory/"evaluation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    (directory/"reward.txt").write_text(f"{reward}.0\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=Path("/tests/verification.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("/logs/verifier"))
    parser.add_argument("--workbook", type=Path, default=Path("/app/output.xlsx"))
    parser.add_argument("--bindings", type=Path, default=Path("/app/bindings.json"))
    parser.add_argument("--scenario-timeout", type=float, default=60.0)
    args = parser.parse_args(argv)
    directory = args.output_dir.absolute()
    if directory.is_symlink() or any(parent.is_symlink() for parent in directory.parents):
        raise ValueError("Verifier log directory must be trusted and cannot be a symbolic link")
    directory.mkdir(parents=True, exist_ok=True)
    (directory/"reward.txt").write_text("0.0\n", encoding="utf-8")
    phase, task_id, digest = "contract", None, None
    try:
        contract = args.contract.absolute()
        if not stat.S_ISREG(contract.lstat().st_mode) or any(parent.is_symlink() for parent in contract.parents):
            raise ValueError("Private verification contract must be a regular file")
        content = contract.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        prepared = loads_verification(content)
        task_id = prepared.task_id
        # Validate the actual CLI budget before reading candidate files.
        _contract(prepared.outputs, prepared.scenarios, args.scenario_timeout)
        phase = "evaluation"
        report = score_submission(args.workbook, args.bindings, prepared.outputs, prepared.scenarios,
                                  directory/"workbook_evaluation", per_scenario_deadline=args.scenario_timeout)
        metric = report.get("binary_complete_task")
        reported_scenarios = report.get("scenarios")
        if (not isinstance(reported_scenarios, list)
                or [row.get("id") for row in reported_scenarios if isinstance(row, dict)] != [item.id for item in prepared.scenarios]
                or len(reported_scenarios) != len(prepared.scenarios)
                or type(metric) is not int or metric not in {0, 1} or report.get("passed") is not bool(metric)
                or (metric == 1 and (not report.get("scenarios") or any(row.get("passed") is not True or row.get("status") != "passed" for row in report["scenarios"])))):
            raise RuntimeError("Numeric evaluation returned an inconsistent complete-task metric")
        report.update(task_id=task_id, contract_sha256=digest, fixed_inputs=list(prepared.fixed_inputs),
                      integer_inputs=list(prepared.integer_inputs), scenario_rationales=prepared.rationales,
                      verifier_status="completed")
        _write(directory, report, metric)
    except Exception as exc:
        metric = 0
        category = "contract_error" if phase == "contract" else "verifier_runtime_error"
        report = {"version": 1, "task_id": task_id, "contract_sha256": digest, "verifier_status": category,
                  "assessment": "not_passed", "passed": False, "binary_complete_task": 0,
                  "failure_categories": [category], "error": {"type": type(exc).__name__, "message": str(exc)},
                  "financial_error_claim": False}
        _write(directory, report, 0)
    print(json.dumps({"task_id": task_id, "verifier_status": report["verifier_status"],
                      "binary_complete_task": metric, "evaluation_file": str(directory/"evaluation.json")}, ensure_ascii=False))
    # Handled failures still expose an explicit reward zero to Harbor.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
