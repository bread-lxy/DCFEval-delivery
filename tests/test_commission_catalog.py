"""Configuration boundaries and actual financial effects of custom commissions."""
from decimal import Decimal
import json
from pathlib import Path

import pytest

from dcfbench.calibration import compile_valuation
from dcfbench.commission_catalog import (
    CommissionCatalog, CommissionDefinition, DistributionDefinition, load_commissions,
)
from dcfbench.task_generation import generate_tasks
from dcfbench.valuation import value_valuation


ROOT = Path(__file__).resolve().parents[1]


def catalog_file(tmp_path, commissions):
    path = tmp_path / 'commissions.json'
    path.write_text(json.dumps({'version': 1, 'commissions': commissions}), encoding='utf-8')
    return path


def usd_commission(**changes):
    return {'task_id': 'custom_usd', 'title': '美元客户委托', 'profile': 'usd_dual_calendar', **changes}


@pytest.mark.parametrize('changes', [
    {'profile': 'unknown'},
    {'task_id': '../G01'},
    {'task_id': '1_custom'},
    {'task_id': 'CON'},
    {'task_id': 'lpt1'},
    {'task_id': ''},
    {'task_id': 'G01\n'},
    {'title': ' '},
    {'title': '第一行\n第二行'},
    {'unrecognized': 1},
    {'distribution': {'business_id': 'healthineers', 'fraction': '.1', 'fee': '0'}},
    {'distribution': {'business_id': 'sfs', 'fraction': '.1', 'fee': '0'}},
    {'distribution': {'business_id': 'unknown', 'fraction': '.1', 'fee': '0'}},
])
def test_invalid_commission_fields_are_rejected(tmp_path, changes):
    with pytest.raises(ValueError):
        load_commissions(catalog_file(tmp_path, [usd_commission(**changes)]))


@pytest.mark.parametrize('profile', ['eur_standard', 'eur_industrial_loss', 'eur_financial_capital'])
@pytest.mark.parametrize('target', ['msft', 'amazon'])
def test_euro_profiles_reject_usd_distribution_targets(tmp_path, profile, target):
    with pytest.raises(ValueError, match='supports distribution only'):
        load_commissions(catalog_file(tmp_path, [usd_commission(profile=profile,
            distribution={'business_id': target, 'fraction': '.1', 'fee': '0'})]))


@pytest.mark.parametrize(('field', 'value'), [
    ('fraction', '-.1'), ('fraction', '0'), ('fraction', '1.0001'),
    ('fraction', 'NaN'), ('fraction', 'Infinity'), ('fraction', True),
    ('fee', '-1'), ('fee', 'NaN'), ('fee', 'Infinity'), ('fee', False),
])
def test_distribution_parameters_require_finite_legal_values(tmp_path, field, value):
    distribution = {'business_id': 'msft', 'fraction': '.15', 'fee': '0', field: value}
    with pytest.raises(ValueError):
        load_commissions(catalog_file(tmp_path, [usd_commission(distribution=distribution)]))


@pytest.mark.parametrize('second_id', ['custom_usd', 'CUSTOM_USD'])
def test_duplicate_ids_are_rejected_before_source_reading(tmp_path, second_id):
    definitions = (CommissionDefinition(**usd_commission()),
                   CommissionDefinition(**usd_commission(task_id=second_id)))
    with pytest.raises(ValueError, match='unique ignoring letter case'):
        generate_tasks(tmp_path / 'no_source_repository', definitions)


@pytest.mark.parametrize('text', [
    '{"version":true,"commissions":[]}',
    '{"version":1,"version":1,"commissions":[]}',
    '{"version":1,"commissions":[],"extra":NaN}',
    '{"version":1,"commissions":[]}',
])
def test_catalog_requires_explicit_version_and_nonempty_unique_json(tmp_path, text):
    path = tmp_path / 'invalid.json'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError):
        load_commissions(path)


@pytest.mark.parametrize(('profile', 'target', 'fraction'), [
    ('usd_dual_calendar', 'msft', '.61'),
    ('usd_dual_calendar', 'amazon', '.41'),
    ('eur_standard', 'healthineers', '.68'),
    ('eur_financial_capital', 'sfs', '.86'),
])
def test_distribution_cannot_exceed_actual_profile_holding(profile, target, fraction):
    definition = CommissionDefinition(task_id='custom', title='客户条件', profile=profile,
        distribution=DistributionDefinition(business_id=target, fraction=Decimal(fraction), fee=Decimal(0)))
    with pytest.raises(ValueError, match='cannot exceed the parent holding'):
        generate_tasks(ROOT, [definition])


def test_profile_and_distribution_drive_scope_without_task_number(tmp_path):
    definitions = load_commissions(catalog_file(tmp_path, [
        usd_commission(task_id='G08'),
        {'task_id': 'loss_with_sfs', 'title': '工业独立税组与金融股份分配',
         'profile': 'eur_industrial_loss',
         'distribution': {'business_id': 'sfs', 'fraction': '.11', 'fee': '48.125'}},
        {'task_id': 'capital_with_h', 'title': '金融资本条件与工业股份分配',
         'profile': 'eur_financial_capital',
         'distribution': {'business_id': 'healthineers', 'fraction': '.12', 'fee': '17.5'}},
    ]))
    usd, industrial, financial = generate_tasks(ROOT, definitions)
    assert usd.public.task_id == 'G08' and usd.recipe.currency == 'USD'
    assert usd.source_families == ('msft_fy2025', 'amazon_fy2024_update')
    assert usd.recipe.industrial is None
    assert tuple(group.group_id for group in industrial.recipe.industrial.tax_groups) == (
        'di_core', 'other_core', 'healthineers')
    assert financial.raw_inputs['client.parent.sfs_ownership'] == Decimal('.85')
    for task, definition in ((industrial, definitions[1]), (financial, definitions[2])):
        plan = compile_valuation(task.raw_inputs, task.recipe).plan
        result = value_valuation(plan)
        distribution = definition.distribution
        assert task.source_families == ('siemens_fy2025',)
        assert task.public.title == definition.title
        assert task.raw_inputs['client.distribution.fraction'] == distribution.fraction
        assert task.raw_inputs['client.distribution.fee'] == distribution.fee
        assert result.distribution.business_id == distribution.business_id
        combined = result.distribution.parent_equity_value_after + result.distribution.distributed_equity_value
        assert abs(combined - (result.equity.parent_equity_value - distribution.fee)) < Decimal('1e-35')
        assert 'distribution.parent_equity_value_after' in {item.field_id for item in task.public.outputs}


def test_empty_direct_catalog_is_rejected():
    with pytest.raises(ValueError):
        CommissionCatalog(version=1, commissions=())
