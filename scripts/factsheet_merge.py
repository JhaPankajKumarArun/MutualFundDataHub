"""Conservative field-level merge for same-period factsheet evidence."""
import re

def merge_candidates(rows):
    if not rows:
        return None
    latest=max(r["verifiedAsOf"] for r in rows)
    rows=[r for r in rows if r["verifiedAsOf"]==latest]
    normalize=lambda s: re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
    benchmarks={normalize(r["name"]):r["name"] for r in rows if r.get("name")}
    if len(benchmarks)>1:
        benchmark=None
    else:
        benchmark=next(iter(benchmarks.values()),None)
    chosen=dict(max(rows,key=lambda r:len(r["metrics"])))
    chosen["name"]=benchmark
    metrics={}
    provenance={}
    conflicts=set()
    for row in rows:
        for key,value in row["metrics"].items():
            if key in metrics and metrics[key]!=value:
                conflicts.add(key)
            else:
                metrics[key]=value
                provenance.setdefault(key,set()).add(row["source"])
    for key in conflicts:
        metrics.pop(key,None)
        provenance.pop(key,None)
    chosen["metrics"]=metrics
    chosen["metricSources"]={k:sorted(v) for k,v in provenance.items()}
    chosen["conflictingMetrics"]=sorted(conflicts)
    return chosen
