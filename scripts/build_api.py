"""Build versioned static public API from validated catalog."""
import json
from pathlib import Path
import shutil
from build_amc_registry import build as build_amc_registry

def build(source=Path("data/factsheets"), target=Path("_site/api/v1")):
    catalog=json.loads((source/"fund-intelligence.json").read_text())
    if catalog.get("schema") != 1 or not isinstance(catalog.get("schemes"),dict):
        raise ValueError("Unsupported catalog")
    target.mkdir(parents=True,exist_ok=True)
    funds=target/"funds"
    funds.mkdir(exist_ok=True)
    index=[]
    for code, fund in sorted(catalog["schemes"].items()):
        if not code.isascii() or not code.isdigit():
            raise ValueError("Invalid AMFI code")
        date=fund["latestReportingDate"]
        latest=fund["snapshots"][date]
        payload={"schema":1,"amfiCode":code,**fund,"latest":latest}
        (funds/(code+".json")).write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False)+"\n")
        index.append({"amfiCode":code,"amc":fund["amc"],"latestReportingDate":date,"metricCount":len(latest.get("metrics",{}))})
    (target/"index.json").write_text(json.dumps({"schema":1,"funds":index})+"\n")
    for name in ("coverage.json","fund-intelligence.json","benchmarks.json"):
        shutil.copyfile(source/name,target/name)
    (target/"amcs.json").write_text(json.dumps(build_amc_registry(json.loads((source/"coverage.json").read_text())),indent=2)+"\n")
    holdings_source=source.parent/"disclosures.json"
    holdings=target/"holdings"
    holdings.mkdir(exist_ok=True)
    rows=json.loads(holdings_source.read_text()).get("rows",[]) if holdings_source.exists() else []
    records={}
    for row in rows:
        code=str(row.get("code",""))
        if not code.isascii() or not code.isdigit():
            continue
        if code not in records or row["date"]>records[code]["date"]:
            records[code]=row
    for code,row in records.items():
        (holdings/(code+".json")).write_text(json.dumps({"schema":1,**row},allow_nan=False)+"\n")
    (holdings/"catalog.json").write_text(json.dumps({"schema":1,"rows":list(records.values())},allow_nan=False)+"\n")
    (holdings/"index.json").write_text(json.dumps({"schema":1,"funds":[{"amfiCode":code,"scheme":row["scheme"],"asOf":row["date"]} for code,row in sorted(records.items())]})+"\n")
    (holdings/"coverage.json").write_text(json.dumps({"schema":1,"availableCodes":len(records),"status":"available" if records else "no_authorized_data"})+"\n")
    (target.parent.parent/".nojekyll").touch()

if __name__=="__main__":
    build()
