"""Restore only the original PDFs selected by validated source manifests."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dcfbench.source_packet_io import SourceDocument, load_source_packet
def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_original(path: Path, document: SourceDocument) -> None:
    if path.is_symlink():
        raise ValueError('The original PDF must not be a file symlink')
    if path.stat().st_size != document.bytes or digest(path) != document.sha256:
        raise ValueError(f'Original PDF size or SHA-256 mismatch: {path}')


def restore_document(document: SourceDocument, assets: Path, destination: Path) -> str:
    """Verify trusted archive hashes, then extract one member with zipfile.

    The member name is never used as a filesystem destination. The validated
    manifest supplies a separate sources/<filename>.pdf destination.
    """
    if destination.exists() or destination.is_symlink():
        _verify_original(destination, document)
        return 'already_verified'
    archive = document.archive
    manifest_path = assets / 'evidence_manifest.json'
    if digest(manifest_path) != archive.manifest_sha256:
        raise ValueError('Archive manifest SHA-256 mismatch')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    records = [row for row in manifest['files'] if row['path'] == archive.member_path]
    if len(records) != 1:
        raise ValueError('Archive requires exactly one selected original member')
    record = records[0]
    if (record['sha256'] != document.sha256 or record['bytes'] != document.bytes
            or record['asset'] != archive.asset_name):
        raise ValueError('Archived original identity differs from the source manifest')
    parts = [row for row in manifest['assets'] if row['name'] == archive.asset_name]
    if len(parts) != 1 or (parts[0]['sha256'], parts[0]['bytes']) != (archive.asset_sha256, archive.asset_bytes):
        raise ValueError('Archive asset identity differs from the source manifest')
    zip_path = assets / archive.asset_name
    if zip_path.stat().st_size != archive.asset_bytes or digest(zip_path) != archive.asset_sha256:
        raise ValueError('Archive ZIP size or SHA-256 mismatch')
    with zipfile.ZipFile(zip_path) as zipped:
        names = zipped.namelist()
        expected = {row['path'] for row in manifest['files'] if row['asset'] == archive.asset_name}
        if len(names) != len(set(names)) or set(names) != expected:
            raise ValueError('Archive member set differs from the verified manifest')
        info = zipped.getinfo(archive.member_path)
        if info.file_size != document.bytes:
            raise ValueError('Original member size differs from the source manifest')
        content = zipped.read(info)
    if hashlib.sha256(content).hexdigest() != document.sha256:
        raise ValueError('Original member SHA-256 mismatch')
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Match the existing archive restorer's exclusive-create behavior. Existing
    # evidence is never overwritten, including a concurrently restored file.
    with destination.open('xb') as stream:
        stream.write(content)
    _verify_original(destination, document)
    return 'restored'


def restore_family(repository: Path, family: str, cache_directory: Path) -> dict:
    if Path(family).name != family or any(char in family for char in '/\\:'):
        raise ValueError('Family must be a single packet directory name')
    directory = repository / 'data/source_packets' / family
    packet = load_source_packet(directory)
    results = []
    for document in packet.manifest.documents:
        destination = directory / document.local_path
        if destination.exists() or destination.is_symlink():
            _verify_original(destination, document)
            status = 'already_verified'
        else:
            parsed = urlsplit(str(document.archive.release_url))
            parts = parsed.path.strip('/').split('/')
            if (parsed.scheme != 'https' or parsed.hostname != 'github.com'
                    or len(parts) != 5 or parts[2:4] != ['releases', 'tag']
                    or parts[4] != document.archive.release_tag):
                raise ValueError('Release URL and tag must identify the same GitHub release')
            repository_name = '/'.join(parts[:2])
            cache_directory.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=family + '-', dir=cache_directory) as temporary:
                assets = Path(temporary)
                subprocess.run([
                    'gh', 'release', 'download', document.archive.release_tag,
                    '--repo', repository_name, '--dir', str(assets),
                    '--pattern', 'evidence_manifest.json', '--pattern', document.archive.asset_name,
                ], check=True)
                status = restore_document(document, assets, destination)
        results.append({'source_id': document.source_id, 'status': status,
                        'path': str(destination.resolve()), 'sha256': document.sha256})
    return {'family': family, 'documents': results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, default=ROOT)
    parser.add_argument('--family', action='append', required=True)
    parser.add_argument('--cache-dir', type=Path, required=True,
                        help='Temporary archive location; use D: locally or RUNNER_TEMP in CI')
    args = parser.parse_args()
    results = [restore_family(args.repository.resolve(), family, args.cache_dir)
               for family in args.family]
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

