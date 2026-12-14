"""Report published data freshness separately from workflow outcomes."""
import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def load(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def previous_weekday(day):
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def reporting_target(day):
    month_end = day.replace(day=1) - timedelta(days=1)
    return month_end if day.day >= 11 else month_end.replace(day=1) - timedelta(days=1)


def build_status(root, day, runs=None):
    nav = load(root / "nav/status.json")
    coverage = load(root / "v1/coverage.json")
    gaps = coverage.get("gaps", {})
    funds = load(root / "v1/index.json").get("funds", [])
    expenses = load(root / "v1/expenses-index.json").get("funds", [])
    holdings = load(root / "v1/holdings/coverage.json")
    holdings_index = load(root / "v1/holdings/index.json").get("funds", [])
    tri = load(root / "tri/status.json")
    tri_latest = load(root / "tri/latest.json")
    daily = previous_weekday(day).isoformat()
    monthly = reporting_target(day).isoformat()

    nav_records = load(root / "nav/latest.json")
    if nav and (nav.get("schema") != 1 or nav_records.get("source") != "AMFI"
                or nav.get("stored") != len(nav_records.get("data", []))):
        raise ValueError("Published NAV snapshot and status disagree")
    if holdings.get("availableCodes", 0) != len(holdings_index):
        raise ValueError("Published holdings index and coverage disagree")

    history_dates = {}
    for index_id in tri.get("historical", []):
        if index_id not in {"nifty50", "nifty500", "midcap150", "smallcap250"}:
            raise ValueError("Unknown published TRI history")
        rows = load(root / "tri" / (index_id + ".json")).get("rows", [])
        if not rows:
            raise ValueError("Published TRI history is missing: " + index_id)
        history_dates[index_id] = rows[-1][0]
    latest_rows = tri_latest.get("indices", [])
    latest_dates = {row["id"]: row["date"] for row in latest_rows if row.get("date")}
    latest_stale = any(not row.get("date") or row["date"] < daily or row.get("status") != "validated"
                       for row in latest_rows)
    history_stale = any(d < daily for d in history_dates.values())
    facts_date = max((row["latestReportingDate"] for row in funds), default=None)
    holdings_date = max((row["asOf"] for row in holdings_index), default=None)
    expenses_date = max((row["asOf"] for row in expenses), default=None)

    def status(available, current):
        return "unavailable" if not available else "fresh" if current else "stale"

    feeds = {
        "nav": {"status": status(bool(nav.get("stored")), nav.get("valid") and nav.get("ready")
                                  and nav.get("target", "") >= daily and nav.get("fresh", 0) > 0),
                "target": nav.get("target"), "freshRecords": nav.get("fresh"), "olderRecords": nav.get("older")},
        "tri": {"status": status(bool(latest_dates or history_dates), bool(latest_dates) and not latest_stale and not history_stale),
                "reason": tri.get("reason"), "latestDates": latest_dates, "historicalThrough": history_dates},
        "factsheets": {"status": status(bool(facts_date), facts_date is not None and facts_date >= monthly
                                       and gaps.get("targetMonth", "") >= monthly
                                       and not gaps.get("missingAMCs") and not gaps.get("staleAMCs")),
                      "latestReportingDate": facts_date, "publishedCodes": len(funds), "coverageTarget": gaps.get("targetMonth"),
                      "missingAMCs": len(gaps.get("missingAMCs", [])), "staleAMCs": len(gaps.get("staleAMCs", []))},
        "expenses": {"status": status(bool(expenses_date), expenses_date is not None and expenses_date >= monthly),
                     "latestAsOf": expenses_date, "publishedCodes": len(expenses)},
        "holdings": {"status": status(bool(holdings_date), holdings_date is not None and holdings_date >= monthly),
                     "latestAsOf": holdings_date, "publishedCodes": len(holdings_index), "reason": holdings.get("status")},
    }
    for name, feed in feeds.items():
        feed["lastRun"] = (runs or {}).get(name)
    return {"schema": 1, "asOfIndia": day.isoformat(), "dailyReference": daily,
            "monthlyReference": monthly, "feeds": feeds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("_site/api"))
    parser.add_argument("--runs", type=Path)
    args = parser.parse_args()
    report = build_status(args.root, datetime.now(ZoneInfo("Asia/Kolkata")).date(),
                          load(args.runs) if args.runs else None)
    (args.root / "status.json").write_text(json.dumps(report, indent=2) + "\n")
    print("| Feed | Published data | Last completed job |")
    print("| --- | --- | --- |")
    for name, feed in report["feeds"].items():
        run = feed["lastRun"] or {}
        print(f"| {name} | {feed['status']} | {run.get('conclusion', 'unknown')} |")


if __name__ == "__main__":
    main()
