"""Legacy bridge mappings and conditional ownership identities.

Existing cash calculators supply enterprise/direct-equity values as inputs to
this stage-isolated comparison. Source allocation stays in explicit adapters.
These tests do not claim automatic accounting classification or a new oracle.
"""
from copy import deepcopy
from dataclasses import fields, replace
from decimal import Decimal as D, Inexact, ROUND_UP, localcontext
import json
from pathlib import Path
import unittest

from dcfbench.equity_bridge import (
    BusinessValue, EquityBridgePlan, DistributionConditions, DistributionPlan,
    value_equity_bridge, value_distribution,
)
from dcfbench.model import BridgeItem, value_model


ROOT = Path(__file__).resolve().parents[1]
MILLION = D(1000000)
MIGRATION_TOLERANCE = D('1e-40')


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'), parse_float=D)


def numeric(raw):
    return {key: None if value is None else D(str(value)) for key, value in raw.items()}


def unchanged_conditions():
    return DistributionConditions(True, True, True, True, True)


def adapt_siemens_bridge(raw, operating_values):
    """The original contract explicitly allocates group debt/cash and NCI."""
    with localcontext() as context:
        context.prec = 50
        inputs = numeric(raw)
        f = lambda name: inputs['facts.' + name]
        a = lambda name: inputs['assumptions.' + name]
        prefix = 'equity_bridge_conditions.'
        debt = f('group.current_debt') + f('group.noncurrent_debt') - f('sfs.debt') - a(prefix + 'healthineers_debt')
        cash = f('group.cash') - a(prefix + 'sfs_operating_cash') - a(prefix + 'healthineers_excess_cash')
        if min(debt, cash) < 0:
            raise ValueError('The supplied source allocation exceeds group debt or cash')
        core_items = (
            BridgeItem('core_debt', debt, 'subtract'), BridgeItem('core_excess_cash', cash, 'add'),
            BridgeItem('core_pension_claim', f('group.pension_provision'), 'subtract'),
            BridgeItem('core_guarantee_claim', f('group.credit_guarantees'), 'subtract'),
            BridgeItem('core_other_shareholder_claim', a(prefix + 'core_noncontrolling_equity_value'), 'subtract'),
        )
        health_items = (
            BridgeItem('health_debt', a(prefix + 'healthineers_debt'), 'subtract'),
            BridgeItem('health_excess_cash', a(prefix + 'healthineers_excess_cash'), 'add'),
            BridgeItem('health_subsidiary_nci', a(prefix + 'healthineers_subsidiary_noncontrolling_equity_value'), 'subtract'),
        )
        businesses = (
            BusinessValue('core', 'enterprise', operating_values['valuation.core.enterprise_value'], core_items, D(1)),
            BusinessValue('health', 'enterprise', operating_values['valuation.healthineers.enterprise_value'],
                          health_items, f('parent.healthineers_ownership')),
            BusinessValue('finance', 'equity', operating_values['valuation.sfs.equity_value'], (),
                          a('sfs_forecast.ownership_fraction')),
        )
        parent_items = (
            BridgeItem('energy_investment', f('group.energy_investment_value'), 'add'),
            BridgeItem('tradable_debt_instruments', f('group.tradable_debt_instruments'), 'add'),
            BridgeItem('other_nonoperating_assets', a(prefix + 'nonoperating_assets.other_nonoperating_value'), 'add'),
        )
        plan = EquityBridgePlan(
            'EUR', 'millions', f('parent.issued_shares') - f('parent.treasury_shares'),
            'FY2025 issued less treasury shares, retained at valuation date under the stated contract',
            businesses, parent_items)
        event = DistributionPlan(
            'health', a('healthineers_distribution_scenario.shares_distributed_fraction_of_total_healthineers_shares'),
            BridgeItem('distribution_transaction_cost',
                       a('healthineers_distribution_scenario.transaction_costs_and_taxes'), 'subtract'),
            unchanged_conditions())
        return plan, event


def map_siemens_bridge(result):
    before = result.before
    core, health, finance = (before.businesses[name] for name in ('core', 'health', 'finance'))
    return {
        'valuation.core.enterprise_value': core.base_value,
        'valuation.core.debt': -core.signed_adjustments['core_debt'],
        'valuation.core.excess_cash': core.signed_adjustments['core_excess_cash'],
        'valuation.core.equity_value': core.equity_value,
        'valuation.healthineers.enterprise_value': health.base_value,
        'valuation.healthineers.equity_value_all_ordinary_shares': health.equity_value,
        'valuation.healthineers.parent_owned_value': health.parent_owned_value,
        'valuation.sfs.equity_value': finance.equity_value,
        'valuation.nonoperating_assets.value': before.parent_adjustment_total,
        'valuation.parent.outstanding_shares': before.share_denominator,
        'valuation.parent.equity_value_before_distribution': before.parent_equity_value,
        'valuation.parent.value_per_share_before_distribution': before.value_per_share,
        'distribution.retained_healthineers_ownership': result.retained_parent_ownership,
        'distribution.parent_equity_value_after': result.parent_equity_value_after,
        'distribution.parent_value_per_share_after': result.parent_value_per_share_after,
        'distribution.distributed_equity_value': result.distributed_equity_value,
        'distribution.distributed_value_per_siemens_share': result.distributed_value_per_parent_share,
        'distribution.combined_value_per_original_siemens_share': result.combined_value_per_original_share,
    }


def adapt_amazon_bridge(raw, enterprise_value):
    """Amounts and award/lease scopes follow the original explicit contract."""
    with localcontext() as context:
        context.prec = 50
        inputs = numeric(raw)
        f = lambda name: inputs['facts.' + name]
        p = lambda name: inputs['parameters.' + name]
        excess_cash = f('cash') - p('required_operating_cash')
        if excess_cash < 0:
            raise ValueError('This legacy adapter requires nonnegative excess cash')
        amounts = (
            ('excess_cash', excess_cash, 'add'),
            ('marketable_securities', f('marketable_securities'), 'add'),
            ('nonmarketable_assets', p('nonmarketable_nonoperating_assets'), 'add'),
            ('borrowings', f('short_term_borrowings') + f('current_long_term_debt') + f('noncurrent_long_term_debt'), 'subtract'),
            ('finance_leases', f('current_finance_leases') + f('noncurrent_finance_leases'), 'subtract'),
            ('financing_obligations', f('current_financing_obligations') + f('noncurrent_financing_obligations'), 'subtract'),
            ('capital_payables', p('opening_capital_payables'), 'subtract'),
            ('existing_awards_net_claim', p('existing_awards_net_claim'), 'subtract'),
        )
        business = BusinessValue('operations', 'enterprise', enterprise_value,
                                 tuple(BridgeItem(*item) for item in amounts), D(1))
        return EquityBridgePlan('USD', 'millions', f('shares'),
                                'Latest permitted reported shares carried to the common valuation date; existing awards valued separately',
                                (business,), ())


def map_amazon_bridge(result):
    business = result.businesses['operations']
    asset_ids = {'excess_cash', 'marketable_securities', 'nonmarketable_assets'}
    values = {f'valuation.{name}': value if name in asset_ids else -value
              for name, value in business.signed_adjustments.items()}
    values.update({'valuation.enterprise_value': business.base_value,
                   'valuation.equity_value': result.parent_equity_value,
                   'valuation.shares': result.share_denominator,
                   'valuation.price_per_share': result.value_per_share})
    return values


class EquityBridgeMigrationTests(unittest.TestCase):
    def assertClose(self, actual, expected):
        with localcontext() as context:
            context.prec = 50
            self.assertLessEqual(abs(actual - expected), MIGRATION_TOLERANCE * max(D(1), abs(expected)))

    def setUp(self):
        self.plan = EquityBridgePlan(
            'USD', 'millions', D(1000000), 'Given valuation-date share denominator; no additional dilution',
            (BusinessValue('industrial', 'enterprise', D(100),
                (BridgeItem('debt', D(20), 'subtract'), BridgeItem('cash', D(5), 'add'),
                 BridgeItem('subsidiary_nci', D(10), 'subtract')), D('.6')),
             BusinessValue('financial', 'equity', D(50), (), D('.5'))),
            (BridgeItem('parent_investment', D(3), 'add'),))
        self.event = DistributionPlan('industrial', D('.2'),
                                      BridgeItem('transaction_cost', D(2), 'subtract'), unchanged_conditions())

    def test_business_claims_precede_parent_ownership_and_financial_value_is_already_equity(self):
        result = value_equity_bridge(self.plan)
        self.assertEqual(result.businesses['industrial'].equity_value, D(75))
        self.assertEqual(result.businesses['industrial'].parent_owned_value, D(45))
        self.assertEqual(result.businesses['financial'].equity_value, D(50))
        self.assertEqual(result.businesses['financial'].parent_owned_value, D(25))
        self.assertEqual(result.parent_equity_value, D(73))
        self.assertEqual(result.value_per_share, D(73))
        changed = replace(self.plan.businesses[1], adjustments=(BridgeItem('financial_debt', D(7), 'subtract'),))
        with self.assertRaisesRegex(ValueError, 'Direct equity'):
            value_equity_bridge(replace(self.plan, businesses=(self.plan.businesses[0], changed)))

    def test_distribution_uses_total_business_fraction_and_charges_cost_once(self):
        result = value_distribution(self.plan, self.event)
        self.assertEqual(result.distributed_equity_value, D(15))
        self.assertEqual(result.retained_parent_ownership, D('.4'))
        self.assertEqual(result.parent_equity_value_after, D(56))
        self.assertEqual(result.parent_value_per_share_after, D(56))
        self.assertEqual(result.distributed_value_per_parent_share, D(15))
        self.assertEqual(result.combined_value_per_original_share, D(71))
        self.assertEqual(result.combined_value_per_original_share,
                         result.before.value_per_share - self.event.transaction_cost.amount)

    def test_negative_equity_is_preserved_and_ownership_zero_is_valid(self):
        loss = BusinessValue('loss', 'enterprise', D(10), (BridgeItem('senior_claim', D(30), 'subtract'),), D('.4'))
        plan = replace(self.plan, businesses=(loss,), parent_adjustments=())
        result = value_equity_bridge(plan)
        self.assertEqual(result.businesses['loss'].equity_value, D(-20))
        self.assertEqual(result.parent_equity_value, D(-8))
        zero_owned = replace(loss, parent_ownership=D(0))
        self.assertEqual(value_equity_bridge(replace(plan, businesses=(zero_owned,))).parent_equity_value, D(0))

    def test_amount_unit_conversion_and_explicit_share_basis(self):
        expected = value_equity_bridge(self.plan).value_per_share
        for unit, multiplier in (('thousands', D(1000)), ('units', MILLION)):
            businesses = tuple(replace(item, value=item.value * multiplier,
                adjustments=tuple(replace(claim, amount=claim.amount * multiplier) for claim in item.adjustments))
                for item in self.plan.businesses)
            parent_items = tuple(replace(item, amount=item.amount * multiplier) for item in self.plan.parent_adjustments)
            result = value_equity_bridge(replace(self.plan, amount_unit=unit,
                businesses=businesses, parent_adjustments=parent_items))
            self.assertEqual(result.value_per_share, expected)
        # A supplied estimate can have a fractional share count. The module
        # preserves its declared basis and does not infer dilution or date.
        fractional = replace(self.plan, share_denominator=D('1000000.5'),
                             share_count_basis='Explicit customer estimate, expressed in shares')
        result = value_equity_bridge(fractional)
        self.assertEqual(result.share_denominator, D('1000000.5'))
        self.assertEqual(result.share_count_basis, fractional.share_count_basis)

    def test_duplicate_claim_identifiers_across_scopes_and_fees_are_rejected(self):
        industrial = self.plan.businesses[0]
        duplicate_local = replace(industrial, adjustments=industrial.adjustments + (industrial.adjustments[0],))
        duplicate_business = BusinessValue('other', 'enterprise', D(1), (BridgeItem('debt', D(1), 'subtract'),), D(1))
        cases = [replace(self.plan, businesses=(duplicate_local,)),
                 replace(self.plan, businesses=self.plan.businesses + (duplicate_business,)),
                 replace(self.plan, parent_adjustments=(BridgeItem('cash', D(1), 'add'),))]
        for plan in cases:
            with self.subTest(plan=plan), self.assertRaisesRegex(ValueError, 'Duplicate adjustment'):
                value_equity_bridge(plan)
        with self.assertRaisesRegex(ValueError, 'Duplicate adjustment'):
            value_distribution(self.plan, replace(self.event, transaction_cost=BridgeItem('debt', D(2), 'subtract')))

    def test_distribution_requires_every_stated_condition_and_valid_ownership(self):
        for field in fields(DistributionConditions):
            for value in (False, 1):
                event = replace(self.event, unchanged_conditions=replace(unchanged_conditions(), **{field.name: value}))
                with self.subTest(condition=field.name, value=value), self.assertRaises(ValueError):
                    value_distribution(self.plan, event)
        invalid = [replace(self.event, business_id='absent'),
                   replace(self.event, distributed_fraction_of_total_equity=D('.61')),
                   replace(self.event, distributed_fraction_of_total_equity=D('-.1')),
                   replace(self.event, transaction_cost=BridgeItem('wrong_sign', D(2), 'add'))]
        for event in invalid:
            with self.subTest(event=event), self.assertRaises(ValueError):
                value_distribution(self.plan, event)

    def test_invalid_units_denominators_identifiers_and_numbers_are_rejected(self):
        invalid = [replace(self.plan, amount_unit='USD million'), replace(self.plan, currency='USD/EUR'),
                   replace(self.plan, share_count_basis=''), replace(self.plan, businesses=()),
                   replace(self.plan, businesses=(self.plan.businesses[0], self.plan.businesses[0]))]
        for number in (D(0), D(-1), D('NaN'), D('Infinity'), True):
            invalid.append(replace(self.plan, share_denominator=number))
        for value in (D('NaN'), True):
            invalid.append(replace(self.plan, businesses=(replace(self.plan.businesses[0], value=value),)))
        for ownership in (D('-.1'), D('1.1'), D('NaN'), True):
            invalid.append(replace(self.plan, businesses=(replace(self.plan.businesses[0], parent_ownership=ownership),)))
        for claim in (BridgeItem('', D(1), 'add'), BridgeItem('negative', D(-1), 'subtract'),
                      BridgeItem('unknown', D(1), 'multiply'), BridgeItem('nonfinite', D('NaN'), 'add')):
            invalid.append(replace(self.plan, parent_adjustments=(claim,)))
        for plan in invalid:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                value_equity_bridge(plan)

    def test_inputs_and_callers_decimal_context_are_unchanged(self):
        saved = deepcopy((self.plan, self.event))
        expected = value_distribution(self.plan, self.event)
        with localcontext() as context:
            context.prec = 6
            context.rounding = ROUND_UP
            context.traps[Inexact] = True
            actual = value_distribution(self.plan, self.event)
            self.assertEqual(actual, expected)
            self.assertEqual(context.prec, 6)
            self.assertEqual(context.rounding, ROUND_UP)
            self.assertTrue(context.traps[Inexact])
        self.assertEqual((self.plan, self.event), saved)


if __name__ == '__main__':
    unittest.main()


