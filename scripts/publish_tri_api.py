"""Publish validated TRI snapshots only with redistribution permission."""
import json
import math
import os
from datetime import date
from pathlib import Path

root = Path("data/benchmarks")
dest = Path("_site/api/tri")
dest.mkdir(parents=True, exist_ok=True)
# Never publish stale build artifacts when permission is absent.
for p in dest.glob("*.json"):
    p.unlink()
allowed = os.environ.get("TRI_REDISTRIBUTION_ALLOWED") == "true"
def write(name, obj):
    (dest / name).write_text(json.dumps(obj, allow_nan=False, separators=(",", ":"))+"\n")
def valid_date(v):
    return isinstance(v,str) and date.fromisoformat(v).isoformat()==v
def valid_value(v):
    return type(v) in (float,int) and math.isfinite(v) and v>0
source = "NSE Indices gross TRI"
status = {"schema":1,"available":False,"reason":"redistribution_not_enabled" if not allowed else "snapshot_unavailable","historical":[]}
latest = {}
if allowed:
    p = root / "latest.json"
    if p.is_file():
        obj = json.loads(p.read_text())
        assert obj["source"] == source and obj["series"] == "TRI"
        seen = set()
        for row in obj["indices"]:
            assert row["id"] not in seen
            seen.add(row["id"])
            assert row["status"] in ("validated","retained","unavailable")
            if row["status"] == "unavailable":
                assert row["date"] is None and row["tri"] is None
            else:
                assert valid_date(row["date"]) and valid_value(row["tri"])
        latest = obj
    for id in ("nifty50","nifty500","midcap150","smallcap250"):
        p = root / (id+".json")
        if not p.is_file(): continue
        obj = json.loads(p.read_text())
        assert obj["source"]==source and obj["series"]=="TRI" and obj["id"]==id
        dates = [r[0] for r in obj["rows"]]
        assert dates and dates==sorted(set(dates))
        assert all(valid_date(d) and valid_value(v) for d,v in obj["rows"])
        write(id+".json",dict(obj,schema=1))
        status["historical"].append(id)
names = {
    "nifty50": "NIFTY 50",
    "nifty500": "NIFTY 500",
    "midcap150": "NIFTY MIDCAP 150",
    "smallcap250": "NIFTY SMALLCAP 250",
}
indices = {row["id"]: row for row in latest.get("indices", [])}
historical_count = 0
for id in status["historical"]:
    obj = json.loads((dest / (id + ".json")).read_text())
    day, value = obj["rows"][-1]
    previous_date = indices.get(id, {}).get("date")
    if previous_date is None or day >= previous_date:
        indices[id] = {
            "id": id, "name": names[id], "date": day, "tri": value,
            "status": "validated",
        }
        historical_count += 1
available_count = sum(row["status"] != "unavailable" for row in indices.values())
if available_count:
    status.update(available=True, reason=None)
    if historical_count:
        status["snapshotSource"] = (
            "historical" if historical_count == available_count else "mixed"
        )
        latest["snapshotSource"] = status["snapshotSource"]
    write("latest.json", dict(
        latest, schema=1, source=source, series="TRI",
        indices=list(indices.values()), available=True,
    ))
write("status.json", status)
if not status["available"]:
    write("latest.json",{"schema":1,"source":source,"series":"TRI","indices":[],"available":False,"reason":status["reason"]})
