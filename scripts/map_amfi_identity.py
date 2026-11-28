"""Exact family matching; never promote ambiguous matches to validated identities."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

def clean(value):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKC", value).casefold()).split())

def family(name):
    name = clean(name)
    # Strip only recognized trailing plan/option descriptors.
    return re.sub(r"\s+(?:(?:direct|regular)(?: plan)?(?: growth(?: option)?| idcw(?: option)?(?: payout| reinvestment)?| dividend(?: payout| reinvestment)?)?|growth(?: option)?|idcw(?: option)?(?: payout| reinvestment)?|dividend(?: payout| reinvestment)?)$", "", name)

def catalog(text):
    rows = {}
    amc = ""
    for line in text.splitlines():
        parts = [x.strip() for x in line.split(";")]
        if len(parts) == 1 and "mutual fund" in line.casefold():
            amc = clean(line)
        if len(parts) < 6 or not parts[0].isdigit() or amc != "hsbc mutual fund":
            continue
        code, isin1, isin2, name = parts[:4]
        key = family(name)
        rows.setdefault(key, {})[code] = {"amfiCode": code, "name": name,
            "isins": sorted({i for i in (isin1, isin2) if re.fullmatch(r"IN[A-Z0-9]{10}", i)}),
            "plan": "direct" if re.search(r"\bdirect\b", clean(name)) else "regular" if re.search(r"\bregular\b", clean(name)) else None,
            "option": "growth" if re.search(r"\bgrowth\b", clean(name)) else "idcw" if re.search(r"\b(?:idcw|dividend)\b", clean(name)) else None}
    return rows

def equivalent_family(key):
    return re.sub(r"\b(?:fund of funds|fof)\b", "fof", key)

def map_sections(sections, nav_text):
    rows = catalog(nav_text)
    results = []
    for name in sorted({s["name"] for s in sections["sections"]}):
        key = family(name)
        variants = list(rows.get(key, {}).values())
        status = "exact_family_candidate" if variants else "unmatched"
        if not variants:
            matches = [k for k in rows if equivalent_family(k) == equivalent_family(key)]
            if len(matches) == 1:
                variants = list(rows[matches[0]].values())
                status = "abbreviation_family_candidate"
        results.append({"schemeName": name, "familyKey": key,
            "status": status,
            "variants": sorted(variants, key=lambda v: v["amfiCode"]),
            "scope": "scheme_family", "validated": False})
    return {"schema": 1, "documentSha256": sections["documentSha256"], "mappings": results,
            "coverage": {"families": len(results), "matched": sum(bool(r["variants"]) for r in results),
                         "unmatched": sum(not r["variants"] for r in results), "catalogFamilies": len(rows)}}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("sections", "nav", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    result = map_sections(json.loads(a.sections.read_text()), a.nav.read_text(encoding="utf-8-sig"))
    a.output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result["coverage"], indent=2))
