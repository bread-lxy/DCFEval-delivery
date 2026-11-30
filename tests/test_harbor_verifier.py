"""Private contract and reward-write boundaries; no candidate model calls."""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal as D
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from dcfbench.calibration import compile_valuation
from dcfbench.calibration_io import dumps_calibration
from dcfbench.harbor_verifier import loads_verification, main
from dcfbench.task_interface import output_layout
from test_interventions import fixture


def contract():
    recipe, raw = fixture()
    fields = output_layout(compile_valuation(raw, recipe).plan, {"finance": "Finance control"})
    return {"version": 1, "task_id": "verifier_control", "raw_inputs": {key: str(value) for key, value in raw.items()},
            "calibration_document": json.loads(dumps_calibration(recipe)), "fixed_inputs": sorted(set(raw)-{"capital"}),
            "integer_inputs": ["shares"], "outputs": [asdict(field) | {"absolute_tolerance": str(field.absolute_tolerance),
                 "relative_tolerance": str(field.relative_tolerance)} for field in fields],
            "scenarios": [{"scenario_id": "base", "overrides": {}, "rationale": "Original control"},
                          {"scenario_id": "capital_change", "overrides": {"capital": "105"}, "rationale": "Declared capital control"}]}


class HarborVerifierBoundaries(unittest.TestCase):
    def test_string_and_object_calibration_produce_same_declared_scenarios(self):
        raw = contract()
        obj = loads_verification(json.dumps(raw))
        raw["calibration_document"] = json.dumps(raw["calibration_document"])
        text = loads_verification(json.dumps(raw))
        self.assertEqual(obj, text)
        self.assertEqual(obj.scenarios[0].expected_inputs["capital"], D(100))
        self.assertEqual(obj.scenarios[1].expected_inputs["capital"], D(105))
        self.assertNotEqual(obj.scenarios[0].expected_outputs, obj.scenarios[1].expected_outputs)

    def test_duplicate_keys_nonfinite_numbers_and_unknown_fields_rejected(self):
        text = json.dumps(contract())
        for value in (text.replace('"version": 1', '"version": 1, "version": 1', 1),
                      text.replace('"version": 1', '"version": 1.0', 1),
                      text.replace('"capital": "100"', '"capital": NaN', 1),
                      json.dumps(contract() | {"unexpected": 1})):
            with self.subTest(text=value[:60]), self.assertRaises((ValueError, TypeError)):
                loads_verification(value)
        for bad in ("NaN", "Infinity"):
            raw = contract()
            raw["raw_inputs"]["capital"] = bad
            with self.subTest(value=bad), self.assertRaises(ValueError):
                loads_verification(json.dumps(raw))

    def test_field_coverage_fixed_and_integer_constraints(self):
        variants = []
        raw = contract(); raw["scenarios"] = raw["scenarios"][:1]; variants.append(raw)
        raw = contract(); raw["scenarios"][1]["overrides"] = {"capital": "100.0000000000000000000000001"}; variants.append(raw)
        raw = contract(); raw["scenarios"][1]["overrides"]["ownership"] = ".95"; variants.append(raw)
        raw = contract(); raw["raw_inputs"]["shares"] = "101.5"; variants.append(raw)
        raw = contract(); raw["raw_inputs"]["unknown"] = "1"; variants.append(raw)
        raw = contract(); raw["outputs"] = raw["outputs"][:-1]; variants.append(raw)
        raw = contract(); raw["scenarios"][1]["scenario_id"] = "base"; variants.append(raw)
        for raw in variants:
            with self.subTest(scenarios=raw["scenarios"]), self.assertRaises(ValueError):
                loads_verification(json.dumps(raw))

    def test_invalid_financial_condition_is_a_private_contract_error(self):
        raw = contract()
        raw["fixed_inputs"].remove("cost_of_equity")
        raw["scenarios"][1]["overrides"]["cost_of_equity"] = ".01"
        with self.assertRaises(ValueError):
            loads_verification(json.dumps(raw))

    def run_cli(self, raw, output, scorer=None):
        path = output.parent/(output.name+"_verification.json")
        path.write_text(json.dumps(raw), encoding="utf-8")
        arguments = ["--contract", str(path), "--output-dir", str(output), "--workbook", str(output.parent/"missing.xlsx"),
                     "--bindings", str(output.parent/"missing.json")]
        if scorer is None:
            code = main(arguments)
        else:
            with patch("dcfbench.harbor_verifier.score_submission", side_effect=scorer):
                code = main(arguments)
        return code, json.loads((output/"evaluation.json").read_text()), (output/"reward.txt").read_text()

    def test_contract_and_missing_submission_write_distinct_zero_records(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            code, report, reward = self.run_cli(contract() | {"unknown": True}, root/"invalid_contract")
            self.assertEqual((code, report["verifier_status"], reward), (0, "contract_error", "0.0\n"))
            code, report, reward = self.run_cli(contract(), root/"missing_submission")
            self.assertEqual((code, report["verifier_status"], reward), (0, "completed", "0.0\n"))
            self.assertEqual(report["failure_categories"], ["invalid_submission"])
            self.assertEqual(report["counts"]["not_run"], 2)

    def test_runtime_failure_and_inconsistent_metric_cannot_write_one(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def failed(*args, **kwargs):
                raise RuntimeError("Controlled runtime failure")
            for index, scorer in enumerate((failed, lambda *a, **k: {"binary_complete_task": 1, "passed": False},
                    lambda *a, **k: {"binary_complete_task": 1, "passed": True, "scenarios": [{"id":"base","passed":True,"status":"passed"}]})):
                code, report, reward = self.run_cli(contract(), root/f"runtime_{index}", scorer)
                self.assertEqual((code, report["verifier_status"], reward), (0, "verifier_runtime_error", "0.0\n"))
                self.assertFalse(report["financial_error_claim"])

    def test_positive_reward_requires_complete_scenario_records(self):
        # This mocks the already-tested numeric layer; it is a writer unit
        # check, not a real workbook success or Harbor/DCF task result.
        def passed(*args, **kwargs):
            return {"binary_complete_task": 1, "passed": True, "scenarios": [{"id":"base","passed":True,"status":"passed"},
                    {"id":"capital_change","passed":True,"status":"passed"}], "failure_categories": []}
        with tempfile.TemporaryDirectory() as directory:
            code, report, reward = self.run_cli(contract(), Path(directory)/"passed", passed)
            self.assertEqual((code, report["verifier_status"], reward), (0, "completed", "1.0\n"))


if __name__ == "__main__":
    unittest.main()
