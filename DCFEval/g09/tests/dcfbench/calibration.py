"""Fixed financial calibrations from primitive inputs to a ValuationPlan.

InputRef names primitive source or customer values already converted by the
source adapter to the declared amount/share unit. These types do not accept
formula strings, arbitrary expression trees or assignments to model paths.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext
from typing import Annotated, Literal

from pydantic import Field

from .equity_bridge import AmountUnit, DistributionConditions, DistributionPlan
from .financial_policies import (
    AnnualTiming, RunRateTiming, IndustrialSegment, IndustrialTaxGroup, IndustrialPlan,
    CashProfitPeriod, CashProfitTerminal, CashProfitPlan, RequiredEquityPlan, TaxLossPolicy,
)
from .tax_losses import DEFAULT_MAX_TRANSITION_YEARS
from .model import BridgeItem, CostOfCapital, ForecastPeriod, TerminalAssumptions, finite
from .valuation import AnnualOperatingPlan, CashFlowBusiness, OwnershipTerms, ValuationPlan, value_valuation

ZERO, ONE = Decimal(0), Decimal(1)


@dataclass(frozen=True, slots=True)
class InputRef:
    input_id: str


@dataclass(frozen=True, slots=True)
class SignedInput:
    reference: InputRef
    treatment: Literal['add', 'subtract']


@dataclass(frozen=True, slots=True)
class SignedAmounts:
    terms: tuple[SignedInput, ...]
    kind: Literal['signed_amounts'] = 'signed_amounts'


@dataclass(frozen=True, slots=True)
class ProportionalAllocation:
    """Allocate one total by raw, nonnegative scale members.

    All occurrences of allocation_id must have the same total and denominator,
    and their numerators must partition the denominator exactly once.
    """
    allocation_id: str
    total: SignedAmounts
    numerator_members: tuple[InputRef, ...]
    denominator_members: tuple[InputRef, ...]
    kind: Literal['proportional_allocation'] = 'proportional_allocation'


AmountInput = Annotated[SignedAmounts | ProportionalAllocation, Field(discriminator='kind')]


@dataclass(frozen=True, slots=True)
class DirectRevenue:
    value: InputRef
    kind: Literal['direct_revenue'] = 'direct_revenue'


@dataclass(frozen=True, slots=True)
class CompletedAnnualRevenue:
    current_nine_months: InputRef
    prior_annual: InputRef
    prior_nine_months: InputRef
    fourth_quarter_growth: InputRef
    kind: Literal['completed_annual_revenue'] = 'completed_annual_revenue'


RevenueInput = Annotated[DirectRevenue | CompletedAnnualRevenue, Field(discriminator='kind')]


@dataclass(frozen=True, slots=True)
class CapitalCostInputs:
    risk_free_rate: InputRef
    equity_risk_premium: InputRef
    initial_levered_beta: InputRef
    final_levered_beta: InputRef
    pretax_cost_of_debt: InputRef
    debt_weight: InputRef
    debt_tax_shield_rate: InputRef


@dataclass(frozen=True, slots=True)
class AnnualEBITInputs:
    business_id: str
    valuation_date: date
    information_cutoff: date
    base_period_end: date
    cash_dates: tuple[date, ...]
    revenue: RevenueInput
    normalized_profit: SignedAmounts
    eligible_da: SignedAmounts
    economic_investment: SignedAmounts
    base_nwc: SignedAmounts
    revenue_growth: tuple[InputRef, ...]
    cash_tax_rate: InputRef
    final_operating_margin: InputRef
    final_da_ratio: InputRef
    final_investment_ratio: InputRef
    capital_cost: CapitalCostInputs
    terminal_growth: InputRef
    terminal_roic: InputRef


@dataclass(frozen=True, slots=True)
class MarginSchedule:
    mode: Literal['base_increment', 'absolute']
    values: tuple[InputRef, ...]


@dataclass(frozen=True, slots=True)
class IndustrialSegmentInputs:
    segment_id: str
    base_revenue: InputRef
    normalized_profit: SignedAmounts
    revenue_growth: tuple[InputRef, ...]
    margin_schedule: MarginSchedule
    eligible_da_ratio: InputRef
    investment_ratio: InputRef
    nwc_ratio: InputRef


@dataclass(frozen=True, slots=True)
class TaxGroupInputs:
    group_id: str
    segment_ids: tuple[str, ...]
    cash_tax_rate: InputRef
    discount_rate: InputRef
    terminal_growth: InputRef
    central_base_cost: AmountInput
    central_cost_growth: tuple[InputRef, ...]


@dataclass(frozen=True, slots=True)
class IndustrialInputs:
    timing: RunRateTiming
    segments: tuple[IndustrialSegmentInputs, ...]
    tax_groups: tuple[TaxGroupInputs, ...]


@dataclass(frozen=True, slots=True)
class RequiredEquityInputs:
    business_id: str
    timing: RunRateTiming
    opening_required_equity: InputRef
    normalized_pretax_profit: SignedAmounts
    base_cash_tax_rate: InputRef
    return_increments: tuple[InputRef, ...]
    capital_growth: tuple[InputRef, ...]
    cost_of_equity: InputRef
    terminal_growth: InputRef


@dataclass(frozen=True, slots=True)
class CashProfitPeriodInputs:
    revenue_growth: InputRef
    cash_margin: InputRef
    tax_depreciation_ratio: InputRef
    investment_ratio: InputRef
    nwc_ratio: InputRef


@dataclass(frozen=True, slots=True)
class CashProfitTerminalInputs:
    growth: InputRef
    cash_margin: InputRef
    tax_depreciation_ratio: InputRef
    investment_ratio: InputRef
    nwc_ratio: InputRef


@dataclass(frozen=True, slots=True)
class TaxLossInputs:
    opening_loss: InputRef
    max_offset_fraction: InputRef
    max_transition_years: int = DEFAULT_MAX_TRANSITION_YEARS


@dataclass(frozen=True, slots=True)
class CashProfitInputs:
    business_id: str
    timing: AnnualTiming
    revenue: RevenueInput
    base_nwc_ratio: InputRef
    periods: tuple[CashProfitPeriodInputs, ...]
    cash_tax_rate: InputRef
    discount_rate: InputRef
    terminal: CashProfitTerminalInputs
    tax_losses: TaxLossInputs | None = None


@dataclass(frozen=True, slots=True)
class ClaimInputs:
    item_id: str
    amount: AmountInput
    treatment: Literal['add', 'subtract']


@dataclass(frozen=True, slots=True)
class OwnershipInputs:
    business_id: str
    parent_ownership: InputRef
    adjustments: tuple[ClaimInputs, ...]


@dataclass(frozen=True, slots=True)
class DistributionInputs:
    business_id: str
    fraction_of_total_equity: InputRef
    transaction_cost: ClaimInputs
    unchanged_conditions: DistributionConditions


@dataclass(frozen=True, slots=True)
class CalibrationSpec:
    valuation_date: date
    currency: str
    amount_unit: AmountUnit
    share_denominator: SignedAmounts
    share_count_basis: str
    industrial: IndustrialInputs | None
    annual_ebit: tuple[AnnualEBITInputs, ...]
    cash_profit: tuple[CashProfitInputs, ...]
    required_equity: tuple[RequiredEquityInputs, ...]
    ownership: tuple[OwnershipInputs, ...]
    parent_adjustments: tuple[ClaimInputs, ...]
    distribution: DistributionInputs | None = None


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    plan: ValuationPlan
    derived_amounts: dict[str, Decimal]
    dependencies: dict[str, tuple[str, ...]]


def _walk(value):
    yield value
    if is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            yield from _walk(getattr(value, field.name))
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _walk(item)


def referenced_inputs(value: object) -> tuple[str, ...]:
    """Return sorted, unique primitive names in a typed calibration fragment.

    Fragments use the same dataclass and sequence structure as CalibrationSpec.
    Plain strings and numeric constants are not primitive input references.
    """
    names = set()
    for item in _walk(value):
        if isinstance(item, InputRef):
            if not isinstance(item.input_id, str) or not item.input_id.strip():
                raise ValueError('Input references require a nonempty input_id')
            names.add(item.input_id)
    return tuple(sorted(names))


def required_inputs(spec: CalibrationSpec) -> tuple[str, ...]:
    return referenced_inputs(spec)


def compile_valuation(raw_values: Mapping[str, Decimal], spec: CalibrationSpec) -> CalibrationResult:
    """Rebuild every derived field from complete primitive inputs.

    Numeric inputs must already have the documented monetary/share units.
    Public input bindings must cover these primitives, never derived_amounts.
    All calibration arithmetic uses the same 50-digit context as valuation.
    """
    if not isinstance(spec, CalibrationSpec):
        raise ValueError('A CalibrationSpec is required')
    required = set(required_inputs(spec))
    if set(raw_values) != required:
        raise ValueError(f'Primitive input mismatch: missing={sorted(required - set(raw_values))}, '
                         f'extra={sorted(set(raw_values) - required)}')
    for name, value in raw_values.items():
        finite(value, name)
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    with localcontext(context):
        return _compile(raw_values, spec)


def _compile(raw: Mapping[str, Decimal], spec: CalibrationSpec) -> CalibrationResult:
    derived, dependencies = {}, {}

    def resolve(reference: InputRef) -> Decimal:
        if not isinstance(reference, InputRef):
            raise ValueError('Numeric policy fields require an InputRef')
        return raw[reference.input_id]

    def record(name: str, value: Decimal, source) -> Decimal:
        if name in derived:
            raise ValueError(f'Duplicate calibration output: {name}')
        finite(value, name)
        derived[name] = value
        dependencies[name] = tuple(sorted({item.input_id for item in _walk(source) if isinstance(item, InputRef)}))
        return value

    def total(source: SignedAmounts) -> Decimal:
        if not isinstance(source, SignedAmounts):
            raise ValueError('An amount sum can contain only primitive signed inputs')
        ids = []
        answer = ZERO
        for term in source.terms:
            if not isinstance(term, SignedInput) or term.treatment not in ('add', 'subtract'):
                raise ValueError('Amount terms require add/subtract roles')
            number = resolve(term.reference)
            ids.append(term.reference.input_id)
            answer += number if term.treatment == 'add' else -number
        if len(ids) != len(set(ids)):
            raise ValueError('A primitive cannot appear twice in one signed amount sum')
        return answer

    allocations = {}
    for item in _walk(spec):
        if isinstance(item, ProportionalAllocation):
            if not isinstance(item.allocation_id, str) or not item.allocation_id.strip():
                raise ValueError('An allocation needs an identifier')
            allocations.setdefault(item.allocation_id, []).append(item)
    for identifier, portions in allocations.items():
        first = portions[0]
        pool = tuple(item.input_id for item in first.denominator_members)
        if not pool or len(pool) != len(set(pool)):
            raise ValueError(f'Allocation {identifier} has an empty or duplicated denominator')
        coverage = Counter()
        for portion in portions:
            members = tuple(item.input_id for item in portion.numerator_members)
            if (portion.total != first.total or set(item.input_id for item in portion.denominator_members) != set(pool)
                    or len(portion.denominator_members) != len(pool)
                    or not members or len(members) != len(set(members)) or not set(members) <= set(pool)):
                raise ValueError(f'Allocation {identifier} has inconsistent total or member sets')
            coverage.update(members)
        if coverage != Counter(pool):
            raise ValueError(f'Allocation {identifier} must partition every member exactly once')
        if any(raw[member] < ZERO for member in pool) or sum((raw[member] for member in pool), ZERO) <= ZERO:
            raise ValueError(f'Allocation {identifier} requires nonnegative scales and a positive total scale')

    def amount(name: str, source: AmountInput) -> Decimal:
        if isinstance(source, SignedAmounts):
            value = total(source)
        elif isinstance(source, ProportionalAllocation):
            numerator = sum((resolve(item) for item in source.numerator_members), ZERO)
            denominator = sum((resolve(item) for item in source.denominator_members), ZERO)
            value = total(source.total) * numerator / denominator
        else:
            raise ValueError('Unsupported amount calibration')
        return record(name, value, source)

    def revenue(name: str, source: RevenueInput) -> Decimal:
        if isinstance(source, DirectRevenue):
            value = resolve(source.value)
        elif isinstance(source, CompletedAnnualRevenue):
            current, annual, prior, growth = (resolve(getattr(source, name)) for name in (
                'current_nine_months', 'prior_annual', 'prior_nine_months', 'fourth_quarter_growth'))
            if current < ZERO or prior < ZERO or annual < prior or growth <= -ONE:
                raise ValueError('Annual revenue completion requires valid nine-month and fourth-quarter conditions')
            value = current + (annual - prior) * (ONE + growth)
        else:
            raise ValueError('Unsupported revenue calibration')
        if value <= ZERO:
            raise ValueError('The annual revenue anchor must be positive')
        return record(name, value, source)

    def sequence(references):
        return tuple(resolve(reference) for reference in references)

    def claim(prefix: str, item: ClaimInputs) -> BridgeItem:
        return BridgeItem(item.item_id, amount(prefix + '.' + item.item_id, item.amount), item.treatment)

    industrial = None
    if spec.industrial is not None:
        source = spec.industrial
        segments = []
        for segment in source.segments:
            prefix = 'industrial.' + segment.segment_id
            base_revenue = resolve(segment.base_revenue)
            if base_revenue <= ZERO:
                raise ValueError('Industrial base revenue must be positive')
            profit = amount(prefix + '.normalized_profit', segment.normalized_profit)
            base_margin = record(prefix + '.base_margin', profit / base_revenue,
                                 (segment.normalized_profit, segment.base_revenue))
            schedule = segment.margin_schedule
            if schedule.mode == 'base_increment':
                increments = sequence(schedule.values)
            elif schedule.mode == 'absolute':
                increments = tuple(resolve(item) - base_margin for item in schedule.values)
            else:
                raise ValueError('Margin schedule must be base_increment or absolute')
            for index, value in enumerate(increments):
                refs = ((schedule.values[index],) if schedule.mode == 'base_increment' else
                        (schedule.values[index], segment.normalized_profit, segment.base_revenue))
                record(prefix + f'.margin_increment.{index}', value, refs)
            segments.append(IndustrialSegment(segment.segment_id, base_revenue, profit,
                sequence(segment.revenue_growth), increments, resolve(segment.eligible_da_ratio),
                resolve(segment.investment_ratio), resolve(segment.nwc_ratio)))
        groups = tuple(IndustrialTaxGroup(group.group_id, group.segment_ids,
            resolve(group.cash_tax_rate), resolve(group.discount_rate), resolve(group.terminal_growth),
            amount('tax_group.' + group.group_id + '.central_base_cost', group.central_base_cost),
            sequence(group.central_cost_growth), ZERO) for group in source.tax_groups)
        industrial = IndustrialPlan(source.timing, tuple(segments), groups)

    businesses = []
    for source in spec.annual_ebit:
        prefix = 'business.' + source.business_id
        count = len(source.cash_dates)
        if count < 2 or len(source.revenue_growth) != count:
            raise ValueError('Annual linear-transition calibration needs at least two aligned periods')
        sales = revenue(prefix + '.base_revenue', source.revenue)
        profit = amount(prefix + '.normalized_profit', source.normalized_profit)
        da = amount(prefix + '.eligible_da', source.eligible_da)
        investment = amount(prefix + '.economic_investment', source.economic_investment)
        nwc = amount(prefix + '.base_nwc', source.base_nwc)
        initial = (profit / sales, da / sales, investment / sales)
        final = (resolve(source.final_operating_margin), resolve(source.final_da_ratio), resolve(source.final_investment_ratio))
        for name, value, origin in zip(('base_margin', 'base_da_ratio', 'base_investment_ratio'), initial,
                                       (source.normalized_profit, source.eligible_da, source.economic_investment), strict=True):
            record(prefix + '.' + name, value, (origin, source.revenue))
        nwc_ratio = record(prefix + '.base_nwc_ratio', nwc / sales, (source.base_nwc, source.revenue))
        cost = source.capital_cost
        first_beta, last_beta = resolve(cost.initial_levered_beta), resolve(cost.final_levered_beta)

        def capital(beta):
            return CostOfCapital(resolve(cost.risk_free_rate), resolve(cost.equity_risk_premium), beta,
                                 resolve(cost.pretax_cost_of_debt), resolve(cost.debt_weight), resolve(cost.debt_tax_shield_rate))

        periods = []
        for index, end in enumerate(source.cash_dates):
            numerator, denominator = Decimal(index), Decimal(count - 1)
            margin, da_ratio, investment_ratio = tuple(start + (finish - start) * numerator / denominator
                                                       for start, finish in zip(initial, final, strict=True))
            beta = first_beta + (last_beta - first_beta) * numerator / denominator
            periods.append(ForecastPeriod(end, resolve(source.revenue_growth[index]), margin,
                resolve(source.cash_tax_rate), da_ratio, investment_ratio, nwc_ratio, capital(beta)))
        terminal = TerminalAssumptions(resolve(source.terminal_growth), final[0],
            resolve(source.cash_tax_rate), resolve(source.terminal_roic), capital(last_beta))
        policy = AnnualOperatingPlan(source.valuation_date, source.information_cutoff, source.base_period_end,
                                     sales, nwc, tuple(periods), terminal)
        businesses.append(CashFlowBusiness(source.business_id, policy))

    for source in spec.cash_profit:
        prefix = 'business.' + source.business_id
        sales = revenue(prefix + '.base_revenue', source.revenue)
        nwc_ratio = resolve(source.base_nwc_ratio)
        record(prefix + '.base_nwc', sales * nwc_ratio, (source.revenue, source.base_nwc_ratio))
        periods = tuple(CashProfitPeriod(**{field.name: resolve(getattr(item, field.name)) for field in fields(item)})
                        for item in source.periods)
        terminal = CashProfitTerminal(**{field.name: resolve(getattr(source.terminal, field.name))
                                        for field in fields(source.terminal)})
        tax_losses = None
        if source.tax_losses is not None:
            inputs = source.tax_losses
            if not isinstance(inputs, TaxLossInputs):
                raise ValueError('Cash-profit tax_losses require TaxLossInputs')
            tax_losses = TaxLossPolicy(
                record(prefix + '.tax_losses.opening_loss', resolve(inputs.opening_loss), inputs.opening_loss),
                record(prefix + '.tax_losses.max_offset_fraction', resolve(inputs.max_offset_fraction),
                       inputs.max_offset_fraction), inputs.max_transition_years)
        policy = CashProfitPlan(source.timing, sales, nwc_ratio, periods, resolve(source.cash_tax_rate),
                                resolve(source.discount_rate), terminal, tax_losses)
        businesses.append(CashFlowBusiness(source.business_id, policy))

    for source in spec.required_equity:
        prefix = 'business.' + source.business_id
        pretax = amount(prefix + '.normalized_pretax_profit', source.normalized_pretax_profit)
        tax = resolve(source.base_cash_tax_rate)
        if not ZERO <= tax <= ONE:
            raise ValueError('Financial base cash tax rate must be between zero and one')
        income = record(prefix + '.normalized_base_net_income', pretax - max(pretax, ZERO) * tax,
                        (source.normalized_pretax_profit, source.base_cash_tax_rate))
        equity = resolve(source.opening_required_equity)
        if equity <= ZERO:
            raise ValueError('Opening required equity must be positive')
        record(prefix + '.base_return', income / equity,
               (source.normalized_pretax_profit, source.base_cash_tax_rate, source.opening_required_equity))
        policy = RequiredEquityPlan(source.timing, equity, income, sequence(source.return_increments),
            sequence(source.capital_growth), resolve(source.cost_of_equity), resolve(source.terminal_growth))
        businesses.append(CashFlowBusiness(source.business_id, policy))

    ownership = tuple(OwnershipTerms(item.business_id, resolve(item.parent_ownership),
                      tuple(claim('claims.' + item.business_id, entry) for entry in item.adjustments))
                      for item in spec.ownership)
    parent_items = tuple(claim('claims.parent', item) for item in spec.parent_adjustments)
    shares = amount('parent.share_denominator', spec.share_denominator)
    event = spec.distribution
    distribution = None if event is None else DistributionPlan(event.business_id,
        resolve(event.fraction_of_total_equity), claim('distribution', event.transaction_cost), event.unchanged_conditions)
    plan = ValuationPlan(spec.valuation_date, spec.currency, spec.amount_unit, shares,
        spec.share_count_basis, industrial, tuple(businesses), ownership, parent_items, distribution)
    value_valuation(plan)
    return CalibrationResult(plan, derived, dependencies)
