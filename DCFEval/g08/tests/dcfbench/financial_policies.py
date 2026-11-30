"""Finite, explicit cash policies extracted from the verified development cases.

All amounts use the caller's single declared currency and scale. These pure
functions take complete conditions; they do not infer source adjustments,
tax-loss carryforwards, accounting projections, or equity-bridge allocations.
The annual EBIT/ROIC policy remains in model.value_model with its existing
ModelInputs, ForecastPeriod and TerminalAssumptions dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext
from typing import Literal

from .discounting import actual_365_discount_factors
from .tax_losses import (
    DEFAULT_MAX_TRANSITION_YEARS, TaxLossPeriod,
    calculate_tax_losses, value_tax_loss_continuation,
)

ZERO, ONE = Decimal(0), Decimal(1)


@dataclass(frozen=True, slots=True)
class RunRateTiming:
    """Valuation-date annualized scale; linear first-period growth and cash.

    Opening working capital and required equity are valuation-date balances.
    Subsequent periods are full consecutive fiscal years, including leap years.
    """
    valuation_date: date
    cash_dates: tuple[date, ...]
    period_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnnualTiming:
    """Full-year growth; first cash and NWC change use the same remaining share.

    The opening NWC is interpolated from the base-period end to valuation date.
    The day-count choice is explicit and never inferred from payment dates.
    actual_365 requires a 365-day first fiscal year so elapsed and remaining
    shares partition that year consistently; leap fiscal years use actual days.
    """
    valuation_date: date
    base_period_end: date
    cash_dates: tuple[date, ...]
    period_ids: tuple[str, ...]
    first_period_basis: Literal['actual_365', 'actual_fiscal_year']


@dataclass(frozen=True, slots=True)
class IndustrialSegment:
    segment_id: str
    base_revenue: Decimal
    normalized_base_profit: Decimal
    revenue_growth: tuple[Decimal, ...]
    margin_increment: tuple[Decimal, ...]
    eligible_da_ratio: Decimal
    investment_ratio: Decimal
    nwc_ratio: Decimal


@dataclass(frozen=True, slots=True)
class IndustrialTaxGroup:
    group_id: str
    segment_ids: tuple[str, ...]
    cash_tax_rate: Decimal
    discount_rate: Decimal
    terminal_growth: Decimal
    central_base_cost: Decimal
    central_cost_growth: tuple[Decimal, ...]
    # Legacy migration only. Original blank-workbook task generation must use 0:
    # operating enterprise value cannot be supplied as a computed shortcut.
    residual_operating_value: Decimal


@dataclass(frozen=True, slots=True)
class IndustrialPlan:
    timing: RunRateTiming
    segments: tuple[IndustrialSegment, ...]
    tax_groups: tuple[IndustrialTaxGroup, ...]


@dataclass(frozen=True, slots=True)
class RequiredEquityPlan:
    """After-tax returns on beginning required equity; capital added at year end.

    normalized_base_net_income already includes financing costs and taxes.
    The result is equity value; no industrial financing-debt deduction belongs
    in this policy. Terminal capital is retained, with no liquidation addback.
    """
    timing: RunRateTiming
    opening_required_equity: Decimal
    normalized_base_net_income: Decimal
    return_increments: tuple[Decimal, ...]
    capital_growth: tuple[Decimal, ...]
    cost_of_equity: Decimal
    terminal_growth: Decimal


@dataclass(frozen=True, slots=True)
class CashProfitPeriod:
    revenue_growth: Decimal
    cash_margin: Decimal
    tax_depreciation_ratio: Decimal
    # Net of disposal receipts, not net of accounting depreciation.
    investment_ratio: Decimal
    nwc_ratio: Decimal


@dataclass(frozen=True, slots=True)
class CashProfitTerminal:
    growth: Decimal
    cash_margin: Decimal
    tax_depreciation_ratio: Decimal
    investment_ratio: Decimal
    nwc_ratio: Decimal


@dataclass(frozen=True, slots=True)
class TaxLossPolicy:
    """One no-expiry tax group; explicit maximum offsets and transition budget."""
    opening_loss: Decimal
    max_offset_fraction: Decimal = ONE
    max_transition_years: int = DEFAULT_MAX_TRANSITION_YEARS


@dataclass(frozen=True, slots=True)
class CashProfitPlan:
    timing: AnnualTiming
    base_revenue: Decimal
    base_nwc_ratio: Decimal
    periods: tuple[CashProfitPeriod, ...]
    cash_tax_rate: Decimal
    discount_rate: Decimal
    terminal: CashProfitTerminal
    tax_losses: TaxLossPolicy | None = None


@dataclass(frozen=True, slots=True)
class OperatingValue:
    forecast: dict[str, dict[str, Decimal]]
    terminal: dict[str, Decimal | int]
    forecast_present_value: Decimal
    enterprise_value: Decimal


@dataclass(frozen=True, slots=True)
class IndustrialValue:
    segment_forecasts: dict[str, dict[str, dict[str, Decimal]]]
    tax_groups: dict[str, OperatingValue]


@dataclass(frozen=True, slots=True)
class RequiredEquityValue:
    forecast: dict[str, dict[str, Decimal]]
    terminal: dict[str, Decimal]
    forecast_present_value: Decimal
    equity_value: Decimal


def _context() -> Context:
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    return context


def _finite(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f'{name} must be a finite Decimal')


def _nonnegative(value: Decimal, name: str) -> None:
    _finite(value, name)
    if value < ZERO:
        raise ValueError(f'{name} must be nonnegative')


def _positive(value: Decimal, name: str) -> None:
    _finite(value, name)
    if value <= ZERO:
        raise ValueError(f'{name} must be positive')


def _tax(value: Decimal) -> None:
    _finite(value, 'cash_tax_rate')
    if not ZERO <= value <= ONE:
        raise ValueError('cash_tax_rate must be between zero and one')


def _series(values: tuple[Decimal, ...], count: int, name: str) -> None:
    if len(values) != count:
        raise ValueError(f'{name} must have {count} entries')
    for value in values:
        _finite(value, name)


def _terminal(rate: Decimal, growth: Decimal) -> None:
    _finite(rate, 'discount_rate')
    _finite(growth, 'terminal_growth')
    if growth <= -ONE or rate <= growth:
        raise ValueError('Terminal growth must exceed -1 and be below the discount rate')


def _identifier(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be a nonempty string')


def _consecutive_year(previous: date, current: date) -> bool:
    return (current.year == previous.year + 1
            and (current.month, current.day) == (previous.month, previous.day))


def _fractions(timing: RunRateTiming | AnnualTiming, expected_type: type) -> tuple[Decimal, ...]:
    if type(timing) is not expected_type:
        raise ValueError(f'This cash policy requires {expected_type.__name__}')
    if type(timing.valuation_date) is not date:
        raise ValueError('valuation_date must be a date without a time')
    dates = timing.cash_dates
    if not dates or len(dates) != len(timing.period_ids):
        raise ValueError('Nonempty cash_dates and period_ids must have equal lengths')
    for period_id in timing.period_ids:
        _identifier(period_id, 'period_id')
    if len(set(timing.period_ids)) != len(timing.period_ids):
        raise ValueError('period_ids must be unique')
    if any(type(end) is not date for end in dates):
        raise ValueError('cash_dates must contain dates without times')
    if dates[0] <= timing.valuation_date or any(
        not _consecutive_year(previous, current) for previous, current in zip(dates, dates[1:])
    ):
        raise ValueError('Cash dates must follow valuation and retain consecutive annual year ends')
    days = Decimal((dates[0] - timing.valuation_date).days)
    if expected_type is RunRateTiming:
        denominator = Decimal(365)
    else:
        if (type(timing.base_period_end) is not date
                or timing.base_period_end > timing.valuation_date
                or not _consecutive_year(timing.base_period_end, dates[0])):
            raise ValueError('Base period, valuation date and first annual cash date are incompatible')
        full_year_days = (dates[0] - timing.base_period_end).days
        if timing.first_period_basis == 'actual_365':
            if full_year_days != 365:
                raise ValueError('actual_365 annual timing requires a 365-day first fiscal year')
            denominator = Decimal(365)
        elif timing.first_period_basis == 'actual_fiscal_year':
            denominator = Decimal(full_year_days)
        else:
            raise ValueError('Unknown first_period_basis')
    fraction = days / denominator
    if not ZERO < fraction <= ONE:
        raise ValueError('First period must have a positive remaining share no greater than one')
    return (fraction,) + (ONE,) * (len(dates) - 1)


def _multiplier(growth: Decimal, fraction: Decimal, *, allow_zero: bool = False) -> Decimal:
    result = ONE + growth * fraction
    if result < ZERO or (result == ZERO and not allow_zero):
        raise ValueError('Growth must preserve the required positive balance')
    return result


def _industrial_cash(rows: list[dict[str, Decimal]], cost: Decimal, tax_rate: Decimal) -> dict[str, Decimal]:
    profit = sum((row['operating_profit'] for row in rows), ZERO) - cost
    cash_tax = max(profit, ZERO) * tax_rate
    cash = profit - cash_tax + sum((row['eligible_da'] - row['capital_investment']
                                    - row['change_nwc'] for row in rows), ZERO)
    return dict(central_cash_cost=cost, operating_profit=profit, cash_tax=cash_tax, fcff=cash)


def value_industrial(plan: IndustrialPlan) -> IndustrialValue:
    """Value run-rate industrial segments with explicit shared tax groups.

    Each segment belongs to exactly one tax group. Profit is aggregated before
    the zero-tax floor; there are no refunds or carryforwards. A group's single
    terminal growth applies to all members and central costs, and each member's
    NWC ratio continues unchanged, so the stable cash stream scales by 1+g.
    """
    with localcontext(_context()):
        factors = _fractions(plan.timing, RunRateTiming)
        count = len(factors)
        segment_ids = [item.segment_id for item in plan.segments]
        group_ids = [group.group_id for group in plan.tax_groups]
        for identifier in segment_ids + group_ids:
            _identifier(identifier, 'business_id')
        if (not segment_ids or not group_ids or len(set(segment_ids)) != len(segment_ids)
                or len(set(group_ids)) != len(group_ids)):
            raise ValueError('Segments and tax groups must be nonempty with unique identifiers')
        memberships = [item for group in plan.tax_groups for item in group.segment_ids]
        if (any(not group.segment_ids for group in plan.tax_groups)
                or len(memberships) != len(segment_ids) or set(memberships) != set(segment_ids)):
            raise ValueError('Each segment must belong to exactly one tax group')
        group_for_segment = {segment: group for group in plan.tax_groups for segment in group.segment_ids}
        for group in plan.tax_groups:
            _tax(group.cash_tax_rate)
            _terminal(group.discount_rate, group.terminal_growth)
            _nonnegative(group.central_base_cost, 'central_base_cost')
            _series(group.central_cost_growth, count, 'central_cost_growth')
            _finite(group.residual_operating_value, 'residual_operating_value')
        segment_rows, terminal_rows = {}, {}
        for segment in plan.segments:
            _positive(segment.base_revenue, 'base_revenue')
            _finite(segment.normalized_base_profit, 'normalized_base_profit')
            _series(segment.revenue_growth, count, 'revenue_growth')
            _series(segment.margin_increment, count, 'margin_increment')
            _nonnegative(segment.eligible_da_ratio, 'eligible_da_ratio')
            _nonnegative(segment.investment_ratio, 'investment_ratio')
            _finite(segment.nwc_ratio, 'nwc_ratio')
            revenue = segment.base_revenue
            base_margin = segment.normalized_base_profit / revenue
            nwc = revenue * segment.nwc_ratio
            rows = {}
            for period, factor, growth, increment in zip(
                plan.timing.period_ids, factors, segment.revenue_growth, segment.margin_increment, strict=True
            ):
                revenue *= _multiplier(growth, factor)
                margin = base_margin + increment
                closing_nwc = revenue * segment.nwc_ratio
                rows[period] = dict(
                    annualized_revenue=revenue, operating_profit=revenue * margin * factor,
                    eligible_da=revenue * segment.eligible_da_ratio * factor,
                    capital_investment=revenue * segment.investment_ratio * factor,
                    opening_nwc=nwc, closing_nwc=closing_nwc, change_nwc=closing_nwc - nwc)
                nwc = closing_nwc
            next_revenue = revenue * (ONE + group_for_segment[segment.segment_id].terminal_growth)
            terminal_rows[segment.segment_id] = dict(
                operating_profit=next_revenue * margin,
                eligible_da=next_revenue * segment.eligible_da_ratio,
                capital_investment=next_revenue * segment.investment_ratio,
                change_nwc=next_revenue * segment.nwc_ratio - nwc)
            segment_rows[segment.segment_id] = rows
        results = {}
        for group in plan.tax_groups:
            discounts = actual_365_discount_factors(
                plan.timing.valuation_date, plan.timing.cash_dates, (group.discount_rate,) * count)
            central_cost, rows = group.central_base_cost, {}
            for period, factor, growth, discount in zip(
                plan.timing.period_ids, factors, group.central_cost_growth, discounts, strict=True
            ):
                central_cost *= _multiplier(growth, factor, allow_zero=True)
                row = _industrial_cash([segment_rows[item][period] for item in group.segment_ids],
                                       central_cost * factor, group.cash_tax_rate)
                row.update(discount_factor=discount, present_value=row['fcff'] * discount)
                rows[period] = row
            terminal = _industrial_cash([terminal_rows[item] for item in group.segment_ids],
                                       central_cost * (ONE + group.terminal_growth), group.cash_tax_rate)
            terminal['next_year_cash_flow'] = terminal['fcff']
            terminal['value'] = terminal['fcff'] / (group.discount_rate - group.terminal_growth)
            terminal['present_value'] = terminal['value'] * discounts[-1]
            forecast_pv = sum((row['present_value'] for row in rows.values()), ZERO)
            results[group.group_id] = OperatingValue(
                rows, terminal, forecast_pv,
                forecast_pv + terminal['present_value'] + group.residual_operating_value)
        return IndustrialValue(segment_rows, results)


def value_required_equity(plan: RequiredEquityPlan) -> RequiredEquityValue:
    """Value shareholder cash after funding the specified required-equity path."""
    with localcontext(_context()):
        factors = _fractions(plan.timing, RunRateTiming)
        _positive(plan.opening_required_equity, 'opening_required_equity')
        _finite(plan.normalized_base_net_income, 'normalized_base_net_income')
        _series(plan.return_increments, len(factors), 'return_increments')
        _series(plan.capital_growth, len(factors), 'capital_growth')
        _terminal(plan.cost_of_equity, plan.terminal_growth)
        discounts = actual_365_discount_factors(
            plan.timing.valuation_date, plan.timing.cash_dates, (plan.cost_of_equity,) * len(factors))
        equity = plan.opening_required_equity
        base_return = plan.normalized_base_net_income / equity
        rows = {}
        for period, factor, increment, growth, discount in zip(
            plan.timing.period_ids, factors, plan.return_increments, plan.capital_growth, discounts, strict=True
        ):
            annual_return = base_return + increment
            income = equity * annual_return * factor
            closing = equity * _multiplier(growth, factor)
            increase = closing - equity
            cash = income - increase
            rows[period] = dict(opening_equity=equity, after_tax_return=annual_return, net_income=income,
                                equity_increase=increase, closing_equity=closing, distributable_cash=cash,
                                discount_factor=discount, present_value=cash * discount)
            equity = closing
        terminal = dict(next_year_net_income=equity * annual_return,
                        next_year_equity_increase=equity * plan.terminal_growth,
                        next_year_cash_flow=equity * (annual_return - plan.terminal_growth))
        terminal['value'] = terminal['next_year_cash_flow'] / (plan.cost_of_equity - plan.terminal_growth)
        terminal['present_value'] = terminal['value'] * discounts[-1]
        forecast_pv = sum((row['present_value'] for row in rows.values()), ZERO)
        return RequiredEquityValue(rows, terminal, forecast_pv, forecast_pv + terminal['present_value'])


def value_cash_profit(plan: CashProfitPlan) -> OperatingValue:
    """Value full-year cash earnings with independent tax depreciation.

    Cash margin includes the stated cash operating costs, including future
    compensation and expense-treated leases. Net investment means investment
    after disposal receipts. Accounting depreciation is neither deducted from
    that investment nor added back to this cash-profit measure. Optional tax
    losses require complete explicit tax years. Terminal loss use is measured
    in standard years from the explicit forecast end; its full value is then
    discounted to valuation with the existing Actual/365 end-date factor.
    """
    with localcontext(_context()):
        factors = _fractions(plan.timing, AnnualTiming)
        if len(plan.periods) != len(factors):
            raise ValueError('Forecast periods must match the timing schedule')
        tax_policy = plan.tax_losses
        if tax_policy is not None:
            if not isinstance(tax_policy, TaxLossPolicy):
                raise ValueError('tax_losses must be a TaxLossPolicy')
            if plan.timing.base_period_end != plan.timing.valuation_date:
                raise ValueError('Tax losses require a complete first tax year: base_period_end must equal valuation_date')
        _positive(plan.base_revenue, 'base_revenue')
        _finite(plan.base_nwc_ratio, 'base_nwc_ratio')
        _tax(plan.cash_tax_rate)
        _terminal(plan.discount_rate, plan.terminal.growth)
        for period in (*plan.periods, plan.terminal):
            _finite(period.cash_margin, 'cash_margin')
            _nonnegative(period.tax_depreciation_ratio, 'tax_depreciation_ratio')
            _finite(period.investment_ratio, 'net_investment_ratio')
            _finite(period.nwc_ratio, 'nwc_ratio')
        if plan.terminal.nwc_ratio != plan.periods[-1].nwc_ratio:
            raise ValueError('Terminal NWC ratio must equal the final explicit-period ratio')
        discounts = actual_365_discount_factors(
            plan.timing.valuation_date, plan.timing.cash_dates, (plan.discount_rate,) * len(factors))
        revenue = plan.base_revenue
        nwc = revenue * plan.base_nwc_ratio
        loss_balance = ZERO if tax_policy is None else tax_policy.opening_loss
        rows = {}
        for period_id, end, factor, period, discount in zip(
            plan.timing.period_ids, plan.timing.cash_dates, factors, plan.periods, discounts, strict=True
        ):
            _finite(period.revenue_growth, 'revenue_growth')
            revenue *= _multiplier(period.revenue_growth, ONE)
            cash_profit = revenue * period.cash_margin
            tax_depreciation = revenue * period.tax_depreciation_ratio
            cash_tax = max(ZERO, cash_profit - tax_depreciation) * plan.cash_tax_rate
            loss_state = None
            if tax_policy is not None:
                loss_state, = calculate_tax_losses(loss_balance, (TaxLossPeriod(
                    cash_profit - tax_depreciation, plan.cash_tax_rate,
                    tax_policy.max_offset_fraction),)).periods
                cash_tax, loss_balance = loss_state.cash_tax, loss_state.closing_loss
            investment = revenue * period.investment_ratio
            closing_nwc = revenue * period.nwc_ratio
            opening_nwc = nwc + (ONE - factor) * (closing_nwc - nwc)
            change_nwc = closing_nwc - opening_nwc
            cash = (cash_profit - cash_tax - investment) * factor - change_nwc
            rows[period_id] = dict(
                annual_revenue=revenue, annual_cash_operating_profit=cash_profit,
                annual_tax_depreciation=tax_depreciation, annual_cash_tax=cash_tax,
                annual_economic_investment=investment, period_fraction=factor,
                opening_nwc=opening_nwc, closing_nwc=closing_nwc, change_nwc=change_nwc, fcff=cash,
                discount_years=Decimal((end - plan.timing.valuation_date).days) / Decimal(365),
                discount_factor=discount, present_value=cash * discount)
            if loss_state is not None:
                rows[period_id].update(
                    taxable_income_before_losses=loss_state.income_before_losses,
                    opening_tax_loss=loss_state.opening_loss, new_tax_loss=loss_state.new_loss,
                    tax_loss_used=loss_state.loss_used, closing_tax_loss=loss_state.closing_loss,
                    taxable_income=loss_state.taxable_income, cash_tax=loss_state.cash_tax)
            nwc = closing_nwc
        terminal = plan.terminal
        next_revenue = revenue * (ONE + terminal.growth)
        cash_profit = next_revenue * terminal.cash_margin
        tax_depreciation = next_revenue * terminal.tax_depreciation_ratio
        cash_tax = max(ZERO, cash_profit - tax_depreciation) * plan.cash_tax_rate
        investment = next_revenue * terminal.investment_ratio
        closing_nwc = next_revenue * terminal.nwc_ratio
        change_nwc = closing_nwc - nwc
        cash = cash_profit - cash_tax - investment - change_nwc
        terminal_values = dict(revenue=next_revenue, cash_operating_profit=cash_profit,
                               tax_depreciation=tax_depreciation, cash_tax=cash_tax,
                               economic_investment=investment, closing_nwc=closing_nwc,
                               change_nwc=change_nwc, fcff=cash,
                               value=cash / (plan.discount_rate - terminal.growth))
        if tax_policy is not None:
            continuation = value_tax_loss_continuation(
                opening_loss=loss_balance,
                first_year_tax_base=cash_profit - tax_depreciation,
                first_year_pretax_cash_flow=cash_profit - investment - change_nwc,
                tax_rate=plan.cash_tax_rate, growth=terminal.growth,
                discount_rate=plan.discount_rate,
                max_offset_fraction=tax_policy.max_offset_fraction,
                max_transition_years=tax_policy.max_transition_years)
            first_tax, = calculate_tax_losses(loss_balance, (TaxLossPeriod(
                cash_profit - tax_depreciation, plan.cash_tax_rate,
                tax_policy.max_offset_fraction),)).periods
            terminal_values.update(
                normal_cash_tax=cash_tax, normal_fcff=cash,
                opening_tax_loss=loss_balance, first_year_tax_loss_used=first_tax.loss_used,
                closing_tax_loss=first_tax.closing_loss,
                cash_tax=first_tax.cash_tax,
                fcff=cash_profit - first_tax.cash_tax - investment - change_nwc,
                normal_tax_value=continuation.normal_tax_value,
                tax_benefit_value=continuation.tax_benefit_present_value,
                exhaustion_year=continuation.exhaustion_year,
                value=continuation.continuing_value)
        terminal_values['present_value'] = terminal_values['value'] * discounts[-1]
        forecast_pv = sum((row['present_value'] for row in rows.values()), ZERO)
        return OperatingValue(rows, terminal_values, forecast_pv,
                              forecast_pv + terminal_values['present_value'])
