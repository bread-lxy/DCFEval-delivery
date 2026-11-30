"""Verify every committed source packet against its manifest."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PACKETS = ROOT / "data" / "source_packets"
def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
def rows(manifest: object) -> list[dict]:
    if isinstance(manifest, list):
        return manifest
    if isinstance(manifest, dict) and isinstance(manifest.get("documents"), list):
        output: list[dict] = []
        for item in manifest["documents"]:
            files = item.get("files")
            output.extend(files if isinstance(files, list) else [item])
        return output
    if isinstance(manifest, dict) and isinstance(manifest.get("sources"), list):
        return manifest["sources"]
    if isinstance(manifest, dict) and isinstance(manifest.get("documents"), dict):
        return list(manifest["documents"].values())
    raise ValueError("Unsupported source manifest shape")
def local_path(row: dict) -> str | None:
    value = row.get("local_path", row.get("local_file"))
    if not isinstance(value, str) or not value:
        return None
    return value.replace("\\", "/")
def main() -> None:
    checked = 0
    packets = [path for path in PACKETS.iterdir() if path.is_dir()]
    for packet in sorted(packets):
        manifest_path = packet / "source_manifest.json"
        if not manifest_path.is_file():
            raise SystemExit(f"Missing manifest: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_rows = [row for row in rows(manifest) if local_path(row) is not None]
        if not manifest_rows:
            raise SystemExit(f"Manifest has no saved source rows: {manifest_path}")
        for row in manifest_rows:
            relative = local_path(row)
            assert relative is not None
            source = (packet / relative).resolve()
            if not source.is_relative_to(packet.resolve()):
                raise SystemExit(f"Source escapes packet: {source}")
            if not source.is_file():
                raise SystemExit(f"Missing source: {source}")
            expected = row.get("sha256")
            if not isinstance(expected, str) or digest(source) != expected:
                raise SystemExit(f"SHA-256 mismatch: {source}")
            checked += 1
    print(json.dumps({"packets": len(packets), "sources": checked}, ensure_ascii=False))
if __name__ == "__main__":
    main()
