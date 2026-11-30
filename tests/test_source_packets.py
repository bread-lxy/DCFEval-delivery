"""Source identity, precision, time bounds and verified archive restoration."""
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import pytest

from dcfbench.source_catalog import ArchivedFactCatalog
from dcfbench.source_packet_io import load_source_packet
from dcfbench.task_materials import PublicTask, validate_public_task
from scripts.restore_source_packets import restore_document, restore_family


ROOT = Path(__file__).resolve().parents[1]
FAMILIES = ('moderna_fy2025', 'roblox_fy2025')


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


@pytest.fixture
def packet_directory(tmp_path):
    directory = tmp_path / 'data/source_packets/moderna_fy2025'
    directory.mkdir(parents=True)
    for name in ('source_manifest.json', 'facts.json'):
        (directory / name).write_bytes((ROOT / 'data/source_packets/moderna_fy2025' / name).read_bytes())
    return directory


@pytest.mark.parametrize('family,count', [('moderna_fy2025', 16), ('roblox_fy2025', 34)])
def test_all_reviewed_fields_preserve_proposal_and_support_exact_get(family, count):
    packet = load_source_packet(ROOT / 'data/source_packets' / family)
    proposal_path = ROOT / packet.observations.prepared_from.path
    assert hashlib.sha256(proposal_path.read_bytes()).hexdigest() == packet.observations.prepared_from.sha256
    proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
    expected = {row['id']: row for row in proposal['facts']}
    assert len(packet.observations.facts) == count
    assert {row.fact_id for row in packet.observations.facts} == set(expected)
    catalog = ArchivedFactCatalog(ROOT)
    for row in packet.observations.facts:
        original = expected[row.fact_id]
        assert row.value == Decimal(original['value'])
        assert row.scale == original['scale'] and row.unit == original['unit']
        assert row.entity_scope == original['entity_scope']
        assert row.tax_jurisdiction == original['tax_jurisdiction']
        assert row.use_constraints == original['use_constraints']
        assert row.source.model_dump(mode='json', exclude_defaults=True) == original['source']
        assert row.precision.normalized_display_step == Decimal(original['precision']['normalized_display_step'])
        selected = catalog.get(family, row.fact_id, 'observed.input', 'Historical observation')
        divisor = Decimal(1000000) if original['unit'] == 'USD' else Decimal(1)
        assert selected.value == Decimal(original['normalized_value']) / divisor
        assert selected.public_input.value is None
        assert selected.public_input.input_id == 'observed.input'
        assert selected.public_input.label == 'Historical observation'
        assert selected.public_input.unit == ('USD million' if original['unit'] == 'USD' else 'shares')
        assert selected.sign_convention == 'reported_sign'
        assert selected.original_path.is_file()
        assert selected.provenance['observation']['use_constraints'] == original['use_constraints']


@pytest.mark.parametrize('family,fact_id,value,step', [
    ('moderna_fy2025', 'mrna.fy2025.common_shares', '394000000', '1000000'),
    ('moderna_fy2025', 'mrna.fy2025.federal_nol_indefinite', '4100', '100'),
    ('moderna_fy2025', 'mrna.fy2025.loan_principal', '600', '1'),
    ('moderna_fy2025', 'mrna.fy2025.loan_carrying_amount', '590', '1'),
    ('roblox_fy2025', 'rblx.fy2025.revenue', '4890.551', '.001'),
    ('roblox_fy2025', 'rblx.fy2025.operating_loss', '-1232.342', '.001'),
    ('roblox_fy2025', 'rblx.fy2025.ppe_cash_acquisition', '-440.978', '.001'),
    ('roblox_fy2025', 'rblx.fy2025.total_shares_outstanding', '708359000', '1000'),
    ('roblox_fy2025', 'rblx.fy2025.nol_federal_indefinite', '3241.5', '.1'),
])
def test_units_sign_and_disclosure_precision(family, fact_id, value, step):
    fact = ArchivedFactCatalog(ROOT).get(family, fact_id, 'input', 'Disclosed input')
    assert fact.value == Decimal(value)
    assert Decimal(fact.provenance['input_display_step']) == Decimal(step)


@pytest.mark.parametrize('family,published', [
    ('moderna_fy2025', date(2026, 3, 16)), ('roblox_fy2025', date(2026, 2, 11)),
])
def test_original_publication_date_cannot_be_backdated_to_financial_year(family, published):
    packet = load_source_packet(ROOT / 'data/source_packets' / family)
    fact = ArchivedFactCatalog(ROOT).get(family, packet.observations.facts[0].fact_id, 'input', 'Input')
    assert fact.source.published_date == published
    task = PublicTask('Example', 'Example', 'Explicit assumptions', date(2026, 2, 10), date(2026, 2, 10),
                      (fact.source,), (), (), ())
    with pytest.raises(ValueError, match='Source was not published'):
        validate_public_task(task)


@pytest.mark.parametrize('mutation', [
    lambda p: p['facts'].append(p['facts'][0]),
    lambda p: p['facts'][0].update(value=1944.0),
    lambda p: p['facts'][0].update(value='NaN'),
    lambda p: p['facts'][0].update(normalized_value='1944000001'),
    lambda p: p['facts'][0]['source'].update(sha256='0' * 64),
    lambda p: p['facts'][0]['source'].update(pdf_page_one_based=10000),
    lambda p: p['facts'][0]['period'].update(start='2026-01-01'),
    lambda p: p['facts'][0].update(unreviewed_value='1'),
    lambda p: p.update(schema_version=True),
])
def test_invalid_or_ambiguous_source_documents_are_rejected(packet_directory, mutation):
    path = packet_directory / 'facts.json'
    packet = json.loads(path.read_text(encoding='utf-8'))
    mutation(packet)
    _write(path, packet)
    with pytest.raises(ValueError):
        load_source_packet(packet_directory)


def test_duplicate_json_members_are_rejected(packet_directory):
    path = packet_directory / 'facts.json'
    text = path.read_text(encoding='utf-8').replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1', 1)
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError, match='Duplicate JSON member'):
        load_source_packet(packet_directory)


@pytest.mark.parametrize('unsafe', ['../original.pdf', 'sources/../original.pdf', 'sources/C:original.pdf', 'sources/CON.pdf'])
def test_original_paths_are_portable_and_bounded(packet_directory, unsafe):
    path = packet_directory / 'source_manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    manifest['documents'][0]['local_path'] = unsafe
    _write(path, manifest)
    with pytest.raises(ValueError, match='Original PDF path'):
        load_source_packet(packet_directory)


def test_no_fuzzy_id_or_period_fallback():
    catalog = ArchivedFactCatalog(ROOT)
    with pytest.raises(ValueError, match='Expected one exact fact'):
        catalog.get('moderna_fy2025', 'revenue', 'input', 'Input')
    with pytest.raises(ValueError, match='Period does not match'):
        catalog.get('moderna_fy2025', 'mrna.fy2025.revenue', 'input', 'Input', period='2024')
    assert catalog.get('moderna_fy2025', 'mrna.fy2025.revenue', 'input', 'Input',
                       period='2025-01-01 / 2025-12-31').value == Decimal(1944)


def _archive_fixture(packet_directory, tmp_path):
    content = b'%PDF-test bytes for hash and archive mechanics only\n'
    checksum = hashlib.sha256(content).hexdigest()
    manifest_path = packet_directory / 'source_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    source = manifest['documents'][0]
    source.update(bytes=len(content), sha256=checksum)
    facts_path = packet_directory / 'facts.json'
    facts = json.loads(facts_path.read_text(encoding='utf-8'))
    for fact in facts['facts']:
        fact['source']['sha256'] = checksum
    _write(facts_path, facts)
    assets = tmp_path / 'assets'
    assets.mkdir()
    member = source['archive']['member_path']
    zip_path = assets / 'evidence-001.zip'
    with zipfile.ZipFile(zip_path, 'w') as zipped:
        zipped.writestr(member, content)
        zipped.writestr('unselected.txt', 'This archived member must not be extracted.')
    archive = {'assets': [{'name': zip_path.name, 'bytes': zip_path.stat().st_size,
                          'sha256': hashlib.sha256(zip_path.read_bytes()).hexdigest()}],
               'files': [{'path': member, 'asset': zip_path.name, 'bytes': len(content), 'sha256': checksum},
                         {'path': 'unselected.txt', 'asset': zip_path.name}]}
    _write(assets / 'evidence_manifest.json', archive)
    source['archive'].update(manifest_sha256=hashlib.sha256((assets / 'evidence_manifest.json').read_bytes()).hexdigest(),
                             asset_sha256=archive['assets'][0]['sha256'], asset_bytes=zip_path.stat().st_size)
    _write(manifest_path, manifest)
    document = load_source_packet(packet_directory).manifest.documents[0]
    return document, assets, packet_directory / document.local_path, content


def test_restore_extracts_only_selected_pdf_and_is_repeatable(packet_directory, tmp_path):
    document, assets, destination, content = _archive_fixture(packet_directory, tmp_path)
    assert restore_document(document, assets, destination) == 'restored'
    assert destination.read_bytes() == content
    assert list(destination.parent.iterdir()) == [destination]
    assert restore_document(document, assets, destination) == 'already_verified'
    destination.write_bytes(b'corrupted original')
    with pytest.raises(ValueError, match='Original PDF'):
        restore_document(document, assets, destination)


@pytest.mark.parametrize('tamper', ['evidence_manifest.json', 'evidence-001.zip'])
def test_archive_corruption_is_rejected_before_output(packet_directory, tmp_path, tamper):
    document, assets, destination, _ = _archive_fixture(packet_directory, tmp_path)
    with (assets / tamper).open('ab') as stream:
        stream.write(b'corruption')
    with pytest.raises(ValueError, match='mismatch'):
        restore_document(document, assets, destination)
    assert not destination.exists()


def test_catalog_rechecks_original_after_successful_read(packet_directory, tmp_path):
    document, assets, destination, _ = _archive_fixture(packet_directory, tmp_path)
    restore_document(document, assets, destination)
    catalog = ArchivedFactCatalog(tmp_path)
    catalog.get('moderna_fy2025', 'mrna.fy2025.revenue', 'input', 'Input')
    destination.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256 or size mismatch'):
        catalog.get('moderna_fy2025', 'mrna.fy2025.revenue', 'input', 'Input')


def test_existing_verified_original_never_invokes_network(packet_directory, tmp_path):
    document, assets, destination, _ = _archive_fixture(packet_directory, tmp_path)
    restore_document(document, assets, destination)
    with patch('scripts.restore_source_packets.subprocess.run') as command:
        result = restore_family(tmp_path, 'moderna_fy2025', tmp_path / 'cache')
    command.assert_not_called()
    assert result['documents'][0]['status'] == 'already_verified'


def test_restore_rejects_file_symlinks_consistently_with_catalog(packet_directory, tmp_path):
    document, assets, destination, content = _archive_fixture(packet_directory, tmp_path)
    restore_document(document, assets, destination)
    # Exercise the same filesystem predicate on hosts where creating an actual
    # file symlink requires administrator rights. Directory junctions stay valid.
    with patch.object(Path, 'is_symlink', return_value=True):
        with pytest.raises(ValueError, match='file symlink'):
            restore_document(document, assets, destination)
        with patch('scripts.restore_source_packets.subprocess.run') as command:
            with pytest.raises(ValueError, match='file symlink'):
                restore_family(tmp_path, 'moderna_fy2025', tmp_path / 'cache')
        command.assert_not_called()
    assert destination.read_bytes() == content

