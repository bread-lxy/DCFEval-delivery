"""Explicit value ownership and equity bridges in one currency and amount unit.

Source scopes, debt allocation, NCI valuation and claim amounts are supplied by
the caller. This module does not classify accounting balances or infer market
values. Direct equity-valued businesses are already after their financing
claims and therefore accept no further business-level bridge adjustments.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext
from typing import Literal

from .model import BridgeItem, finite


AmountUnit = Literal['units', 'thousands', 'millions']
ValueBasis = Literal['enterprise', 'equity']
ZERO, ONE = Decimal(0), Decimal(1)
AMOUNT_SCALES = {'units': ONE, 'thousands': Decimal(1000), 'millions': Decimal(1000000)}


@dataclass(frozen=True, slots=True)
class BusinessValue:
    business_id: str
    value_basis: ValueBasis
    value: Decimal
    adjustments: tuple[BridgeItem, ...]
    parent_ownership: Decimal


@dataclass(frozen=True, slots=True)
class EquityBridgePlan:
    """All business values and adjustments share this currency and amount unit.

    share_denominator is expressed in individual shares. share_count_basis
    retains the source/customer definition; no weighted-average denominator is
    relabeled as period-end shares and no dilution is inferred. A supplied
    positive fractional estimate is permitted. Parent adjustments exclude every
    amount already valued in a business. All amounts share the stated unit.
    """
    currency: str
    amount_unit: AmountUnit
    share_denominator: Decimal
    share_count_basis: str
    businesses: tuple[BusinessValue, ...]
    parent_adjustments: tuple[BridgeItem, ...]


@dataclass(frozen=True, slots=True)
class BusinessEquity:
    value_basis: ValueBasis
    base_value: Decimal
    signed_adjustments: dict[str, Decimal]
    net_adjustment: Decimal
    equity_value: Decimal
    parent_ownership: Decimal
    parent_owned_value: Decimal


@dataclass(frozen=True, slots=True)
class EquityBridgeResult:
    currency: str
    amount_unit: AmountUnit
    businesses: dict[str, BusinessEquity]
    signed_parent_adjustments: dict[str, Decimal]
    parent_adjustment_total: Decimal
    parent_equity_value: Decimal
    share_denominator: Decimal
    share_count_basis: str
    value_per_share: Decimal


@dataclass(frozen=True, slots=True)
class DistributionConditions:
    """Client assertions required for this fixed-valuation distribution.

    pro_rata_to_existing_shareholders also asserts that the supplied share
    denominator describes that original shareholder population. A historical
    weighted-average denominator alone does not establish this condition.
    """
    operating_cash_flows_unchanged: bool
    valuation_rates_and_equity_pricing_unchanged: bool
    financing_and_other_claims_unchanged: bool
    parent_share_count_unchanged: bool
    pro_rata_to_existing_shareholders: bool


@dataclass(frozen=True, slots=True)
class DistributionPlan:
    business_id: str
    # Fraction of all shares of the distributed business, not of the parent's
    # existing holding. It cannot exceed parent_ownership.
    distributed_fraction_of_total_equity: Decimal
    # Explicit nonnegative cost paid by the parent, in the common amount unit.
    transaction_cost: BridgeItem
    unchanged_conditions: DistributionConditions


@dataclass(frozen=True, slots=True)
class DistributionResult:
    before: EquityBridgeResult
    business_id: str
    retained_parent_ownership: Decimal
    distributed_equity_value: Decimal
    transaction_cost: Decimal
    parent_equity_value_after: Decimal
    parent_value_per_share_after: Decimal
    distributed_value_per_parent_share: Decimal
    combined_value_per_original_share: Decimal


def _context() -> Context:
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    return context


def _identifier(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be a nonempty string')


def _fraction(value: Decimal, name: str) -> None:
    finite(value, name)
    if not ZERO <= value <= ONE:
        raise ValueError(f'{name} must be between zero and one')


def _adjustments(items: tuple[BridgeItem, ...], seen: set[str]) -> dict[str, Decimal]:
    signed = {}
    for item in items:
        if not isinstance(item, BridgeItem):
            raise ValueError('Every adjustment must be a BridgeItem')
        _identifier(item.item_id, 'adjustment item_id')
        if item.item_id in seen:
            raise ValueError(f'Duplicate adjustment identifier: {item.item_id}')
        finite(item.amount, item.item_id)
        if item.amount < ZERO or item.treatment not in ('add', 'subtract'):
            raise ValueError('Adjustment amounts must be nonnegative with add/subtract treatment')
        seen.add(item.item_id)
        signed[item.item_id] = item.amount if item.treatment == 'add' else -item.amount
    return signed


def value_equity_bridge(plan: EquityBridgePlan) -> EquityBridgeResult:
    """Apply business claims before ownership, then parent-only adjustments.

    Enterprise and equity values may be negative under the supplied conditions.
    A unique item ID prevents an item from being applied twice by that ID; the
    upstream source adapter must establish that differently named items do not
    describe overlapping claims. No foreign-exchange conversion is performed.
    """
    with localcontext(_context()):
        if (not isinstance(plan.currency, str) or len(plan.currency) != 3
                or not plan.currency.isascii() or not plan.currency.isalpha()
                or not plan.currency.isupper()):
            raise ValueError('currency must be a three-letter uppercase currency identifier')
        if not isinstance(plan.amount_unit, str) or plan.amount_unit not in AMOUNT_SCALES:
            raise ValueError('amount_unit must be units, thousands or millions')
        finite(plan.share_denominator, 'share_denominator')
        if plan.share_denominator <= ZERO:
            raise ValueError('share_denominator must be positive and expressed in individual shares')
        _identifier(plan.share_count_basis, 'share_count_basis')
        if not plan.businesses:
            raise ValueError('At least one explicitly valued business is required')
        seen, results = set(), {}
        for business in plan.businesses:
            _identifier(business.business_id, 'business_id')
            if business.business_id in results:
                raise ValueError(f'Duplicate business identifier: {business.business_id}')
            if business.value_basis not in ('enterprise', 'equity'):
                raise ValueError('value_basis must be enterprise or equity')
            finite(business.value, business.business_id + '.value')
            _fraction(business.parent_ownership, 'parent_ownership')
            if business.value_basis == 'equity' and business.adjustments:
                raise ValueError('Direct equity values cannot receive a second business-level bridge')
            signed = _adjustments(business.adjustments, seen)
            adjustment = sum(signed.values(), ZERO)
            equity = business.value + adjustment
            results[business.business_id] = BusinessEquity(
                business.value_basis, business.value, signed, adjustment, equity,
                business.parent_ownership, equity * business.parent_ownership)
        parent_items = _adjustments(plan.parent_adjustments, seen)
        parent_adjustment = sum(parent_items.values(), ZERO)
        parent_equity = sum((item.parent_owned_value for item in results.values()), ZERO) + parent_adjustment
        per_share = parent_equity * AMOUNT_SCALES[plan.amount_unit] / plan.share_denominator
        return EquityBridgeResult(plan.currency, plan.amount_unit, results, parent_items,
                                  parent_adjustment, parent_equity, plan.share_denominator,
                                  plan.share_count_basis, per_share)


def value_distribution(bridge: EquityBridgePlan, distribution: DistributionPlan) -> DistributionResult:
    """Value the stated pro-rata distribution with its single parent-paid cost.

    This is a conditional ownership calculation. A changed operating forecast,
    financing scope, equity pricing, share count or recipient population needs
    a separately specified valuation and is rejected by this finite policy.
    """
    with localcontext(_context()):
        conditions = distribution.unchanged_conditions
        if not isinstance(conditions, DistributionConditions):
            raise ValueError('DistributionConditions must be supplied explicitly')
        if any(getattr(conditions, item.name) is not True for item in fields(conditions)):
            raise ValueError('All stated unchanged and pro-rata distribution conditions must hold')
        before = value_equity_bridge(bridge)
        _identifier(distribution.business_id, 'distributed business_id')
        if distribution.business_id not in before.businesses:
            raise ValueError('Distributed business is absent from the valuation')
        business = before.businesses[distribution.business_id]
        fraction = distribution.distributed_fraction_of_total_equity
        _fraction(fraction, 'distributed_fraction_of_total_equity')
        if fraction > business.parent_ownership:
            raise ValueError('Distributed ownership cannot exceed the parent holding')
        seen = set(before.signed_parent_adjustments)
        for item in before.businesses.values():
            seen.update(item.signed_adjustments)
        _adjustments((distribution.transaction_cost,), seen)
        if distribution.transaction_cost.treatment != 'subtract':
            raise ValueError('The parent-paid transaction cost must use subtract treatment')
        cost = distribution.transaction_cost.amount
        distributed = fraction * business.equity_value
        after = before.parent_equity_value - distributed - cost
        scale = AMOUNT_SCALES[bridge.amount_unit]
        shares = before.share_denominator
        return DistributionResult(
            before, distribution.business_id, business.parent_ownership - fraction,
            distributed, cost, after, after * scale / shares,
            distributed * scale / shares, (after + distributed) * scale / shares)
