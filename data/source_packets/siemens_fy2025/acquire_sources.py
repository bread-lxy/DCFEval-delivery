"""Download official Siemens source documents and record immutable identities."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import requests
import fitz

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ('siemens_2025_cfs', 'Siemens Consolidated Financial Statements FY2025', 'https://assets.ctfassets.net/17si5cpawjzf/2oGG6KsNz8dVPLHJsqeHoN/c8297337d92d62c5206e3c3144c6f9eb/consolidated_financial_statement.pdf'),
    ('siemens_2025_management', 'Siemens Combined Management Report FY2025', 'https://assets.ctfassets.net/17si5cpawjzf/7fsL7b4fVwzepgl02GEs8m/cc249e081d481e962a3d3da2c5911980/combined_management_report.pdf'),
    ('siemens_2024_annual', 'Siemens Report 2024', 'https://assets.new.siemens.com/siemens/assets/api/uuid:344347ec-a1bd-44cb-aaaa-711d1b3ec1b8/Siemens-Annual-Report-2024.pdf'),
    ('siemens_2025_results_release', 'Siemens FY2025 results press release, November 13 2025', 'https://assets.new.siemens.com/siemens/assets/api/uuid:4f2a7444-211a-4f8c-b01c-16f4e4cbe3b9/251113-press-release-en.pdf'),
]


def main():
    directory = ROOT / 'sources'
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = ROOT / 'source_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else []
    for source_id, title, url in SOURCES:
        prior = next((entry for entry in manifest if entry['source_id'] == source_id), {})
        path = directory / (source_id + '.pdf')
        response = requests.get(url, timeout=90)
        response.raise_for_status()
        content = response.content
        if not content.startswith(b'%PDF'):
            raise ValueError('Not a PDF: ' + url)
        if path.exists() and path.read_bytes() != content:
            raise ValueError('Existing source differs; preserve both versions explicitly')
        path.write_bytes(content)
        with fitz.open(path) as document:
            pages = [{'pdf_page': index + 1, 'text': page.get_text(sort=True)}
                     for index, page in enumerate(document)]
            metadata = document.metadata
        (directory / (source_id + '.pages.json')).write_text(
            json.dumps(pages, ensure_ascii=False, indent=2), encoding='utf-8')
        manifest = [entry for entry in manifest if entry['source_id'] != source_id]
        manifest.append(dict(source_id=source_id, title=title, url=url,
            discovery_page='https://www.siemens.com/en-us/company/investor-relations/annual-reports/'
                if 'release' not in source_id else 'https://www.siemens.com/en-us/company/investor-relations/financial-results/',
            retrieved_utc=datetime.now(timezone.utc).isoformat(), final_url=response.url,
            local_file=str(path.relative_to(ROOT)), bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(), pdf_pages=len(pages), pdf_metadata=metadata,
            redistribution='Official public download; no open redistribution licence established. Originals retained for local verification only.'))
        for key in ['publication_evidence', 'authorization_for_issue']:
            if key in prior:
                manifest[-1][key] = prior[key]
        print(source_id, len(content), len(pages), flush=True)
        (ROOT / 'source_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
