"""Evidence index: candidates are not validated financial metrics."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PAIR = re.compile(r"^(.{1,150}?)\s*[:：]\s*(\S.*)$")
NUMBER = re.compile(r"^([+-]?(?:\d[\d,]*)(?:\.\d+)?)\s*(%|bps|years?|days?|months?|crores?|lakhs?)?$", re.I)

def index(raw, sections):
    owners = {}
    for section in sections["sections"]:
        for page in section["pages"]:
            owners.setdefault(page["page"], set()).add(section["name"])
    observations = []
    def add(page, kind, location, text, label=None, box=None):
        source = {"documentSha256": raw["sha256"], "page": page, "location": location, "bbox": box}
        key = hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
        match = NUMBER.fullmatch(text.strip()) if isinstance(text, str) else None
        names = sorted(owners.get(page, set()))
        observations.append({"id": key, "kind": kind, "schemeCandidates": names,
            "originalLabel": label, "originalText": text, "numericText": match[1] if match else None,
            "unitCandidate": match[2] if match else None, "source": source,
            "status": "unmapped"})
    for p in raw["pages"]:
        page = p["page"]
        for b in p["blocks"]:
            for i, line in enumerate(b["text"].splitlines()):
                pair = PAIR.fullmatch(line.strip())
                add(page, "key_value_candidate" if pair else "text_line",
                    ["block", b["block"], i], line, pair[1] if pair else None, b["bbox"])
                if pair:
                    add(page, "value_candidate", ["block", b["block"], i, "value"], pair[2], pair[1], b["bbox"])
        for t, table in enumerate(p["tables"]):
            for row, cells in enumerate(table["cells"]):
                for col, cell in enumerate(cells):
                    add(page, "table_cell", ["table", t, row, col], cell, box=table["bbox"])
    return {"schema": 1, "observations": observations, "coverage": {
        "observations": len(observations),
        "tableCells": sum(o["kind"] == "table_cell" for o in observations),
        "valueCandidates": sum(o["kind"] == "value_candidate" for o in observations),
        "unassigned": sum(not o["schemeCandidates"] for o in observations)}}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("raw", "sections", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    result = index(json.loads(a.raw.read_text()), json.loads(a.sections.read_text()))
    a.output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result["coverage"], indent=2))
