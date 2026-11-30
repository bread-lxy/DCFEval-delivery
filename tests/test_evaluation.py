"""Boundary checks for numeric scoring; real UNO controls are archived separately."""
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

from dcfbench.evaluation import EvaluationScenario, score_submission
from dcfbench.task_interface import OutputField

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/native_workbook"


def observation(value):
    return dict(type="VALUE", state="number", value=value, text=str(value), formula=None, formula_result_type=None, error_code=0)


class EvaluationBoundaries(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "output.xlsx"
        shutil.copyfile(FIXTURE / "control.xlsx", self.source)
        self.bindings = json.loads((FIXTURE / "bindings.json").read_text())
        self.fields = (OutputField("sum", "Sum", "Results", "B2", "control unit", D("1e-10"), D("1e-10")),)
        self.base = EvaluationScenario("base", {}, {"x": D(2), "y": D(3)}, {"sum": D(5)})
        self.changed = EvaluationScenario("change", {"x": D(4)}, {"x": D(4), "y": D(3)}, {"sum": D(7)})
        self.native_calls = 0
        self.score_calls = 0

    def native(self, submission, edits, directory, deadline_sec):
        self.native_calls += 1
        before = {"x": observation(2.0), "y": observation(3.0)}
        after = deepcopy(before)
        after.update({name: observation(value) for name, value in edits.items()})
        return {"status": "success", "worker_pid": 123, "source_unchanged": True,
                "source_sha256": submission.source_sha256, "working_copy_sha256": submission.source_sha256,
                "output_sha256": "0" * 64, "worker": {"inputs_before": before, "inputs_after": after,
                    "outputs": {"sum": observation(after["x"]["value"] + after["y"]["value"])},
                    "overrides": [{"field": key, "value": value, "verified": True} for key, value in edits.items()]}}

    def score(self, scenarios=None):
        self.score_calls += 1
        return score_submission(self.source, self.bindings, self.fields, scenarios or (self.base, self.changed), self.root / f"score_{self.score_calls}")

    def test_complete_numeric_checks_and_full_input_coverage(self):
        with patch("dcfbench.evaluation.recalculate_submission", side_effect=self.native):
            result = self.score()
        self.assertEqual(result["binary_complete_task"], 1)
        self.assertEqual(result["counts"]["native_started"], 2)
        self.assertEqual({c["field"] for c in result["scenarios"][1]["checks"] if c["group"] == "inputs_after"}, {"x", "y"})

    def test_private_contract_rejects_missing_fields_nonfinite_and_undeclared_changes(self):
        invalid = (
            EvaluationScenario("change", {}, {"x": D(2)}, {"sum": D(5)}),
            EvaluationScenario("change", {}, {"x": D(2), "y": D(3)}, {}),
            EvaluationScenario("change", {"x": D(4)}, {"x": D(4), "y": D(9)}, {"sum": D(13)}),
            EvaluationScenario("change", {}, {"x": D(2), "y": D(3)}, {"sum": D("NaN")}),
            EvaluationScenario("change", {"x": D("1e999")}, {"x": D("1e999"), "y": D(3)}, {"sum": D(5)}),
        )
        for scenario in invalid:
            with self.subTest(scenario=scenario), self.assertRaises(ValueError):
                self.score((self.base, scenario))
        self.assertFalse(list(self.root.glob("score_*")))

    def test_primitive_input_alias_is_invalid_before_native_execution(self):
        self.bindings["inputs"]["y"] = self.bindings["inputs"]["x"]
        with patch("dcfbench.evaluation.recalculate_submission") as native:
            result = self.score()
            native.assert_not_called()
        self.assertEqual(result["binary_complete_task"], 0)
        self.assertEqual(result["failure_categories"], ["invalid_submission"])
        self.assertTrue(all(row["status"] == "not_run" for row in result["scenarios"]))

    def test_numeric_text_nan_and_formula_errors_do_not_become_numbers(self):
        for state, value, error in (("text", "5", 0), ("number", float("nan"), 0), ("error", 5.0, 532)):
            with self.subTest(state=state):
                def altered(*args, **kwargs):
                    result = self.native(*args, **kwargs)
                    result["worker"]["outputs"]["sum"].update(state=state, value=value, error_code=error)
                    return result
                with patch("dcfbench.evaluation.recalculate_submission", side_effect=altered):
                    result = self.score((self.base,))
                self.assertEqual(result["binary_complete_task"], 0)
                self.assertIn("numerical_failure", result["failure_categories"])

    def test_untouched_input_change_is_detected_even_if_output_matches(self):
        def altered(*args, **kwargs):
            result = self.native(*args, **kwargs)
            result["worker"]["inputs_after"]["y"] = observation(9.0)
            return result
        with patch("dcfbench.evaluation.recalculate_submission", side_effect=altered):
            result = self.score()
        self.assertEqual(result["binary_complete_task"], 0)
        self.assertEqual(result["failure_categories"], ["input_mismatch"])

    def test_engine_timeout_and_write_failure_are_not_numeric_failure(self):
        def altered(submission, edits, *args, **kwargs):
            result = self.native(submission, edits, *args, **kwargs)
            if not edits:
                result["status"] = "timeout"
            else:
                result["worker"]["overrides"][0]["verified"] = False
            return result
        with patch("dcfbench.evaluation.recalculate_submission", side_effect=altered):
            result = self.score()
        self.assertEqual(result["failure_categories"], ["scenario_setup_failure", "timeout"])
        self.assertEqual(result["binary_complete_task"], 0)

    def test_source_integrity_failure_leaves_following_scenario_not_run(self):
        def altered(*args, **kwargs):
            result = self.native(*args, **kwargs)
            result["source_unchanged"] = False
            return result
        with patch("dcfbench.evaluation.recalculate_submission", side_effect=altered):
            result = self.score()
        self.assertEqual(self.native_calls, 1)
        self.assertEqual(result["scenarios"][1]["status"], "not_run")
        self.assertEqual(result["binary_complete_task"], 0)

    def test_incomplete_worker_observations_are_technical_failure(self):
        def altered(*args, **kwargs):
            result = self.native(*args, **kwargs)
            del result["worker"]["inputs_after"]["y"]
            return result
        with patch("dcfbench.evaluation.recalculate_submission", side_effect=altered):
            result = self.score()
        self.assertEqual(result["failure_categories"], ["observation_schema_failure"])


if __name__ == "__main__":
    unittest.main()

