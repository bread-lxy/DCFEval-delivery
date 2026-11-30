"""Versioned JSON for the finite valuation policies.

Pydantic handles dates, Decimal strings, nested dataclasses and tagged unions.
The financial modules remain independent of the storage format and dependency.
"""
from dataclasses import fields
from datetime import date
from decimal import Decimal
import json
from typing import Annotated, Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

from .equity_bridge import AmountUnit, DistributionPlan
from .financial_policies import CashProfitPlan, IndustrialPlan, RequiredEquityPlan
from .model import BridgeItem
from .valuation import (
    AnnualOperatingPlan, CashFlowBusiness, OwnershipTerms, ValuationPlan, value_valuation,
)


class _Document(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)


class AnnualBusinessDocument(_Document):
    kind: Literal['annual_ebit']
    business_id: str
    parameters: AnnualOperatingPlan


class CashProfitBusinessDocument(_Document):
    kind: Literal['cash_profit']
    business_id: str
    parameters: CashProfitPlan


class RequiredEquityBusinessDocument(_Document):
    kind: Literal['required_equity']
    business_id: str
    parameters: RequiredEquityPlan


BusinessDocument = Annotated[
    AnnualBusinessDocument | CashProfitBusinessDocument | RequiredEquityBusinessDocument,
    Field(discriminator='kind'),
]


class ValuationDocument(_Document):
    version: Literal[1]
    valuation_date: date
    currency: str
    amount_unit: AmountUnit
    share_denominator: Decimal
    share_count_basis: str
    industrial: IndustrialPlan | None
    cash_flow_businesses: tuple[BusinessDocument, ...]
    ownership: tuple[OwnershipTerms, ...]
    parent_adjustments: tuple[BridgeItem, ...]
    distribution: DistributionPlan | None

    def to_plan(self) -> ValuationPlan:
        values = {field.name: getattr(self, field.name) for field in fields(ValuationPlan)}
        values['cash_flow_businesses'] = tuple(
            CashFlowBusiness(item.business_id, item.parameters) for item in self.cash_flow_businesses)
        return ValuationPlan(**values)


_SERIALIZED_DOCUMENT = Draft202012Validator(ValuationDocument.model_json_schema(mode='serialization'))


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON member: {key}')
        result[key] = value
    return result


def _reject_constant(value: str):
    raise ValueError(f'Nonstandard JSON numeric constant: {value}')


def loads_valuation(text: str | bytes) -> ValuationPlan:
    # json.loads is only the duplicate-key/nonstandard-constant check. Its
    # numeric objects never feed the model: Pydantic reads the original text.
    # Emitted decimals are strings, preserving all digits across runtimes.
    raw = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    if not isinstance(raw, dict) or type(raw.get('version')) is not int:
        raise ValueError('Valuation document requires an integer version')
    # Strict JSON Decimal validation still accepts JSON numbers in Pydantic.
    # The JSON engine can first round a fractional number to binary floating
    # point. Enforce the emitted schema (Decimal fields are strings) before
    # parsing, so an apparently successful load cannot silently lose digits.
    error = next(_SERIALIZED_DOCUMENT.iter_errors(raw), None)
    if error is not None:
        raise ValueError(f'Invalid serialized valuation at {list(error.absolute_path)}: {error.message}')
    document = ValuationDocument.model_validate_json(text, strict=True, extra='forbid')
    plan = document.to_plan()
    value_valuation(plan)
    return plan


def dumps_valuation(plan: ValuationPlan) -> str:
    value_valuation(plan)
    documents = {
        AnnualOperatingPlan: (AnnualBusinessDocument, 'annual_ebit'),
        CashProfitPlan: (CashProfitBusinessDocument, 'cash_profit'),
        RequiredEquityPlan: (RequiredEquityBusinessDocument, 'required_equity'),
    }
    businesses = []
    for business in plan.cash_flow_businesses:
        document, kind = documents[type(business.policy)]
        businesses.append(document(kind=kind, business_id=business.business_id, parameters=business.policy))
    values = {field.name: getattr(plan, field.name) for field in fields(ValuationPlan)}
    values['cash_flow_businesses'] = tuple(businesses)
    return ValuationDocument(version=1, **values).model_dump_json(indent=2) + '\n'


def valuation_json_schema() -> dict:
    return ValuationDocument.model_json_schema(mode='serialization')
