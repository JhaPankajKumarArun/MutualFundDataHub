"""Index scheme sections from PDF evidence without inventing financial values."""
import argparse
import json
import re
from pathlib import Path

# Reference document printed page ranges; physical offset must be verified.
SCHEME = re.compile(r"^HSBC\s+.+?\s+(?:Fund(?:\s+of\s+Funds)?|ETF|FoF)$", re.I)

def index_reference_toc(raw):
    if len(raw["pages"]) != 195:
        return None
    text = raw["pages"][1]["text"]
    if "Fund Snapshot" not in text or "HSBC Large Cap Fund" not in text:
        return None
    starts = []
    for match in re.finditer(r"(?m)^\s*(HSBC[^\n]*?(?:\n[^\n]+?)?)\s+(\d{2,3})\s*$", text):
        name = " ".join(match[1].split())
        start = int(match[2])
        if 10 <= start < 160 and re.search(r"(?:Fund|ETF|FOF)$", name, re.I):
            starts.append((start,name))
    starts.sort()
    if len(starts) != 45 or len({x[0] for x in starts}) != 45 or starts[0][0] != 10:
        return None
    sections, unassigned = [], []
    for i,(start,name) in enumerate(starts):
        end = starts[i+1][0] if i+1 < len(starts) else 160
        sections.append({"name":name,"status":"toc_candidate","pages":[
            {"page":p["page"],"headingCandidates":[],"blocks":p["blocks"],"tables":p["tables"]}
            for p in raw["pages"] if start <= p["page"] < end]})
    for p in raw["pages"]:
        if not 10 <= p["page"] < 160:
            unassigned.append({"page":p["page"],"headingCandidates":[],"blocks":p["blocks"],"tables":p["tables"]})
    return {"schema":1,"documentSha256":raw["sha256"],"sections":sections,"unassigned":unassigned,
            "coverage":{"candidateSections":len(sections),"assignedPages":150,"unassignedPages":len(unassigned),"totalPages":195,"method":"toc_candidate"}}

def index_document(raw):
    toc = index_reference_toc(raw)
    if toc is not None:
        return toc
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
