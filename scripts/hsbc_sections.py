"""Index scheme sections from PDF evidence without inventing financial values."""
import argparse
import json
import re
from pathlib import Path

# Reference document printed page ranges; physical offset must be verified.
SCHEME = re.compile(r"^HSBC\s+.+?\s+(?:Fund(?:\s+of\s+Funds)?|ETF|FoF)$", re.I)

def index_document(raw):
    sections = []
    unassigned = []
    current = None
    for page in raw["pages"]:
        # Only heading-like lines near the top; ambiguous headings remain unassigned.
        candidates = set()
        for block in page["blocks"]:
            if block["bbox"][1] > page["height"] * .25:
                continue
            for line in block["text"].splitlines():
                line = " ".join(line.split())
                if SCHEME.fullmatch(line):
                    candidates.add(line)
        if len(candidates) > 1:
            current = None
        elif len(candidates) == 1:
            name = next(iter(candidates))
            if current is None or current["name"].casefold() != name.casefold():
                current = {"name": name, "pages": [], "status": "candidate"}
                sections.append(current)
        evidence = {"page": page["page"], "headingCandidates": sorted(candidates),
                    "blocks": page["blocks"], "tables": page["tables"]}
        if current is not None and len(candidates) == 1:
            current["pages"].append(evidence)
        else:
            unassigned.append(evidence)
    return {"schema": 1, "documentSha256": raw["sha256"], "sections": sections,
            "unassigned": unassigned, "coverage": {
                "candidateSections": len(sections),
                "assignedPages": sum(len(s["pages"]) for s in sections),
                "unassignedPages": len(unassigned),
                "totalPages": len(raw["pages"])}}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = index_document(json.loads(args.raw.read_text()))
    args.output.write_text(json.dumps(result, ensure_ascii=False))
    print(json.dumps(result["coverage"], indent=2))
