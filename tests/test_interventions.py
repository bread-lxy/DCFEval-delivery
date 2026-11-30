"""Controls for the predeclared valid financial intervention domain."""
from datetime import date
from copy import deepcopy
from dataclasses import asdict, replace
from decimal import Decimal as D, Inexact, ROUND_UP, localcontext
from pathlib import Path
import unittest

from dcfbench.calibration import (
    CalibrationSpec, CashProfitInputs, CashProfitPeriodInputs, CashProfitTerminalInputs,
    ClaimInputs, DirectRevenue, IndustrialInputs, IndustrialSegmentInputs, InputRef,
    MarginSchedule, OwnershipInputs, ProportionalAllocation, RequiredEquityInputs,
    SignedAmounts, SignedInput, TaxGroupInputs,
)
from dcfbench.financial_policies import AnnualTiming, RunRateTiming
from dcfbench.interventions import (
    InputIntervention, build_interventions, build_joint_interventions, complete_valuation,
)


def fixture():
    def amount(identifier):
        return SignedAmounts((SignedInput(InputRef(identifier), 'add'),))
    timing = RunRateTiming(date(2024, 12, 31), (date(2025, 12, 31),), ('FY2025',))
    business = RequiredEquityInputs(
        'finance', timing, InputRef('capital'), amount('profit'), InputRef('tax'),
        (InputRef('return_increment'),), (InputRef('capital_growth'),),
        InputRef('cost_of_equity'), InputRef('terminal_growth'))
    recipe = CalibrationSpec(timing.valuation_date, 'USD', 'millions', amount('shares'),
        'Individual shares', None, (), (), (business,),
        (OwnershipInputs('finance', InputRef('ownership'), ()),), ())
    values = dict(capital='100', profit='20', tax='.25', return_increment='0',
        capital_growth='.3', cost_of_equity='.1', terminal_growth='.02', shares='101', ownership='1')
    return recipe, {name: D(value) for name, value in values.items()}


class InterventionTests(unittest.TestCase):
    def test_all_editable_primitives_have_valid_changes_and_fixed_fields_stay_fixed(self):
        recipe, raw = fixture()
        before = raw.copy()
        plan = build_interventions(raw, recipe, fixed_inputs=frozenset({'ownership'}),
                                   integer_inputs=frozenset({'shares'}))
        self.assertFalse(plan.uncovered_inputs)
        changed = [next(iter(item.overrides)) for item in plan.scenarios[1:]]
        self.assertEqual(set(changed), set(raw) - {'ownership'})
        self.assertEqual(len(changed), len(set(changed)))
        self.assertEqual(raw, before)
        for item in plan.scenarios:
            complete_valuation(raw | item.overrides, recipe)
        share_change = next(item.overrides['shares'] for item in plan.scenarios if 'shares' in item.overrides)
        self.assertEqual(share_change, D(106))

    def test_negative_interim_funding_call_is_allowed(self):
        recipe, raw = fixture()
        result = complete_valuation(raw, recipe)
        self.assertEqual(result.business_values['finance'].cash_flows[0], D(-15))
        self.assertGreater(result.equity.parent_equity_value, 0)

    def test_negative_final_common_equity_is_outside_declared_domain(self):
        recipe, raw = fixture()
        with self.assertRaisesRegex(ValueError, 'Negative business common equity'):
            complete_valuation(raw | {'profit': D(-100)}, recipe)

    def test_boundaries_choose_legal_direction_and_small_zero_probe(self):
        recipe, raw = fixture()
        plan = build_interventions(raw, recipe)
        changes = {key: value for item in plan.scenarios for key, value in item.overrides.items()}
        self.assertEqual(changes['ownership'], D('.95'))
        self.assertEqual(changes['return_increment'], D('.001'))

    def test_input_contract_errors_precede_generation(self):
        recipe, raw = fixture()
        for options in ({'fixed_inputs': frozenset({'unknown'})}, {'integer_inputs': frozenset({'tax'})}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                build_interventions(raw, recipe, **options)
        with self.assertRaises(ValueError):
            build_interventions({key: value for key, value in raw.items() if key != 'shares'},
                                recipe, integer_inputs=frozenset({'shares'}))

    def test_generator_ignores_external_decimal_rounding_and_traps(self):
        recipe, raw = fixture()
        expected = build_interventions(raw, recipe)
        with localcontext() as context:
            context.prec = 7
            context.rounding = ROUND_UP
            context.traps[Inexact] = True
            self.assertEqual(build_interventions(raw, recipe), expected)


def claim(identifier, field, treatment='add'):
    return ClaimInputs(identifier, SignedAmounts((SignedInput(InputRef(field), 'add'),)), treatment)


def cash_fixture():
    """An operating value of exactly 200 before separate equity claims."""
    start = date(2024, 12, 31)
    timing = AnnualTiming(start, start, (date(2025, 12, 31),), ('FY2025',), 'actual_365')
    fields = tuple(InputRef(name) for name in ('growth', 'margin', 'depreciation', 'investment', 'nwc'))
    business = CashProfitInputs('operating', timing, DirectRevenue(InputRef('sales')), InputRef('nwc'),
        (CashProfitPeriodInputs(*fields),), InputRef('tax'), InputRef('discount'),
        CashProfitTerminalInputs(InputRef('terminal_growth'), *fields[1:]))
    recipe = CalibrationSpec(start, 'USD', 'millions',
        SignedAmounts((SignedInput(InputRef('shares'), 'add'),)), 'Individual shares',
        None, (), (business,), (), (OwnershipInputs('operating', InputRef('ownership'), ()),), ())
    values = dict(sales='100', growth='0', margin='.2', depreciation='0', investment='0', nwc='0',
                  tax='0', discount='.1', terminal_growth='0', shares='101', ownership='1')
    return recipe, {name: D(value) for name, value in values.items()}


def industrial_fixture():
    """Separate allocation scales permit a zero member with positive revenue."""
    recipe, raw = cash_fixture()
    timing = RunRateTiming(recipe.valuation_date, (date(2025, 12, 31),), ('FY2025',))
    profit = SignedAmounts((SignedInput(InputRef('profit'), 'add'),))
    cost = SignedAmounts((SignedInput(InputRef('central_cost'), 'add'),))
    members = (InputRef('scale_a'), InputRef('scale_b'))
    segments = tuple(IndustrialSegmentInputs(name, InputRef('sales'), profit,
        (InputRef('growth'),), MarginSchedule('absolute', (InputRef('margin'),)),
        InputRef('depreciation'), InputRef('investment'), InputRef('nwc')) for name in ('a', 'b'))
    groups = tuple(TaxGroupInputs(name, (name,), InputRef('tax'), InputRef('discount'),
        InputRef('terminal_growth'), ProportionalAllocation('central', cost, (member,), members),
        (InputRef('growth'),)) for name, member in zip(('a', 'b'), members, strict=True))
    recipe = replace(recipe, cash_profit=(), industrial=IndustrialInputs(timing, segments, groups),
        ownership=tuple(OwnershipInputs(name, InputRef('ownership'), ()) for name in ('a', 'b')))
    raw.update(profit=D(20), central_cost=D(2), scale_a=D(3), scale_b=D(7))
    return recipe, raw


class JointInterventionTests(unittest.TestCase):
    def test_capital_return_pair_has_expected_mixed_cash_and_preserves_source(self):
        recipe, raw = fixture()
        single = build_interventions(raw, recipe, integer_inputs=frozenset({'shares'}))
        original = deepcopy((raw, single))
        plan = build_joint_interventions(raw, recipe, single, integer_inputs=frozenset({'shares'}))
        self.assertEqual((raw, single), original)
        self.assertFalse(plan.uncovered_relations)
        self.assertEqual(len(plan.scenarios), 1)
        self.assertEqual(plan.scenarios[0].overrides, {'capital_growth': D('.315'), 'return_increment': D('.001')})
        relation = next(item for item in plan.relations if item.kind == 'required_equity')
        # Closing capital increases by 1.5; the return increase is .001.
        self.assertEqual(dict(relation.mixed_output_changes)['business.finance.terminal.cash_flow'], D('.0015'))
        self.assertEqual(set(asdict(plan.scenarios[0])), {'scenario_id', 'overrides', 'rationale'})

    def test_fixed_factors_are_recorded_and_integer_source_changes_are_validated(self):
        recipe, raw = fixture()
        single = build_interventions(raw, recipe, fixed_inputs=frozenset({'capital_growth', 'ownership'}),
                                     integer_inputs=frozenset({'shares'}))
        result = build_joint_interventions(raw, recipe, single, integer_inputs=frozenset({'shares'}))
        self.assertFalse(result.scenarios)
        self.assertTrue(all(item.status == 'not_applicable' for item in result.relations))
        invalid = deepcopy(single)
        next(item for item in invalid.scenarios if 'shares' in item.overrides).overrides['shares'] = D('106.5')
        with self.assertRaisesRegex(ValueError, 'integer inputs'):
            build_joint_interventions(raw, recipe, invalid, integer_inputs=frozenset({'shares'}))
        invalid = replace(single, scenarios=single.scenarios + (
            InputIntervention('extra_fixed', {'ownership': D('.95')}, 'Invalid fixed edit'),))
        with self.assertRaisesRegex(ValueError, 'fixed or repeated'):
            build_joint_interventions(raw, recipe, invalid)

    def test_shared_capital_and_return_primitive_is_explicitly_uncovered(self):
        recipe, raw = fixture()
        business = replace(recipe.required_equity[0], return_increments=(InputRef('capital_growth'),))
        recipe = replace(recipe, required_equity=(business,))
        raw.pop('return_increment')
        single = build_interventions(raw, recipe)
        result = build_joint_interventions(raw, recipe, single)
        uncovered = result.uncovered_relations
        self.assertEqual(len(uncovered), 1)
        self.assertEqual(uncovered[0].reason, 'shared_primitive_dependencies')
        self.assertFalse(result.scenarios)

    def test_ownership_dependency_reused_in_operating_profit_is_uncovered(self):
        recipe, raw = cash_fixture()
        old = recipe.cash_profit[0]
        business = replace(old, periods=(replace(old.periods[0], cash_margin=InputRef('ownership')),),
                           terminal=replace(old.terminal, cash_margin=InputRef('ownership')))
        owner = replace(recipe.ownership[0], adjustments=(claim('cash', 'cash'),))
        recipe = replace(recipe, cash_profit=(business,), ownership=(owner,))
        raw.pop('margin')
        raw['cash'] = D(10)
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        relation = next(item for item in result.relations if item.kind == 'ownership')
        self.assertEqual((relation.status, relation.reason), ('uncovered', 'shared_primitive_dependencies'))

    def test_valid_single_changes_can_have_invalid_joint_equity_domain(self):
        recipe, raw = cash_fixture()
        # Business equity is 100 after debt. Either a 5% ownership reduction
        # or 5 extra debt is affordable; both leave negative parent equity.
        owner = replace(recipe.ownership[0], adjustments=(claim('business_debt', 'business_debt', 'subtract'),))
        recipe = replace(recipe, ownership=(owner,), parent_adjustments=(claim('parent_debt', 'parent_debt', 'subtract'),))
        raw.update(business_debt=D(100), parent_debt=D(92))
        single = build_interventions(raw, recipe)
        selected = [item for item in single.scenarios if set(item.overrides) in ({'ownership'}, {'business_debt'})]
        self.assertEqual(len(selected), 2)
        for item in selected:
            complete_valuation(raw | item.overrides, recipe)
        result = build_joint_interventions(raw, recipe, single)
        relation = next(item for item in result.relations if item.kind == 'ownership')
        self.assertEqual(relation.status, 'uncovered')
        self.assertIn('Negative parent common equity', relation.reason)
        self.assertIsNone(relation.scenario_id)

    def test_inactive_first_field_does_not_silently_select_a_later_field(self):
        recipe, raw = cash_fixture()
        owner = replace(recipe.ownership[0], adjustments=(claim('in', 'cancelled'),
            claim('out', 'cancelled', 'subtract'), claim('later_asset', 'later')))
        recipe = replace(recipe, ownership=(owner,))
        raw.update(cancelled=D(10), later=D(20))
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        relation = next(item for item in result.relations if item.kind == 'ownership')
        self.assertEqual(relation.input_ids, ('ownership', 'cancelled'))
        self.assertEqual((relation.status, relation.reason), ('uncovered', 'selected_factor_not_activated'))
        self.assertFalse(any('later' in item.overrides for item in result.scenarios))

    def test_missing_single_input_is_not_silently_replaced(self):
        recipe, raw = fixture()
        single = build_interventions(raw, recipe)
        incomplete = replace(single, scenarios=tuple(item for item in single.scenarios if 'capital_growth' not in item.overrides))
        with self.assertRaisesRegex(ValueError, 'missing or inconsistent primitive coverage'):
            build_joint_interventions(raw, recipe, incomplete)
        declared = replace(incomplete, uncovered_inputs={'capital_growth': ('No valid single proposal',)})
        result = build_joint_interventions(raw, recipe, declared)
        self.assertEqual(result.uncovered_relations[0].reason, 'selected_single_input_uncovered')
        self.assertFalse(result.scenarios)

    def test_multi_input_or_repeated_source_records_are_rejected(self):
        recipe, raw = fixture()
        single = build_interventions(raw, recipe)
        invalid = deepcopy(single)
        invalid.scenarios[1].overrides['unexpected_second_field'] = D(1)
        with self.assertRaisesRegex(ValueError, 'exactly one input'):
            build_joint_interventions(raw, recipe, invalid)
        invalid = replace(single, scenarios=single.scenarios + (single.scenarios[1],))
        with self.assertRaisesRegex(ValueError, 'unique nonempty'):
            build_joint_interventions(raw, recipe, invalid)

    def test_identical_pairs_share_one_condition_but_keep_each_relation(self):
        recipe, raw = cash_fixture()
        first = replace(recipe.ownership[0], adjustments=(claim('cash', 'cash'),))
        second = replace(first, business_id='second', adjustments=(claim('second_cash', 'cash'),))
        recipe = replace(recipe, ownership=(first, second),
                         cash_profit=(*recipe.cash_profit, replace(recipe.cash_profit[0], business_id='second')))
        raw['cash'] = D(10)
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        self.assertEqual(len(result.scenarios), 1)
        self.assertEqual(len(result.relations), 2)
        self.assertTrue(all(item.status == 'covered' for item in result.relations))
        self.assertEqual(len({item.scenario_id for item in result.relations}), 1)

    def test_allocations_outside_industrial_central_costs_are_not_selected(self):
        recipe, raw = cash_fixture()
        pool = SignedAmounts((SignedInput(InputRef('pool'), 'add'),))
        members = (InputRef('scale_a'), InputRef('scale_b'))
        adjustments = tuple(ClaimInputs('portion_' + name,
            ProportionalAllocation('outside_scope', pool, (member,), members), 'add')
            for name, member in zip(('a', 'b'), members, strict=True))
        recipe = replace(recipe, ownership=(replace(recipe.ownership[0], adjustments=adjustments),))
        raw.update(pool=D(10), scale_a=D(2), scale_b=D(3))
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        self.assertFalse(any(item.kind == 'central_allocation' for item in result.relations))
        self.assertFalse(any('pool' in item.overrides or 'scale_a' in item.overrides for item in result.scenarios))

    def test_central_allocation_with_shared_total_and_scale_is_uncovered(self):
        recipe, raw = industrial_fixture()
        total = SignedAmounts((SignedInput(InputRef('scale_a'), 'add'),))
        groups = tuple(replace(group, central_base_cost=replace(group.central_base_cost, total=total))
                       for group in recipe.industrial.tax_groups)
        recipe = replace(recipe, industrial=replace(recipe.industrial, tax_groups=groups))
        raw.pop('central_cost')
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        relation = next(item for item in result.relations if item.kind == 'central_allocation')
        self.assertEqual((relation.status, relation.reason), ('uncovered', 'shared_primitive_dependencies'))
        self.assertFalse(result.scenarios)

    def test_zero_outside_scale_does_not_activate_allocation_share(self):
        recipe, raw = industrial_fixture()
        raw['scale_b'] = D(0)
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        relation = next(item for item in result.relations if item.kind == 'central_allocation')
        self.assertEqual(relation.input_ids, ('central_cost', 'scale_a'))
        self.assertEqual((relation.status, relation.reason), ('uncovered', 'selected_factor_not_activated'))
        self.assertTrue(all(pair[1] == 1 for pair in relation.factors))
        self.assertFalse(result.scenarios)

    def test_full_denominator_allocation_is_explicitly_not_applicable(self):
        recipe, raw = industrial_fixture()
        first, second = recipe.industrial.tax_groups
        allocation = first.central_base_cost
        first = replace(first, central_base_cost=replace(allocation, numerator_members=allocation.denominator_members))
        second = replace(second, central_base_cost=SignedAmounts((SignedInput(InputRef('other_cost'), 'add'),)))
        recipe = replace(recipe, industrial=replace(recipe.industrial, tax_groups=(first, second)))
        raw['other_cost'] = D(0)
        result = build_joint_interventions(raw, recipe, build_interventions(raw, recipe))
        relation = next(item for item in result.relations if item.kind == 'central_allocation')
        self.assertEqual((relation.status, relation.reason), ('not_applicable', 'constant_allocation_share'))
        self.assertFalse(result.scenarios)

    def test_joint_generation_is_deterministic_under_external_decimal_context(self):
        recipe, raw = fixture()
        single = build_interventions(raw, recipe)
        expected = build_joint_interventions(raw, recipe, single)
        with localcontext() as context:
            context.prec = 7
            context.rounding = ROUND_UP
            context.traps[Inexact] = True
            actual = build_joint_interventions(dict(reversed(tuple(raw.items()))), recipe, single)
        self.assertEqual(actual, expected)

    def test_current_ten_tasks_keep_twenty_two_pairs_and_registered_values(self):
        from dcfbench.task_generation import generate_tasks
        tasks = generate_tasks(Path(__file__).resolve().parents[1])
        expected_counts = [2, 2, 2, 2, 2, 2, 3, 3, 2, 2]
        required_pairs = {
            'G01': {'client.parent.msft_ownership': D('.6300'), 'facts.msft.cash': D('31754.10')},
            'G08': {'facts.central.innovation': D('-650.75'), 'facts.di.revenue': D('18341.40')},
            'G10': {'client.sfs.capital_growth.2026': D('.2310'), 'client.sfs.return_increment.2031': D('.0420')},
        }
        for task, count in zip(tasks, expected_counts, strict=True):
            with self.subTest(task=task.public.task_id):
                integers = frozenset(item.input_id for item in task.public.inputs if item.unit == 'shares')
                single = build_interventions(task.raw_inputs, task.recipe,
                    fixed_inputs=task.fixed_inputs, integer_inputs=integers)
                before = deepcopy(single)
                result = build_joint_interventions(task.raw_inputs, task.recipe, single, integer_inputs=integers)
                self.assertEqual(len(result.scenarios), count)
                self.assertFalse(result.uncovered_relations)
                self.assertEqual(single, before)
                for scenario in result.scenarios:
                    self.assertEqual(len(scenario.overrides), 2)
                    self.assertFalse(set(scenario.overrides) & task.fixed_inputs)
                if task.public.task_id in required_pairs:
                    self.assertIn(required_pairs[task.public.task_id], [item.overrides for item in result.scenarios])


if __name__ == '__main__':
    unittest.main()
