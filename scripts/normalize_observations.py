"""Normalize candidates without asserting source validation."""
import argparse
import json
import re
from decimal import Decimal, InvalidOperation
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

def normalize(o):
    result = dict(o)
    label = " ".join((o.get("originalLabel") or "").casefold().split())
    field = REGISTRY.get(label)
    result["canonicalField"] = field[0] if field else None
    result["normalizedValue"] = None
    result["normalizedUnit"] = None
    result["normalizationIssues"] = []
    if o.get("kind") != "value_candidate" or not field:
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
    observations = [normalize(o) for o in data["observations"]]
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
