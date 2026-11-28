"""Process an explicit manifest of official documents; keep raw evidence local."""
import argparse
import hashlib
import json
import re
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from extract_document import extract
from hsbc_sections import index_document
from extract_observations import index
from normalize_observations import process
from map_amfi_identity import map_sections
from audit_reference import audit

VERSION = "1"
HOST = "www.assetmanagement.hsbc.co.in"

def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

def ingest(manifest, root, nav):
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for entry in manifest:
        url = entry["url"]
        reporting = date.fromisoformat(entry["reportingDate"]).isoformat()
        if urlparse(url).scheme != "https" or urlparse(url).hostname != HOST:
            raise ValueError("Unexpected source host")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / "source.pdf"
                with urlopen(url, timeout=90) as response:
                    if urlparse(response.geturl()).hostname != HOST or urlparse(response.geturl()).scheme != "https":
                        raise ValueError("Unexpected redirect")
                    payload = response.read(100_000_001)
                if len(payload) > 100_000_000 or not payload.startswith(b"%PDF"):
                    raise ValueError("Invalid or oversized PDF")
                digest = hashlib.sha256(payload).hexdigest()
                nav_digest = hashlib.sha256(nav.encode()).hexdigest()
                dest = root / reporting / digest / VERSION / nav_digest
                dest.mkdir(parents=True, exist_ok=True)
                if (dest / "complete.json").exists():
                    results.append({"date": reporting, "sha256": digest, "status": "cached"})
                    continue
                pdf.write_bytes(payload)
                raw = extract(pdf)
                sections = index_document(raw)
                observations = process(index(raw, sections))
                identities = map_sections(sections, nav)
                report = audit(raw, sections, observations, identities)
                for name, data in (("raw", raw), ("sections", sections), ("observations", observations), ("identities", identities), ("audit", report)):
                    write(dest / (name + ".json"), data)
                if report["missingEvidence"] or report["extraEvidence"]:
                    raise ValueError("Evidence reconciliation failed")
                write(dest / "complete.json", {"url": url, "reportingDate": reporting, "sha256": digest, "pipelineVersion": VERSION, "publicationReady": False})
                results.append({"date": reporting, "sha256": digest, "status": "processed"})
        except Exception as exc:
            results.append({"date": reporting, "status": "failed", "error": str(exc)})
    write(root / "ingestion-report.json", results)
    return results

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("manifest", "nav", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    results = ingest(json.loads(a.manifest.read_text()), a.output, a.nav.read_text(encoding="utf-8-sig"))
    print(json.dumps(results, indent=2))
    if any(r["status"] == "failed" for r in results):
        raise SystemExit(1)
