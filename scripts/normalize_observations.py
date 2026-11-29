"""Normalize candidates without asserting source validation."""
import argparse
import json
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime
from pathlib import Path

REGISTRY = {
    "alpha": ("alpha", None),
    "beta": ("beta", None),
    "sharpe ratio": ("sharpeRatio", None),
    "standard deviation": ("standardDeviation", "%"),
    "tracking error": ("trackingError", "%"),
    "tracking difference": ("trackingDifference", "%"),
    "yield to maturity": ("yieldToMaturity", "%"),
    "average maturity": ("averageMaturity", "years"),
    "modified duration": ("modifiedDuration", "years"),
    "macaulay duration": ("macaulayDuration", "years"),
    "aum": ("aum", "INR"),
    "average aum": ("averageAum", "INR"),
    "direct ter": ("directTER", "%"),
    "regular ter": ("regularTER", "%"),
    "portfolio turnover ratio": ("portfolioTurnover", None),
}
UNITS = {"%": ("%", 1), "bps": ("%", Decimal("0.01")),
         "year": ("years", 1), "years": ("years", 1),
         "month": ("months", 1), "months": ("months", 1),
         "day": ("days", 1), "days": ("days", 1),
         "crore": ("INR", 10000000), "crores": ("INR", 10000000),
         "lakh": ("INR", 100000), "lakhs": ("INR", 100000)}

ALIASES = {
    "annualised standard deviation": "standard deviation",
    "annualized standard deviation": "standard deviation",
    "portfolio turnover": "portfolio turnover ratio",
    "ytm": "yield to maturity",
    "sharpe": "sharpe ratio",
}
def canonical_label(value):
    label = " ".join((value or "").casefold().split()).rstrip(":").strip()
    label = re.sub(r"\s*[\(\[]\s*(?:%|years?|annualised|annualized)\s*[\)\]]\s*$", "", label)
    return ALIASES.get(label, label)

TEXT_FIELDS = {
    "inception date": "inceptionDate",
    "date of inception / allotment": "inceptionDate",
    "benchmark name": "benchmark",
    "type of scheme": "schemeType",
    "exit load": "exitLoad",
}
def normalize(o):
    result = dict(o)
    label = canonical_label(o.get("originalLabel"))
    field = REGISTRY.get(label)
    text_field = TEXT_FIELDS.get(label.rstrip(":").strip())
    result["canonicalField"] = field[0] if field else None
    result["normalizedValue"] = None
    result["normalizedUnit"] = None
    result["normalizationIssues"] = []
    if text_field and o.get("kind") == "value_candidate" and len(o.get("schemeCandidates", [])) == 1:
        value = " ".join((o.get("originalText") or "").split())
        result["canonicalField"] = text_field
        if text_field == "inceptionDate":
            parsed = None
            for fmt in ("%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y"):
                try:
                    parsed = datetime.strptime(value, fmt).date().isoformat()
                    break
                except ValueError:
                    pass
            if parsed:
                result["normalizedValue"] = parsed
                result["status"] = "normalized_candidate"
            else:
                result["normalizationIssues"].append("date_unresolved")
        elif value:
            # Text may be a partial line; retain as a candidate, not a complete disclosure.
            result["normalizedValue"] = value
            result["status"] = "normalized_candidate"
            result["normalizationIssues"].append("text_completeness_unverified")
        return result
    if o.get("kind") not in ("value_candidate", "table_cell") or not field:
        return result
    value = o.get("numericText")
    unit = (o.get("unitCandidate") or "").casefold()
    if value is None:
        result["normalizationIssues"].append("numeric_value_unresolved")
        return result
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?", value):
        result["normalizationIssues"].append("invalid_number_format")
        return result
    try:
        number = Decimal(value.replace(",", ""))
    except InvalidOperation:
        result["normalizationIssues"].append("invalid_number")
        return result
    # Explicit label units are evidence, not defaults inferred from the metric.
    label_unit_match = re.search(r"[\(\[]\s*(%|years?)\s*[\)\]]\s*:?\s*$", (o.get("originalLabel") or "").casefold())
    label_unit = label_unit_match.group(1) if label_unit_match else ""
    if label_unit and unit and UNITS.get(label_unit) != UNITS.get(unit):
        result["normalizationIssues"].append("conflicting_explicit_units")
        return result
    unit = unit or label_unit
    if unit and unit not in UNITS:
        result["normalizationIssues"].append("unknown_unit")
        return result
    canonical, multiplier = UNITS.get(unit, (None, 1))
    if field[1] != canonical:
        result["normalizationIssues"].append("unit_missing_or_incompatible")
        return result
    # Bare lakh/crore does not independently establish currency.
    if canonical == "INR":
        result["normalizationIssues"].append("currency_context_required")
        return result
    result["normalizedValue"] = str(number * multiplier)
    result["normalizedUnit"] = canonical
    result["status"] = "normalized_candidate"
    if len(o.get("schemeCandidates", [])) != 1:
        result["normalizationIssues"].append("scheme_unresolved")
    return result

def process(data):
    # Only associate a two-cell row with an exact recognized metric label.
    # Do not infer plan or period from ambiguous multi-column tables.
    rows = {}
    for o in data["observations"]:
        if o["kind"] == "table_cell":
            source = o["source"]
            loc = source["location"]
            rows.setdefault((source["page"], loc[1], loc[2]), []).append(o)
    labels = {}
    for cells in rows.values():
        cells.sort(key=lambda o: o["source"]["location"][3])
        nonempty = [o for o in cells if (o.get("originalText") or "").strip()]
        if len(nonempty) == 2:
            label, value = nonempty
            if canonical_label(label["originalText"]) in REGISTRY and value.get("numericText") is not None:
                labels[value["id"]] = label
    observations = []
    for o in data["observations"]:
        if o["id"] in labels:
            label = labels[o["id"]]
            o = dict(o, originalLabel=label["originalText"], labelSource=label["source"])
        observations.append(normalize(o))
    return {"schema": 1, "observations": observations, "coverage": {
        "total": len(observations),
        "recognized": sum(o["canonicalField"] is not None for o in observations),
        "normalizedCandidates": sum(o["status"] == "normalized_candidate" for o in observations),
        "withIssues": sum(bool(o["normalizationIssues"]) for o in observations)}}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = process(json.loads(a.input.read_text()))
    a.output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result["coverage"], indent=2))
