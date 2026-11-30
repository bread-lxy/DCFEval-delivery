"""Exact, offline selection from an archived SEC companyfacts JSON response."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path


class FactSelectionError(ValueError):
    """A selection failed; ``code`` is stable and ``details`` retains diagnostics."""

    def __init__(self, code, message, **details):
        self.code, self.details = code, details
        super().__init__(f'{code}: {message}')


@dataclass(frozen=True)
class FactEvidence:
    json_pointer: str
    accn: str
    filed: str
    start: str | None
    end: str
    value: Decimal


@dataclass(frozen=True)
class SelectedFact:
    value: Decimal
    cik: str
    entity_name: str
    taxonomy: str
    concept: str
    label: str
    description: str
    unit: str
    accession: str
    start: str | None
    end: str
    information_cutoff: str
    source_path: str
    source_sha256: str
    evidence: tuple[FactEvidence, ...]


def _date(value, code):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError('Require YYYY-MM-DD')
        return parsed
    except (ValueError, TypeError):
        raise FactSelectionError(code, 'Require a calendar date in YYYY-MM-DD', value=value) from None


def _cik(value, code):
    text = str(value)
    if not text.isascii() or not text.isdigit() or not 1 <= len(text) <= 10 or int(text) == 0:
        raise FactSelectionError(code, 'Require a positive CIK of at most ten digits')
    return text.zfill(10)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise FactSelectionError('invalid_source', 'Duplicate JSON object key', key=key)
        result[key] = value
    return result


def _constant(value):
    raise FactSelectionError('invalid_source', 'Non-finite JSON number', value=value)


def _pointer(*parts):
    return '/' + '/'.join(str(p).replace('~', '~0').replace('/', '~1') for p in parts)


class CompanyFacts:
    """Read bytes once, preserve their hash, and reuse them for explicit selections.

    Cutoff is inclusive by SEC filing date, not a claim about intraday availability.
    ``start=None`` means an instant fact whose record has no ``start`` key.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        raw = self.path.read_bytes()
        self.sha256 = sha256(raw).hexdigest()
        try:
            self._data = json.loads(raw, parse_int=Decimal, parse_float=Decimal,
                                    parse_constant=_constant, object_pairs_hook=_object)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise FactSelectionError('invalid_source', 'Invalid JSON encoding or syntax') from exc
        if not isinstance(self._data, dict) or not isinstance(self._data.get('facts'), dict):
            raise FactSelectionError('invalid_source', 'Require a companyfacts object with facts')
        self.cik = _cik(self._data.get('cik'), 'invalid_source')
        self.entity_name = self._data.get('entityName')
        if not isinstance(self.entity_name, str) or not self.entity_name.strip():
            raise FactSelectionError('invalid_source', 'Missing entityName')

    def select(self, *, cik: str, taxonomy: str, concept: str, unit: str,
               accession: str, start: str | None, end: str, information_cutoff: str) -> SelectedFact:
        expected_cik = _cik(cik, 'invalid_request')
        if expected_cik != self.cik:
            raise FactSelectionError('cik_mismatch', 'Source belongs to another CIK', actual=self.cik)
        if any(not isinstance(v, str) or not v.strip() for v in (taxonomy, concept, unit, accession)):
            raise FactSelectionError('invalid_request', 'Require explicit taxonomy, concept, unit and accession')
        end_date, cutoff = _date(end, 'invalid_request'), _date(information_cutoff, 'invalid_request')
        if start is not None and _date(start, 'invalid_request') > end_date:
            raise FactSelectionError('invalid_request', 'Start must not follow end')
        namespace = self._data['facts'].get(taxonomy)
        if namespace is None:
            raise FactSelectionError('missing_taxonomy', 'Requested taxonomy absent', taxonomy=taxonomy)
        if not isinstance(namespace, dict):
            raise FactSelectionError('invalid_source', 'Taxonomy must contain concepts')
        node = namespace.get(concept)
        if node is None:
            raise FactSelectionError('missing_concept', 'Requested concept absent', concept=concept)
        if not isinstance(node, dict) or not isinstance(node.get('units'), dict):
            raise FactSelectionError('invalid_source', 'Concept must contain units')
        if any(not isinstance(node.get(k), str) or not node[k].strip() for k in ('label', 'description')):
            raise FactSelectionError('invalid_source', 'Concept label and description are required')
        units = node['units']

        def matching(records):
            if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
                raise FactSelectionError('invalid_source', 'Unit facts must be an array of objects')
            return [(i, r) for i, r in enumerate(records) if r.get('accn') == accession
                    and r.get('end') == end and (('start' not in r) if start is None else r.get('start') == start)]

        if unit not in units:
            raise FactSelectionError('unit_mismatch', 'Exact unit absent; no conversion attempted', available_units=list(units))
        candidates = matching(units[unit])
        if not candidates:
            other = [key for key, records in units.items() if key != unit and matching(records)]
            code = 'unit_mismatch' if other else 'missing_fact'
            raise FactSelectionError(code, 'No exact accession/period/unit fact', matching_other_units=other)
        evidence = []
        for index, row in candidates:
            locator = _pointer('facts', taxonomy, concept, 'units', unit, index)
            filed = _date(row.get('filed'), 'invalid_source')
            if filed > cutoff:
                raise FactSelectionError('future_disclosure', 'Matching fact filed after cutoff', json_pointer=locator, filed=row['filed'])
            value = row.get('val')
            if not isinstance(value, Decimal) or not value.is_finite():
                raise FactSelectionError('invalid_source', 'Fact value must be a finite JSON number', json_pointer=locator)
            evidence.append(FactEvidence(locator, row['accn'], row['filed'], start, row['end'], value))
        if len({e.value for e in evidence}) != 1:
            raise FactSelectionError('conflicting_values', 'Exact selection has different values',
                                     candidates=[{'json_pointer': e.json_pointer, 'value': str(e.value)} for e in evidence])
        return SelectedFact(evidence[0].value, self.cik, self.entity_name, taxonomy, concept,
                            node['label'], node['description'], unit, accession, start, end,
                            information_cutoff, str(self.path), self.sha256, tuple(evidence))
