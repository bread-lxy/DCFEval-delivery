"""Independent controls for source dependencies and finite financial calibration."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, Inexact, ROUND_UP, localcontext
import unittest

from dcfbench.calibration import (
    AnnualEBITInputs, CalibrationSpec, CapitalCostInputs, ClaimInputs,
    CompletedAnnualRevenue, DirectRevenue, IndustrialInputs, IndustrialSegmentInputs,
    InputRef, MarginSchedule, OwnershipInputs, ProportionalAllocation,
    RequiredEquityInputs, SignedAmounts, SignedInput, TaxGroupInputs,
    compile_valuation, referenced_inputs, required_inputs,
)
from dcfbench.financial_policies import RunRateTiming


def R(name):
    return InputRef(name)


def amount(*terms):
    return SignedAmounts(tuple(SignedInput(R(name), operation) for name, operation in terms))


def raw_for(spec, values):
    return {name: D(str(values[name])) for name in required_inputs(spec)}


def annual_spec():
    start = date(2024, 12, 31)
    business = AnnualEBITInputs(
        'annual', start, start, start, (date(2025, 12, 31), date(2026, 12, 31)),
        DirectRevenue(R('sales')),
        amount(('profit', 'add'), ('gain', 'subtract')), amount(('da', 'add')),
        amount(('cash_capex', 'add'), ('lease_additions', 'add'), ('capital_payables_close', 'add'),
               ('capital_payables_open', 'subtract')),
        amount(('operating_assets', 'add'), ('current_liabilities', 'subtract'), ('capital_payables_close', 'add')),
        (R('growth_1'), R('growth_2')), R('tax'), R('final_margin'), R('final_da'), R('final_capex'),
        CapitalCostInputs(R('risk_free'), R('premium'), R('beta_1'), R('beta_2'), R('debt_rate'),
                          R('debt_weight'), R('debt_tax')),
        R('terminal_growth'), R('terminal_roic'),
    )
    spec = CalibrationSpec(
        start, 'USD', 'millions', amount(('issued', 'add'), ('treasury', 'subtract')), 'Issued less treasury',
        None, (business,), (), (),
        (OwnershipInputs('annual', R('ownership'), (
            ClaimInputs('debt', amount(('debt', 'add'), ('capital_payables_close', 'add')), 'subtract'),)),), (),
    )
    values = dict(sales=1000, profit=150, gain=30, da=40, cash_capex=90, lease_additions=20,
                  capital_payables_open=10, capital_payables_close=25, operating_assets=80,
                  current_liabilities=65, growth_1='.1', growth_2='.05', tax='.25', final_margin='.15',
                  final_da='.04', final_capex='.12', risk_free='.04', premium='.05', beta_1='1.2',
                  beta_2=1, debt_rate='.06', debt_weight='.2', debt_tax='.25', terminal_growth='.02',
                  terminal_roic='.12', issued=11000000, treasury=1000000, ownership=1, debt=50)
    return spec, raw_for(spec, values)


def industrial_spec():
    timing = RunRateTiming(date(2024, 12, 31), (date(2025, 12, 31),), ('FY2025',))
    segments = tuple(IndustrialSegmentInputs(
        name, R(name + '_sales'), amount((name + '_profit', 'add')), (R('growth'),),
        MarginSchedule('absolute', (R(name + '_margin'),)), R('da_ratio'), R('investment_ratio'), R('nwc_ratio'))
        for name in ('a', 'b'))
    groups = tuple(TaxGroupInputs(
        name, (name,), R('tax'), R('discount'), R('terminal_growth'),
        ProportionalAllocation('central', amount(('central_cost', 'add')), (R(name + '_sales'),),
                               (R('a_sales'), R('b_sales'))),
        (R('growth'),)) for name in ('a', 'b'))
    spec = CalibrationSpec(timing.valuation_date, 'EUR', 'millions', amount(('shares', 'add')), 'Existing shares',
                           IndustrialInputs(timing, segments, groups), (), (), (),
                           tuple(OwnershipInputs(name, R('ownership'), ()) for name in ('a', 'b')), ())
    values = dict(a_sales=300, b_sales=700, a_profit=-10, b_profit=70, a_margin='-.05', b_margin='.1',
                  growth=0, da_ratio='.02', investment_ratio='.03', nwc_ratio='.1', tax='.25',
                  discount='.1', terminal_growth='.02', central_cost=20, shares=1000000, ownership=1)
    return spec, raw_for(spec, values)


class CalibrationTests(unittest.TestCase):
    def test_fragment_dependencies_are_typed_unique_and_sorted(self):
        fragment = (amount(('debt', 'add'), ('cash', 'subtract')),
                    [R('debt'), 'unrelated_label', D(7)], None)
        self.assertEqual(referenced_inputs(fragment), ('cash', 'debt'))
        spec, _ = annual_spec()
        self.assertEqual(referenced_inputs(spec), required_inputs(spec))

    def test_fragment_dependencies_reject_invalid_reference_names(self):
        for name in ('', '  ', None, 123):
            with self.subTest(name=name), self.assertRaises(ValueError):
                referenced_inputs((R('valid'), [InputRef(name)]))

    def test_annual_normalization_and_transition_have_independent_expected_values(self):
        spec, raw = annual_spec()
        result = compile_valuation(raw, spec)
        first, last = result.plan.cash_flow_businesses[0].policy.periods
        self.assertEqual(result.derived_amounts['business.annual.normalized_profit'], D(120))
        self.assertEqual(first.operating_margin, D('.12'))
        self.assertEqual(first.depreciation_ratio, D('.04'))
        self.assertEqual(first.capex_ratio, D('.125'))
        self.assertEqual(first.operating_nwc_ratio, D('.04'))
        self.assertEqual(last.operating_margin, D('.15'))
        self.assertEqual((first.capital_cost.levered_beta, last.capital_cost.levered_beta), (D('1.2'), D(1)))
        self.assertEqual(result.plan.share_denominator, D(10000000))

    def test_one_capital_payable_input_updates_investment_nwc_and_financing_claim(self):
        spec, raw = annual_spec()
        before = compile_valuation(raw, spec)
        after = compile_valuation(raw | {'capital_payables_close': D(30)}, spec)
        for name, expected in (('economic_investment', D(130)), ('base_nwc', D(45))):
            self.assertEqual(after.derived_amounts['business.annual.' + name], expected)
            self.assertIn('capital_payables_close', after.dependencies['business.annual.' + name])
        self.assertEqual(after.plan.ownership[0].adjustments[0].amount, D(80))
        self.assertEqual(before.plan.ownership[0].adjustments[0].amount, D(75))
        first = after.plan.cash_flow_businesses[0].policy.periods[0]
        self.assertEqual((first.capex_ratio, first.operating_nwc_ratio), (D('.13'), D('.045')))

    def test_absolute_margin_budget_remains_absolute_when_source_profit_changes(self):
        spec, raw = industrial_spec()
        before = compile_valuation(raw, spec)
        after = compile_valuation(raw | {'a_profit': D(80)}, spec)
        for result in (before, after):
            segment = result.plan.industrial.segments[0]
            with localcontext() as context:
                context.prec = 50
                margin = segment.normalized_base_profit / segment.base_revenue + segment.margin_increment[0]
            self.assertLess(abs(margin - D('-.05')), D('1e-48'))
        self.assertNotEqual(before.plan.industrial.segments[0].margin_increment,
                            after.plan.industrial.segments[0].margin_increment)

    def test_base_increment_budget_moves_with_normalized_source_profit(self):
        spec, raw = industrial_spec()
        segment = replace(spec.industrial.segments[0], margin_schedule=MarginSchedule('base_increment', (R('a_margin'),)))
        spec = replace(spec, industrial=replace(spec.industrial, segments=(segment, spec.industrial.segments[1])))
        result = compile_valuation(raw | {'a_profit': D(90), 'a_margin': D('.02')}, spec)
        actual = result.plan.industrial.segments[0]
        self.assertEqual(actual.margin_increment, (D('.02'),))
        self.assertEqual(actual.normalized_base_profit / actual.base_revenue + actual.margin_increment[0], D('.32'))

    def test_proportional_allocations_conserve_cost_and_react_to_raw_scale(self):
        spec, raw = industrial_spec()
        result = compile_valuation(raw, spec)
        self.assertEqual(tuple(group.central_base_cost for group in result.plan.industrial.tax_groups), (D(6), D(14)))
        changed = compile_valuation(raw | {'a_sales': D(700)}, spec)
        self.assertEqual(tuple(group.central_base_cost for group in changed.plan.industrial.tax_groups), (D(10), D(10)))

    def test_partial_duplicate_or_mismatched_allocations_are_rejected(self):
        spec, raw = industrial_spec()
        first, second = spec.industrial.tax_groups
        bad_allocations = [
            replace(second.central_base_cost, numerator_members=(R('a_sales'),)),
            replace(second.central_base_cost, numerator_members=(R('b_sales'), R('b_sales'))),
            replace(second.central_base_cost, denominator_members=(R('b_sales'),)),
            replace(second.central_base_cost, allocation_id='another_incomplete_pool'),
            replace(second.central_base_cost, total=amount(('central_cost', 'subtract'))),
        ]
        for allocation in bad_allocations:
            changed = replace(spec, industrial=replace(spec.industrial, tax_groups=(first, replace(second, central_base_cost=allocation))))
            with self.subTest(allocation=allocation), self.assertRaisesRegex(ValueError, 'Allocation'):
                compile_valuation(raw, changed)

    def test_nine_month_revenue_completion_is_recomputed_from_original_periods(self):
        spec, raw = annual_spec()
        completed = CompletedAnnualRevenue(R('nine_now'), R('prior_annual'), R('nine_prior'), R('q4_growth'))
        spec = replace(spec, annual_ebit=(replace(spec.annual_ebit[0], revenue=completed),))
        values = raw | dict(nine_now=D(900), prior_annual=D(1000), nine_prior=D(750), q4_growth=D('.1'))
        raw = raw_for(spec, values)
        self.assertEqual(compile_valuation(raw, spec).plan.cash_flow_businesses[0].policy.base_revenue, D(1175))
        self.assertEqual(compile_valuation(raw | {'nine_prior': D(700)}, spec).plan.cash_flow_businesses[0].policy.base_revenue, D(1230))
        for changes in ({'prior_annual': D(700)}, {'q4_growth': D(-1)}, {'nine_now': D(-1)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                compile_valuation(raw | changes, spec)

    def test_financial_base_tax_is_applied_after_gain_normalization_without_loss_refund(self):
        original, _ = annual_spec()
        timing = RunRateTiming(original.valuation_date, (date(2025, 12, 31),), ('FY2025',))
        finance = RequiredEquityInputs('finance', timing, R('capital'), amount(('profit', 'add'), ('gain', 'subtract')),
                                       R('tax'), (R('increment'),), (R('capital_growth'),), R('discount'), R('terminal_growth'))
        spec = replace(original, annual_ebit=(), required_equity=(finance,),
                       ownership=(OwnershipInputs('finance', R('ownership'), ()),))
        values = dict(capital=100, profit=30, gain=10, tax='.25', increment=0, capital_growth='.02',
                      discount='.1', terminal_growth='.02', ownership=1, issued=11000000, treasury=1000000)
        raw = raw_for(spec, values)
        self.assertEqual(compile_valuation(raw, spec).plan.cash_flow_businesses[0].policy.normalized_base_net_income, D(15))
        self.assertEqual(compile_valuation(raw | {'profit': D(5)}, spec).plan.cash_flow_businesses[0].policy.normalized_base_net_income, D(-5))

    def test_missing_extra_boolean_and_nonfinite_primitives_are_rejected(self):
        spec, raw = annual_spec()
        invalid = [dict(raw, unexpected=D(0)), {name: value for name, value in raw.items() if name != 'sales'},
                   raw | {'sales': True}, raw | {'sales': D('NaN')}, raw | {'sales': D('Infinity')}]
        for values in invalid:
            with self.subTest(values=list(values)), self.assertRaises(ValueError):
                compile_valuation(values, spec)

    def test_duplicate_terms_and_nonpositive_net_shares_are_rejected(self):
        spec, raw = annual_spec()
        bad = replace(spec, share_denominator=amount(('issued', 'add'), ('issued', 'add'), ('treasury', 'subtract')))
        with self.assertRaisesRegex(ValueError, 'twice'):
            compile_valuation(raw, bad)
        with self.assertRaisesRegex(ValueError, 'positive'):
            compile_valuation(raw | {'treasury': raw['issued']}, spec)

    def test_inputs_and_caller_decimal_context_are_unchanged(self):
        spec, raw = annual_spec()
        original = deepcopy((spec, raw))
        expected = compile_valuation(raw, spec)
        with localcontext() as context:
            context.prec, context.rounding = 7, ROUND_UP
            context.traps[Inexact] = True
            self.assertEqual(compile_valuation(raw, spec), expected)
            self.assertEqual((context.prec, context.rounding, context.traps[Inexact]), (7, ROUND_UP, True))
        self.assertEqual((spec, raw), original)


if __name__ == '__main__':
    unittest.main()
