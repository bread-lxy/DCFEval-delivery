"""Author-workbook observations, independent loss identities and terminal cash."""
from dataclasses import replace
from decimal import Decimal as D, Inexact, Overflow, ROUND_DOWN, Underflow, localcontext
from itertools import product
from fractions import Fraction
import unittest

from dcfbench.tax_losses import (
    TaxLossPeriod, TaxLossTransitionLimitError,
    calculate_tax_losses, value_tax_loss_continuation,
)


# Fixed observations from each exported_cache.json in native run 46095156846.
# Commit: 7efbace655bbf0a6572d67f9a4c3e35a79e6d4df.
# Artifact SHA256: c2ca30167e24144f5f61263840f318e57351dabc140e460ff791b918a887edc4.
# The tax-loss policy is exercised by the unit and task-generation tests.
# remote/nonzero_execution_20261128/. Taxes below are exported EBIT minus NOPAT.
# Decimal comparisons retain that run's fixed 1e-10 absolute tolerance.
AUTHOR_RATES = ('0.175',) * 5 + ('0.19', '0.205', '0.22', '0.235', '0.25')
AUTHOR_OBSERVATIONS = {
    'S1': {
        'opening': '731.4',
        'income': ('3213.945', '3374.64225', '3543.3743625', '3720.543080625',
                   '3906.57023465625', '4098.61722739195', '4296.66241181953',
                   '4500.66794313272', '4710.57909600043', '4926.32361859725'),
        'losses': ('0',) * 10,
        'taxes': ('434.445375', '590.56239375', '620.0905134375', '651.09503910937',
                  '683.64979106484', '778.73727320447', '880.81579442300',
                  '990.14694748920', '1106.98608756010', '1231.58090464931'),
    },
    'S2': {
        'opening': '0',
        'income': ('-105', '29.835414', '104.87202705', '187.33771287',
                   '277.787787204375', '291.443834823342', '305.526400922006',
                   '320.032794437783', '334.959123970361', '350.300251848204'),
        'losses': ('105', '75.164586') + ('0',) * 8,
        'taxes': ('0', '0', '5.19880218375', '32.78409975225', '48.612862760766',
                  '55.374328616435', '62.632912189011', '70.407214776312',
                  '78.715394133035', '87.575062962051'),
    },
    'S3': {
        'opening': '731.4',
        'income': ('10.5', '11.025', '11.57625', '12.1550625', '12.762815625',
                   '13.390235641125', '14.0372518273042', '14.7037405440646',
                   '15.3895230030397', '16.094363156579'),
        'losses': ('720.9', '709.875', '698.29875', '686.1436875', '673.380871875',
                   '659.990636233875', '645.953384406571', '631.249643862506',
                   '615.860120859467', '599.765757702888'),
        'taxes': ('0',) * 10,
    },
}


def continuation(**changes):
    inputs = dict(opening_loss=D('240'), first_year_tax_base=D('100'),
                  first_year_pretax_cash_flow=D('60'), tax_rate=D('.25'),
                  growth=D('.03'), discount_rate=D('.10'), max_offset_fraction=D('.8'))
    return value_tax_loss_continuation(**(inputs | changes))


class TaxLossTests(unittest.TestCase):
    def assertDecimalClose(self, actual, expected, tolerance=D('1e-40')):
        with localcontext() as context:
            context.prec = 50
            self.assertLessEqual(abs(actual - expected), tolerance * max(D(1), abs(expected)))

    def test_all_ten_years_of_three_completed_author_scenarios(self):
        for name, observed in AUTHOR_OBSERVATIONS.items():
            with self.subTest(scenario=name):
                periods = tuple(TaxLossPeriod(D(income), D(rate)) for income, rate
                                in zip(observed['income'], AUTHOR_RATES, strict=True))
                result = calculate_tax_losses(D(observed['opening']), periods)
                self.assertEqual(len(result.periods), 10)
                for state, loss, tax in zip(result.periods, observed['losses'], observed['taxes'], strict=True):
                    self.assertLessEqual(abs(state.closing_loss - D(loss)), D('1e-10'))
                    self.assertLessEqual(abs(state.cash_tax - D(tax)), D('1e-10'))

    def test_no_balance_and_immediate_exhaustion(self):
        no_loss = calculate_tax_losses(D(0), (TaxLossPeriod(D(100), D('.25')),))
        self.assertEqual(no_loss.periods[0].cash_tax, D(25))
        exhausted = calculate_tax_losses(D(40), (TaxLossPeriod(D(100), D('.25')),))
        self.assertEqual(exhausted.closing_loss, D(0))
        self.assertEqual(exhausted.periods[0].loss_used, D(40))
        self.assertEqual(exhausted.periods[0].cash_tax, D(15))
        self.assertEqual(calculate_tax_losses(D(7), ()).closing_loss, D(7))

    def test_profit_followed_by_loss_does_not_refund_earlier_tax(self):
        result = calculate_tax_losses(D(5), tuple(
            TaxLossPeriod(D(income), D('.2')) for income in (10, -20, 15, 20)))
        self.assertEqual(tuple(s.closing_loss for s in result.periods), (D(0), D(20), D(5), D(0)))
        self.assertEqual(tuple(s.cash_tax for s in result.periods), (D(1), D(0), D(0), D(3)))

    def test_fraction_cap_allows_cash_tax_while_loss_balance_remains(self):
        result = calculate_tax_losses(D(100), (TaxLossPeriod(D(50), D('.25'), D('.8')),))
        state, = result.periods
        self.assertEqual((state.loss_used, state.closing_loss, state.taxable_income, state.cash_tax),
                         (D(40), D(60), D(10), D('2.5')))

    def test_zero_rate_still_uses_maximum_without_future_rate_optimization(self):
        result = calculate_tax_losses(D(100), (
            TaxLossPeriod(D(80), D(0)), TaxLossPeriod(D(80), D(1))))
        self.assertEqual(tuple(s.loss_used for s in result.periods), (D(80), D(20)))
        self.assertEqual(tuple(s.cash_tax for s in result.periods), (D(0), D(60)))

    def test_independent_prefix_maximum_matches_256_mixed_paths(self):
        fractions = tuple(map(D, ('.5', '.8', '1', '.25')))
        rates = tuple(map(D, ('0', '.2', '.4', '.3')))
        with localcontext() as context:
            context.prec = 50
            for incomes in product((-30, 0, 10, 60), repeat=4):
                periods = tuple(TaxLossPeriod(D(e), rate, cap) for e, rate, cap
                                in zip(incomes, rates, fractions, strict=True))
                result = calculate_tax_losses(D(25), periods)
                prefix, highest = D(0), D(25)
                for state, period in zip(result.periods, periods, strict=True):
                    capacity = period.max_offset_fraction * max(period.income_before_losses, D(0))
                    prefix += capacity - max(-period.income_before_losses, D(0))
                    updated = max(highest, prefix)
                    unused_capacity = updated - highest
                    used = capacity - unused_capacity
                    self.assertEqual(state.closing_loss, updated - prefix)
                    self.assertEqual(state.loss_used, used)
                    self.assertEqual(state.cash_tax,
                                     period.tax_rate * (max(period.income_before_losses, D(0)) - used))
                    highest = updated

    def test_continuation_matches_direct_cash_and_normal_tail(self):
        for loss, cap, growth in product(('0', '40', '240'), ('1', '.8'), ('0', '.03')):
            with self.subTest(loss=loss, cap=cap, growth=growth), localcontext() as context:
                context.prec = 50
                result = continuation(opening_loss=D(loss), max_offset_fraction=D(cap), growth=D(growth))
                normal = (D(60) - D('.25') * D(100)) / (D('.10') - D(growth))
                # Direct cash calculations use powers, not the implementation's discount recursion.
                direct, cumulative_capacity, previous_use = D(0), D(0), D(0)
                for state in result.transition:
                    year = state.year
                    income = D(100) * (1 + D(growth)) ** (year - 1)
                    before = D(60) * (1 + D(growth)) ** (year - 1)
                    cumulative_capacity += D(cap) * income
                    cumulative_use = min(D(loss), cumulative_capacity)
                    used = cumulative_use - previous_use
                    cash = before - D('.25') * (income - used)
                    self.assertDecimalClose(state.tax.income_before_losses, income)
                    self.assertDecimalClose(state.tax.loss_used, used)
                    self.assertDecimalClose(state.tax.closing_loss, max(D(loss) - cumulative_capacity, D(0)))
                    self.assertDecimalClose(state.pretax_cash_flow, before)
                    self.assertDecimalClose(state.cash_flow, cash)
                    direct += cash / D('1.10') ** year
                    previous_use = cumulative_use
                count = result.exhaustion_year
                self.assertEqual(previous_use, D(loss))
                self.assertEqual(count, len(result.transition))
                if count:
                    previous_capacity = sum((D(cap) * D(100) * (1 + D(growth)) ** year
                                             for year in range(count - 1)), D(0))
                    self.assertLess(previous_capacity, D(loss))
                next_normal = (D(60) - D('.25') * D(100)) * (1 + D(growth)) ** count
                direct += next_normal / (D('.10') - D(growth)) / D('1.10') ** count
                self.assertDecimalClose(result.normal_tax_value, normal)
                self.assertDecimalClose(result.continuing_value, direct)
                benefit = sum((D('.25') * row.tax.loss_used / D('1.10') ** row.year
                               for row in result.transition), D(0))
                self.assertDecimalClose(result.tax_benefit_present_value, benefit)
                self.assertDecimalClose(result.continuing_value, normal + benefit)

    def test_zero_balance_and_exact_or_partial_final_year(self):
        empty = continuation(opening_loss=D(0))
        self.assertEqual((empty.transition, empty.exhaustion_year, empty.tax_benefit_present_value), ((), 0, D(0)))
        exact = continuation(opening_loss=D(160), growth=D(0), max_transition_years=2)
        self.assertEqual(exact.exhaustion_year, 2)
        self.assertEqual(tuple(row.tax.loss_used for row in exact.transition), (D(80), D(80)))
        partial = continuation(opening_loss=D(170), growth=D(0))
        self.assertEqual(partial.exhaustion_year, 3)
        self.assertEqual(tuple(row.tax.loss_used for row in partial.transition), (D(80), D(80), D(10)))
        self.assertEqual(partial.transition[-1].tax.cash_tax, D('22.5'))
        small_remainder = continuation(opening_loss=D('160.00000000000000000001'), growth=D(0))
        self.assertEqual(small_remainder.exhaustion_year, 3)
        self.assertEqual(small_remainder.transition[-1].tax.loss_used, D('1e-20'))

    def test_first_payment_is_one_standard_year_after_valuation(self):
        result = continuation(opening_loss=D(40), growth=D(0), max_offset_fraction=D(1))
        first, = result.transition
        self.assertEqual((first.year, result.exhaustion_year), (1, 1))
        with localcontext() as context:
            context.prec = 50
            self.assertEqual(first.discount_factor, D(1) / D('1.10'))
            self.assertDecimalClose(result.tax_benefit_present_value, D(10) / D('1.10'))

    def test_temporary_losses_leave_investment_cash_and_discounting_unchanged(self):
        small = continuation(opening_loss=D(40))
        large = continuation(opening_loss=D(240))
        self.assertEqual(small.normal_tax_value, large.normal_tax_value)
        for left, right in zip(small.transition, large.transition):
            self.assertEqual((left.pretax_cash_flow, left.normal_cash_flow, left.discount_factor),
                             (right.pretax_cash_flow, right.normal_cash_flow, right.discount_factor))
        higher_investment = continuation(first_year_pretax_cash_flow=D(40))
        self.assertEqual(large.tax_benefit_present_value, higher_investment.tax_benefit_present_value)
        self.assertEqual(tuple(row.tax for row in large.transition), tuple(row.tax for row in higher_investment.transition))
        with localcontext() as context:
            context.prec = 50
            self.assertDecimalClose(large.continuing_value - higher_investment.continuing_value,
                                    D(20) / D('.07'))

    def test_zero_tax_rate_and_negative_pretax_cash_flow(self):
        result = continuation(tax_rate=D(0), first_year_pretax_cash_flow=D(-10))
        self.assertGreater(result.exhaustion_year, 0)
        self.assertEqual(result.tax_benefit_present_value, D(0))
        self.assertTrue(all(row.tax.cash_tax == 0 for row in result.transition))
        self.assertLess(result.continuing_value, 0)
        self.assertEqual(result.continuing_value, result.normal_tax_value)

    def test_transition_limit_preserves_remaining_balance_in_error(self):
        for rate in (D(0), D('.25')):
            with self.subTest(rate=rate), self.assertRaises(TaxLossTransitionLimitError) as caught:
                continuation(opening_loss=D(170), growth=D(0), tax_rate=rate, max_transition_years=2)
            self.assertEqual(caught.exception.remaining_loss, D(10))
            self.assertEqual(caught.exception.max_transition_years, 2)

    def test_invalid_decimal_values_and_policy_domains_are_rejected(self):
        valid = TaxLossPeriod(D(10), D('.25'), D('.8'))
        for value in (D('NaN'), D('sNaN'), D('Infinity'), D('-Infinity'), 1, .8, True):
            with self.subTest(opening=value), self.assertRaises(ValueError):
                calculate_tax_losses(value, (valid,))
            for field in ('income_before_losses', 'tax_rate', 'max_offset_fraction'):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    calculate_tax_losses(D(1), (replace(valid, **{field: value}),))
        for field, value in (('tax_rate', D('-.1')), ('tax_rate', D('1.1')),
                             ('max_offset_fraction', D(0)), ('max_offset_fraction', D('-.1')),
                             ('max_offset_fraction', D('1.1'))):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                calculate_tax_losses(D(1), (replace(valid, **{field: value}),))
        with self.assertRaises(ValueError):
            calculate_tax_losses(D(-1), (valid,))
        with self.assertRaises(ValueError):
            calculate_tax_losses(D(1), (D(10),))
        # A positive fraction arbitrarily close to zero remains a valid cap.
        tiny = calculate_tax_losses(D(1), (replace(valid, max_offset_fraction=D('1e-20')),))
        self.assertEqual(tiny.periods[0].loss_used, D('1e-19'))

    def test_continuation_domains_and_resource_limit_type(self):
        invalid = [('opening_loss', D(-1)), ('first_year_tax_base', D(0)),
                   ('first_year_tax_base', D(-1)), ('first_year_pretax_cash_flow', D('NaN')),
                   ('tax_rate', D('1.1')), ('growth', D('-.01')),
                   ('discount_rate', D('.03')), ('discount_rate', D(0)),
                   ('max_offset_fraction', D(0)), ('max_offset_fraction', D('1.01')),
                   ('max_transition_years', 0), ('max_transition_years', -1),
                   ('max_transition_years', True), ('max_transition_years', 2.0)]
        for field, value in invalid:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                continuation(**{field: value})
        for field in ('first_year_tax_base', 'first_year_pretax_cash_flow', 'tax_rate',
                      'growth', 'discount_rate', 'max_offset_fraction'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                continuation(**{field: D('Infinity')})

    def test_numeric_context_is_isolated_and_underflow_is_not_silently_zero(self):
        expected = continuation()
        with localcontext() as context:
            context.prec = 7
            context.rounding = ROUND_DOWN
            context.traps[Inexact] = True
            self.assertEqual(continuation(), expected)
            self.assertEqual((context.prec, context.rounding, context.traps[Inexact]), (7, ROUND_DOWN, True))
        with self.assertRaises(Underflow):
            calculate_tax_losses(D(1), (TaxLossPeriod(D('1e-999999'), D('.25'), D('1e-100')),))
        with self.assertRaises(Overflow):
            continuation(opening_loss=D('1e999999'), first_year_tax_base=D('1e999999'),
                         max_offset_fraction=D('.01'), growth=D(10), discount_rate=D(11))

    def test_input_precision_cannot_round_offset_above_original_positive_base(self):
        too_precise = D('0.' + '9' * 51)
        with self.assertRaisesRegex(ValueError, '50 significant digits'):
            calculate_tax_losses(D(2), (TaxLossPeriod(too_precise, D('.25')),))
        precise_balance = D('1.' + '0' * 50 + '1')
        result = continuation(opening_loss=precise_balance)
        self.assertEqual(result.transition[0].tax.loss_used, precise_balance)
        self.assertEqual(result.transition[0].tax.closing_loss, D(0))
        exact_with_trailing_zeros = D('1.' + '0' * 70)
        state, = calculate_tax_losses(D(2), (TaxLossPeriod(exact_with_trailing_zeros, D(1)),)).periods
        self.assertEqual((state.loss_used, state.taxable_income, state.cash_tax), (D(1), D(0), D(0)))

    def test_balance_update_cannot_silently_lose_a_small_new_loss(self):
        periods = tuple(TaxLossPeriod(D(income), D(1)) for income in ('-1', '1e50', '1'))
        result = calculate_tax_losses(D('1e50'), periods)
        self.assertEqual(tuple(state.closing_loss for state in result.periods[1:]), (D(1), D(0)))
        self.assertEqual(Fraction(result.periods[0].closing_loss), Fraction(D('1e50')) + 1)
        self.assertTrue(all(state.cash_tax == 0 for state in result.periods))

    def test_exact_balance_survives_separate_calls_and_extreme_scale_differences(self):
        balance = D('1e50')
        incomes = ('-1e-80', '1e50', '1')
        states = []
        for income in incomes:
            result = calculate_tax_losses(balance, (TaxLossPeriod(D(income), D(1), D(1)),))
            state, = result.periods
            self.assertEqual(Fraction(state.closing_loss),
                             Fraction(balance) + Fraction(state.new_loss) - Fraction(state.loss_used))
            self.assertGreaterEqual(state.taxable_income, D(0))
            self.assertGreaterEqual(state.cash_tax, D(0))
            states.append(state)
            balance = result.closing_loss
        self.assertEqual(states[1].closing_loss, D('1e-80'))
        self.assertEqual(states[2].loss_used, D('1e-80'))
        self.assertEqual(balance, D(0))

    def test_precise_opening_loss_keeps_last_residue_in_continuation(self):
        opening = D('160.' + '0' * 79 + '1')
        result = continuation(opening_loss=opening, growth=D(0), max_transition_years=3)
        self.assertEqual(result.exhaustion_year, 3)
        self.assertEqual(tuple(row.tax.loss_used for row in result.transition), (D(80), D(80), D('1e-80')))
        self.assertEqual(result.transition[-1].tax.closing_loss, D(0))

    def test_growing_capacity_exhausts_in_the_independently_known_year(self):
        result = continuation()
        self.assertEqual(result.exhaustion_year, 3)
        self.assertEqual(tuple(row.tax.loss_used for row in result.transition),
                         (D('80'), D('82.4'), D('77.6')))


if __name__ == '__main__':
    unittest.main()

