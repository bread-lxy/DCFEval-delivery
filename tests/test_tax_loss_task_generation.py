"""Source scope, complete customer terms and mutable tax-state outputs."""
from copy import deepcopy
from decimal import Decimal as D, localcontext
import json
from pathlib import Path

import pytest

from dcfbench.calibration import compile_valuation
from dcfbench.commission_catalog import CommissionCatalog, load_commissions
from dcfbench.interventions import build_interventions, complete_valuation
from dcfbench.financial_policies import value_cash_profit
from dcfbench.tax_losses import value_tax_loss_continuation
from dcfbench.task_generation import generate_tasks
from dcfbench.task_interface import output_layout


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'config/tax_loss_commissions.json'


@pytest.fixture(scope='module')
def tasks():
    return generate_tasks(ROOT, load_commissions(CATALOG))


def test_source_dates_units_and_customer_bridge_are_explicit(tasks):
    assert [task.source_families for task in tasks] == [('moderna_fy2025',), ('roblox_fy2025',)]
    for task in tasks:
        policy = task.recipe.cash_profit[0]
        assert policy.timing.valuation_date == policy.timing.base_period_end
        assert all(source.published_date <= task.public.information_cutoff for source in task.public.sources)
        assert len(task.source_files) == 1
        prose = '\n'.join(section.text for section in task.public.policies)
        for term in ('日期桥接', '单一税池', '标准年', '全部普通股', '既有', '未来', '无额外融资费用'):
            assert term in prose
        assert task.recipe.parent_adjustments == ()
        assert all(item.unit in ('USD million', 'shares', 'fraction') for item in task.public.inputs)
    assert tasks[0].raw_inputs['facts.moderna.shares'] == D('394000000')
    assert tasks[1].raw_inputs['facts.roblox.class_a'] + tasks[1].raw_inputs['facts.roblox.class_b'] == D('708359000')


def test_two_full_tasks_preserve_losses_and_first_year_cash_meaning(tasks):
    for task, exhaustion in zip(tasks, (7, 3), strict=True):
        business = task.recipe.cash_profit[0].business_id
        result = complete_valuation(task.raw_inputs, task.recipe)
        values = result.outputs()
        prefix = f'business.{business}'
        assert values[f'{prefix}.forecast.Y1.new_tax_loss'] > 0
        assert values[f'{prefix}.forecast.Y4.closing_tax_loss'] > 0
        assert values[f'{prefix}.forecast.Y4.cash_tax'] > 0
        compiled = compile_valuation(task.raw_inputs, task.recipe).plan
        assert value_cash_profit(compiled.cash_flow_businesses[0].policy).terminal['exhaustion_year'] == exhaustion
        assert f'{prefix}.terminal.exhaustion_year' not in values
        assert values[f'{prefix}.terminal.cash_flow'] > values[f'{prefix}.terminal.normal_fcff']
        assert values[f'{prefix}.terminal.tax_benefit_value'] > 0
        assert values['parent.equity_value'] > 0
        assert len(task.public.outputs) == len(values) == 70
        assert set(values) == {field.field_id for field in task.public.outputs}


def test_each_editable_input_has_a_valid_recalculation_and_outputs_stay_fixed(tasks):
    for task in tasks:
        integers = frozenset(item.input_id for item in task.public.inputs if item.unit == 'shares')
        changes = build_interventions(task.raw_inputs, task.recipe, fixed_inputs=task.fixed_inputs,
                                     integer_inputs=integers)
        assert changes.uncovered_inputs == {}
        assert len(changes.scenarios) == len(task.raw_inputs) - len(task.fixed_inputs) + 1
        labels = {task.recipe.cash_profit[0].business_id: task.public.title}
        base = compile_valuation(task.raw_inputs, task.recipe).plan
        layout = output_layout(base, labels)
        for scenario in changes.scenarios[1:]:
            changed = compile_valuation(task.raw_inputs | scenario.overrides, task.recipe).plan
            assert output_layout(changed, labels) == layout


def test_renaming_commission_does_not_select_another_financial_rule(tasks):
    definition = load_commissions(CATALOG)[0]
    renamed = definition.model_copy(update={'task_id': 'another_id', 'title': '另一委托名称'})
    task = generate_tasks(ROOT, (renamed,))[0]
    assert task.recipe == tasks[0].recipe
    assert task.raw_inputs == tasks[0].raw_inputs


@pytest.mark.parametrize('change', ['missing_tax', 'wrong_profile', 'unused', 'missing_ref', 'bad_years', 'bad_growth', 'wrong_units'])
def test_incomplete_or_inconsistent_commissions_fail_before_packaging(change):
    raw = deepcopy(json.loads(CATALOG.read_text(encoding='utf-8')))
    definition = raw['commissions'][0]
    condition = definition['tax_loss']
    if change == 'missing_tax':
        del definition['tax_loss']
    elif change == 'wrong_profile':
        definition['profile'] = 'eur_standard'
    elif change == 'unused':
        condition['client_amounts']['unused'] = {'value': '1', 'label': '没有用途'}
    elif change == 'missing_ref':
        condition['claims'][0]['terms'][0]['input_key'] = 'missing'
    elif change == 'bad_years':
        condition['budget']['cash_margin'].pop()
    elif change == 'bad_growth':
        condition['budget']['terminal_growth'] = '-.01'
    else:
        condition['facts']['shares']['fact_id'] = condition['facts']['revenue']['fact_id']
    with pytest.raises(ValueError):
        catalog = CommissionCatalog.model_validate_json(json.dumps(raw))
        generate_tasks(ROOT, catalog.commissions)


def test_equity_field_scope_is_explicit_for_existing_profiles():
    task = generate_tasks(ROOT)[3]
    fields = {item.field_id: item.label for item in task.public.outputs}
    assert '母公司统一调整前' in fields['business.core.equity_value']
    assert '母公司统一调整前' in fields['business.core.parent_owned_value']


def test_discrete_exhaustion_year_is_not_an_economic_scoring_requirement(tasks):
    # All amounts are millions. A valid three-year tax loss can leave a tiny
    # binary residue under subtraction, despite exact cumulative capacity.
    exact = value_tax_loss_continuation(opening_loss=D('240.24'), first_year_tax_base=D('100.1'),
        first_year_pretax_cash_flow=D('100.1'), tax_rate=D('.21'), growth=D(0),
        discount_rate=D('.1'), max_offset_fraction=D('.8'))
    balance = float('240.24')
    for _ in range(3):
        balance -= min(balance, float('100.1') * float('.8'))
    cumulative_balance = max(float('240.24') - sum([float('100.1') * float('.8')] * 3), 0)
    assert exact.exhaustion_year == 3 and cumulative_balance == 0 and balance > 0
    assert D(str(balance)) < D('.000001')  # less than one currency unit
    for task in tasks:
        assert all(not field.field_id.endswith('.exhaustion_year') for field in task.public.outputs)


def test_multiple_full_precision_growth_inputs_preserve_loss_ledger(tasks):
    # Independently recomputed at 150 decimal digits from the public cash,
    # tax, investment, NWC and claim terms; all six growth inputs change.
    expected = ((D('7850.9512309695844721423918488'), 8),
                (D('9999.2654219555918672649940522'), 3))
    for task, (equity, exhaustion) in zip(tasks, expected, strict=True):
        business = task.recipe.cash_profit[0].business_id
        changed = task.raw_inputs | {
            f'client.{business}.revenue_growth.Y{year}': D('0.1234567890123456')
            for year in range(1, 7)}
        compiled = compile_valuation(changed, task.recipe).plan
        result = complete_valuation(changed, task.recipe)
        policy_value = value_cash_profit(compiled.cash_flow_businesses[0].policy)
        with localcontext() as context:
            context.prec = 150
            assert abs(result.outputs()['parent.equity_value'] - equity) < D('1e-23')
        assert policy_value.terminal['exhaustion_year'] == exhaustion
        assert any(len(row['closing_tax_loss'].as_tuple().digits) > 50
                   for row in policy_value.forecast.values())
