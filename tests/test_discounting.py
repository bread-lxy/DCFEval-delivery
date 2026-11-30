"""Migration and domain controls for shared Actual/365 discount factors."""
from datetime import date, datetime
from decimal import Decimal as D, Inexact, ROUND_DOWN, Underflow, localcontext
import json
from pathlib import Path
import unittest

from dcfbench.discounting import actual_365_discount_factors
from dcfbench.model import cost_of_capital, read_model, value_model


ROOT = Path(__file__).resolve().parents[1]
# Direct powers and successive powers have different final Decimal rounding.
# This bound is deliberately far smaller than workbook scoring tolerances.
FACTOR_TOLERANCE = D('1e-45')


def read_conditions(relative_path):
    return json.loads((ROOT / relative_path).read_text(encoding='utf-8'), parse_float=D)


class DiscountingTests(unittest.TestCase):
    def assertFactorsClose(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        with localcontext() as context:
            context.prec = 50
            for index, (got, wanted) in enumerate(zip(actual, expected, strict=True)):
                with self.subTest(period=index):
                    bound = FACTOR_TOLERANCE * max(D(1), abs(wanted))
                    self.assertLessEqual(abs(got - wanted), bound)

    def test_piecewise_rates_apply_to_their_own_intervals(self):
        actual = actual_365_discount_factors(
            date(2024, 12, 31), (date(2025, 12, 31), date(2026, 12, 31)),
            (D('.1'), D('.2')))
        with localcontext() as context:
            context.prec = 50
            self.assertFactorsClose(actual, (D(1) / D('1.1'), D(1) / (D('1.1') * D('1.2'))))

    def test_leap_day_remains_in_actual_365(self):
        actual = actual_365_discount_factors(
            date(2023, 12, 31), (date(2024, 12, 31),), (D('.1'),))
        with localcontext() as context:
            context.prec = 50
            self.assertFactorsClose(actual, (D(1) / D('1.1') ** (D(366) / D(365)),))
            self.assertNotEqual(actual[0], D(1) / D('1.1'))

    def test_valuation_date_cash_has_factor_one(self):
        valuation = date(2025, 1, 1)
        actual = actual_365_discount_factors(
            valuation, (valuation, date(2026, 1, 1)), (D('.9'), D('.1')))
        self.assertEqual(actual[0], D(1))
        with localcontext() as context:
            context.prec = 50
            self.assertFactorsClose(actual, (D(1), D(1) / D('1.1')))

    def test_zero_negative_valid_rates_and_empty_schedule(self):
        valuation, end = date(2025, 1, 1), date(2026, 1, 1)
        self.assertEqual(actual_365_discount_factors(valuation, (end,), (D(0),)), (D(1),))
        self.assertGreater(actual_365_discount_factors(valuation, (end,), (D('-.1'),))[0], D(1))
        self.assertEqual(actual_365_discount_factors(valuation, (), ()), ())

    def test_precision_rounding_and_traps_do_not_depend_on_caller_context(self):
        arguments = (date(2025, 1, 1), (date(2025, 7, 1),), (D('.1'),))
        expected = actual_365_discount_factors(*arguments)
        self.assertEqual(len(expected[0].as_tuple().digits), 50)
        with localcontext() as context:
            context.prec = 7
            context.rounding = ROUND_DOWN
            context.traps[Inexact] = True
            self.assertEqual(actual_365_discount_factors(*arguments), expected)
            self.assertEqual(context.prec, 7)
            self.assertEqual(context.rounding, ROUND_DOWN)
            self.assertTrue(context.traps[Inexact])

    def test_cumulative_underflow_raises_instead_of_returning_zero(self):
        # Each annual power fits Decimal's range, but the two-year cumulative
        # reciprocal does not. This is a numeric guard, not a financial case.
        valuation = date(2025, 1, 1)
        dates = (date(2026, 1, 1), date(2027, 1, 1))
        rate = D('1e600000')
        with localcontext() as context:
            context.traps[Underflow] = False
            self.assertEqual(actual_365_discount_factors(valuation, dates[:1], (rate,)),
                             (D('1e-600000'),))
            with self.assertRaises(Underflow):
                actual_365_discount_factors(valuation, dates, (rate, rate))
            self.assertFalse(context.traps[Underflow])

    def test_rejects_invalid_rates_even_for_zero_length_interval(self):
        valuation = date(2025, 1, 1)
        invalid = (D('-1'), D('-2'), D('NaN'), D('sNaN'), D('Infinity'),
                   D('-Infinity'), True, False, 0.1, 0, '0.1', None)
        for rate in invalid:
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                actual_365_discount_factors(valuation, (valuation,), (rate,))

    def test_rejects_mismatched_lengths_and_invalid_date_order(self):
        valuation = date(2025, 1, 1)
        dates = (date(2026, 1, 1), date(2027, 1, 1))
        invalid = [((dates[0],), ()), ((), (D('.1'),)),
                   ((date(2024, 12, 31),), (D('.1'),)),
                   ((dates[0], dates[0]), (D('.1'), D('.1'))),
                   ((valuation, valuation), (D('.1'), D('.1'))),
                   (tuple(reversed(dates)), (D('.1'), D('.1')))]
        for cash_dates, rates in invalid:
            with self.subTest(dates=cash_dates, rates=rates), self.assertRaises(ValueError):
                actual_365_discount_factors(valuation, cash_dates, rates)

    def test_rejects_ambiguous_date_types(self):
        invalid = ('2025-01-01', datetime(2025, 1, 1), True, None)
        for value in invalid:
            with self.subTest(value=value, role='valuation'), self.assertRaises(ValueError):
                actual_365_discount_factors(value, (), ())
            with self.subTest(value=value, role='cash_date'), self.assertRaises(ValueError):
                actual_365_discount_factors(date(2025, 1, 1), (value,), (D('.1'),))


if __name__ == '__main__':
    unittest.main()
