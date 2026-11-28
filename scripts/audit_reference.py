"""Reconcile extracted evidence; never equate raw coverage with financial completeness."""
import argparse
import json
from collections import Counter
from pathlib import Path

def audit(raw, sections, normalized, identities):
    expected = Counter()
    actual = Counter()
    for p in raw["pages"]:
        for b in p["blocks"]:
            for i, _ in enumerate(b["text"].splitlines()):
                expected[(p["page"], "block", b["block"], i)] += 1
        for t, table in enumerate(p["tables"]):
            for row, cells in enumerate(table["cells"]):
                for col, _ in enumerate(cells):
                    expected[(p["page"], "table", t, row, col)] += 1
    statuses = Counter()
    issues = Counter()
    for o in normalized["observations"]:
        statuses[o["status"]] += 1
        issues.update(o.get("normalizationIssues", []))
        if o["kind"] in ("text_line", "key_value_candidate", "table_cell"):
            s = o["source"]
            actual[(s["page"], *s["location"])] += 1
    missing = expected - actual
    extra = actual - expected
    blockers = ["Independent source field inventory not reconciled",
                "Chart and image data not validated",
                "Semantic table interpretation not validated"]
    if missing or extra:
        blockers.append("Evidence index mismatch")
    if sections["coverage"]["unassignedPages"]:
        blockers.append("Unassigned pages require classification")
    if identities["coverage"]["unmatched"]:
        blockers.append("Unmatched scheme identities")
    return {"schema": 1, "documentSha256": raw["sha256"],
            "expectedEvidence": sum(expected.values()), "indexedEvidence": sum(actual.values()),
            "missingEvidence": [list(k) for k in missing.elements()],
            "extraEvidence": [list(k) for k in extra.elements()],
            "statuses": dict(statuses), "normalizationIssues": dict(issues),
            "visualReviewPages": [p["page"] for p in raw["pages"] if p["requiresVisualReview"]],
            "tableErrorPages": [p["page"] for p in raw["pages"] if p["errors"]],
            "unassignedPages": [p["page"] for p in sections["unassigned"]],
            "financialCompleteness": None, "publicationReady": False, "blockers": blockers}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("raw", "sections", "normalized", "identities", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    result = audit(*(json.loads(getattr(a, name).read_text()) for name in ("raw", "sections", "normalized", "identities")))
    a.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result["missingEvidence"] or result["extraEvidence"]:
        raise SystemExit("Evidence reconciliation failed")
