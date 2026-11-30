"""Selection controls: provenance, time leakage, accounting scope and precision."""
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dcfbench.edgar_facts import CompanyFacts, FactSelectionError


class EdgarFactSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'companyfacts.json'
        self.fact = {'start': '2024-07-01', 'end': '2025-06-30', 'val': 100,
                     'accn': '0000950170-25-100235', 'filed': '2025-07-30',
                     'fy': 2025, 'fp': 'FY', 'form': '10-K'}
        self.node = {'label': 'Revenue', 'description': 'Fixture revenue concept.', 'units': {'USD': [self.fact]}}
        self.data = {'cik': 789019, 'entityName': 'Fixture Entity', 'facts': {'us-gaap': {'Revenue': self.node}}}
        self.request = dict(cik='0000789019', taxonomy='us-gaap', concept='Revenue', unit='USD',
                            accession=self.fact['accn'], start=self.fact['start'], end=self.fact['end'],
                            information_cutoff='2025-07-30')

    def source(self, text=None):
        self.path.write_text(text if text is not None else json.dumps(self.data), 'utf-8')
        return CompanyFacts(self.path)

    def assert_failure(self, code, source=None, **overrides):
        with self.assertRaises(FactSelectionError) as caught:
            (source or self.source()).select(**(self.request | overrides))
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_value_and_all_required_provenance_are_preserved(self):
        source = self.source(); result = source.select(**self.request)
        self.assertEqual(result.value, Decimal(100))
        self.assertEqual(result.cik, '0000789019')
        self.assertEqual((result.label, result.description), ('Revenue', 'Fixture revenue concept.'))
        self.assertEqual(result.source_sha256, sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(result.source_path, str(self.path.resolve()))
        e = result.evidence[0]
        self.assertEqual(e.json_pointer, '/facts/us-gaap/Revenue/units/USD/0')
        self.assertEqual((e.accn, e.filed, e.start, e.end),
                         (self.fact['accn'], self.fact['filed'], self.fact['start'], self.fact['end']))

    def test_file_bytes_are_read_once_and_selection_does_not_write(self):
        source = self.source(); before = self.path.read_bytes()
        source.select(**self.request)
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_text('{}', 'utf-8')
        result = source.select(**self.request)
        self.assertEqual(result.source_sha256, sha256(before).hexdigest())
        self.assertEqual(result.value, Decimal(100))

    def test_accession_and_exact_dates_ignore_latest_fy_fp_and_frame(self):
        self.node['units']['USD'] += [
            self.fact | {'start': '2025-04-01', 'val': 400, 'frame': 'CY2025'},
            self.fact | {'end': '2025-03-31', 'val': 300},
            self.fact | {'accn': '0001193125-26-323660', 'filed': '2026-07-29', 'val': 999, 'fy': 2026},
        ]
        self.fact.update(fy=1900, fp='Q4', frame='CY1800')
        self.assertEqual(self.source().select(**self.request).value, Decimal(100))

    def test_instant_requires_absent_start_and_does_not_select_duration(self):
        instant = {k: v for k, v in self.fact.items() if k != 'start'}
        instant['val'] = 17
        self.node['units']['USD'].extend([instant, self.fact | {'start': None, 'val': 999}])
        result = self.source().select(**(self.request | {'start': None}))
        self.assertEqual(result.value, Decimal(17))
        self.assertIsNone(result.evidence[0].start)
        self.assertTrue(result.evidence[0].json_pointer.endswith('/1'))

    def test_equal_values_deduplicate_value_but_retain_every_row(self):
        self.node['units']['USD'].append(self.fact | {'val': 100.0, 'frame': 'CY2025'})
        result = self.source().select(**self.request)
        self.assertEqual(result.value, Decimal(100))
        self.assertEqual(len(result.evidence), 2)
        self.assertNotEqual(result.evidence[0].json_pointer, result.evidence[1].json_pointer)

    def test_conflict_is_not_averaged_or_chosen_by_row_order(self):
        self.node['units']['USD'] += [self.fact | {'val': 100}, self.fact | {'val': 101}]
        error = self.assert_failure('conflicting_values')
        self.assertEqual(len(error.details['candidates']), 3)
        self.node['units']['USD'].reverse()
        self.assert_failure('conflicting_values')

    def test_decimal_distinguishes_values_that_binary_float_would_merge(self):
        self.node['units']['USD'].append(deepcopy(self.fact))
        raw = json.dumps(self.data).replace('"val": 100', '"val": 0.10000000000000000000000000001', 1)
        raw = raw.replace('"val": 100', '"val": 0.1', 1)
        self.assert_failure('conflicting_values', self.source(raw))

    def test_decimal_preserves_long_fraction_without_rounding(self):
        number = '0.123456789012345678901234567890123456789'
        source = self.source(json.dumps(self.data).replace('"val": 100', '"val": ' + number))
        self.assertEqual(source.select(**self.request).value, Decimal(number))

    def test_future_matching_filing_rejected_even_with_same_value_earlier_row(self):
        self.assert_failure('future_disclosure', information_cutoff='2025-07-29')
        self.node['units']['USD'].append(self.fact | {'filed': '2025-07-31'})
        self.assert_failure('future_disclosure')

    def test_missing_concept_taxonomy_or_fact_do_not_fall_back(self):
        self.assert_failure('missing_concept', concept='RevenueAlias')
        self.assert_failure('missing_taxonomy', taxonomy='ifrs-full')
        self.assert_failure('missing_fact', accession='0000950170-24-100235')
        self.assert_failure('missing_fact', start='2025-01-01')

    def test_wrong_unit_not_converted_or_accepted_from_another_period(self):
        self.assert_failure('unit_mismatch', unit='USDm')
        self.node['units']['EUR'] = [self.fact | {'val': 90}]
        self.node['units']['USD'] = [self.fact | {'end': '2024-06-30'}]
        error = self.assert_failure('unit_mismatch')
        self.assertEqual(error.details['matching_other_units'], ['EUR'])

    def test_actual_zero_is_a_number_but_missing_value_is_not_zero(self):
        self.fact['val'] = 0
        self.assertEqual(self.source().select(**self.request).value, Decimal(0))
        del self.fact['val']
        self.assert_failure('invalid_source')

    def test_boolean_null_and_numeric_string_are_not_json_numbers(self):
        for value in [True, None, '100']:
            with self.subTest(value=value):
                self.fact['val'] = value
                self.assert_failure('invalid_source')

    def test_malformed_or_absent_filing_date_rejected(self):
        for value in [None, '2025-02-30', '20250730', '2025-07-30T10:00:00Z']:
            with self.subTest(value=value):
                self.fact['filed'] = value
                self.assert_failure('invalid_source')

    def test_wrong_cik_and_invalid_request_fail_explicitly(self):
        self.assert_failure('cik_mismatch', cik='0001018724')
        for overrides in [dict(cik=True), dict(concept=''), dict(start='2026-01-01'),
                          dict(information_cutoff='2025-07-30T14:00:00Z')]:
            with self.subTest(overrides=overrides):
                self.assert_failure('invalid_request', **overrides)

    def test_schema_failures_do_not_become_empty_facts(self):
        self.node['units']['USD'] = {}
        self.assert_failure('invalid_source')
        self.node['units']['USD'] = [self.fact]
        del self.node['description']
        self.assert_failure('invalid_source')

    def test_duplicate_json_keys_and_nonfinite_literals_fail_loading(self):
        for raw in ['{"facts": {}, "facts": {}}', '{"facts": NaN}', '{"facts": Infinity}', '{']:
            with self.subTest(raw=raw), self.assertRaises(FactSelectionError) as caught:
                self.source(raw)
            self.assertEqual(caught.exception.code, 'invalid_source')

    def test_json_pointer_escapes_compound_units(self):
        self.node['units']['USD/shares'] = self.node['units'].pop('USD')
        result = self.source().select(**(self.request | {'unit': 'USD/shares'}))
        self.assertEqual(result.evidence[0].json_pointer, '/facts/us-gaap/Revenue/units/USD~1shares/0')


class ArchivedSecResponseTests(unittest.TestCase):
    def test_real_responses_exact_facts_and_cutoff_rejections(self):
        archive = Path(__file__).resolve().parents[1] / 'tests/fixtures/edgar_source_probe'
        cases = [
            ('0000789019', '2024-07-01', '2025-06-30', '0000950170-25-100235', '2025-07-30',
             '2025-07-29', '281724000000', '30242000000', '8c1903c041f5c27e86ed15f37debb1f41882b7904bba129ef9edc76478b1e8ea'),
            ('0001018724', '2024-01-01', '2024-12-31', '0001018724-25-000004', '2025-02-07',
             '2025-02-06', '637959000000', '78779000000', 'acddb7c0a6973a1fd08372de3b292298a34eae7f42a7eedc4bdebd3ac659c8fd'),
        ]
        for cik, start, end, accn, cutoff, early, revenue, cash, digest in cases:
            with self.subTest(cik=cik):
                source = CompanyFacts(archive / f'CIK{cik}.json')
                self.assertEqual(source.sha256, digest)
                query = dict(cik=cik, taxonomy='us-gaap', unit='USD', accession=accn,
                             start=start, end=end, information_cutoff=cutoff,
                             concept='RevenueFromContractWithCustomerExcludingAssessedTax')
                self.assertEqual(source.select(**query).value, Decimal(revenue))
                query.update(start=None, concept='CashAndCashEquivalentsAtCarryingValue')
                self.assertEqual(source.select(**query).value, Decimal(cash))
                query['information_cutoff'] = early
                with self.assertRaises(FactSelectionError) as caught:
                    source.select(**query)
                self.assertEqual(caught.exception.code, 'future_disclosure')


if __name__ == '__main__':
    unittest.main()

