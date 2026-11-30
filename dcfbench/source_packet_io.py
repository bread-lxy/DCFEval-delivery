"""Strict, versioned source observations without company-specific calculations."""
from __future__ import annotations

from datetime import date
from decimal import Context, Decimal, localcontext
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Annotated, Literal, Self

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator, field_validator


Identifier = Annotated[str, Field(pattern=r'^[A-Za-z][A-Za-z0-9_.-]{0,127}$')]
Family = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_]{0,63}$')]
Sha256 = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
Text = Annotated[str, Field(min_length=1)]
Number = Annotated[Decimal, Field(max_digits=50)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              allow_inf_nan=False, revalidate_instances='always')


class EvidenceRecord(_Strict):
    path: Text
    sha256: Sha256


class ArchiveLocation(_Strict):
    release_url: HttpUrl
    release_tag: Annotated[str, Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]+$')]
    manifest_sha256: Sha256
    asset_name: Annotated[str, Field(pattern=r'^evidence-[0-9]{3}\.zip$')]
    asset_sha256: Sha256
    asset_bytes: Annotated[int, Field(gt=0)]
    member_path: Text
    restore_program_commit: Annotated[str, Field(pattern=r'^[0-9a-f]{40}$')]


class SourceDocument(_Strict):
    source_id: Identifier
    title: Text
    local_path: Text
    url: HttpUrl
    sec_url: HttpUrl
    accession: Text
    filing_date: date
    published_date: date
    publication_basis: Text
    sha256: Sha256
    bytes: Annotated[int, Field(gt=0)]
    pages: Annotated[int, Field(gt=0)]
    archive: ArchiveLocation

    @field_validator('local_path')
    @classmethod
    def original_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (len(path.parts) != 2 or path.parts[0] != 'sources'
                or '\\' in value or ':' in value or path.suffix != '.pdf'
                or any(part in ('', '.', '..') for part in value.split('/'))
                or PureWindowsPath(path.name).is_reserved()
                or any(character in path.name for character in '<>"|?*')):
            raise ValueError('Original PDF path must be sources/<portable filename>.pdf')
        return value

    @model_validator(mode='after')
    def availability(self) -> Self:
        if self.published_date < self.filing_date:
            raise ValueError('The archived document cannot predate its stated filing')
        return self


class SourceManifest(_Strict):
    schema_version: Literal[1]
    family: Family
    issuer: Text
    cik: Annotated[str, Field(pattern=r'^[0-9]{10}$')]
    documents: tuple[SourceDocument, ...] = Field(min_length=1)

    @model_validator(mode='after')
    def unique_documents(self) -> Self:
        ids = [item.source_id for item in self.documents]
        paths = [item.local_path.casefold() for item in self.documents]
        if len(set(ids)) != len(ids) or len(set(paths)) != len(paths):
            raise ValueError('Document IDs and original filenames must be unique')
        return self


class ObservationPeriod(_Strict):
    kind: Literal['flow', 'instant']
    start: date | None = None
    end: date

    @model_validator(mode='after')
    def bounds(self) -> Self:
        if self.kind == 'flow':
            if self.start is None or self.start > self.end:
                raise ValueError('A flow requires an ordered start and end date')
        elif self.start is not None:
            raise ValueError('An instant observation has no start date')
        return self

    @property
    def label(self) -> str:
        return f'{self.start} / {self.end}' if self.kind == 'flow' else str(self.end)


class FactLocator(_Strict):
    document_id: Identifier
    sha256: Sha256
    pdf_page_one_based: Annotated[int, Field(gt=0)]
    printed_page: Text
    row_or_paragraph_search_label: Text
    column: Text
    table_or_paragraph: Text | None = None
    search_label_policy: Text | None = None
    supporting_pdf_pages_one_based: tuple[Annotated[int, Field(gt=0)], ...] = ()


class DisclosurePrecision(_Strict):
    as_disclosed: Literal[True]
    normalized_display_step: Number = Field(gt=0)
    exact_to_currency_unit_or_individual_share: bool


class ArchivedObservation(_Strict):
    fact_id: Identifier
    label_zh: Text
    value: Number
    unit: Literal['USD', 'shares']
    scale: Literal['1', '1000', '1000000', '1000000000']
    normalized_value: Number
    period: ObservationPeriod
    entity_scope: Text
    tax_jurisdiction: Text | None
    source: FactLocator
    precision: DisclosurePrecision
    status: Literal['observed_historical_fact']
    sign_convention: Literal['reported_sign']
    use_constraints: Text

    @model_validator(mode='after')
    def disclosed_conversion(self) -> Self:
        with localcontext(Context(prec=80)):
            if self.value * Decimal(self.scale) != self.normalized_value:
                raise ValueError('Normalized value must preserve the disclosed value and sign')
            if self.normalized_value % self.precision.normalized_display_step:
                raise ValueError('Value exceeds the declared disclosure precision')
        return self

    @property
    def input_unit(self) -> str:
        return 'USD million' if self.unit == 'USD' else 'shares'

    @property
    def input_multiplier(self) -> Decimal:
        return Decimal('.000001') if self.unit == 'USD' else Decimal(1)

    @property
    def input_value(self) -> Decimal:
        with localcontext(Context(prec=80)):
            return self.normalized_value * self.input_multiplier

    @property
    def input_display_step(self) -> Decimal:
        with localcontext(Context(prec=80)):
            return self.precision.normalized_display_step * self.input_multiplier


class FactPacket(_Strict):
    schema_version: Literal[1]
    family: Family
    prepared_from: EvidenceRecord
    review_records: tuple[EvidenceRecord, ...] = Field(min_length=1)
    facts: tuple[ArchivedObservation, ...] = Field(min_length=1)

    @model_validator(mode='after')
    def unique_facts(self) -> Self:
        ids = [item.fact_id for item in self.facts]
        if len(set(ids)) != len(ids):
            raise ValueError('Fact IDs must be unique; select periods with distinct exact IDs')
        return self


class SourcePacket(_Strict):
    manifest: SourceManifest
    observations: FactPacket

    @model_validator(mode='after')
    def referenced_documents(self) -> Self:
        if self.manifest.family != self.observations.family:
            raise ValueError('Source manifest and facts must belong to the same family')
        documents = {item.source_id: item for item in self.manifest.documents}
        for fact in self.observations.facts:
            document = documents.get(fact.source.document_id)
            if document is None or document.sha256 != fact.source.sha256:
                raise ValueError(f'Conflicting original document identity: {fact.fact_id}')
            if fact.period.end > document.published_date:
                raise ValueError(f'Historical observation follows source publication: {fact.fact_id}')
            pages = (fact.source.pdf_page_one_based, *fact.source.supporting_pdf_pages_one_based)
            if any(page > document.pages for page in pages):
                raise ValueError(f'Locator exceeds original page count: {fact.fact_id}')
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


def _load(path: Path, model):
    text = path.read_text(encoding='utf-8')
    raw = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    if not isinstance(raw, dict) or type(raw.get('schema_version')) is not int:
        raise ValueError('Source documents require an integer schema_version')
    # Decimal strings are checked before Pydantic parses JSON, avoiding the
    # binary-float rounding that JSON numeric literals can introduce.
    schema = Draft202012Validator(model.model_json_schema(mode='serialization'))
    error = next(schema.iter_errors(raw), None)
    if error is not None:
        raise ValueError(f'Invalid source document at {list(error.absolute_path)}: {error.message}')
    return model.model_validate_json(text)


def load_source_packet(directory: Path) -> SourcePacket:
    """Read exact observations and validate references before exposing any fact."""
    manifest = _load(directory / 'source_manifest.json', SourceManifest)
    observations = _load(directory / 'facts.json', FactPacket)
    if manifest.family != directory.name:
        raise ValueError('Source family must match its packet directory')
    return SourcePacket(manifest=manifest, observations=observations)
