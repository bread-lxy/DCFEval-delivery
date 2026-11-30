import copy
from pathlib import Path
import tempfile
import unittest

import openpyxl

from dcfbench.workbook_bindings import bindings_from_mapping, read_bindings


class WorkbookBindingTests(unittest.TestCase):
    def fixture(self):
        return {"version": 1, "inputs": {"historical_revenue": {"sheet": "Sources", "cell": "$B$6"},
                                          "cash_tax": {"sheet": "Assumptions", "cell": "B14"}},
                "outputs": {"equity": {"sheet": "Valuation", "cell": "B23"},
                            "parent_equity": {"sheet": "Valuation", "cell": "B23"}}}

    def resolve(self, data):
        return bindings_from_mapping(data, input_fields={"historical_revenue", "cash_tax"},
                                     output_fields={"equity", "parent_equity"})

    def test_real_workbook_lookup_and_legitimate_output_alias(self):
        bindings = self.resolve(self.fixture())
        path = Path(__file__).resolve().parents[1] / "tests/fixtures/financial/msft/reference_docx_recalculated.xlsx"
        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            bindings.validate_workbook(workbook)
            self.assertEqual(bindings.inputs["historical_revenue"].cell, "B6")
            self.assertEqual(bindings.inputs["historical_revenue"].read(workbook).value, 281724)
            self.assertEqual(bindings.outputs["equity"], bindings.outputs["parent_equity"])
        finally:
            workbook.close()

    def test_independent_inputs_cannot_alias(self):
        data = self.fixture()
        data["inputs"]["cash_tax"] = {"sheet": "sources", "cell": "B6"}
        with self.assertRaises(ValueError):
            self.resolve(data)

    def test_unknown_fields_ranges_and_invalid_addresses_are_rejected(self):
        for address in ("B6:C6", "A:A", "1:1", "Sources!B6", "XFE1", "A1048577", "=SUM(B6)"):
            with self.subTest(address=address):
                data = self.fixture()
                data["inputs"]["historical_revenue"]["cell"] = address
                with self.assertRaises(ValueError):
                    self.resolve(data)
        data = self.fixture()
        data["inputs"]["unexpected"] = copy.deepcopy(data["inputs"]["cash_tax"])
        with self.assertRaises(ValueError):
            self.resolve(data)

    def test_duplicate_json_members_are_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bindings.json"
            path.write_text('{"version":1,"version":1,"inputs":{},"outputs":{}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON member"):
                read_bindings(path, input_fields=set(), output_fields=set())


if __name__ == "__main__":
    unittest.main()
