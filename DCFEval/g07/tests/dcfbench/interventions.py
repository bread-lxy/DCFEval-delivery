"""Deterministic valid input changes for complete conditional DCF tasks.

Single-input interventions check primitive dependencies. Joint interventions
exercise three declared financial relations. Both collections are finite.
"""
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, Underflow, localcontext
from math import isfinite
from typing import Literal, Mapping

from .calibration import (
    CalibrationSpec, OwnershipInputs, ProportionalAllocation, RequiredEquityInputs,
    SignedAmounts, compile_valuation, referenced_inputs, required_inputs,
)
from .financial_policies import value_required_equity
from .valuation import value_valuation


@dataclass(frozen=True, slots=True)
class InputIntervention:
    scenario_id: str
    overrides: dict[str, Decimal]
    rationale: str


@dataclass(frozen=True, slots=True)
class InterventionPlan:
    scenarios: tuple[InputIntervention, ...]
    fixed_inputs: tuple[str, ...]
    uncovered_inputs: dict[str, tuple[str, ...]]


def complete_valuation(raw: Mapping[str, Decimal], recipe: CalibrationSpec):
    """Apply the declared continuing-business domain used by generated tasks.

    Negative interim cash and funding calls are allowed. Negative residual
    common equity needs an additional limited-liability/default policy that
    this task family does not provide, so it is outside the testing domain.
    """
    result = value_valuation(compile_valuation(raw, recipe).plan)
    if any(not isfinite(float(value)) or (value != 0 and float(value) == 0)
           for value in (*raw.values(), *result.outputs().values())):
        raise ValueError('Inputs and required results must fit finite spreadsheet numbers')
    if any(item.equity_value < 0 for item in result.equity.businesses.values()):
        raise ValueError('Negative business common equity requires a separate liability policy')
    if result.equity.parent_equity_value < 0:
        raise ValueError('Negative parent common equity requires a separate liability policy')
    if result.distribution is not None and result.distribution.parent_equity_value_after < 0:
        raise ValueError('Distribution would leave negative parent common equity')
    return result


def build_interventions(
    raw_inputs: Mapping[str, Decimal], recipe: CalibrationSpec, *,
    fixed_inputs: frozenset[str] = frozenset(), integer_inputs: frozenset[str] = frozenset(),
) -> InterventionPlan:
    """Try a declared 5% change in each direction, retaining one valid change.

    Fixed structural fields remain observed but are never changed. Integral
    quantities retain whole units. Each rejected proposal is recorded when no
    valid, distinguishable change can be found; coverage is never invented.
    """
    required = set(required_inputs(recipe))
    if not fixed_inputs <= required or not integer_inputs <= required:
        raise ValueError('Fixed and integer input IDs must belong to the recipe')
    complete_valuation(raw_inputs, recipe)
    if any(raw_inputs[name] != raw_inputs[name].to_integral_value() for name in integer_inputs):
        raise ValueError('Declared integer inputs must have integral baseline values')
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    scenarios = [InputIntervention('base', {}, '原始资料和给定客户条件。')]
    uncovered = {}
    with localcontext(context):
        for identifier in sorted(required - fixed_inputs):
            original = raw_inputs[identifier]
            # Small zero probes avoid turning a zero fraction into 100%. Whole
            # share quantities are separately declared and retain whole units.
            step = abs(original) * Decimal('.05') if original else Decimal('.001')
            if identifier in integer_inputs:
                step = max(Decimal(1), step.to_integral_value(rounding=ROUND_HALF_EVEN))
            proposals = (original + step, original - step)
            failures = []
            for proposed in proposals:
                if float(proposed) == float(original):
                    failures.append('Change is not distinguishable in a double-precision input cell')
                    continue
                try:
                    complete_valuation(dict(raw_inputs) | {identifier: proposed}, recipe)
                except (ArithmeticError, ValueError) as error:
                    failures.append(f'{type(error).__name__}: {error}')
                    continue
                scenarios.append(InputIntervention(
                    f'input_{len(scenarios):03}', {identifier: proposed},
                    f'只修改原始字段 {identifier}，重新计算其所有校准与估值用途；其他原始值和结构条件不变。',
                ))
                break
            else:
                uncovered[identifier] = tuple(failures)
    return InterventionPlan(tuple(scenarios), tuple(sorted(fixed_inputs)), uncovered)


@dataclass(frozen=True, slots=True)
class JointRelation:
    """Generation evidence, kept outside the three-field scenario contract.

    Mixed output changes describe four reference evaluations. They are not
    scoring tolerances, proof of exceeding those tolerances, or proof that
    every error at this relation is detected.
    """
    relation_id: str
    kind: Literal['ownership', 'central_allocation', 'required_equity']
    status: Literal['covered', 'uncovered', 'not_applicable']
    reason: str
    input_ids: tuple[str, ...] = ()
    source_scenario_ids: tuple[str, ...] = ()
    scenario_id: str | None = None
    factors: tuple[tuple[Decimal, Decimal], ...] = ()  # base, left, right, joint
    mixed_output_changes: tuple[tuple[str, Decimal], ...] = ()


@dataclass(frozen=True, slots=True)
class JointInterventionPlan:
    scenarios: tuple[InputIntervention, ...]
    relations: tuple[JointRelation, ...]
    rule_version: str = 'typed_financial_pairs_v1'

    @property
    def uncovered_relations(self) -> tuple[JointRelation, ...]:
        return tuple(item for item in self.relations if item.status == 'uncovered')


@dataclass(frozen=True, slots=True)
class _JointTarget:
    relation_id: str
    kind: Literal['ownership', 'central_allocation', 'required_equity']
    business_id: str
    source: OwnershipInputs | ProportionalAllocation | RequiredEquityInputs
    left_options: tuple[str, ...]
    right_options: tuple[str, ...]
    left_dependencies: frozenset[str]
    right_dependencies: frozenset[str]


def _joint_targets(recipe: CalibrationSpec):
    for owner in recipe.ownership:
        business = tuple(item for item in (*recipe.annual_ebit, *recipe.cash_profit, *recipe.required_equity)
                         if item.business_id == owner.business_id)
        if recipe.industrial:
            groups = tuple(group for group in recipe.industrial.tax_groups if group.group_id == owner.business_id)
            members = {name for group in groups for name in group.segment_ids}
            business += (groups, tuple(segment for segment in recipe.industrial.segments if segment.segment_id in members))
        share = owner.parent_ownership.input_id
        adjustment_inputs = tuple(term.reference.input_id for claim in owner.adjustments
                                  if isinstance(claim.amount, SignedAmounts) for term in claim.amount.terms)
        yield _JointTarget('ownership.' + owner.business_id, 'ownership', owner.business_id,
            owner, (share,), adjustment_inputs, frozenset({share}),
            frozenset(referenced_inputs((business, owner.adjustments))))

    seen = set()
    if recipe.industrial:
        for group in recipe.industrial.tax_groups:
            source = group.central_base_cost
            if not isinstance(source, ProportionalAllocation) or source.allocation_id in seen:
                continue
            seen.add(source.allocation_id)
            yield _JointTarget('central_allocation.' + source.allocation_id, 'central_allocation',
                group.group_id, source, tuple(term.reference.input_id for term in source.total.terms),
                tuple(item.input_id for item in source.numerator_members),
                frozenset(referenced_inputs(source.total)), frozenset(referenced_inputs(source.denominator_members)))

    for source in recipe.required_equity:
        increment = source.return_increments[-1].input_id
        yield _JointTarget('required_equity.' + source.business_id, 'required_equity', source.business_id,
            source, tuple(item.input_id for item in source.capital_growth), (increment,),
            frozenset(referenced_inputs((source.opening_required_equity, source.capital_growth))),
            frozenset({increment}))


def _single_index(raw, recipe, plan, integers):
    """Validate the source plan without changing or regenerating its proposals."""
    required, fixed = set(required_inputs(recipe)), set(plan.fixed_inputs)
    if len(fixed) != len(plan.fixed_inputs) or not fixed <= required or not integers <= required:
        raise ValueError('Fixed and integer input IDs must belong to the recipe')
    if any(raw[name] != raw[name].to_integral_value() for name in integers):
        raise ValueError('Declared integer inputs must have integral baseline values')
    if not plan.scenarios or plan.scenarios[0].scenario_id != 'base' or plan.scenarios[0].overrides:
        raise ValueError('The source plan must begin with the unmodified base condition')
    by_input, ids = {}, {'base'}
    for item in plan.scenarios[1:]:
        if item.scenario_id in ids or not isinstance(item.scenario_id, str) or not item.scenario_id:
            raise ValueError('Source scenario IDs must be unique nonempty strings')
        ids.add(item.scenario_id)
        if len(item.overrides) != 1:
            raise ValueError('Each source intervention must change exactly one input')
        name, value = next(iter(item.overrides.items()))
        if name not in required or name in fixed or name in by_input:
            raise ValueError('Source interventions contain an unknown, fixed or repeated input')
        if (not isinstance(value, Decimal) or not value.is_finite() or not isfinite(float(value))
                or float(value) == float(raw[name]) or (value != 0 and float(value) == 0)):
            raise ValueError('Source changes must be finite distinguishable Decimal values')
        if name in integers and value != value.to_integral_value():
            raise ValueError('Source changes must retain declared integer inputs')
        by_input[name] = item
    uncovered = set(plan.uncovered_inputs)
    if (uncovered & by_input.keys() or not uncovered <= required - fixed
            or set(by_input) | uncovered != required - fixed):
        raise ValueError('Source plan has missing or inconsistent primitive coverage')
    return by_input, fixed, ids


def _factors(target, raw, recipe, valuation):
    source = target.source
    if isinstance(source, OwnershipInputs):
        return raw[source.parent_ownership.input_id], valuation.equity.businesses[target.business_id].equity_value
    if isinstance(source, ProportionalAllocation):
        # Extract relation factors only; the existing evaluator determines all
        # financial forecasts, domain checks and required output values.
        total = sum((raw[term.reference.input_id] if term.treatment == 'add' else -raw[term.reference.input_id]
                     for term in source.total.terms), Decimal(0))
        share = (sum((raw[item.input_id] for item in source.numerator_members), Decimal(0))
                 / sum((raw[item.input_id] for item in source.denominator_members), Decimal(0)))
        return total, share
    compiled = compile_valuation(raw, recipe).plan
    policy = next(item.policy for item in compiled.cash_flow_businesses if item.business_id == target.business_id)
    capital = value_required_equity(policy).forecast[policy.timing.period_ids[-1]]['closing_equity']
    return capital, raw[source.return_increments[-1].input_id]


def _mixed_outputs(target, valuations):
    outputs = tuple(value.outputs() for value in valuations)
    prefix = 'business.' + target.business_id + '.'
    if target.kind == 'ownership':
        selected = (prefix + 'parent_owned_value',)
    elif target.kind == 'required_equity':
        selected = (prefix + 'terminal.cash_flow',)
    else:
        selected = tuple(key for key in outputs[0] if key.startswith(prefix) and key.endswith('.cash_flow'))
    changes = []
    for key in sorted(selected):
        difference = outputs[3][key] - outputs[1][key] - outputs[2][key] + outputs[0][key]
        if difference:
            changes.append((key, difference))
    return tuple(changes)


def build_joint_interventions(
    raw_inputs: Mapping[str, Decimal], recipe: CalibrationSpec, single_plan: InterventionPlan, *,
    integer_inputs: frozenset[str] = frozenset(),
) -> JointInterventionPlan:
    """Prepare fixed pairs from existing single-input values, without attaching them.

    Select the first non-fixed primitive in each declared role. Missing source
    conditions, overlapping dependencies, invalid joint domains and inactive
    factors are reported; no replacement field or magnitude is searched for.
    Only industrial tax-group central costs support the allocation rule.
    """
    context = Context(prec=50, rounding=ROUND_HALF_EVEN)
    context.traps[Underflow] = True
    with localcontext(context):
        baseline = complete_valuation(raw_inputs, recipe)
        singles, fixed, used_ids = _single_index(raw_inputs, recipe, single_plan, integer_inputs)
        scenarios, relations, by_change = [], [], {}
        for target in _joint_targets(recipe):
            choices = tuple(next((name for name in options if name not in fixed), None)
                            for options in (target.left_options, target.right_options))
            if None in choices:
                reason = 'no_supported_scalar_adjustment' if not target.right_options else 'fixed_factor'
                relations.append(JointRelation(target.relation_id, target.kind, 'not_applicable', reason))
                continue
            fields = tuple(choices)
            source_ids = tuple(singles[name].scenario_id for name in fields if name in singles)
            def record(status, reason, scenario_id=None, factors=(), changes=()):
                return JointRelation(target.relation_id, target.kind, status, reason,
                                     fields, source_ids, scenario_id, factors, changes)
            if target.left_dependencies & target.right_dependencies:
                relations.append(record('uncovered', 'shared_primitive_dependencies'))
                continue
            if any(name not in singles for name in fields):
                relations.append(record('uncovered', 'selected_single_input_uncovered'))
                continue
            source = target.source
            if (isinstance(source, ProportionalAllocation)
                    and set(referenced_inputs(source.numerator_members)) == target.right_dependencies):
                relations.append(record('not_applicable', 'constant_allocation_share'))
                continue
            overrides = {name: singles[name].overrides[name] for name in fields}
            snapshots = (dict(raw_inputs), dict(raw_inputs) | {fields[0]: overrides[fields[0]]},
                         dict(raw_inputs) | {fields[1]: overrides[fields[1]]}, dict(raw_inputs) | overrides)
            try:
                valuations = (baseline, *(complete_valuation(raw, recipe) for raw in snapshots[1:]))
                factors = tuple(_factors(target, raw, recipe, value) for raw, value in zip(snapshots, valuations, strict=True))
            except (ArithmeticError, ValueError) as error:
                relations.append(record('uncovered', f'invalid_selected_condition: {type(error).__name__}: {error}'))
                continue
            base, left, right, joint = factors
            if left[1] != base[1] or right[0] != base[0] or joint != (left[0], right[1]):
                relations.append(record('uncovered', 'factor_dependencies_not_separate', factors=factors))
                continue
            if left[0] == base[0] or right[1] == base[1]:
                relations.append(record('uncovered', 'selected_factor_not_activated', factors=factors))
                continue
            changes = _mixed_outputs(target, valuations)
            if not changes:
                relations.append(record('uncovered', 'no_mixed_change_in_supported_outputs', factors=factors))
                continue
            signature = tuple(sorted(overrides.items()))
            scenario_id = by_change.get(signature)
            if scenario_id is None:
                scenario_id = f'joint_{len(scenarios) + 1:03}'
                if scenario_id in used_ids:
                    raise ValueError('Joint scenario ID conflicts with an existing source condition')
                used_ids.add(scenario_id)
                scenarios.append(InputIntervention(scenario_id, overrides,
                    f'同时修改已声明关系 {target.relation_id} 的两个原始字段；保留其余数值与经济条件。'))
                by_change[signature] = scenario_id
            relations.append(record('covered', 'finite_declared_relation_check', scenario_id, factors, changes))
        return JointInterventionPlan(tuple(scenarios), tuple(relations))
