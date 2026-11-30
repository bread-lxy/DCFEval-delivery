"""Composition tests use analytical perpetuities, not company reference files."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, Inexact, ROUND_UP, localcontext
import unittest

from dcfbench.equity_bridge import DistributionConditions, DistributionPlan
from dcfbench.financial_policies import (
    AnnualTiming, CashProfitPeriod, CashProfitPlan, CashProfitTerminal,
    IndustrialPlan, IndustrialSegment, IndustrialTaxGroup, RequiredEquityPlan, RunRateTiming,
)
from dcfbench.model import BridgeItem, CostOfCapital, ForecastPeriod, TerminalAssumptions
from dcfbench.valuation import (
    AnnualOperatingPlan, CashFlowBusiness, OwnershipTerms, ValuationPlan, value_valuation,
)


def analytical_plan():
    start, end = date(2024, 12, 31), date(2025, 12, 31)
    run_rate = RunRateTiming(start, (end,), ('FY2025',))
    annual = AnnualTiming(start, start, (end,), ('FY2025',), 'actual_fiscal_year')
    capital = CostOfCapital(D('.1'), D(0), D(1), D(0), D(0), D('.2'))
    ebit = AnnualOperatingPlan(
        start, start, start, D(1000), D(0),
        (ForecastPeriod(end, D(0), D('.1'), D('.2'), D('.01'), D('.01'), D(0), capital),),
        TerminalAssumptions(D(0), D('.1'), D('.2'), D('.1'), capital),
    )
    cash = CashProfitPlan(
        annual, D(1000), D(0), (CashProfitPeriod(D(0), D('.1'), D(0), D(0), D(0)),),
        D('.2'), D('.1'), CashProfitTerminal(D(0), D('.1'), D(0), D(0), D(0)),
    )
    finance = RequiredEquityPlan(run_rate, D(100), D(10), (D(0),), (D(0),), D('.1'), D(0))
    industrial = IndustrialPlan(
        run_rate,
        (IndustrialSegment('factory', D(1000), D(100), (D(0),), (D(0),), D('.01'), D('.01'), D(0)),),
        (IndustrialTaxGroup('industrial', ('factory',), D('.2'), D('.1'), D(0), D(0), (D(0),), D(0)),),
    )
    return ValuationPlan(
        start, 'USD', 'millions', D(1000000), 'One million existing common shares at the valuation date',
        industrial,
        (CashFlowBusiness('annual', ebit), CashFlowBusiness('cash', cash), CashFlowBusiness('finance', finance)),
        (OwnershipTerms('industrial', D('.75'), (BridgeItem('factory_debt', D(80), 'subtract'),)),
         OwnershipTerms('annual', D(1), (BridgeItem('annual_excess_cash', D(20), 'add'),)),
         OwnershipTerms('cash', D('.5'), (BridgeItem('cash_debt', D(200), 'subtract'),)),
         OwnershipTerms('finance', D('.6'), ())),
        (BridgeItem('parent_claim', D(20), 'subtract'),),
    )


class ValuationCompositionTests(unittest.TestCase):
    def assertClose(self, actual, expected):
        self.assertLess(abs(actual - expected), D('1e-43'))

    def test_four_cash_policies_feed_one_ownership_bridge(self):
        result = value_valuation(analytical_plan())
        for name in ('industrial', 'annual', 'cash'):
            self.assertClose(result.business_values[name].value, D(800))
            self.assertClose(result.business_values[name].cash_flows[0], D(80))
        self.assertClose(result.business_values['finance'].value, D(100))
        # 75%*(800-80) + (800+20) + 50%*(800-200) + 60%*100 - 20.
        self.assertClose(result.equity.parent_equity_value, D(1700))
        self.assertClose(result.equity.value_per_share, D(1700))
        self.assertEqual(result.business_values['finance'].value_basis, 'equity')
        outputs = result.outputs()
        self.assertEqual(outputs['parent.value_per_share'], result.equity.value_per_share)
        self.assertClose(outputs['business.finance.equity_value'], D(100))
        self.assertNotIn('business.finance.enterprise_value', outputs)

    def test_distribution_conserves_original_holder_value_less_cost(self):
        event = DistributionPlan('cash', D('.2'), BridgeItem('distribution_cost', D(5), 'subtract'),
                                 DistributionConditions(True, True, True, True, True))
        result = value_valuation(replace(analytical_plan(), distribution=event))
        outputs = result.outputs()
        self.assertClose(outputs['distribution.equity_value'], D(120))
        self.assertClose(outputs['distribution.parent_equity_value_after'], D(1575))
        self.assertClose(outputs['distribution.combined_value_per_original_share'], D(1695))
        self.assertEqual(outputs['distribution.retained_parent_ownership'], D('.3'))

    def test_annual_terminal_cash_preserves_legacy_reinvestment_arithmetic(self):
        plan = analytical_plan()
        annual = plan.cash_flow_businesses[0]
        terminal = replace(annual.policy.terminal,
            growth=D('0.079999999999999999999999999999999999999999999999999'),
            return_on_new_invested_capital=D('.08'))
        isolated = replace(plan, industrial=None,
            cash_flow_businesses=(replace(annual, policy=replace(annual.policy, terminal=terminal)),),
            ownership=plan.ownership[1:2], parent_adjustments=())
        value = value_valuation(isolated).business_values['annual']
        # At 50 digits the legacy funded-cash numerator is 1E-48. Computing
        # NOPAT * (1 - rounded_growth_to_ROIC) instead gives 8.64E-49.
        # This checks preserved calculator arithmetic, not exact real-number
        # valuation at an arbitrarily close reinvestment boundary.
        self.assertEqual(value.terminal_cash_flow, D('1e-48'))

    def test_no_precomputed_operating_value_can_enter_original_task(self):
        plan = analytical_plan()
        group = replace(plan.industrial.tax_groups[0], residual_operating_value=D(1))
        with self.assertRaisesRegex(ValueError, 'Precomputed residual'):
            value_valuation(replace(plan, industrial=replace(plan.industrial, tax_groups=(group,))))

    def test_no_business_can_be_silently_omitted_or_counted_twice(self):
        plan = analytical_plan()
        for ownership in (plan.ownership[:-1], plan.ownership + (plan.ownership[0],),
                          plan.ownership + (OwnershipTerms('unknown', D(1), ()),)):
            with self.subTest(ownership=ownership), self.assertRaisesRegex(ValueError, 'exactly one'):
                value_valuation(replace(plan, ownership=ownership))
        with self.assertRaisesRegex(ValueError, 'Duplicate computed'):
            value_valuation(replace(plan, cash_flow_businesses=plan.cash_flow_businesses + (
                replace(plan.cash_flow_businesses[0], business_id='industrial'),)))

    def test_mixed_valuation_dates_are_rejected(self):
        plan = analytical_plan()
        for index in range(3):
            business = plan.cash_flow_businesses[index]
            if index == 0:
                policy = replace(business.policy, valuation_date=date(2025, 1, 1))
            else:
                policy = replace(business.policy, timing=replace(business.policy.timing,
                                                                 valuation_date=date(2025, 1, 1)))
            businesses = list(plan.cash_flow_businesses)
            businesses[index] = replace(business, policy=policy)
            with self.subTest(policy=index), self.assertRaisesRegex(ValueError, 'share the valuation date'):
                value_valuation(replace(plan, cash_flow_businesses=tuple(businesses)))

    def test_equity_policy_cannot_receive_financing_deduction_again(self):
        plan = analytical_plan()
        finance = replace(plan.ownership[-1], adjustments=(BridgeItem('finance_debt', D(30), 'subtract'),))
        with self.assertRaisesRegex(ValueError, 'second business-level bridge'):
            value_valuation(replace(plan, ownership=plan.ownership[:-1] + (finance,)))

    def test_one_cash_business_does_not_require_industrial_stub(self):
        plan = analytical_plan()
        result = value_valuation(replace(plan, industrial=None, cash_flow_businesses=plan.cash_flow_businesses[:1],
                                         ownership=plan.ownership[1:2], parent_adjustments=()))
        self.assertEqual(set(result.business_values), {'annual'})
        self.assertClose(result.equity.parent_equity_value, D(820))

    def test_identifier_separators_do_not_alias_output_fields(self):
        plan = analytical_plan()
        for identifier in ('bad.path', '', 'with space', '业务'):
            business = replace(plan.cash_flow_businesses[0], business_id=identifier)
            with self.subTest(identifier=identifier), self.assertRaisesRegex(ValueError, 'ASCII'):
                value_valuation(replace(plan, cash_flow_businesses=(business,) + plan.cash_flow_businesses[1:]))

    def test_unknown_policy_fails_closed(self):
        plan = analytical_plan()
        with self.assertRaisesRegex(ValueError, 'Unsupported cash-flow policy'):
            value_valuation(replace(plan, cash_flow_businesses=(CashFlowBusiness('unknown', object()),)))

    def test_caller_context_and_inputs_are_preserved(self):
        plan = analytical_plan()
        original = deepcopy(plan)
        expected = value_valuation(plan).outputs()
        with localcontext() as context:
            context.prec, context.rounding = 7, ROUND_UP
            context.traps[Inexact] = True
            self.assertEqual(value_valuation(plan).outputs(), expected)
            self.assertEqual((context.prec, context.rounding, context.traps[Inexact]), (7, ROUND_UP, True))
        self.assertEqual(plan, original)


if __name__ == '__main__':
    unittest.main()
