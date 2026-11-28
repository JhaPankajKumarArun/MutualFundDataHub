"""Conservative field-level merge for same-period factsheet evidence."""
import re

def merge_candidates(rows):
    if not rows:
        return None
    latest=max(r["verifiedAsOf"] for r in rows)
    rows=[r for r in rows if r["verifiedAsOf"]==latest]
    normalize=lambda s: re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
    benchmarks={normalize(r["name"]):r["name"] for r in rows if r.get("name")}
    if len(benchmarks)>1 or any(r.get("benchmarkStatus")=="conflicting" for r in rows):
        benchmark=None
    else:
        benchmark=next(iter(benchmarks.values()),None)
    chosen=dict(max(rows,key=lambda r:len(r["metrics"])))
    chosen["name"]=benchmark
    chosen["benchmarkStatus"]="conflicting" if len(benchmarks)>1 or any(r.get("benchmarkStatus")=="conflicting" for r in rows) else "validated" if benchmark else "missing"
    metrics={}
    provenance={}
    conflicts={k for row in rows for k in row.get("conflictingMetrics",[])}
    pages={}
    for row in rows:
        for key,value in row["metrics"].items():
            if key in metrics and metrics[key]!=value:
                conflicts.add(key)
            else:
                metrics[key]=value
                provenance.setdefault(key,set()).update(row.get("metricSources",{}).get(key,[row["source"]]))
                for p in row.get("metricPages",{}).get(key,[]):
                    pages.setdefault(key,set()).add((p["source"],p["page"]))
    for key in conflicts:
        metrics.pop(key,None)
        provenance.pop(key,None)
    chosen["metricPages"]={k:[{"source":u,"page":p} for u,p in sorted(v)] for k,v in pages.items() if k in metrics}
    chosen["metrics"]=metrics
    chosen["metricSources"]={k:sorted(v) for k,v in provenance.items()}
    chosen["conflictingMetrics"]=sorted(conflicts)
    return chosen
