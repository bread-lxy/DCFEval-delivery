"""Preserve source normalization rules at the public task boundary."""
from decimal import Decimal
from pathlib import Path

import pytest

from dcfbench.source_catalog import ArchivedFactCatalog
from dcfbench.task_generation import generate_tasks


ROOT = Path(__file__).resolve().parents[1]
FAMILY = 'amazon_fy2024_update'


@pytest.mark.parametrize('fact_id,expected', [
    ('current_portion_long_term_debt', '5017'),
    ('finance_lease_current', '1375'),
])
def test_reconciliation_deductions_expose_positive_balance_requirement(fact_id, expected):
    fact = ArchivedFactCatalog(ROOT).get(FAMILY, fact_id, 'selected.fact',
                                         'Selected disclosed obligation', period='2024-12-31')
    assert fact.value == Decimal(expected)
    assert fact.sign_convention == 'positive_obligation_balance'
    assert fact.provenance['raw_display_value'].startswith('(')
    assert '正数的义务余额' in fact.public_input.notes
    assert '括号' in fact.public_input.notes and '绝对额' in fact.public_input.notes
    assert expected not in fact.public_input.notes
    assert fact.public_input.value is None


@pytest.mark.parametrize('invalid', [None, 'unreviewed interpretation'])
def test_unknown_source_sign_rule_is_not_silently_omitted(invalid):
    catalog = ArchivedFactCatalog(ROOT)
    packet = catalog._document(FAMILY, 'facts.json')
    fact = next(row for row in packet['facts'] if row['id'] == 'current_portion_long_term_debt')
    row = next(row for row in fact['observations'] if row['period']['label'] == '2024-12-31')
    row['sign_convention'] = invalid
    with pytest.raises(ValueError, match='Unsupported archived sign convention'):
        catalog.get(FAMILY, fact['id'], 'selected.fact', 'Selected obligation', period='2024-12-31')


def test_negative_normalized_obligation_is_rejected():
    catalog = ArchivedFactCatalog(ROOT)
    packet = catalog._document(FAMILY, 'facts.json')
    fact = next(row for row in packet['facts'] if row['id'] == 'current_portion_long_term_debt')
    row = next(row for row in fact['observations'] if row['period']['label'] == '2024-12-31')
    row['normalized_value'] = -5017
    with pytest.raises(ValueError, match='obligation balance must not be negative'):
        catalog.get(FAMILY, fact['id'], 'selected.fact', 'Selected obligation', period='2024-12-31')


def test_generated_contract_carries_field_rules_without_changing_cash_outflow_sign():
    tasks = generate_tasks(ROOT)
    for task in tasks[:3]:
        fields = {row.input_id: row for row in task.public.inputs}
        assert task.raw_inputs['facts.amazon.debt_current'] == Decimal('5017')
        assert task.raw_inputs['facts.amazon.finance_lease_current'] == Decimal('1375')
        assert '正数的义务余额' in fields['facts.amazon.debt_current'].notes
        assert '正数的义务余额' in fields['facts.amazon.finance_lease_current'].notes
        assert '符号按required_inputs.csv的口径要求填写' in task.public.policies[0].text
        assert task.raw_inputs['facts.msft.cash_ppe'] < 0
        assert '保留来源的符号' in fields['facts.msft.cash_ppe'].notes
    for task in tasks[3:]:
        assert '事实输入保留报告的符号与披露精度' in task.public.policies[0].text
