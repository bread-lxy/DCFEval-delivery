"""Explicit legacy adapters, migration comparisons and financial boundaries.

Adapters below retain company-specific source normalization outside the shared
policies. No workbook, model API, source downloader or frozen file is modified.
The migrated scopes exclude historical/book projections and equity bridges.
"""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import unittest

from dcfbench.discounting import actual_365_discount_factors
from dcfbench.financial_policies import (
    AnnualTiming, RunRateTiming, IndustrialSegment, IndustrialTaxGroup,
    IndustrialPlan, RequiredEquityPlan, CashProfitPeriod, CashProfitTerminal,
    CashProfitPlan, value_industrial, value_required_equity, value_cash_profit,
)
from dcfbench.model import cost_of_capital, json_value, read_model, value_model


ROOT = Path(__file__).resolve().parents[1]
# 50-digit formulas may differ in their final digits after regrouping and
# cumulative instead of direct powers. This is not a workbook score tolerance.
MIGRATION_TOLERANCE = D('1e-40')


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'), parse_float=D)


def decimal_inputs(raw):
    return {key: None if value is None else D(str(value)) for key, value in raw.items()}


def adapt_siemens(raw, conditions):
    """Map disclosed scopes and normalized amounts explicitly; no new facts."""
    with localcontext() as context:
        context.prec = 50
        values = decimal_inputs(raw)
        f = lambda key: values['facts.' + key]
        a = lambda key: values['assumptions.' + key]
        ids = tuple(conditions['forecast_timing']['period_ids'])
        timing = RunRateTiming(date.fromisoformat(conditions['valuation_date']),
                              tuple(map(date.fromisoformat, conditions['forecast_timing']['cash_flow_dates'])), ids)
        names = {'di': 'digital_industries', 'si': 'smart_infrastructure',
                 'mobility': 'mobility', 'healthineers': 'healthineers'}
        segments = []
        for identifier, condition_name in names.items():
            prefix = 'industrial_forecasts.' + condition_name + '.'
            normalized = f(identifier + '.profit')
            if identifier == 'si':
                normalized -= f('si.disposal_gain')
            segments.append(IndustrialSegment(
                identifier, f(identifier + '.external_revenue'), normalized,
                tuple(a(prefix + 'annual_revenue_growth.' + period) for period in ids),
                tuple(a(prefix + 'margin_increment.' + period) for period in ids),
                a(prefix + 'eligible_da_to_revenue'), a(prefix + 'capital_investment_to_revenue'),
                a(prefix + 'noncash_nwc_to_revenue')))
        groups = (
            IndustrialTaxGroup(
                'core', ('di', 'si', 'mobility'), a('industrial_forecasts.cash_tax.core_rate'),
                a('industrial_forecasts.discount_rates.core_wacc'), a('industrial_forecasts.terminal.core_growth'),
                f('central.innovation_cost') + f('central.governance_cost'),
                tuple(a('industrial_forecasts.central_operations.annual_cost_growth.' + period) for period in ids),
                a('industrial_forecasts.central_operations.residual_operating_enterprise_value')),
            IndustrialTaxGroup(
                'healthineers', ('healthineers',), a('industrial_forecasts.cash_tax.healthineers_rate'),
                a('industrial_forecasts.discount_rates.healthineers_wacc'),
                a('industrial_forecasts.terminal.healthineers_growth'), D(0), (D(0),) * len(ids), D(0)),
        )
        pretax = f('sfs.profit') - f('sfs.disposal_gain')
        net_income = pretax - max(pretax, D(0)) * a('sfs_forecast.base_cash_tax_rate')
        equity = RequiredEquityPlan(
            timing, f('sfs.allocated_equity'), net_income,
            tuple(a('sfs_forecast.after_tax_return_increment.' + period) for period in ids),
            tuple(a('sfs_forecast.required_equity_growth.' + period) for period in ids),
            a('sfs_forecast.cost_of_equity'), a('sfs_forecast.terminal_growth'))
        return IndustrialPlan(timing, tuple(segments), groups), equity


def map_siemens_outputs(industrial, equity):
    mapped = {}
    for segment, rows in industrial.segment_forecasts.items():
        for period, row in rows.items():
            for metric in ('annualized_revenue', 'operating_profit', 'eligible_da',
                           'capital_investment', 'closing_nwc', 'change_nwc'):
                mapped[f'forecast.{segment}.{period}.{metric}'] = row[metric]
    for group, result in industrial.tax_groups.items():
        for period, row in result.forecast.items():
            for metric in ('cash_tax', 'fcff', 'present_value'):
                mapped[f'forecast.{group}.{period}.{metric}'] = row[metric]
            if group == 'core':
                mapped[f'forecast.core.{period}.central_cash_cost'] = row['central_cash_cost']
        for metric in ('next_year_cash_flow', 'value', 'present_value'):
            mapped[f'terminal.{group}.{metric}'] = result.terminal[metric]
        mapped[f'valuation.{group}.enterprise_value'] = result.enterprise_value
    for period, row in equity.forecast.items():
        for metric in ('opening_equity', 'after_tax_return', 'net_income', 'equity_increase',
                       'closing_equity', 'distributable_cash', 'present_value'):
            mapped[f'forecast.sfs.{period}.{metric}'] = row[metric]
    for metric, value in equity.terminal.items():
        mapped[f'terminal.sfs.{metric}'] = value
    mapped['valuation.sfs.equity_value'] = equity.equity_value
    return mapped


def adapt_amazon(raw, conditions, version):
    """The historical revenue anchor is assembled here, outside cash policy."""
    with localcontext() as context:
        context.prec = 50
        values = decimal_inputs(raw)
        f = lambda key: values['facts.' + key]
        p = lambda key: values['parameters.' + key]
        years = tuple(conditions['forecast_years'])
        timing = AnnualTiming(date.fromisoformat(conditions['valuation_date']), date(years[0] - 1, 12, 31),
                              tuple(date(year, 12, 31) for year in years),
                              tuple(f'FY{year}' for year in years), 'actual_365')
        revenue = (f('revenue_9m2024') + (f('revenue_fy2023') - f('revenue_9m2023'))
                   * (D(1) + p('old_q4_revenue_growth')) if version == 'old' else f('revenue_fy2024'))
        periods = tuple(CashProfitPeriod(
            *(p(key + f'.FY{year}') for key in ('revenue_growth', 'cash_operating_margin',
                                               'tax_depreciation_ratio', 'net_economic_investment_ratio',
                                               'working_capital_ratio'))) for year in years)
        terminal = CashProfitTerminal(*(p('terminal_' + key) for key in (
            'growth', 'cash_operating_margin', 'tax_depreciation_ratio',
            'net_economic_investment_ratio', 'working_capital_ratio')))
        return CashProfitPlan(timing, revenue, p('base_working_capital_ratio'), periods,
                              p('cash_tax_rate'), p('wacc'), terminal)


def map_amazon_outputs(result):
    values = {f'forecast.{period}.{metric}': value
              for period, row in result.forecast.items() for metric, value in row.items()}
    values.update({f'terminal.{metric}': value for metric, value in result.terminal.items()})
    values.update({'valuation.forecast_present_value': result.forecast_present_value,
                   'valuation.enterprise_value': result.enterprise_value})
    return values


class FinancialPolicyMigrationTests(unittest.TestCase):
    def assertClose(self, actual, expected):
        self.assertIsInstance(actual, D)
        self.assertIsInstance(expected, D)
        with localcontext() as context:
            context.prec = 50
            self.assertLessEqual(abs(actual - expected), MIGRATION_TOLERANCE * max(D(1), abs(expected)))

    def setUp(self):
        self.conditions = read('tests/fixtures/financial/siemens/assumption_design.json')
        raw = read('tests/fixtures/financial/siemens/numeric_inputs.json')
        self.industrial, self.equity = adapt_siemens(raw, self.conditions)
        amazon_conditions = read('tests/fixtures/financial/amazon/assumptions.json')
        amazon_raw = read('tests/fixtures/financial/amazon/numeric_inputs.json')['updated']
        self.cash_plan = adapt_amazon(amazon_raw, amazon_conditions, 'updated')

    def assertClose(self, actual, expected):
        with localcontext() as context:
            context.prec = 50
            self.assertLessEqual(abs(actual - expected), MIGRATION_TOLERANCE * max(D(1), abs(expected)))

    def test_tax_group_nets_profit_loss_and_central_cost_before_tax_floor(self):
        timing = RunRateTiming(date(2024, 12, 31), (date(2025, 12, 31),), ('Y1',))
        profitable = IndustrialSegment('gain', D(1000), D(100), (D(0),), (D(0),), D(0), D(0), D(0))
        loss = replace(profitable, segment_id='loss', normalized_base_profit=D(-80))
        group = IndustrialTaxGroup('tax', ('gain', 'loss'), D('.25'), D('.1'), D(0), D(10), (D(0),), D(0))
        result = value_industrial(IndustrialPlan(timing, (profitable, loss), (group,))).tax_groups['tax']
        self.assertEqual(result.forecast['Y1']['operating_profit'], D(10))
        self.assertEqual(result.forecast['Y1']['cash_tax'], D('2.5'))
        self.assertEqual(result.forecast['Y1']['fcff'], D('7.5'))

    def test_run_rate_first_nwc_change_is_not_prorated_twice(self):
        result = value_industrial(self.industrial)
        segment = self.industrial.segments[0]
        first = result.segment_forecasts[segment.segment_id]['FY2026']
        with localcontext() as context:
            context.prec = 50
            fraction = D(300) / D(365)
            expected_revenue = segment.base_revenue * (D(1) + segment.revenue_growth[0] * fraction)
            self.assertClose(first['annualized_revenue'], expected_revenue)
            self.assertClose(first['opening_nwc'], segment.base_revenue * segment.nwc_ratio)
            self.assertClose(first['change_nwc'], (expected_revenue - segment.base_revenue) * segment.nwc_ratio)

    def test_financial_capital_identity_and_terminal_continue_from_actual_closing_capital(self):
        changed = replace(self.equity, capital_growth=self.equity.capital_growth[:-1] + (D('.04'),))
        result = value_required_equity(changed)
        with localcontext() as context:
            context.prec = 50
            for row in result.forecast.values():
                self.assertClose(row['closing_equity'], row['opening_equity'] + row['equity_increase'])
                self.assertClose(row['distributable_cash'], row['net_income'] - row['equity_increase'])
            last = result.forecast['FY2031']
            self.assertClose(result.terminal['next_year_net_income'], last['closing_equity'] * last['after_tax_return'])
            self.assertClose(result.terminal['next_year_equity_increase'], last['closing_equity'] * changed.terminal_growth)
            self.assertNotEqual(result.terminal['next_year_cash_flow'],
                                last['distributable_cash'] * (D(1) + changed.terminal_growth))

    def test_industrial_terminal_continues_at_one_common_growth_per_tax_group(self):
        original = value_industrial(self.industrial)
        timing = replace(self.industrial.timing,
                         cash_dates=self.industrial.timing.cash_dates + (date(2032, 9, 30),),
                         period_ids=self.industrial.timing.period_ids + ('FY2032',))
        growth = {identifier: group.terminal_growth for group in self.industrial.tax_groups for identifier in group.segment_ids}
        segments = tuple(replace(segment, revenue_growth=segment.revenue_growth + (growth[segment.segment_id],),
                                 margin_increment=segment.margin_increment + (segment.margin_increment[-1],))
                         for segment in self.industrial.segments)
        groups = tuple(replace(group, central_cost_growth=group.central_cost_growth + (group.terminal_growth,))
                       for group in self.industrial.tax_groups)
        continued = value_industrial(IndustrialPlan(timing, segments, groups))
        with localcontext() as context:
            context.prec = 50
            for group in groups:
                first_cash = original.tax_groups[group.group_id].terminal['next_year_cash_flow']
                next_result = continued.tax_groups[group.group_id]
                self.assertClose(next_result.forecast['FY2032']['fcff'], first_cash)
                self.assertClose(next_result.terminal['next_year_cash_flow'], first_cash * (D(1) + group.terminal_growth))

    def test_cash_terminal_continuity_requires_unchanged_nwc_ratio(self):
        original = value_cash_profit(self.cash_plan)
        stable = self.cash_plan.terminal
        timing = replace(self.cash_plan.timing,
                         cash_dates=self.cash_plan.timing.cash_dates + (date(2035, 12, 31),),
                         period_ids=self.cash_plan.timing.period_ids + ('FY2035',))
        added = CashProfitPeriod(stable.growth, stable.cash_margin, stable.tax_depreciation_ratio,
                                 stable.investment_ratio, stable.nwc_ratio)
        continued = value_cash_profit(replace(self.cash_plan, timing=timing, periods=self.cash_plan.periods + (added,)))
        with localcontext() as context:
            context.prec = 50
            self.assertClose(continued.forecast['FY2035']['fcff'], original.terminal['fcff'])
            self.assertClose(continued.terminal['fcff'], original.terminal['fcff'] * (D(1) + stable.growth))
        with self.assertRaisesRegex(ValueError, 'Terminal NWC'):
            value_cash_profit(replace(self.cash_plan, terminal=replace(stable, nwc_ratio=D('-.03'))))

    def test_no_loss_carryforward_and_negative_shareholder_cash_allowed(self):
        periods = (replace(self.cash_plan.periods[0], cash_margin=D('-.1')),) + self.cash_plan.periods[1:]
        result = value_cash_profit(replace(self.cash_plan, periods=periods))
        self.assertEqual(result.forecast['FY2025']['annual_cash_tax'], D(0))
        second = result.forecast['FY2026']
        with localcontext() as context:
            context.prec = 50
            self.assertClose(second['annual_cash_tax'],
                (second['annual_cash_operating_profit'] - second['annual_tax_depreciation']) * self.cash_plan.cash_tax_rate)
        equity = value_required_equity(replace(self.equity, normalized_base_net_income=D(0),
                                               return_increments=(D(0),) * 6))
        self.assertLess(equity.forecast['FY2026']['distributable_cash'], D(0))
        self.assertLess(equity.equity_value, D(0))

    def test_rejects_timing_policy_mismatch_and_nonannual_dates(self):
        for plan, evaluator, wrong_timing in (
            (self.equity, value_required_equity, self.cash_plan.timing),
            (self.industrial, value_industrial, self.cash_plan.timing),
            (self.cash_plan, value_cash_profit, self.industrial.timing),
        ):
            with self.subTest(evaluator=evaluator.__name__), self.assertRaises(ValueError):
                evaluator(replace(plan, timing=wrong_timing))
        timing = self.industrial.timing
        invalid = [replace(timing, cash_dates=(timing.valuation_date,) + timing.cash_dates[1:]),
                   replace(timing, valuation_date=date(2024, 1, 1)),
                   replace(timing, cash_dates=timing.cash_dates[:1] + (date(2027, 6, 30),) + timing.cash_dates[2:]),
                   replace(timing, period_ids=('same',) * 6)]
        for changed in invalid:
            with self.subTest(timing=changed), self.assertRaises(ValueError):
                value_required_equity(replace(self.equity, timing=changed))
        with self.assertRaises(ValueError):
            value_cash_profit(replace(self.cash_plan, timing=replace(self.cash_plan.timing,
                base_period_end=date(2024, 9, 30))))

    def test_leap_first_year_requires_actual_fiscal_year_for_cash_and_nwc(self):
        timing = AnnualTiming(date(2024, 1, 1), date(2023, 12, 31),
                              (date(2024, 12, 31),), ('FY2024',), 'actual_365')
        plan = replace(self.cash_plan, timing=timing, periods=self.cash_plan.periods[:1])
        # There are 365 remaining days but 366 in the complete fiscal year.
        # Treating the remaining cash share as 1 would erase one elapsed day.
        with self.assertRaisesRegex(ValueError, '365-day first fiscal year'):
            value_cash_profit(plan)
        valid = replace(plan, timing=replace(timing, first_period_basis='actual_fiscal_year'))
        row = value_cash_profit(valid).forecast['FY2024']
        with localcontext() as context:
            context.prec = 50
            base_nwc = valid.base_revenue * valid.base_nwc_ratio
            self.assertClose(row['period_fraction'], D(365) / D(366))
            self.assertClose(row['opening_nwc'],
                             base_nwc + (row['closing_nwc'] - base_nwc) * D(1) / D(366))

    def test_rejects_incomplete_groups_schedules_and_invalid_numeric_domains(self):
        core, health = self.industrial.tax_groups
        for groups in ((replace(core, segment_ids=('di', 'si')), health),
                       (replace(core, segment_ids=core.segment_ids + ('healthineers',)), health)):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                value_industrial(replace(self.industrial, tax_groups=groups))
        bad_equity = [replace(self.equity, opening_required_equity=D(0)),
                      replace(self.equity, return_increments=self.equity.return_increments[:-1]),
                      replace(self.equity, terminal_growth=self.equity.cost_of_equity),
                      replace(self.equity, normalized_base_net_income=D('NaN')),
                      replace(self.equity, cost_of_equity=True),
                      replace(self.equity, capital_growth=(D(-2),) * 6)]
        for plan in bad_equity:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                value_required_equity(plan)
        with self.assertRaises(ValueError):
            value_cash_profit(replace(self.cash_plan, cash_tax_rate=D('1.1')))
        with self.assertRaises(ValueError):
            value_cash_profit(replace(self.cash_plan, periods=self.cash_plan.periods[:-1]))


if __name__ == '__main__':
    unittest.main()


