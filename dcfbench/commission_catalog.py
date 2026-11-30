"""Validated commissions for the supported explicit financial profiles."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path, PureWindowsPath
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .tax_loss_commission import TaxLossCommission


Profile = Literal[
    'usd_dual_calendar', 'eur_standard', 'eur_industrial_loss', 'eur_financial_capital',
    'usd_tax_loss_recovery',
]


class DistributionDefinition(BaseModel):
    """Same-day shares distributed as a fraction of the target's total equity.

    The fee is in millions of the profile's currency. Existing financial rules
    determine who pays it and which operating conditions remain unchanged.
    """
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              allow_inf_nan=False, revalidate_instances='always')

    business_id: Literal['msft', 'amazon', 'healthineers', 'sfs']
    fraction: Decimal = Field(gt=0, le=1)
    fee: Decimal = Field(ge=0)


class CommissionDefinition(BaseModel):
    """Identity and economic choices; identifiers never select financial rules."""
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              allow_inf_nan=False, revalidate_instances='always')

    task_id: str = Field(pattern=r'^[A-Za-z][A-Za-z0-9_-]{0,63}$')
    title: str
    profile: Profile
    distribution: DistributionDefinition | None = None
    tax_loss: TaxLossCommission | None = None

    @field_validator('task_id')
    @classmethod
    def portable_directory_name(cls, value: str) -> str:
        if PureWindowsPath(value).is_reserved():
            raise ValueError('Commission task ID cannot be a reserved Windows directory name')
        return value

    @field_validator('title')
    @classmethod
    def single_line_title(cls, value: str) -> str:
        if not value.strip() or '\n' in value or '\r' in value:
            raise ValueError('Commission title must be a nonempty single line')
        return value

    @model_validator(mode='after')
    def supported_distribution(self) -> Self:
        if self.profile == 'usd_tax_loss_recovery':
            if self.tax_loss is None or self.distribution is not None:
                raise ValueError('Tax-loss recovery requires complete conditions and no distribution')
            return self
        if self.tax_loss is not None:
            raise ValueError('Tax-loss conditions require the tax-loss recovery profile')
        targets = ('msft', 'amazon') if self.profile == 'usd_dual_calendar' else ('healthineers', 'sfs')
        if self.distribution is not None and self.distribution.business_id not in targets:
            raise ValueError(f'{self.profile} supports distribution only for {targets}')
        return self

    @property
    def source_families(self) -> tuple[str, ...]:
        if self.tax_loss is not None:
            return (self.tax_loss.source_family,)
        if self.profile == 'usd_dual_calendar':
            return ('msft_fy2025', 'amazon_fy2024_update')
        return ('siemens_fy2025',)


class CommissionCatalog(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              allow_inf_nan=False, revalidate_instances='always')

    version: Literal[1]
    commissions: tuple[CommissionDefinition, ...] = Field(min_length=1)

    @model_validator(mode='after')
    def unique_identifiers(self) -> Self:
        # Packaging uses lowercase directory names, including on case-sensitive hosts.
        identifiers = [item.task_id.casefold() for item in self.commissions]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Commission task IDs must be unique ignoring letter case')
        return self


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON member: {key}')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f'Nonstandard JSON constant: {value}')


def load_commissions(path: Path) -> tuple[CommissionDefinition, ...]:
    """Load a versioned JSON catalog; decimal strings preserve supplied precision."""
    text = Path(path).read_text(encoding='utf-8')
    raw = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    if not isinstance(raw, dict) or type(raw.get('version')) is not int:
        raise ValueError('Commission catalog requires an integer version')
    return CommissionCatalog.model_validate_json(text).commissions
