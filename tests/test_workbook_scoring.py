"""Unit checks for unavailable-state handling in the development scorer."""
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

import openpyxl

from dcfbench.workbook_bindings import bindings_from_mapping
from dcfbench.workbook_scoring import compare_value, score_bound_workbook


class WorkbookScoringUnavailableTests(unittest.TestCase):
    def test_unavailable_error_requires_explicit_allowlist(self):
        pending = compare_value('#NUM!', None, unit='EUR million')
        self.assertFalse(pending['passed'])
        self.assertTrue(pending['requires_review'])
        self.assertEqual(pending['reason'], 'unavailable_code_requires_review')

        accepted = compare_value('#N/A', None, unit='EUR million',
                                allowed_unavailable_codes={'#N/A'})
        self.assertEqual(accepted, {
            'passed': True,
            'state': 'unavailable',
            'requires_review': False,
            'reason': 'explicit_unavailable',
        })

    def test_unavailable_text_requires_semantic_review(self):
        result = compare_value('终值无定义', None, unit='EUR million')
        self.assertFalse(result['passed'])
        self.assertTrue(result['requires_review'])
        self.assertEqual(result['reason'], 'unavailable_text_requires_review')

        unhashable = compare_value([], None, unit='EUR million')
        self.assertFalse(unhashable['passed'])
        self.assertFalse(unhashable['requires_review'])
        self.assertEqual(unhashable['reason'], 'unavailable_state_not_verified')

    def test_score_summary_keeps_pending_state_separate_from_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            workbook_path = Path(directory) / 'candidate.xlsx'
            workbook = openpyxl.Workbook()
            workbook.active.title = 'Results'
            workbook['Results']['B2'] = '#NUM!'
            workbook.save(workbook_path)
            workbook.close()
            bindings = bindings_from_mapping(
                {'version': 1, 'inputs': {},
                 'outputs': {'terminal': {'sheet': 'Results', 'cell': 'B2'}}},
                input_fields=set(), output_fields={'terminal'})

            pending = score_bound_workbook(
                workbook_path, bindings, inputs={}, outputs={'terminal': None},
                output_units={'terminal': 'EUR million'})
            self.assertFalse(pending['passed'])
            self.assertEqual(pending['assessment'], 'needs_review')
            self.assertEqual(pending['definite_failure_count'], 0)
            self.assertEqual(pending['pending_review_count'], 1)

            accepted = score_bound_workbook(
                workbook_path, bindings, inputs={}, outputs={'terminal': None},
                output_units={'terminal': 'EUR million'},
                allowed_unavailable_codes={'terminal': {'#NUM!'}})
            self.assertTrue(accepted['passed'])
            self.assertEqual(accepted['assessment'], 'passed')

            with self.assertRaisesRegex(ValueError, 'unavailable output expectation'):
                score_bound_workbook(
                    workbook_path, bindings, inputs={}, outputs={'terminal': Decimal('1')},
                    output_units={'terminal': 'EUR million'},
                    allowed_unavailable_codes={'terminal': {'#N/A'}})


if __name__ == '__main__':
    unittest.main()
