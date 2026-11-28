"""Build versioned static public API from validated catalog."""
import json
from pathlib import Path
import shutil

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
    (target.parent.parent/".nojekyll").touch()

if __name__=="__main__":
    build()
