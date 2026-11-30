"""Explicit loss carryforwards for one tax group, without expiry or refunds.

Income before losses is the customer's tax base, not an inferred accounting
profit. Losses are used to the permitted maximum each period, including periods
with a zero tax rate. Company names and tax-rate optimization have no role.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, Inexact, ROUND_HALF_EVEN, Underflow, localcontext

ZERO, ONE = Decimal(0), Decimal(1)
DEFAULT_MAX_TRANSITION_YEARS = 1000


@dataclass(frozen=True, slots=True)
class TaxLossPeriod:
    income_before_losses: Decimal
    tax_rate: Decimal
    max_offset_fraction: Decimal = ONE


@dataclass(frozen=True, slots=True)
class TaxLossState:
    income_before_losses: Decimal
    tax_rate: Decimal
    max_offset_fraction: Decimal
    opening_loss: Decimal
    positive_tax_base: Decimal
    new_loss: Decimal
    loss_used: Decimal
    closing_loss: Decimal
    taxable_income: Decimal
    cash_tax: Decimal


@dataclass(frozen=True, slots=True)
class TaxLossSchedule:
    opening_loss: Decimal
    periods: tuple[TaxLossState, ...]
    closing_loss: Decimal


@dataclass(frozen=True, slots=True)
class TaxLossTransitionYear:
    year: int
    tax: TaxLossState
    pretax_cash_flow: Decimal
    normal_cash_flow: Decimal
    cash_flow: Decimal
    discount_factor: Decimal
    cash_flow_present_value: Decimal
    tax_benefit_present_value: Decimal


@dataclass(frozen=True, slots=True)
class TaxLossContinuationValue:
    transition: tuple[TaxLossTransitionYear, ...]
    # Zero means no loss balance at the valuation instant.
    exhaustion_year: int
    normal_tax_value: Decimal
    tax_benefit_present_value: Decimal
    continuing_value: Decimal


class TaxLossTransitionLimitError(ValueError):
    """The resource limit was reached while an undiscounted loss remained."""

    def __init__(self, max_transition_years: int, remaining_loss: Decimal):
        self.max_transition_years = max_transition_years
        self.remaining_loss = remaining_loss
        super().__init__(
            f'Tax loss remains after max_transition_years={max_transition_years}: '
            f'{remaining_loss}; no continuing value was returned')


def _context() -> Context:
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    return context


def _finite(value: Decimal, name: str, *, check_precision: bool = True) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f'{name} must be a finite Decimal')
    # Inputs must remain exact on entering our context. Otherwise, for c=1,
    # rounded c*P could exceed the caller's unrounded P and create a tax refund.
    if check_precision and any(value.as_tuple().digits[50:]):
        raise ValueError(f'{name} must be exactly representable with 50 significant digits')


def _opening_loss(value: Decimal) -> None:
    # A preceding exact balance update can contain more digits than an
    # individual income or rate. It must remain admissible next period.
    _finite(value, 'opening_loss', check_precision=False)
    if value < ZERO:
        raise ValueError('opening_loss must be nonnegative')


def _validate_period(period: TaxLossPeriod) -> None:
    if not isinstance(period, TaxLossPeriod):
        raise ValueError('periods must contain TaxLossPeriod instances')
    _finite(period.income_before_losses, 'income_before_losses')
    _finite(period.tax_rate, 'tax_rate')
    _finite(period.max_offset_fraction, 'max_offset_fraction')
    if not ZERO <= period.tax_rate <= ONE:
        raise ValueError('tax_rate must be between zero and one')
    if not ZERO < period.max_offset_fraction <= ONE:
        raise ValueError('max_offset_fraction must be greater than zero and at most one')


def _advance_loss(opening: Decimal, period: TaxLossPeriod) -> TaxLossState:
    positive = max(period.income_before_losses, ZERO)
    new_loss = max(period.income_before_losses.copy_negate(), ZERO)
    used = min(opening, period.max_offset_fraction * positive)
    # Cover every decimal position present in the operands, plus one carry
    # digit for addition. Keep the loss ledger exact even when its entries
    # have very different scales; valuation arithmetic stays at 50 digits.
    nonzero = tuple(value for value in (opening, new_loss, used) if value)
    with localcontext() as balance_context:
        if nonzero:
            highest = max(value.adjusted() for value in nonzero)
            lowest = min(value.as_tuple().exponent for value in nonzero)
            balance_context.prec = max(balance_context.prec, highest - lowest + 2)
        balance_context.traps[Inexact] = True
        closing = opening + new_loss - used
    taxable = positive - used
    return TaxLossState(
        period.income_before_losses, period.tax_rate, period.max_offset_fraction,
        opening, positive, new_loss, used, closing, taxable, period.tax_rate * taxable)


def calculate_tax_losses(
    opening_loss: Decimal,
    periods: Sequence[TaxLossPeriod],
) -> TaxLossSchedule:
    """Apply each period's explicit tax rate and maximum offset fraction.

    Opening loss is nonnegative; income may have either sign; rates are in
    [0, 1] and offset fractions in (0, 1]. All numbers must be finite Decimals.
    Income and rates must be exactly representable with 50 significant digits
    (trailing zeros allowed). Balances retain their complete supplied precision.
    An empty schedule retains its opening balance. Valuation arithmetic uses
    a separate 50-digit, half-even context; Decimal overflow and underflow raise.
    Balance addition and subtraction use enough local precision to be exact.
    """
    _opening_loss(opening_loss)
    conditions = tuple(periods)
    for period in conditions:
        _validate_period(period)
    with localcontext(_context()):
        balance = opening_loss
        states = []
        for period in conditions:
            state = _advance_loss(balance, period)
            states.append(state)
            balance = state.closing_loss
        return TaxLossSchedule(opening_loss, tuple(states), balance)


def value_tax_loss_continuation(
    *,
    opening_loss: Decimal,
    first_year_tax_base: Decimal,
    first_year_pretax_cash_flow: Decimal,
    tax_rate: Decimal,
    growth: Decimal,
    discount_rate: Decimal,
    max_offset_fraction: Decimal = ONE,
    max_transition_years: int = DEFAULT_MAX_TRANSITION_YEARS,
) -> TaxLossContinuationValue:
    """Value a stable business at time zero, including its finite loss use.

    Time zero is the end of the explicit forecast. The first cash payment is
    one standard year later; there are no calendar-day or partial-year rules.
    Positive tax base and pretax free cash flow grow together at constant
    growth >= 0. The discount rate exceeds growth; tax and offset rates remain
    constant. Pretax cash already includes investment, which does not respond
    to temporary loss relief. Pretax cash can be negative.

    A zero balance has exhaustion_year=0 and no transition rows. Otherwise the
    final transition row uses the last loss balance before normal taxes apply.
    max_transition_years is a positive integer resource limit, not an expiry
    rule. An unexhausted balance raises TaxLossTransitionLimitError, even when
    tax_rate is zero. No balance is discarded on a tolerance or PV threshold.
    """
    _opening_loss(opening_loss)
    _validate_period(TaxLossPeriod(first_year_tax_base, tax_rate, max_offset_fraction))
    _finite(first_year_pretax_cash_flow, 'first_year_pretax_cash_flow')
    _finite(growth, 'growth')
    _finite(discount_rate, 'discount_rate')
    if first_year_tax_base <= ZERO:
        raise ValueError('first_year_tax_base must be positive')
    if growth < ZERO or discount_rate <= growth:
        raise ValueError('growth must be nonnegative and below discount_rate')
    if type(max_transition_years) is not int or max_transition_years <= 0:
        raise ValueError('max_transition_years must be a positive integer')

    with localcontext(_context()):
        normal_first_cash = first_year_pretax_cash_flow - tax_rate * first_year_tax_base
        normal_value = normal_first_cash / (discount_rate - growth)
        balance, tax_base, pretax_cash = opening_loss, first_year_tax_base, first_year_pretax_cash_flow
        factor, benefit_pv = ONE, ZERO
        rows = []
        for year in range(1, max_transition_years + 1):
            if balance == ZERO:
                break
            tax = _advance_loss(balance, TaxLossPeriod(tax_base, tax_rate, max_offset_fraction))
            normal_cash = pretax_cash - tax_rate * tax_base
            cash = pretax_cash - tax.cash_tax
            factor /= ONE + discount_rate
            current_benefit_pv = tax_rate * tax.loss_used * factor
            benefit_pv += current_benefit_pv
            rows.append(TaxLossTransitionYear(
                year, tax, pretax_cash, normal_cash, cash, factor,
                cash * factor, current_benefit_pv))
            balance = tax.closing_loss
            if balance == ZERO:
                break
            tax_base *= ONE + growth
            pretax_cash *= ONE + growth
        if balance > ZERO:
            raise TaxLossTransitionLimitError(max_transition_years, balance)
        return TaxLossContinuationValue(
            tuple(rows), len(rows), normal_value, benefit_pv, normal_value + benefit_pv)
