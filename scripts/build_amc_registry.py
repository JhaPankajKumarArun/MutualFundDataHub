"""Build a reconciled AMC registry without inventing source URLs."""
import json
from pathlib import Path
from factsheet_sources import SOURCES

def build(coverage):
    rows=[]
    results = {s["url"]:s["status"] for s in coverage.get("sources",[])}
    results.update({url:"discovered" for url in coverage.get("browserSources",[])})
    directory = {k.casefold():v for k,v in coverage.get("directorySources",{}).items()}
    for amc in coverage["amcUniverse"]:
        name=amc["name"]
        matches=[(key,url) for key,url in SOURCES.items()
                 if name.casefold()==key.casefold() or name.casefold().startswith(key.casefold()+" ")]
        matches.sort(key=lambda item:len(item[0]),reverse=True)
        source=matches[0][1] if matches else None
        official=directory.get(name.casefold())
        if official and (not source or results.get(official) == "discovered"):
            source=official
        rows.append({"name":name,"amfiCodes":amc["amfiCodes"],
                     "factsheetSource":source,
                     "sourceStatus":results.get(source,"configured_unverified") if source else "missing",
                     "latestReportingDate":amc.get("latestReportingDate"),
                     "currentCodes":amc.get("currentCodes"),
                     "codesWithMetrics":amc["codesWithMetrics"],
                     "catalogCodes":amc["catalogCodes"]})
    if len({r["name"] for r in rows})!=len(rows) or len(rows)!=coverage["amcCount"]:
        raise ValueError("AMC universe mismatch")
    return {"schema":1,"amcCount":len(rows),
            "configuredSources":sum(bool(r["factsheetSource"]) for r in rows),
            "amcsWithMetrics":sum(r["codesWithMetrics"]>0 for r in rows),
            "amcs":rows}

if __name__=="__main__":
    root=Path("data/factsheets")
    result=build(json.loads((root/"coverage.json").read_text()))
    (root/"amcs.json").write_text(json.dumps(result,indent=2)+"\n")
    print({k:v for k,v in result.items() if k!="amcs"})
    print("Missing sources:",[r["name"] for r in result["amcs"] if not r["factsheetSource"]])
