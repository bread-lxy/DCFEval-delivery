"""Declarative complete commissions for a shared loss-carryforward policy.

Source identities select observations only. All companies use the same budget,
tax and claim rules; company names never select a calculation implementation.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Definition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              allow_inf_nan=False, revalidate_instances='always')


InputKey = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_]*$')]


class FactSelection(_Definition):
    fact_id: str = Field(min_length=1)
    label: str = Field(min_length=1)


class ClientAmount(_Definition):
    value: Decimal
    label: str = Field(min_length=1)


class AmountTerm(_Definition):
    input_key: str = Field(pattern=r'^[a-z][a-z0-9_]*$')
    treatment: Literal['add', 'subtract']


class CashClaim(_Definition):
    item_id: str = Field(pattern=r'^[a-z][a-z0-9_]*$')
    label: str = Field(min_length=1)
    treatment: Literal['add', 'subtract']
    terms: tuple[AmountTerm, ...] = Field(min_length=1)


class RecoveryBudget(_Definition):
    revenue_growth: tuple[Decimal, ...] = Field(min_length=2)
    cash_margin: tuple[Decimal, ...]
    tax_depreciation_ratio: tuple[Decimal, ...]
    investment_ratio: tuple[Decimal, ...]
    nwc_ratio: tuple[Decimal, ...]
    base_nwc_ratio: Decimal
    cash_tax_rate: Decimal = Field(ge=0, le=1)
    discount_rate: Decimal = Field(gt=0)
    max_offset_fraction: Decimal = Field(gt=0, le=1)
    terminal_growth: Decimal = Field(ge=0)
    terminal_cash_margin: Decimal
    terminal_tax_depreciation_ratio: Decimal = Field(ge=0)
    terminal_investment_ratio: Decimal

    @model_validator(mode='after')
    def aligned_periods(self) -> Self:
        count = len(self.revenue_growth)
        if any(len(series) != count for series in (
                self.cash_margin, self.tax_depreciation_ratio, self.investment_ratio, self.nwc_ratio)):
            raise ValueError('All recovery budget series must have the same number of years')
        if any(growth <= -1 for growth in self.revenue_growth):
            raise ValueError('Annual growth must preserve positive revenue')
        if any(ratio < 0 for ratio in self.tax_depreciation_ratio):
            raise ValueError('Tax depreciation ratios must be nonnegative')
        if self.discount_rate <= self.terminal_growth:
            raise ValueError('Discount rate must exceed terminal growth')
        if self.terminal_cash_margin <= self.terminal_tax_depreciation_ratio:
            raise ValueError('Stable taxable operating income must be positive')
        return self


class TaxLossCommission(_Definition):
    source_family: str = Field(pattern=r'^[a-z][a-z0-9_]*$')
    business_id: str = Field(pattern=r'^[a-z][a-z0-9_]*$')
    business_label: str = Field(min_length=1)
    facts: dict[InputKey, FactSelection]
    client_amounts: dict[InputKey, ClientAmount]
    revenue_key: str
    opening_loss_key: str
    share_terms: tuple[AmountTerm, ...] = Field(min_length=1)
    claims: tuple[CashClaim, ...]
    scope_conditions: tuple[str, ...] = Field(min_length=1)
    budget: RecoveryBudget
    # A computational bound, not a forecast horizon or a loss-expiry rule.
    max_transition_years: int = Field(default=40, ge=1, le=1000)

    @model_validator(mode='after')
    def complete_references(self) -> Self:
        names = set(self.facts) | set(self.client_amounts)
        if set(self.facts) & set(self.client_amounts):
            raise ValueError('Fact and client amount keys must be disjoint')
        if self.revenue_key not in self.facts or self.opening_loss_key not in self.facts:
            raise ValueError('Revenue and opening loss must refer to historical facts')
        terms = (*self.share_terms, *(term for claim in self.claims for term in claim.terms))
        if any(term.input_key not in names for term in terms):
            raise ValueError('Every share and claim term must refer to a supplied primitive input')
        used = {term.input_key for term in terms} | {self.revenue_key, self.opening_loss_key}
        if names != used:
            raise ValueError('Every supplied fact and client amount must have a declared use')
        if len({claim.item_id for claim in self.claims}) != len(self.claims):
            raise ValueError('Claim identifiers must be unique')
        if any(not paragraph.strip() for paragraph in self.scope_conditions):
            raise ValueError('Scope conditions must contain text')
        return self
