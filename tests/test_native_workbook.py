"""Native verifier entry checks. Real Linux/UNO controls are archived separately."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from zipfile import ZipFile

from dcfbench.native_workbook import SubmissionError, inspect_submission, read_input_bindings


FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/native_workbook"


class NativeWorkbookInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.xlsx = self.directory / "submission.xlsx"
        shutil.copyfile(FIXTURE / "control.xlsx", self.xlsx)
        self.bindings = self.directory / "bindings.json"
        shutil.copyfile(FIXTURE / "bindings.json", self.bindings)
        self.outputs = json.loads((FIXTURE / "outputs.json").read_text())

    def inspect(self):
        return inspect_submission(self.xlsx, self.bindings, {"x", "y"}, self.outputs)

    def test_formula_workbook_and_version_two_locations(self):
        result = self.inspect()
        self.assertEqual(result.input_bindings["x"], {"sheet": "Inputs", "cell": "B2"})
        self.assertEqual(result.output_bindings, self.outputs)

    def test_mapping_uses_the_same_version_two_envelope(self):
        raw = json.loads(self.bindings.read_text())
        result = inspect_submission(self.xlsx, raw, {"x", "y"}, self.outputs)
        self.assertEqual(result.input_bindings, self.inspect().input_bindings)
        for invalid in (raw["inputs"], {**raw, "version": 2.0}, {**raw, "outputs": {}}):
            with self.subTest(data=invalid), self.assertRaises(SubmissionError):
                inspect_submission(self.xlsx, invalid, {"x", "y"}, self.outputs)

    def test_duplicate_json_keys_extra_fields_and_old_version_rejected(self):
        for data in ('{"version":2,"version":2,"inputs":{}}',
                     '{"version":1,"inputs":{}}', '{"version":2,"inputs":{},"outputs":{}}'):
            with self.subTest(data=data):
                self.bindings.write_text(data)
                with self.assertRaises(SubmissionError):
                    self.inspect()

    def test_input_field_set_and_distinct_cells_required(self):
        data = json.loads(self.bindings.read_text())
        data["inputs"]["y"] = {"sheet": "Inputs", "cell": "$B$2"}
        self.bindings.write_text(json.dumps(data))
        with self.assertRaises(SubmissionError) as caught:
            self.inspect()
        self.assertEqual(caught.exception.code, "duplicate_input_cell")
        with self.assertRaises(SubmissionError):
            read_input_bindings(self.bindings, {"x"})

    def test_ranges_and_missing_sheets_rejected(self):
        for replacement in ({"sheet": "Inputs", "cell": "B2:B3"}, {"sheet": "absent", "cell": "B2"}):
            with self.subTest(binding=replacement):
                data = json.loads((FIXTURE / "bindings.json").read_text())
                data["inputs"]["x"] = replacement
                self.bindings.write_text(json.dumps(data))
                with self.assertRaises(SubmissionError):
                    self.inspect()

    def test_output_constants_and_input_alias_are_not_rejected_by_formula_style(self):
        self.outputs = {"constant": {"sheet": "Inputs", "cell": "A2"}}
        self.inspect()
        self.outputs = {"input_alias": {"sheet": "Inputs", "cell": "B2"}}
        self.inspect()

    def test_macro_and_external_workbook_parts_rejected(self):
        for member, code in (("xl/vbaProject.bin", "macros_not_allowed"),
                             ("xl/externalLinks/externalLink1.xml", "external_workbook_links"),
                             ("xl/connections.xml", "external_data_connections"),
                             ("xl/queryTables/queryTable1.xml", "external_data_connections"),
                             ("xl/embeddings/oleObject1.bin", "embedded_or_legacy_active_content")):
            with self.subTest(member=member):
                shutil.copyfile(FIXTURE / "control.xlsx", self.xlsx)
                with ZipFile(self.xlsx, "a") as archive:
                    archive.writestr(member, b"entrypoint rejection control")
                with self.assertRaises(SubmissionError) as caught:
                    self.inspect()
                self.assertEqual(caught.exception.code, code)

    def test_external_formula_detection_preserves_hyperlinks_and_table_references(self):
        from dcfbench.native_workbook import _check_formula_external
        for formula in ('=DDE("app","topic","item")', '=WEBSERVICE("https://example.com")', "='[other.xlsx]Sheet1'!A1"):
            with self.subTest(formula=formula), self.assertRaises(SubmissionError):
                _check_formula_external(formula)
        for formula in ('=HYPERLINK("https://example.com","source")', '=SUM(Table1[Revenue])', "='Local Sheet'!A1"):
            _check_formula_external(formula)

    def test_directory_is_not_a_workbook(self):
        directory = self.directory / "not_a_file.xlsx"
        directory.mkdir()
        with self.assertRaises(SubmissionError) as caught:
            inspect_submission(directory, self.bindings, {"x", "y"}, self.outputs)
        self.assertEqual(caught.exception.code, "not_regular_file")

    def test_symbolic_link_is_not_a_workbook(self):
        link = self.directory / "linked.xlsx"
        try:
            link.symlink_to(self.xlsx)
        except OSError as exc:
            self.skipTest(f"Symlink creation unavailable: {exc}")
        with self.assertRaises(SubmissionError) as caught:
            inspect_submission(link, self.bindings, {"x", "y"}, self.outputs)
        self.assertEqual(caught.exception.code, "not_regular_file")


if __name__ == "__main__":
    unittest.main()

