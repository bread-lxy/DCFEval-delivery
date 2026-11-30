"""Successive Actual/365 discount factors, independent of operating periods."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext


def actual_365_discount_factors(
    valuation_date: date,
    cash_dates: Sequence[date],
    annual_rates: Sequence[Decimal],
) -> tuple[Decimal, ...]:
    """Return cumulative present-value factors with 50-digit Decimal arithmetic.

    Each rate applies only from the preceding cash date (initially the valuation
    date) to the current date. Cash dates increase strictly, except that the
    first can equal the valuation date and then has factor one. Empty schedules
    return an empty tuple. Inputs must be plain dates and finite Decimal rates
    greater than -1; no implicit date, float or percentage conversion is made.

    This preserves value_model's successive division order. Rounding is fixed
    to ROUND_HALF_EVEN and the caller's Decimal context is left unchanged.
    Decimal overflow and underflow raise rather than returning a misleading
    zero cumulative factor outside the supported numeric representation.
    Operating cash prorating, revenue growth and capital balances are separate.
    """
    if type(valuation_date) is not date:
        raise ValueError("valuation_date must be a datetime.date without a time")
    dates, rates = tuple(cash_dates), tuple(annual_rates)
    if len(dates) != len(rates):
        raise ValueError("cash_dates and annual_rates must have equal lengths")
    previous = valuation_date
    for index, (cash_date, rate) in enumerate(zip(dates, rates, strict=True)):
        if type(cash_date) is not date:
            raise ValueError(f"cash_dates[{index}] must be a datetime.date without a time")
        if cash_date < previous or (index > 0 and cash_date == previous):
            raise ValueError("cash_dates must increase strictly and cannot precede valuation_date")
        if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= -1:
            raise ValueError(f"annual_rates[{index}] must be a finite Decimal greater than -1")
        previous = cash_date

    with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)) as context:
        context.traps[Underflow] = True
        factor = Decimal(1)
        previous = valuation_date
        factors = []
        for cash_date, rate in zip(dates, rates, strict=True):
            years = Decimal((cash_date - previous).days) / Decimal(365)
            factor /= (Decimal(1) + rate) ** years
            factors.append(factor)
            previous = cash_date
        return tuple(factors)
