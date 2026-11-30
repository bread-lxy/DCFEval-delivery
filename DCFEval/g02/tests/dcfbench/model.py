"""Calculate the explicitly defined annual FCFF task family.

This module does not infer accounting policy, forecast assumptions, or fair value.
Amounts use one declared currency and scale; shares use the same scale.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, localcontext
import json
from pathlib import Path

ZERO = Decimal(0)
ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class CostOfCapital:
    risk_free_rate: Decimal
    equity_risk_premium: Decimal
    levered_beta: Decimal
    pretax_cost_of_debt: Decimal
    debt_weight: Decimal
    debt_tax_shield_rate: Decimal


@dataclass(frozen=True, slots=True)
class ForecastPeriod:
    period_end: date
    revenue_growth: Decimal
    operating_margin: Decimal
    cash_tax_rate: Decimal
    depreciation_ratio: Decimal
    capex_ratio: Decimal
    operating_nwc_ratio: Decimal
    capital_cost: CostOfCapital


@dataclass(frozen=True, slots=True)
class TerminalAssumptions:
    growth: Decimal
    operating_margin: Decimal
    cash_tax_rate: Decimal
    return_on_new_invested_capital: Decimal
    capital_cost: CostOfCapital


@dataclass(frozen=True, slots=True)
class BridgeItem:
    item_id: str
    amount: Decimal
    treatment: str


@dataclass(frozen=True, slots=True)
class ModelInputs:
    valuation_date: date
    information_cutoff: date
    base_period_end: date
    base_revenue: Decimal
    base_operating_nwc: Decimal
    shares_outstanding: Decimal
    periods: tuple[ForecastPeriod, ...]
    terminal: TerminalAssumptions
    equity_bridge: tuple[BridgeItem, ...]


def finite(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")


def tax_rate_check(value: Decimal) -> None:
    finite(value, "cash_tax_rate")
    if not ZERO <= value <= ONE:
        raise ValueError("cash_tax_rate must be between zero and one")


def cost_of_capital(inputs: CostOfCapital) -> Decimal:
    """Use given market-value debt weights; no circular enterprise-value weights."""
    tax_rate_check(inputs.debt_tax_shield_rate)
    for name, value in asdict(inputs).items():
        finite(value, name)
    if not ZERO <= inputs.debt_weight <= ONE:
        raise ValueError("debt_weight must be between zero and one")
    equity_cost = inputs.risk_free_rate + inputs.levered_beta * inputs.equity_risk_premium
    return ((ONE - inputs.debt_weight) * equity_cost
            + inputs.debt_weight * inputs.pretax_cost_of_debt * (ONE - inputs.debt_tax_shield_rate))


def continuing_value(next_year_nopat: Decimal, growth: Decimal,
                     return_on_new_capital: Decimal, discount_rate: Decimal) -> Decimal:
    """Value a stable FCFF stream with explicitly funded future growth.

    next_year_nopat is held fixed in identities involving this function. A full
    model can also change this numerator when its growth assumption changes.
    """
    for name, value in {"next_year_nopat": next_year_nopat, "growth": growth,
                        "return_on_new_capital": return_on_new_capital,
                        "discount_rate": discount_rate}.items():
        finite(value, name)
    if return_on_new_capital <= ZERO:
        raise ValueError("Terminal return on new capital must be positive")
    if growth <= -ONE or discount_rate <= growth:
        raise ValueError("Terminal growth must exceed -1 and remain below the discount rate")
    reinvestment = next_year_nopat * growth / return_on_new_capital
    return (next_year_nopat - reinvestment) / (discount_rate - growth)


def validate(inputs: ModelInputs) -> None:
    if not inputs.periods:
        raise ValueError("At least one forecast period is required")
    if inputs.information_cutoff > inputs.valuation_date:
        raise ValueError("Information cutoff cannot follow the valuation date in this task family")
    if not inputs.base_period_end <= inputs.valuation_date < inputs.periods[0].period_end:
        raise ValueError("Valuation date must lie between the base period and first forecast end")
    for name in ("base_revenue", "base_operating_nwc", "shares_outstanding"):
        finite(getattr(inputs, name), name)
    if inputs.base_revenue <= ZERO or inputs.shares_outstanding <= ZERO:
        raise ValueError("Base revenue and shares must be positive")
    previous = inputs.base_period_end
    for period in inputs.periods:
        if period.period_end.year != previous.year + 1 or (
            period.period_end.month, period.period_end.day
        ) != (previous.month, previous.day):
            raise ValueError("Forecast periods must retain consecutive annual fiscal year ends")
        previous = period.period_end
        for name in ("revenue_growth", "operating_margin", "depreciation_ratio",
                     "capex_ratio", "operating_nwc_ratio"):
            finite(getattr(period, name), name)
        if period.revenue_growth <= -ONE:
            raise ValueError("Forecast revenue growth must exceed -1")
        if period.depreciation_ratio < ZERO or period.capex_ratio < ZERO:
            raise ValueError("Depreciation and capital expenditure ratios must be nonnegative")
        tax_rate_check(period.cash_tax_rate)
        if cost_of_capital(period.capital_cost) <= -ONE:
            raise ValueError("Each discount rate must exceed -1")
    terminal = inputs.terminal
    tax_rate_check(terminal.cash_tax_rate)
    finite(terminal.operating_margin, "terminal operating margin")
    continuing_value(ONE, terminal.growth, terminal.return_on_new_invested_capital,
                     cost_of_capital(terminal.capital_cost))
    ids = [item.item_id for item in inputs.equity_bridge]
    if len(ids) != len(set(ids)):
        raise ValueError("Equity bridge item identifiers must be unique")
    for item in inputs.equity_bridge:
        finite(item.amount, item.item_id)
        if item.amount < ZERO or item.treatment not in ("add", "subtract"):
            raise ValueError("Bridge amounts must be nonnegative with explicit add/subtract treatment")


def value_model(inputs: ModelInputs) -> dict:
    """Return every economic calculation, using 50-digit Decimal arithmetic.

    Forecast annual cash flows occur at fiscal year end. Only the first flow is
    prorated for elapsed fiscal-year days, under the task's uniform-flow rule.
    Discounting uses successive Actual/365 intervals and period-specific WACC.
    Cash taxes are floored at zero; there are no refunds or loss carryforwards.
    """
    with localcontext() as context:
        context.prec = 50
        validate(inputs)
        revenue = inputs.base_revenue
        nwc = inputs.base_operating_nwc
        discount_factor = ONE
        previous_cash_date = inputs.valuation_date
        results = []
        for index, period in enumerate(inputs.periods):
            revenue *= ONE + period.revenue_growth
            ebit = revenue * period.operating_margin
            cash_tax = max(ebit, ZERO) * period.cash_tax_rate
            nopat = ebit - cash_tax
            depreciation = revenue * period.depreciation_ratio
            capex = revenue * period.capex_ratio
            closing_nwc = revenue * period.operating_nwc_ratio
            nwc_investment = closing_nwc - nwc
            annual_fcff = nopat + depreciation - capex - nwc_investment
            year_fraction = Decimal((period.period_end - previous_cash_date).days) / Decimal(365)
            if index == 0:
                flow_fraction = (Decimal((period.period_end - inputs.valuation_date).days)
                                 / Decimal((period.period_end - inputs.base_period_end).days))
            else:
                flow_fraction = ONE
            wacc = cost_of_capital(period.capital_cost)
            discount_factor /= (ONE + wacc) ** year_fraction
            fcff = annual_fcff * flow_fraction
            results.append(dict(period_end=period.period_end, revenue=revenue, ebit=ebit,
                                cash_tax=cash_tax, nopat=nopat, depreciation=depreciation,
                                capex=capex, operating_nwc=closing_nwc, nwc_investment=nwc_investment,
                                annual_fcff=annual_fcff, flow_fraction=flow_fraction, fcff=fcff,
                                discount_year_fraction=year_fraction, wacc=wacc,
                                discount_factor=discount_factor, present_value=fcff * discount_factor))
            nwc, previous_cash_date = closing_nwc, period.period_end
        terminal = inputs.terminal
        terminal_revenue = revenue * (ONE + terminal.growth)
        terminal_ebit = terminal_revenue * terminal.operating_margin
        next_nopat = terminal_ebit - max(terminal_ebit, ZERO) * terminal.cash_tax_rate
        terminal_wacc = cost_of_capital(terminal.capital_cost)
        terminal_value = continuing_value(next_nopat, terminal.growth,
                                          terminal.return_on_new_invested_capital, terminal_wacc)
        pv_forecast = sum((row["present_value"] for row in results), ZERO)
        pv_terminal = terminal_value * discount_factor
        enterprise_value = pv_forecast + pv_terminal
        bridge = sum((item.amount if item.treatment == "add" else -item.amount
                      for item in inputs.equity_bridge), ZERO)
        equity_value = enterprise_value + bridge
        return dict(forecast=results, terminal_revenue=terminal_revenue,
                    terminal_nopat=next_nopat, terminal_wacc=terminal_wacc,
                    terminal_reinvestment_rate=terminal.growth / terminal.return_on_new_invested_capital,
                    terminal_value=terminal_value, present_value_forecast=pv_forecast,
                    present_value_terminal=pv_terminal, enterprise_value=enterprise_value,
                    equity_bridge=bridge, equity_value=equity_value,
                    shares_outstanding=inputs.shares_outstanding,
                    value_per_share=equity_value / inputs.shares_outstanding)


def model_from_mapping(data: dict) -> ModelInputs:
    """Read the concrete model fields; unknown fields are rejected by constructors."""
    data = dict(data)
    def capital_cost(raw):
        return CostOfCapital(**{key: Decimal(str(value)) for key, value in raw.items()})
    periods = []
    for raw in data.pop("periods"):
        raw = dict(raw)
        end = date.fromisoformat(raw.pop("period_end"))
        cost = capital_cost(raw.pop("capital_cost"))
        periods.append(ForecastPeriod(period_end=end, capital_cost=cost,
                       **{key: Decimal(str(value)) for key, value in raw.items()}))
    raw = dict(data.pop("terminal"))
    cost = capital_cost(raw.pop("capital_cost"))
    terminal = TerminalAssumptions(capital_cost=cost, **{key: Decimal(str(value)) for key, value in raw.items()})
    bridge = []
    for item in data.pop("equity_bridge"):
        item = dict(item)
        item["amount"] = Decimal(str(item["amount"]))
        bridge.append(BridgeItem(**item))
    dates = {name: date.fromisoformat(data.pop(name))
             for name in ("valuation_date", "information_cutoff", "base_period_end")}
    return ModelInputs(**dates, periods=tuple(periods), terminal=terminal, equity_bridge=tuple(bridge),
                       **{key: Decimal(str(value)) for key, value in data.items()})


def json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


def read_model(path: Path) -> ModelInputs:
    return model_from_mapping(json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal))
