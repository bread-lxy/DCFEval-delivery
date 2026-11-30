"""Read archived, previously checked fact packets.

This is a bounded adapter for existing evidence records. It does not claim to
extract arbitrary financial reports or to select a company's accounting policy.
Every selected original document is verified against its saved SHA-256.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
import hashlib
import json
from pathlib import Path
from typing import Literal

from .source_packet_io import load_source_packet
from .task_materials import PublicInput, PublicSource


@dataclass(frozen=True, slots=True)
class SourceFact:
    value: Decimal
    public_input: PublicInput
    source: PublicSource
    original_path: Path
    provenance: dict
    sign_convention: Literal['reported_sign', 'positive_obligation_balance'] = 'reported_sign'


_AMAZON_SIGN_CONVENTIONS = {
    'reported sign': ('reported_sign', '原始数值保留报告符号。'),
    'positive obligation balance; parentheses in reconciliation denote subtraction': (
        'positive_obligation_balance',
        '本字段记录正数的义务余额；附注调节表中的括号表示从总额扣除该部分，填入其绝对额。'),
}


def _read(path: Path):
    return json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ArchivedFactCatalog:
    """Exact IDs and periods, with no fuzzy matching or latest-value fallback."""

    def __init__(self, repository: Path):
        self.root = repository.resolve() / 'data/source_packets'
        self._cache: dict[str, object] = {}
        self._verified: set[tuple[Path, str]] = set()

    def _document(self, family: str, name: str):
        key = family + '/' + name
        if key not in self._cache:
            self._cache[key] = _read(self.root / key)
        return self._cache[key]

    def _source(self, family: str, source_id: str) -> tuple[PublicSource, Path]:
        manifest = self._document(family, 'source_manifest.json')
        if family == 'amazon_fy2024_update':
            row = next(x for x in manifest['documents'] if x['id'] == source_id)
            file = next(x for x in row['files'] if x['local_path'].endswith('.pdf'))
            local, digest = file['local_path'], file['sha256']
            public = PublicSource('amazon_' + source_id, Path(local).name,
                                  row['title'], row['pdf_url'], date.fromisoformat(row['filing_date']), digest)
        else:
            rows = manifest if isinstance(manifest, list) else manifest['sources']
            row = next(x for x in rows if x['source_id'] == source_id)
            local = row.get('local_path', row.get('local_file')).replace('\\', '/')
            digest = row['sha256']
            available = '2025-07-30' if family == 'msft_fy2025' else '2025-12-03'
            public = PublicSource(source_id, Path(local).name, row['title'],
                                  row.get('url', row.get('requested_url')), date.fromisoformat(available), digest)
        path = self.root / family / local
        if (path, digest) not in self._verified:
            if _sha(path) != digest:
                raise ValueError(f'Archived original SHA-256 mismatch: {path}')
            self._verified.add((path, digest))
        return public, path

    def _standard_fact(self, family: str, fact_id: str, input_id: str, label: str,
                       period: str | None) -> SourceFact:
        if (not family or Path(family).name != family or family in ('.', '..')
                or '/' in family or '\\' in family or ':' in family):
            raise ValueError('Source family must be a single directory name')
        directory = self.root / family
        if not (directory / 'source_manifest.json').is_file():
            raise ValueError(f'Unsupported archived family: {family}')
        # Validate current packet bytes on each read. A long-lived catalog must
        # not attach a newly changed packet hash to an old cached observation.
        packet = load_source_packet(directory)
        matches = [row for row in packet.observations.facts if row.fact_id == fact_id]
        if len(matches) != 1:
            raise ValueError(f'Expected one exact fact: {family}/{fact_id}')
        row = matches[0]
        if period is not None and period != row.period.label:
            raise ValueError(f'Period does not match archived fact: {fact_id}/{period}')
        document = next(item for item in packet.manifest.documents
                        if item.source_id == row.source.document_id)
        logical_path = directory / document.local_path
        if logical_path.is_symlink():
            raise ValueError('The original PDF must not be a file symlink')
        # sources/ may be a documented junction to the restored D-drive archive.
        # Packaging receives the verified real file, not the junction path.
        original = logical_path.resolve(strict=True)
        if original.stat().st_size != document.bytes or _sha(original) != document.sha256:
            raise ValueError(f'Archived original SHA-256 or size mismatch: {original}')
        source = PublicSource(document.source_id, original.name, document.title,
                              str(document.url), document.published_date, document.sha256)
        evidence = row.source
        locator = (f'PDF第{evidence.pdf_page_one_based}页，印刷第{evidence.printed_page}页；'
                   f'{row.label_zh}；{evidence.column}')
        if evidence.table_or_paragraph:
            locator += '；' + evidence.table_or_paragraph
        if evidence.supporting_pdf_pages_one_based:
            locator += '；补充PDF页：' + ', '.join(map(str, evidence.supporting_pdf_pages_one_based))
        # The reviewed search labels and use constraints may themselves quote
        # source amounts. Keep them in provenance, outside candidate input prose.
        notes = (f'主体范围：{row.entity_scope}。'
                 f'保留报告符号；输入披露步长为{row.input_display_step} {row.input_unit}。')
        if row.tax_jurisdiction:
            notes += f' 税区：{row.tax_jurisdiction}。'
        public = PublicInput(input_id, label, row.input_unit, 'reported_fact',
                             row.period.label, notes, source_id=source.source_id, locator=locator)
        provenance = {
            'family': family, 'packet': 'facts.json',
            'packet_sha256': _sha(directory / 'facts.json'),
            'manifest_sha256': _sha(directory / 'source_manifest.json'),
            'fact_id': fact_id, 'period_selector': period,
            'stored_value': str(row.normalized_value), 'stored_unit': row.unit,
            'multiply_to_input_unit': str(row.input_multiplier), 'input_unit': row.input_unit,
            'input_display_step': str(row.input_display_step),
            'source_sha256': source.sha256, 'sign_convention': row.sign_convention,
            'observation': row.model_dump(mode='json'),
            'prepared_from': packet.observations.prepared_from.model_dump(mode='json'),
            'review_records': [item.model_dump(mode='json') for item in packet.observations.review_records],
            'adapter_scope': 'Exact archived verified observation; unit conversion only',
        }
        return SourceFact(row.input_value, public, source, original, provenance, row.sign_convention)

    def get(self, family: str, fact_id: str, input_id: str, label: str,
            *, period: str | None = None) -> SourceFact:
        auxiliary_evidence = None
        sign_convention = 'reported_sign'
        if family == 'msft_fy2025':
            packet = 'facts.json'
            rows = self._document(family, packet)['facts']
            rows = [x for x in rows if x['fact_id'] == fact_id]
            if len(rows) != 1:
                raise ValueError(f'Expected one exact fact: {family}/{fact_id}')
            row = rows[0]
            value = Decimal(str(row['normalized_value']))
            unit = row['normalized_unit'].replace('_', ' ')
            unit = {'USD millions': 'USD million', 'shares': 'shares'}[unit]
            # The annual web page also contains a later shareholder letter.
            # The original July 30 filing supplies all 24 selected task facts.
            evidence_path = self.root.parents[1] / 'data/provenance/msft_10k_locators.json'
            evidence = _read(evidence_path)
            auxiliary_evidence = {'path': evidence_path.relative_to(self.root.parents[1]).as_posix(),
                                  'sha256': _sha(evidence_path)}
            if evidence['facts_packet_sha256'] != _sha(self.root / family / packet):
                raise ValueError('Microsoft original locator record uses a different fact packet')
            original_record = next((x for x in evidence['facts'] if x['fact_id'] == fact_id), None)
            if original_record is None or Decimal(original_record['value_millions']) != value:
                raise ValueError(f'Missing or conflicting original filing locator: {fact_id}')
            source, original = self._source(family, evidence['source_id'])
            if source.sha256 != evidence['sha256']:
                raise ValueError('Original Microsoft filing identity differs from locator record')
            locator = f"{row['section']}; {row['row_label']}; {json.dumps(original_record['locator'], ensure_ascii=False)}"
            period_text = row.get('period_start', '') + ' / ' + row['period_end']
            conversion = Decimal(1)
            source_unit = row['normalized_unit']
            note = '保留来源的符号和披露精度；金额输入单位为百万美元。'
        elif family == 'amazon_fy2024_update':
            packet = 'facts.json'
            rows = [x for x in self._document(family, packet)['facts'] if x['id'] == fact_id]
            if len(rows) != 1 or period is None:
                raise ValueError('Amazon requires an exact fact ID and period label')
            matches = [x for x in rows[0]['observations'] if x['period']['label'] == period]
            if len(matches) != 1:
                raise ValueError(f'Expected one exact observation: {fact_id}/{period}')
            row = matches[0]
            value, source_unit = Decimal(str(row['normalized_value'])), row['normalized_unit']
            if source_unit not in ('USD million', 'shares'):
                raise ValueError(f'Unsupported source unit: {source_unit}')
            unit, conversion = source_unit, Decimal(1)
            evidence = row['source']
            source, original = self._source(family, evidence['document_id'])
            locator = f"PDF第{evidence['pdf_page_1based']}页；{evidence['section']}；{evidence['row_or_locator']}；{period}"
            period_text = period + ' / ' + row['period'].get('end', row['period'].get('date', period))
            note = '使用指定期间和披露口径，保留原文精度；同口径存在较细表格时采用表格。'
            source_sign = row.get('sign_convention')
            if source_sign not in _AMAZON_SIGN_CONVENTIONS:
                raise ValueError(f'Unsupported archived sign convention: {fact_id}/{period}/{source_sign}')
            sign_convention, sign_note = _AMAZON_SIGN_CONVENTIONS[source_sign]
            if sign_convention == 'positive_obligation_balance' and value < 0:
                raise ValueError(f'An obligation balance must not be negative: {fact_id}/{period}')
            note += sign_note
        elif family == 'siemens_fy2025':
            # The ownership sentence is a previously checked source disclosure,
            # retained as an explicit evidence record, not inferred from NCI.
            if fact_id == 'healthineers.announced_ownership':
                packet = 'facts.json'
                disclosure = next(x for x in self._document(family, packet)['disclosures']
                                  if x['id'] == 'healthineers_control')
                if '67%' not in disclosure['statement_zh']:
                    raise ValueError('Archived ownership disclosure has changed')
                source, original = self._source(family, 'siemens_2025_cfs')
                value, conversion, source_unit, unit = Decimal('.67'), Decimal('.01'), 'percent', 'fraction'
                row = {'normalized_value': 67, 'disclosure_id': 'healthineers_control'}
                locator = 'CFS PDF第46页，印刷第44页，Note 34；2025-11-12公告时持股67%的原文'
                period_text = '2025-11-12'
                note = '原文百分数除以100；本任务沿用至估值日。'
            else:
                selected = []
                for packet_name in ('supplemental_facts.json', 'facts.json'):
                    selected = [x for x in self._document(family, packet_name)['facts'] if x['fact_id'] == fact_id]
                    if selected:
                        packet = packet_name
                        break
                if len(selected) != 1:
                    raise ValueError(f'Expected one exact fact: {family}/{fact_id}')
                row = selected[0]
                source_unit = row['normalized_unit']
                conversion = {'EUR': Decimal('.000001'), 'EUR million': Decimal(1), 'shares': Decimal(1)}[source_unit]
                with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)):
                    value = Decimal(str(row['normalized_value'])) * conversion
                unit = 'shares' if source_unit == 'shares' else 'EUR million'
                evidence = row['source']
                source, original = self._source(family, evidence['source_id'])
                page = evidence.get('pdf_page_1based', evidence.get('pdf_page'))
                locator = f"PDF第{page}页，印刷第{evidence.get('printed_page', '')}页；{evidence['section']}；{evidence['row_label']}；{evidence.get('column_label', '')}"
                period_text = row['period'].get('start', '') + ' / ' + row['period']['end']
                note = '金额按原报告百万欧元填写；费用及调节扣项保留原文负号，计算时再按所述经济用途处理。'
        else:
            return self._standard_fact(family, fact_id, input_id, label, period)
        if not value.is_finite():
            raise ValueError('Source observation must be finite')
        public = PublicInput(input_id, label, unit, 'reported_fact', period_text,
                             note, source_id=source.source_id, locator=locator)
        provenance = {
            'family': family, 'packet': packet, 'packet_sha256': _sha(self.root / family / packet),
            'fact_id': fact_id, 'period_selector': period,
            'stored_value': str(row['normalized_value']), 'stored_unit': source_unit,
            'multiply_to_input_unit': str(conversion), 'input_unit': unit,
            'source_sha256': source.sha256,
            'adapter_scope': 'Exact archived verified observation; no new report extraction',
            'auxiliary_evidence': auxiliary_evidence,
        }
        if family == 'amazon_fy2024_update':
            provenance['sign_convention'] = sign_convention
            provenance['source_sign_convention'] = row['sign_convention']
            provenance['raw_display_value'] = row['raw_value']
        return SourceFact(value, public, source, original, provenance, sign_convention)

