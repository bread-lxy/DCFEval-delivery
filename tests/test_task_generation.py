"""Controls for actual generated scope and preserved economic prerequisites."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from dcfbench.calibration import compile_valuation, required_inputs
from dcfbench.financial_policies import value_industrial
from dcfbench.task_generation import generate_tasks
from dcfbench.valuation import value_valuation


@pytest.fixture(scope='module')
def tasks():
    return generate_tasks(Path(__file__).resolve().parents[1])


def test_ten_complete_commissions_have_exact_public_primitive_and_output_contracts(tasks):
    assert [t.public.task_id for t in tasks] == [f'G{i:02}' for i in range(1,11)]
    assert len({t.profile for t in tasks}) == 4
    assert {f for t in tasks for f in t.source_families} == {'msft_fy2025','amazon_fy2024_update','siemens_fy2025'}
    for task in tasks:
        plan = compile_valuation(task.raw_inputs,task.recipe).plan
        values=value_valuation(plan)
        assert set(required_inputs(task.recipe)) == set(task.raw_inputs) == {p.input_id for p in task.public.inputs}
        assert set(values.outputs()) == {x.field_id for x in task.public.outputs}
        assert all(v.is_finite() for v in values.outputs().values())
        assert values.equity.parent_equity_value > 0
        assert all(x.equity_value > 0 for x in values.equity.businesses.values())
        assert all(s.published_date <= task.public.information_cutoff for s in task.public.sources)
        assert all(p.value is None for p in task.public.inputs if p.origin == 'reported_fact')
        if task.recipe.industrial:
            assert all(g.residual_operating_value == 0 for g in plan.industrial.tax_groups)
            assert task.fixed_inputs == frozenset({'client.parent.full_ownership'})
            assert task.raw_inputs['client.parent.full_ownership']==1
        else:
            assert task.fixed_inputs == frozenset()


def test_complete_cash_budgets_share_terminal_nwc_authority(tasks):
    for task in tasks:
        for policy in task.recipe.cash_profit:
            assert policy.terminal.nwc_ratio == policy.periods[-1].nwc_ratio
            assert policy.terminal.nwc_ratio.input_id in task.raw_inputs


def test_microsoft_public_packet_uses_original_filing_without_later_shareholder_letter(tasks):
    for task in tasks[:3]:
        sources={s.source_id:s for s in task.public.sources}
        assert 'msft_ar2025' not in sources
        assert sources['msft_2025_10k_docx'].filename=='msft_fy2025_10k.docx'
        for key,provenance in task.source_provenance.items():
            if key.startswith('facts.msft.'):
                assert provenance['auxiliary_evidence']['path']=='data/provenance/msft_10k_locators.json'


def test_tax_separation_changes_real_tax_with_negative_industrial_budget(tasks):
    task=tasks[6]
    plan=compile_valuation(task.raw_inputs,task.recipe).plan.industrial
    separated=value_industrial(plan)
    first='FY2026'
    di=separated.tax_groups['di_core'].forecast[first]
    other=separated.tax_groups['other_core'].forecast[first]
    assert di['operating_profit'] < 0 and di['cash_tax'] == 0
    assert other['cash_tax'] > 0
    # Same operating forecasts and central costs, only the counterfactual tax
    # membership changes. This proves that the intended tax mechanism is active.
    first_group, second_group, h_group = plan.tax_groups
    joined=replace(first_group,group_id='joined_core',segment_ids=('di','si','mobility'),
                   central_base_cost=first_group.central_base_cost+second_group.central_base_cost)
    together=value_industrial(replace(plan,tax_groups=(joined,h_group)))
    assert together.tax_groups['joined_core'].forecast[first]['cash_tax'] < di['cash_tax']+other['cash_tax']


def test_financial_capital_profile_has_actual_equity_calls_and_distinct_terminal_growth(tasks):
    task=tasks[8]
    plan=compile_valuation(task.raw_inputs,task.recipe).plan
    result=value_valuation(plan)
    assert result.business_values['sfs'].cash_flows[0] < 0
    sfs=task.recipe.required_equity[0]
    assert task.raw_inputs[sfs.capital_growth[-1].input_id] != task.raw_inputs[sfs.terminal_growth.input_id]
    assert task.raw_inputs['client.parent.sfs_ownership']==Decimal('.85')
    assert not next(x for x in plan.ownership if x.business_id=='sfs').adjustments


def test_distribution_preserves_operating_forecasts_and_charges_explicit_cost(tasks):
    for base_index,event_index in [(0,1),(0,2),(3,4),(3,5),(6,7),(8,9)]:
        base=tasks[base_index]; event=tasks[event_index]
        before=value_valuation(compile_valuation(base.raw_inputs,base.recipe).plan)
        after=value_valuation(compile_valuation(event.raw_inputs,event.recipe).plan)
        assert before.business_values==after.business_values
        fee=event.raw_inputs['client.distribution.fee']
        combined=after.distribution.parent_equity_value_after+after.distribution.distributed_equity_value
        assert abs(combined-(before.equity.parent_equity_value-fee)) < Decimal('1e-35')

