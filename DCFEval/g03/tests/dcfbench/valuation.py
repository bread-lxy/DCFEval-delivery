"""Compose the supported cash policies into one explicitly scoped valuation.

Cash policies own forecasting and discounting. This module only connects their
computed values to ownership and claims, and exposes a small economic output
interface. It neither reads documents nor interprets spreadsheet formulas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext

from .equity_bridge import (
    AmountUnit, BusinessValue, DistributionPlan, DistributionResult,
    EquityBridgePlan, EquityBridgeResult, value_distribution, value_equity_bridge,
)
from .financial_policies import (
    CashProfitPlan, IndustrialPlan, OperatingValue, RequiredEquityPlan,
    RequiredEquityValue, value_cash_profit, value_industrial, value_required_equity,
)
from .model import BridgeItem, ForecastPeriod, ModelInputs, TerminalAssumptions, value_model


@dataclass(frozen=True, slots=True)
class AnnualOperatingPlan:
    """The existing annual EBIT/ROIC policy, before financing claims.

    Omitting shares and bridge items here prevents two competing authorities
    for parent ownership or claim deductions in a combined valuation.
    """
    valuation_date: date
    information_cutoff: date
    base_period_end: date
    base_revenue: Decimal
    base_operating_nwc: Decimal
    periods: tuple[ForecastPeriod, ...]
    terminal: TerminalAssumptions


@dataclass(frozen=True, slots=True)
class CashFlowBusiness:
    business_id: str
    policy: AnnualOperatingPlan | CashProfitPlan | RequiredEquityPlan


@dataclass(frozen=True, slots=True)
class OwnershipTerms:
    # The ID must identify exactly one computed industrial tax group or other
    # cash-flow business. The value basis is determined by that cash policy.
    business_id: str
    parent_ownership: Decimal
    adjustments: tuple[BridgeItem, ...]


@dataclass(frozen=True, slots=True)
class ValuationPlan:
    valuation_date: date
    currency: str
    amount_unit: AmountUnit
    share_denominator: Decimal
    share_count_basis: str
    industrial: IndustrialPlan | None
    cash_flow_businesses: tuple[CashFlowBusiness, ...]
    ownership: tuple[OwnershipTerms, ...]
    parent_adjustments: tuple[BridgeItem, ...]
    distribution: DistributionPlan | None = None


@dataclass(frozen=True, slots=True)
class BusinessCashValue:
    value_basis: str
    cash_dates: tuple[date, ...]
    period_ids: tuple[str, ...]
    cash_flows: tuple[Decimal, ...]
    present_values: tuple[Decimal, ...]
    terminal_cash_flow: Decimal
    terminal_value: Decimal
    terminal_present_value: Decimal
    forecast_present_value: Decimal
    value: Decimal
    tax_forecast: dict[str, dict[str, Decimal]] | None = None
    tax_terminal: dict[str, Decimal] | None = None


@dataclass(frozen=True, slots=True)
class ValuationResult:
    business_values: dict[str, BusinessCashValue]
    equity: EquityBridgeResult
    distribution: DistributionResult | None

    def outputs(self) -> dict[str, Decimal]:
        """Named economic results; no internal worksheet layout is prescribed.

        Cash and present value by period are useful diagnostics. Forecast and
        terminal subtotals distinguish time-value errors from claim errors.
        Scoring must treat each task as one observation, not these correlated
        cells as independent financial cases.
        """
        result = {}
        for identifier, business in self.business_values.items():
            prefix = f'business.{identifier}'
            for period, cash, present_value in zip(
                business.period_ids, business.cash_flows, business.present_values, strict=True
            ):
                result[f'{prefix}.forecast.{period}.cash_flow'] = cash
                result[f'{prefix}.forecast.{period}.present_value'] = present_value
            result.update({
                f'{prefix}.terminal.cash_flow': business.terminal_cash_flow,
                f'{prefix}.terminal.value': business.terminal_value,
                f'{prefix}.terminal.present_value': business.terminal_present_value,
                f'{prefix}.forecast_present_value': business.forecast_present_value,
                f'{prefix}.{business.value_basis}_value': business.value,
                f'{prefix}.equity_value': self.equity.businesses[identifier].equity_value,
                f'{prefix}.parent_owned_value': self.equity.businesses[identifier].parent_owned_value,
            })
            if business.tax_forecast is not None:
                for period, values in business.tax_forecast.items():
                    result.update({f'{prefix}.forecast.{period}.{name}': value
                                   for name, value in values.items()})
                result.update({f'{prefix}.terminal.{name}': value
                               for name, value in business.tax_terminal.items()})
        result['parent.equity_value'] = self.equity.parent_equity_value
        result['parent.value_per_share'] = self.equity.value_per_share
        if self.distribution is not None:
            event = self.distribution
            result.update({
                'distribution.retained_parent_ownership': event.retained_parent_ownership,
                'distribution.equity_value': event.distributed_equity_value,
                'distribution.parent_equity_value_after': event.parent_equity_value_after,
                'distribution.parent_value_per_share_after': event.parent_value_per_share_after,
                'distribution.value_per_original_share': event.distributed_value_per_parent_share,
                'distribution.combined_value_per_original_share': event.combined_value_per_original_share,
            })
        return result


def _identifier(identifier: str) -> None:
    # Field IDs form dot-separated paths in the public output interface.
    # Restrict just their components, rather than inventing a path parser.
    if (not isinstance(identifier, str) or not identifier or not identifier.isascii()
            or not all(character.isalnum() or character == '_' for character in identifier)):
        raise ValueError('Business and period IDs must contain ASCII letters, digits or underscores')


def _cash_value(value: OperatingValue | RequiredEquityValue,
                dates: tuple[date, ...], periods: tuple[str, ...]) -> BusinessCashValue:
    equity = isinstance(value, RequiredEquityValue)
    cash_key = 'distributable_cash' if equity else 'fcff'
    terminal_cash_key = 'next_year_cash_flow' if equity else 'fcff'
    tax_forecast = tax_terminal = None
    if 'opening_tax_loss' in value.terminal:
        tax_forecast = {period: {name: row[name] for name in (
            'taxable_income_before_losses', 'opening_tax_loss', 'new_tax_loss',
            'tax_loss_used', 'closing_tax_loss', 'taxable_income', 'cash_tax')}
            for period, row in value.forecast.items()}
        tax_terminal = {name: Decimal(value.terminal[name]) for name in (
            'normal_cash_tax', 'normal_fcff', 'opening_tax_loss', 'first_year_tax_loss_used',
            'closing_tax_loss', 'normal_tax_value', 'tax_benefit_value')}
    return BusinessCashValue(
        'equity' if equity else 'enterprise', dates, periods,
        tuple(value.forecast[period][cash_key] for period in periods),
        tuple(value.forecast[period]['present_value'] for period in periods),
        value.terminal[terminal_cash_key], value.terminal['value'], value.terminal['present_value'],
        value.forecast_present_value, value.equity_value if equity else value.enterprise_value,
        tax_forecast, tax_terminal,
    )


def _annual_value(plan: AnnualOperatingPlan) -> BusinessCashValue:
    # The legacy calculator also reports a per-share result. A neutral one-share
    # adapter and empty claims leave its verified operating calculation intact;
    # that per-share result is deliberately not part of this interface.
    value = value_model(ModelInputs(
        plan.valuation_date, plan.information_cutoff, plan.base_period_end,
        plan.base_revenue, plan.base_operating_nwc, Decimal(1), plan.periods,
        plan.terminal, (),
    ))
    rows = value['forecast']
    # Preserve continuing_value's arithmetic order rather than multiplying by
    # a separately rounded reinvestment ratio near complete reinvestment.
    nopat = value['terminal_nopat']
    terminal_cash = nopat - nopat * plan.terminal.growth / plan.terminal.return_on_new_invested_capital
    return BusinessCashValue(
        'enterprise', tuple(row['period_end'] for row in rows),
        tuple(f'FY{row["period_end"].year}' for row in rows),
        tuple(row['fcff'] for row in rows), tuple(row['present_value'] for row in rows),
        terminal_cash, value['terminal_value'], value['present_value_terminal'],
        value['present_value_forecast'], value['enterprise_value'],
    )


def value_valuation(plan: ValuationPlan) -> ValuationResult:
    """Compute every included business, then apply its claims exactly once.

    All included businesses must share a valuation date, currency and amount
    unit. Currency conversions and acquisition funding are outside this finite
    contract. An industrial residual operating value is prohibited: every
    operating business in an original task needs its own cash-flow forecast.
    """
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    with localcontext(context):
        if type(plan.valuation_date) is not date:
            raise ValueError('valuation_date must be a date without a time')
        values = {}

        def add(identifier: str, value: BusinessCashValue, valuation_date: date) -> None:
            _identifier(identifier)
            for period_id in value.period_ids:
                _identifier(period_id)
            if identifier in values:
                raise ValueError(f'Duplicate computed business: {identifier}')
            if valuation_date != plan.valuation_date:
                raise ValueError('All businesses must share the valuation date')
            values[identifier] = value

        if plan.industrial is not None:
            if any(group.residual_operating_value != 0 for group in plan.industrial.tax_groups):
                raise ValueError('Precomputed residual operating values are not task inputs')
            industrial = value_industrial(plan.industrial)
            timing = plan.industrial.timing
            for identifier, value in industrial.tax_groups.items():
                add(identifier, _cash_value(value, timing.cash_dates, timing.period_ids), timing.valuation_date)
        for business in plan.cash_flow_businesses:
            policy = business.policy
            if type(policy) is AnnualOperatingPlan:
                value = _annual_value(policy)
                valuation_date = policy.valuation_date
            elif type(policy) is CashProfitPlan:
                value = _cash_value(value_cash_profit(policy), policy.timing.cash_dates, policy.timing.period_ids)
                valuation_date = policy.timing.valuation_date
            elif type(policy) is RequiredEquityPlan:
                value = _cash_value(value_required_equity(policy), policy.timing.cash_dates, policy.timing.period_ids)
                valuation_date = policy.timing.valuation_date
            else:
                raise ValueError('Unsupported cash-flow policy')
            add(business.business_id, value, valuation_date)
        identifiers = [terms.business_id for terms in plan.ownership]
        if len(set(identifiers)) != len(identifiers) or set(identifiers) != set(values):
            raise ValueError('Every computed business needs exactly one ownership record')
        bridge = EquityBridgePlan(
            plan.currency, plan.amount_unit, plan.share_denominator, plan.share_count_basis,
            tuple(BusinessValue(terms.business_id, values[terms.business_id].value_basis,
                                values[terms.business_id].value, terms.adjustments, terms.parent_ownership)
                  for terms in plan.ownership), plan.parent_adjustments,
        )
        if plan.distribution is None:
            return ValuationResult(values, value_equity_bridge(bridge), None)
        distribution = value_distribution(bridge, plan.distribution)
        return ValuationResult(values, distribution.before, distribution)
