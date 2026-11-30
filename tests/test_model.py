"""Analytical controls and financial-condition boundaries for the annual model."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, localcontext
import unittest

from dcfbench.model import (BridgeItem, CostOfCapital, ForecastPeriod, ModelInputs,
                           TerminalAssumptions, continuing_value, cost_of_capital, value_model)


def perpetual_case():
    cost = CostOfCapital(D('.1'), D(0), D(1), D(0), D(0), D('.2'))
    period = ForecastPeriod(date(2025, 12, 31), D(0), D('.1'), D('.2'),
                            D('.01'), D('.01'), D(0), cost)
    terminal = TerminalAssumptions(D(0), D('.1'), D('.2'), D('.1'), cost)
    return ModelInputs(date(2024, 12, 31), date(2024, 12, 31), date(2024, 12, 31),
                       D(1000), D(0), D(10), (period,), terminal,
                       (BridgeItem('cash', D(100), 'add'), BridgeItem('debt', D(20), 'subtract')))


class AnnualModelTests(unittest.TestCase):
    def assertDecimalClose(self, actual, expected):
        self.assertLess(abs(actual - expected), D('1e-40'))

    def test_constant_perpetuity_has_analytical_enterprise_value(self):
        case = perpetual_case()
        for horizon in (1, 2):
            periods = tuple(replace(case.periods[0], period_end=date(2025+i, 12, 31))
                            for i in range(horizon))
            result = value_model(replace(case, periods=periods))
            self.assertDecimalClose(result['enterprise_value'], D(800))
            self.assertDecimalClose(result['value_per_share'], D(88))

    def test_stub_scales_only_remaining_cash_and_discounts_actual_days(self):
        case = replace(perpetual_case(), valuation_date=date(2025, 6, 30))
        result = value_model(case)
        with localcontext() as context:
            context.prec = 50
            remaining = D(184) / D(365)
            expected = (D(80)*remaining + D(800)) / (D('1.1')**remaining)
            self.assertDecimalClose(result['enterprise_value'], expected)
            self.assertDecimalClose(result['forecast'][0]['flow_fraction'], remaining)

    def test_time_varying_discount_rates_are_compounded_in_sequence(self):
        case = perpetual_case()
        second = replace(case.periods[0], period_end=date(2026, 12, 31),
                         capital_cost=replace(case.periods[0].capital_cost, risk_free_rate=D('.2')))
        result = value_model(replace(case, periods=case.periods+(second,)))
        with localcontext() as context:
            context.prec = 50
            expected = D(80)/D('1.1') + D(880)/(D('1.1')*D('1.2'))
            self.assertDecimalClose(result['enterprise_value'], expected)

    def test_actual_365_retains_leap_day(self):
        case = perpetual_case()
        period = replace(case.periods[0], period_end=date(2024, 12, 31))
        case = replace(case, base_period_end=date(2023, 12, 31),
                       valuation_date=date(2023, 12, 31), information_cutoff=date(2023, 12, 31), periods=(period,))
        result = value_model(case)
        with localcontext() as context:
            context.prec = 50
            self.assertDecimalClose(result['enterprise_value'], D(880)/(D('1.1')**(D(366)/D(365))))
            self.assertEqual(result['forecast'][0]['flow_fraction'], D(1))

    def test_terminal_growth_identity_requires_fixed_next_year_nopat(self):
        for growth in (D(0), D('.03'), D('.08')):
            self.assertEqual(continuing_value(D(100), growth, D('.1'), D('.1')), D(1000))
        self.assertNotEqual(value_model(perpetual_case())['terminal_value'],
                            value_model(replace(perpetual_case(), terminal=replace(
                                perpetual_case().terminal, growth=D('.03'))))['terminal_value'])

    def test_bridge_change_has_exact_per_share_effect(self):
        case = perpetual_case()
        updated = replace(case, equity_bridge=case.equity_bridge+(BridgeItem('investment', D(150), 'add'),))
        self.assertDecimalClose(value_model(updated)['value_per_share']-value_model(case)['value_per_share'], D(15))

    def test_negative_ebit_does_not_create_tax_refund(self):
        case = perpetual_case()
        result = value_model(replace(case, periods=(replace(case.periods[0], operating_margin=D('-.1')),)))
        self.assertEqual(result['forecast'][0]['cash_tax'], D(0))
        self.assertEqual(result['forecast'][0]['nopat'], D(-100))

    def test_wacc_uses_market_debt_weight_and_after_tax_cost(self):
        cost = CostOfCapital(D('.04'), D('.05'), D('1.2'), D('.06'), D('.25'), D('.2'))
        self.assertEqual(cost_of_capital(cost), D('.087'))

    def test_operating_tax_and_debt_tax_shield_are_independent_inputs(self):
        case = perpetual_case()
        cost = CostOfCapital(D('.04'), D('.05'), D('1.2'), D('.06'), D('.25'), D(0))
        first = replace(case.periods[0], cash_tax_rate=D('.2'), capital_cost=cost)
        second = replace(first, cash_tax_rate=D('.3'))
        one = value_model(replace(case, periods=(first,)))['forecast'][0]
        two = value_model(replace(case, periods=(second,)))['forecast'][0]
        self.assertEqual(one['wacc'], two['wacc'])
        self.assertNotEqual(one['cash_tax'], two['cash_tax'])

    def test_invalid_financial_conditions_are_rejected(self):
        case = perpetual_case()
        invalid = [replace(case, shares_outstanding=D(0)),
                   replace(case, information_cutoff=date(2025, 1, 1)),
                   replace(case, terminal=replace(case.terminal, growth=D('.1'))),
                   replace(case, terminal=replace(case.terminal, return_on_new_invested_capital=D(0))),
                   replace(case, base_revenue=D('NaN')),
                   replace(case, equity_bridge=(case.equity_bridge[0], case.equity_bridge[0]))]
        for inputs in invalid:
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                value_model(inputs)


if __name__ == '__main__':
    unittest.main()
