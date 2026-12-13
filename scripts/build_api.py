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
    expense_file = source/"expenses.json"
    expenses = json.loads(expense_file.read_text())["schemes"] if expense_file.exists() else {}
    expense_index = []
    expected_codes = set(catalog["schemes"]) | set(expenses)
    for old in funds.glob("*.json"):
        if old.stem.isdigit() and old.stem not in expected_codes:
            old.unlink()
    for code, record in expenses.items():
        if not code.isascii() or not code.isdigit() or not record["history"]:
            raise ValueError("Invalid expense record")
        date = max(record["history"])
        expense_index.append({"amfiCode":code,"amc":record["amc"],"asOf":date})
        if code not in catalog["schemes"]:
            payload = {"schema":1,"amfiCode":code,"amc":record["amc"],"isins":record["isins"],
                       "expenseHistory":record["history"],"snapshots":{},"latestReportingDate":None,"latest":None}
            (funds/(code+".json")).write_text(json.dumps(payload,allow_nan=False)+"\n")
    (target/"expenses-index.json").write_text(json.dumps({"schema":1,"funds":expense_index})+"\n")
    index=[]
    for code, fund in sorted(catalog["schemes"].items()):
        if not code.isascii() or not code.isdigit():
            raise ValueError("Invalid AMFI code")
        date=fund["latestReportingDate"]
        latest=fund["snapshots"][date]
        payload={"schema":1,"amfiCode":code,**fund,"latest":latest}
        expense = expenses.get(code)
        if expense and expense["amc"] == fund["amc"] and set(expense["isins"]).intersection(fund["isins"]):
            payload["expenseHistory"] = expense["history"]
        (funds/(code+".json")).write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False)+"\n")
        index.append({"amfiCode":code,"amc":fund["amc"],"latestReportingDate":date,"metricCount":len(latest.get("metrics",{}))})
    (target/"index.json").write_text(json.dumps({"schema":1,"funds":index})+"\n")
    for name in ("coverage.json","fund-intelligence.json","benchmarks.json"):
        shutil.copyfile(source/name,target/name)
    coverage = json.loads((source/"coverage.json").read_text())
    registry = build_amc_registry(coverage)
    for row in registry["amcs"]:
        fact_codes = {c for c,f in catalog["schemes"].items() if f["amc"] == row["name"]}
        expense_codes = {c for c,f in expenses.items() if f["amc"] == row["name"]}
        row["expenseCodes"] = len(expense_codes)
        row["availableCodes"] = len(fact_codes | expense_codes)
    registry["availableCodes"] = len(expected_codes)
    registry["amcsWithExpenses"] = len({v["amc"] for v in expenses.values()})
    (target/"amcs.json").write_text(json.dumps(registry,indent=2)+"\n")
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
