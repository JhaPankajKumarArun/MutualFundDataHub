"""Collect month-end expense disclosures independently from factsheet snapshots."""
import datetime as dt
import json
import re
import time
from pathlib import Path

BASE = "https://www.amfiindia.com/api/"
ROOT = Path("data/factsheets/expenses.json")
FIELDS = {"D_TER":"directTER", "R_TER":"regularTER", "D_BER":"directBER", "R_BER":"regularBER"}


def fetch_house(load, house, month):
    house_id = str(house["mfId"])
    if not house_id.isdigit():
        raise ValueError("Invalid AMC identifier")
    url = BASE + f"populate-te-rdata-revised?MF_ID={house_id}&Month={month:%m-%Y}&strCat=-1&strType=1"
    rows = []
    page, pages = 1, 1
    while page <= pages:
        source = url + f"&page={page}&pageSize=1000"
        payload = load(source)
        meta = payload["meta"]
        if int(meta["page"]) != page or not 0 <= int(meta["pageCount"]) <= 200:
            raise ValueError("Invalid AMFI pagination")
        pages = int(meta["pageCount"])
        for row in payload["data"]:
            if str(row["MF_ID"]) != house_id:
                raise ValueError("Unexpected AMC")
            if row["TER_Date"][:10] == month.isoformat():
                rows.append((row, source))
        page += 1
    return rows


def collect(load, month):
    houses = load(BASE + "populate-mf")
    if not isinstance(houses, list) or not houses:
        raise ValueError("Invalid AMC list")
    previous = json.loads(ROOT.read_text())["schemes"] if ROOT.exists() else {}
    done = {normalized(r["amc"]) for r in previous.values() if month.isoformat() in r["history"]}
    houses.sort(key=lambda h: normalized(h["mfName"]) in done)
    result = {}
    for house in houses:
        try:
            result[house["mfName"]] = fetch_house(load, house, month)
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            print("::warning::Expense disclosure failed", house.get("mfName"), status, type(exc).__name__, flush=True)
            if status == 429:
                print("::warning::AMFI rate limited the import. Remaining AMCs will retry on the next scheduled run.")
                break
    return result


def normalized(text):
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def merge_disclosures(prior, houses, month, nav):
    """Require a unique scheme identifier and exact name inside the same AMC."""
    lookup = {}
    for house, rows in houses.items():
        for row, source in rows:
            if row["TER_Date"][:10] != month.isoformat() or "/" not in (row.get("NSDLSchemeCode") or ""):
                continue
            key = normalized(house), normalized(row["Scheme_Name"])
            lookup.setdefault(key, []).append((row, source))

    owner = None
    matched = set()
    for line in nav.splitlines():
        parts = [part.strip() for part in line.split(";")]
        if len(parts) == 1 and parts[0]:
            owner = parts[0] if re.search(r"mutual fund(?: \(IDF\))?$", parts[0], re.I) else None
        if not owner or len(parts)<6 or not parts[0].isdigit():
            continue
        code = parts[0]
        name = re.split(r"\s+-\s+(?:direct|regular|growth|idcw|dividend)\b", parts[3], flags=re.I)[0]
        rows = lookup.get((normalized(owner), normalized(name)), [])
        if len({row["NSDLSchemeCode"] for row,_ in rows}) != 1:
            continue
        metrics = {}
        for key, field in FIELDS.items():
            vals = {float(str(r[key])) for r,_ in rows if re.fullmatch(r"\d+(?:\.\d+)?", str(r.get(key)))}
            if len(vals) == 1 and 0 < next(iter(vals)) <= 10:
                metrics[field] = {"value": vals.pop(), "unit": "%"}
        if not metrics:
            continue
        isins = [i for i in parts[1:3] if re.fullmatch(r"INF[A-Z0-9]{9}", i)]
        if not isins:
            continue
        record = prior.setdefault(code, {"amc":owner, "isins":isins, "history":{}})
        if record["amc"] != owner or not set(record["isins"]).intersection(isins):
            continue
        record["isins"] = isins
        record["history"][month.isoformat()] = {"metrics":metrics, "source":rows[0][1],
                                                "schemeId":rows[0][0]["NSDLSchemeCode"]}
        matched.add(code)
    return len(matched)


def publish(houses, month):
    prior = json.loads(ROOT.read_text()) if ROOT.exists() else {"schema":1,"schemes":{}}
    count = merge_disclosures(prior["schemes"], houses, month, ROOT.with_name("amfi-nav-catalog.txt").read_text())
    print("Monthly expense codes", count)
    if count:
        ROOT.write_text(json.dumps(prior, sort_keys=True, indent=2)+"\n")
    else:
        print("::warning::No new AMFI expenses. Retaining previous data.")


if __name__ == "__main__":
    from refresh_amc_factsheets import load
    month = dt.date.today().replace(day=1) - dt.timedelta(days=1)
    def paced_load(url):
        time.sleep(2)
        return load(url).json()
    try:
        houses = collect(paced_load, month)
    except (ValueError, OSError) as exc:
        print("::warning::AMFI directory unavailable, retaining expense history", type(exc).__name__)
    else:
        publish(houses, month)
