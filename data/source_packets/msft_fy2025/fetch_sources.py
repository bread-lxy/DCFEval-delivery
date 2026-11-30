"""Download Microsoft primary-source documents without changing source bytes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ("msft_ar2025", "Microsoft 2025 Annual Report", "https://www.microsoft.com/investor/reports/ar25/", "msft_ar2025.html"),
    ("msft_ar2024", "Microsoft 2024 Annual Report", "https://www.microsoft.com/investor/reports/ar24/", "msft_ar2024.html"),
    ("msft_2025_10k_pdf", "Microsoft Form 10-K, filed July 30 2025", "https://microsoft.gcs-web.com/static-files/9640e86d-a99f-4502-934d-1d3c883fa786", "msft_fy2025_10k.pdf"),
    ("sec_2025_filing_index", "EDGAR filing index, accession 0000950170-25-100235", "https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/0000950170-25-100235-index.htm", "sec_2025_filing_index.html"),
    ("msft_2025_10k_docx", "Microsoft 2025 Form 10-K, company download", "https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/MSFT_FY25q4_10K", "msft_fy2025_10k.docx"),
    ("msft_ar2025_download_center", "Microsoft 2025 Annual Report Download Center", "https://www.microsoft.com/investor/reports/ar25/download-center/index.html", "msft_ar2025_download_center.html"),
]


def fetch(item):
    identity, title, url, filename = item
    record = dict(source_id=identity, title=title, requested_url=url,
                  retrieved_utc=datetime.now(timezone.utc).isoformat())
    try:
        response = requests.get(url, timeout=60, headers={"User-Agent": "DCF benchmark research source verification"})
        record.update(http_status=response.status_code, resolved_url=response.url,
                      content_type=response.headers.get("Content-Type"))
        response.raise_for_status()
        if filename.endswith(".pdf") and not response.content.startswith(b"%PDF"):
            raise ValueError("Expected a PDF document")
        path = ROOT / "sources" / filename
        if path.exists() and path.read_bytes() != response.content:
            raise ValueError("Source bytes differ from an existing saved snapshot")
        path.write_bytes(response.content)
        record.update(status="saved", local_path=path.relative_to(ROOT).as_posix(),
                      bytes=len(response.content), sha256=hashlib.sha256(response.content).hexdigest())
    except Exception as error:
        record.update(status="not_saved", error_type=type(error).__name__, error=str(error))
    return record


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(fetch, SOURCES))
    (ROOT / "source_manifest.json").write_text(json.dumps({"sources": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps([{k: v for k, v in result.items() if k not in ("requested_url", "resolved_url")} for result in results], ensure_ascii=False, indent=2))
