"""Cash-profit loss carryforwards, stable transitions and typed calibration."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, localcontext
import json
import unittest

from dcfbench.calibration import (
    CalibrationSpec, CashProfitInputs, CashProfitPeriodInputs, CashProfitTerminalInputs,
    DirectRevenue, InputRef, OwnershipInputs, SignedAmounts, SignedInput, TaxLossInputs,
    compile_valuation, required_inputs,
)
from dcfbench.calibration_io import dumps_calibration, loads_calibration
from dcfbench.financial_policies import (
    AnnualTiming, CashProfitPeriod, CashProfitTerminal, CashProfitPlan, TaxLossPolicy,
    value_cash_profit,
)
from dcfbench.tax_losses import TaxLossTransitionLimitError
from dcfbench.valuation import value_valuation
from dcfbench.valuation_io import dumps_valuation, loads_valuation


def cash_plan(*, margins=('.3',), tax_losses=None, terminal_growth='.02'):
    timing = AnnualTiming(date(2023, 12, 31), date(2023, 12, 31),
                          tuple(date(2024 + i, 12, 31) for i in range(len(margins))),
                          tuple(f'y{i + 1}' for i in range(len(margins))), 'actual_fiscal_year')
    periods = tuple(CashProfitPeriod(D(0), D(margin), D('.1'), D('.05'), D('.1'))
                    for margin in margins)
    return CashProfitPlan(timing, D(100), D('.1'), periods, D('.25'), D('.1'),
                          CashProfitTerminal(D(terminal_growth), D('.3'), D('.1'), D('.05'), D('.1')),
                          tax_losses)


def calibration(*, with_losses=True):
    reference = InputRef
    direct = cash_plan()
    losses = TaxLossInputs(reference('losses'), reference('cap'), 20) if with_losses else None
    cash = CashProfitInputs(
        'operations', direct.timing, DirectRevenue(reference('sales')), reference('nwc'),
        (CashProfitPeriodInputs(reference('growth'), reference('margin'), reference('depreciation'),
                                reference('investment'), reference('nwc')),),
        reference('tax'), reference('discount'),
        CashProfitTerminalInputs(reference('terminal_growth'), reference('margin'),
                                 reference('depreciation'), reference('investment'), reference('nwc')),
        losses)
    spec = CalibrationSpec(
        direct.timing.valuation_date, 'USD', 'units',
        SignedAmounts((SignedInput(reference('shares'), 'add'),)), 'specified period-end shares',
        None, (), (cash,), (), (OwnershipInputs('operations', reference('ownership'), ()),), ())
    raw = {name: D(value) for name, value in {
        'sales': '100', 'nwc': '.1', 'growth': '0', 'margin': '.3', 'depreciation': '.1',
        'investment': '.05', 'tax': '.25', 'discount': '.1', 'terminal_growth': '.02',
        'shares': '10', 'ownership': '1',
    }.items()}
    if with_losses:
        raw.update(losses=D(80), cap=D('.8'))
    return raw, spec


class CashProfitTaxLossTests(unittest.TestCase):
    def assertDecimalClose(self, actual, expected):
        with localcontext() as context:
            context.prec = 50
            self.assertLessEqual(abs(actual - expected), D('1e-40') * max(D(1), abs(expected)))

    def test_none_keeps_existing_output_fields_and_amounts(self):
        result = value_cash_profit(cash_plan())
        row = result.forecast['y1']
        self.assertEqual(set(row), {
            'annual_revenue', 'annual_cash_operating_profit', 'annual_tax_depreciation',
            'annual_cash_tax', 'annual_economic_investment', 'period_fraction', 'opening_nwc',
            'closing_nwc', 'change_nwc', 'fcff', 'discount_years', 'discount_factor', 'present_value'})
        self.assertEqual(set(result.terminal), {
            'revenue', 'cash_operating_profit', 'tax_depreciation', 'cash_tax', 'economic_investment',
            'closing_nwc', 'change_nwc', 'fcff', 'value', 'present_value'})
        self.assertEqual(row['annual_cash_tax'], D(5))
        self.assertEqual(row['fcff'], D(20))
        self.assertEqual(result.terminal['value'], D('252.5'))
        with localcontext() as context:
            context.prec = 50
            self.assertDecimalClose(result.enterprise_value,
                                    D('272.5') / D('1.1') ** (D(366) / D(365)))

    def test_zero_loss_with_positive_income_matches_legacy_values(self):
        plan = cash_plan(margins=('.3', '.3'))
        legacy = value_cash_profit(plan)
        actual = value_cash_profit(replace(plan, tax_losses=TaxLossPolicy(D(0), D('.8'))))
        for period, old in legacy.forecast.items():
            for name, value in old.items():
                self.assertDecimalClose(actual.forecast[period][name], value)
            self.assertEqual(actual.forecast[period]['closing_tax_loss'], D(0))
        for name, value in legacy.terminal.items():
            self.assertDecimalClose(actual.terminal[name], value)
        self.assertEqual(actual.terminal['exhaustion_year'], 0)
        self.assertEqual(actual.terminal['tax_benefit_value'], D(0))
        self.assertDecimalClose(actual.enterprise_value, legacy.enterprise_value)

    def test_explicit_loss_survives_to_later_profit_and_is_not_refunded(self):
        plan = cash_plan(margins=('.0', '.3'), tax_losses=TaxLossPolicy(D(0)))
        result = value_cash_profit(plan)
        first, second = result.forecast.values()
        self.assertEqual((first['taxable_income_before_losses'], first['new_tax_loss'],
                          first['closing_tax_loss'], first['cash_tax']), (D(-10), D(10), D(10), D(0)))
        self.assertEqual((second['opening_tax_loss'], second['tax_loss_used'],
                          second['closing_tax_loss'], second['cash_tax']), (D(10), D(10), D(0), D('2.5')))
        self.assertEqual(result.terminal['opening_tax_loss'], D(0))

    def test_fraction_limit_keeps_positive_balance_and_positive_cash_tax(self):
        result = value_cash_profit(cash_plan(tax_losses=TaxLossPolicy(D(80), D('.8'), 20)))
        row = result.forecast['y1']
        self.assertEqual((row['taxable_income_before_losses'], row['tax_loss_used'],
                          row['closing_tax_loss'], row['taxable_income'], row['cash_tax']),
                         (D(20), D(16), D(64), D(4), D(1)))
        self.assertEqual(row['cash_tax'], row['annual_cash_tax'])
        self.assertEqual(result.terminal['opening_tax_loss'], D(64))
        self.assertEqual(result.terminal['first_year_tax_loss_used'], D('16.32'))
        self.assertEqual(result.terminal['cash_tax'], D('1.02'))
        self.assertEqual(result.terminal['normal_cash_tax'], D('5.1'))

    def test_all_prior_losses_enter_terminal_opening_balance(self):
        result = value_cash_profit(cash_plan(margins=('.0', '-.1'),
                                             tax_losses=TaxLossPolicy(D(7), D(1), 20)))
        self.assertEqual(result.forecast['y1']['closing_tax_loss'], D(17))
        self.assertEqual(result.forecast['y2']['closing_tax_loss'], D(37))
        self.assertEqual(result.terminal['opening_tax_loss'], D(37))
        self.assertEqual(result.terminal['exhaustion_year'], 2)

    def test_terminal_value_matches_independent_cash_then_normal_tail(self):
        plan = cash_plan(tax_losses=TaxLossPolicy(D(80), D('.8'), 20))
        result = value_cash_profit(plan)
        terminal = result.terminal
        with localcontext() as context:
            context.prec = 50
            growth, discount, cap, loss = D('.02'), D('.1'), D('.8'), D(64)
            first_income = D('20.4')
            first_pretax_cash = D('30.6') - D('5.1') - D('.2')
            normal_first = first_pretax_cash - D('.25') * first_income
            capacity, previous_used, direct_value = D(0), D(0), D(0)
            for year in range(1, 21):
                multiplier = (1 + growth) ** (year - 1)
                income = first_income * multiplier
                capacity += cap * income
                cumulative_used = min(loss, capacity)
                used = cumulative_used - previous_used
                cash = first_pretax_cash * multiplier - D('.25') * (income - used)
                direct_value += cash / (1 + discount) ** year
                if year == 1:
                    self.assertDecimalClose(terminal['fcff'], cash)
                if cumulative_used == loss:
                    break
                previous_used = cumulative_used
            self.assertEqual(cumulative_used, loss)
            self.assertLess(previous_used, loss)
            self.assertEqual(terminal['exhaustion_year'], year)
            direct_value += (normal_first * (1 + growth) ** year / (discount - growth)
                             / (1 + discount) ** year)
            self.assertDecimalClose(terminal['value'], direct_value)
            self.assertDecimalClose(terminal['normal_tax_value'], normal_first / (discount - growth))
            self.assertDecimalClose(terminal['value'], terminal['normal_tax_value'] + terminal['tax_benefit_value'])
            end_factor = D(1) / (1 + discount) ** (D(366) / D(365))
            self.assertDecimalClose(terminal['present_value'], direct_value * end_factor)
            self.assertDecimalClose(result.enterprise_value,
                                    result.forecast_present_value + direct_value * end_factor)
            self.assertNotEqual(terminal['value'], terminal['fcff'] / (discount - growth))

    def test_tax_losses_do_not_change_investment_working_capital_or_discounting(self):
        base = cash_plan(margins=('.0', '.3'))
        legacy = value_cash_profit(base)
        losses = value_cash_profit(replace(base, tax_losses=TaxLossPolicy(D(80), D('.8'), 20)))
        fields = ('annual_revenue', 'annual_cash_operating_profit', 'annual_tax_depreciation',
                  'annual_economic_investment', 'period_fraction', 'opening_nwc', 'closing_nwc',
                  'change_nwc', 'discount_years', 'discount_factor')
        for period in legacy.forecast:
            for field in fields:
                self.assertEqual(losses.forecast[period][field], legacy.forecast[period][field])
        for field in ('revenue', 'economic_investment', 'closing_nwc', 'change_nwc'):
            self.assertEqual(losses.terminal[field], legacy.terminal[field])

    def test_loss_policy_requires_full_tax_year_and_supported_terminal(self):
        policy = TaxLossPolicy(D(10))
        base = cash_plan()
        stub = replace(base, timing=replace(base.timing, valuation_date=date(2024, 6, 30)))
        value_cash_profit(stub)
        with self.assertRaisesRegex(ValueError, 'complete first tax year'):
            value_cash_profit(replace(stub, tax_losses=policy))
        # The full leap fiscal year is valid with actual_fiscal_year; it is
        # still rejected by the existing actual_365 operating-year condition.
        with self.assertRaisesRegex(ValueError, '365-day'):
            value_cash_profit(replace(base, timing=replace(base.timing, first_period_basis='actual_365'),
                                      tax_losses=policy))
        for terminal in (replace(base.terminal, growth=D('-.01')),
                         replace(base.terminal, cash_margin=D('.1'))):
            value_cash_profit(replace(base, terminal=terminal))
            with self.assertRaises(ValueError):
                value_cash_profit(replace(base, terminal=terminal, tax_losses=policy))

    def test_transition_budget_failure_propagates_without_truncation(self):
        with self.assertRaises(TaxLossTransitionLimitError) as caught:
            value_cash_profit(cash_plan(tax_losses=TaxLossPolicy(D(80), D('.8'), 1)))
        self.assertEqual(caught.exception.remaining_loss, D('47.68'))
        for policy in (TaxLossPolicy(D(-1)), TaxLossPolicy(D(10), D(0)),
                       TaxLossPolicy(D(10), D(1), True)):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                value_cash_profit(cash_plan(tax_losses=policy))

    def test_calibration_adds_only_the_two_explicit_references_and_dependencies(self):
        raw, spec = calibration()
        old_raw, old_spec = calibration(with_losses=False)
        self.assertEqual(set(required_inputs(spec)) - set(required_inputs(old_spec)), {'losses', 'cap'})
        compiled = compile_valuation(raw, spec)
        tax_policy = compiled.plan.cash_flow_businesses[0].policy.tax_losses
        self.assertEqual(tax_policy, TaxLossPolicy(D(80), D('.8'), 20))
        self.assertEqual(compiled.dependencies['business.operations.tax_losses.opening_loss'], ('losses',))
        self.assertEqual(compiled.dependencies['business.operations.tax_losses.max_offset_fraction'], ('cap',))
        self.assertFalse(any('max_transition_years' in name for name in required_inputs(spec)))
        self.assertIsNone(compile_valuation(old_raw, old_spec).plan.cash_flow_businesses[0].policy.tax_losses)
        with self.assertRaisesRegex(ValueError, 'Primitive input mismatch'):
            compile_valuation({key: value for key, value in raw.items() if key != 'losses'}, spec)

    def test_calibration_and_valuation_round_trip_with_integer_budget(self):
        raw, spec = calibration()
        recipe_text = dumps_calibration(spec)
        restored_spec = loads_calibration(recipe_text)
        self.assertEqual(restored_spec, spec)
        self.assertIs(type(restored_spec.cash_profit[0].tax_losses.max_transition_years), int)
        plan = compile_valuation(raw, spec).plan
        restored_plan = loads_valuation(dumps_valuation(plan))
        self.assertEqual(restored_plan, plan)
        self.assertEqual(value_valuation(restored_plan), value_valuation(plan))

    def test_old_serialized_recipes_and_plans_allow_absent_optional_policy(self):
        raw, spec = calibration(with_losses=False)
        recipe = json.loads(dumps_calibration(spec))
        self.assertIsNone(recipe['specification']['cash_profit'][0].pop('tax_losses'))
        self.assertEqual(loads_calibration(json.dumps(recipe)), spec)
        plan = compile_valuation(raw, spec).plan
        document = json.loads(dumps_valuation(plan))
        self.assertIsNone(document['cash_flow_businesses'][0]['parameters'].pop('tax_losses'))
        self.assertEqual(loads_valuation(json.dumps(document)), plan)


if __name__ == '__main__':
    unittest.main()
