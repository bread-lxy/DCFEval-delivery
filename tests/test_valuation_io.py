from dataclasses import replace
from decimal import Decimal
import json
import unittest

from dcfbench.valuation_io import dumps_valuation, loads_valuation, valuation_json_schema
from test_valuation import analytical_plan


class ValuationDocumentTests(unittest.TestCase):
    def test_round_trip_preserves_exact_values_and_policy_types(self):
        plan = analytical_plan()
        exact = Decimal('1000000.000000000000000000000123456789')
        plan = replace(plan, share_denominator=exact)
        text = dumps_valuation(plan)
        self.assertEqual(loads_valuation(text), plan)
        raw = json.loads(text)
        self.assertEqual(raw['share_denominator'], str(exact))
        self.assertEqual([item['kind'] for item in raw['cash_flow_businesses']],
                         ['annual_ebit', 'cash_profit', 'required_equity'])
        self.assertEqual(raw['valuation_date'], '2024-12-31')

    def test_policy_tag_is_mandatory_and_must_match_parameters(self):
        for kind in (None, 'cash_profit', 'unknown'):
            raw = json.loads(dumps_valuation(analytical_plan()))
            item = raw['cash_flow_businesses'][0]
            if kind is None:
                del item['kind']
            else:
                item['kind'] = kind
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                loads_valuation(json.dumps(raw))

    def test_decimal_json_numbers_are_rejected_before_they_can_lose_digits(self):
        text = dumps_valuation(analytical_plan())
        for number in ('1000000', '1000000.000000000000000000000123456789'):
            changed = text.replace('"share_denominator": "1000000"', f'"share_denominator": {number}')
            with self.subTest(number=number), self.assertRaisesRegex(ValueError, 'Invalid serialized valuation'):
                loads_valuation(changed)

    def test_extra_fields_are_rejected_at_every_nested_boundary(self):
        for location in ('root', 'policy', 'parameters', 'terminal', 'capital', 'industrial', 'ownership'):
            raw = json.loads(dumps_valuation(analytical_plan()))
            policy = raw['cash_flow_businesses'][0]
            target = {
                'root': raw, 'policy': policy, 'parameters': policy['parameters'],
                'terminal': policy['parameters']['terminal'],
                'capital': policy['parameters']['terminal']['capital_cost'],
                'industrial': raw['industrial']['segments'][0], 'ownership': raw['ownership'][0],
            }[location]
            target['unrecognized'] = 'must not be ignored'
            with self.subTest(location=location), self.assertRaises(ValueError):
                loads_valuation(json.dumps(raw))

    def test_boolean_is_not_a_financial_number_or_document_version(self):
        for field in ('version', 'share_denominator'):
            raw = json.loads(dumps_valuation(analytical_plan()))
            raw[field] = True
            with self.subTest(field=field), self.assertRaises(ValueError):
                loads_valuation(json.dumps(raw))

    def test_duplicate_keys_and_nonstandard_numbers_are_rejected(self):
        text = dumps_valuation(analytical_plan())
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON'):
            loads_valuation(text.replace('"version": 1', '"version": 1, "version": 1'))
        for value in ('NaN', 'Infinity', '-Infinity'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'Nonstandard JSON'):
                loads_valuation(text.replace('"share_denominator": "1000000"', f'"share_denominator": {value}'))

    def test_dates_and_financial_domain_are_validated(self):
        for field, value in (('valuation_date', '2024-12-31T00:00:00'),
                             ('valuation_date', '2024-02-30'), ('share_denominator', '0'),
                             ('share_denominator', 'NaN'), ('version', 2)):
            raw = json.loads(dumps_valuation(analytical_plan()))
            raw[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                loads_valuation(json.dumps(raw))

    def test_published_schema_contains_discriminated_policy_union(self):
        schema = valuation_json_schema()
        item = schema['properties']['cash_flow_businesses']['items']
        self.assertEqual(item['discriminator']['propertyName'], 'kind')
        self.assertEqual(set(item['discriminator']['mapping']), {'annual_ebit', 'cash_profit', 'required_equity'})


if __name__ == '__main__':
    unittest.main()
