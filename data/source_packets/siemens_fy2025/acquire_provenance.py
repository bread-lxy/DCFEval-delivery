"""Preserve publication-date and issuer-index evidence alongside the PDFs."""
from pathlib import Path
import json
import hashlib
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ('siemens_reports_index', 'Siemens annual reports index', 'https://www.siemens.com/en-us/company/investor-relations/annual-reports/'),
    ('siemens_results_index', 'Siemens financial results index', 'https://www.siemens.com/en-us/company/investor-relations/financial-results/'),
    ('eqs_issuer_report_dates', 'Siemens issuer annual-report distribution dates at EQS', 'https://www.eqs-news.com/company/siemens-ag/reports/5b71005f-ea7c-11e8-902f-2c44fd856d8c'),
]

if __name__ == '__main__':
    manifest_path = ROOT / 'source_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for source_id, title, url in SOURCES:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        path = ROOT / 'sources' / (source_id + '.html')
        path.write_bytes(response.content)
        text = BeautifulSoup(response.content, 'html.parser').get_text('\n', strip=True)
        path.with_suffix('.txt').write_text(text, encoding='utf-8')
        manifest = [entry for entry in manifest if entry['source_id'] != source_id]
        manifest.append(dict(source_id=source_id, title=title, url=url,
            retrieved_utc=datetime.now(timezone.utc).isoformat(), final_url=response.url,
            local_file=str(path.relative_to(ROOT)), bytes=len(response.content),
            sha256=hashlib.sha256(response.content).hexdigest(),
            redistribution='Public web page; no open redistribution licence established. Saved locally as provenance evidence.'))
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(source_id, len(response.content), flush=True)
