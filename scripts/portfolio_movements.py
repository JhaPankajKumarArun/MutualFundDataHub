"""Compare validated complete holdings snapshots; do not infer executed trades."""
from decimal import Decimal
from datetime import date
import argparse
import json
from pathlib import Path

def compare(old, new, actions):
    if old["schemeId"] != new["schemeId"]:
        raise ValueError("Scheme mismatch")
    if date.fromisoformat(old["reportingDate"]) >= date.fromisoformat(new["reportingDate"]):
        raise ValueError("Invalid reporting period")
    def index(snapshot):
        if snapshot.get("complete") is not True or snapshot.get("validated") is not True:
            raise ValueError("Complete validated holdings required")
        rows = {}
        for row in snapshot["holdings"]:
            key = row["isin"]
            if not key or key in rows or row.get("status") != "validated":
                raise ValueError("Invalid or duplicate security identity")
            rows[key] = row
        return rows
    a,b = index(old),index(new)
    result = []
    for isin in sorted(a.keys() | b.keys()):
        x,y = a.get(isin),b.get(isin)
        def val(row, field):
            return Decimal(0) if row is None else Decimal(str(row[field])) if row.get(field) is not None else None
        q1,q2 = val(x,"quantity"),val(y,"quantity")
        w1,w2 = val(x,"weight"),val(y,"weight")
        action = actions.get(isin,{})
        adjusted = None
        if action.get("verified") is True and action.get("from") == old["reportingDate"] and action.get("to") == new["reportingDate"] and q1 is not None and q2 is not None:
            factor = Decimal(str(action["quantityFactor"]))
            if factor <= 0 or not factor.is_finite():
                raise ValueError("Invalid corporate action factor")
            adjusted = q2-q1*factor
        result.append({"isin":isin,"presence":"added" if x is None else "exited" if y is None else "retained",
            "quantityChange":str(q2-q1) if q1 is not None and q2 is not None else None,
            "weightChangePercentagePoints":str(w2-w1) if w1 is not None and w2 is not None else None,
            "adjustedQuantityChange":str(adjusted) if adjusted is not None else None,
            "corporateActionEvidence":action if adjusted is not None else None,
            "executedTradeInference":False})
    return {"schemeId":old["schemeId"],"from":old["reportingDate"],"to":new["reportingDate"],"movements":result}

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    for name in ("old","new","actions"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(compare(*(json.loads(getattr(a,n).read_text()) for n in ("old","new","actions"))),indent=2))
