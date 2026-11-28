"""Versioned public fund intelligence projection; legacy benchmark catalog stays compatible."""
from factsheet_schema import validate_fields, UNITS, TEXT_FIELDS, ALLOCATION_FIELDS

FIELDS=set(UNITS)|TEXT_FIELDS|ALLOCATION_FIELDS|{"holdings","inceptionDate","fundManagers","schemeRiskometer","benchmarkRiskometer","publishedPerformance"}
def field_quality(record,date):
    valid=validate_fields(record.get("metrics",{}),date)
    conflicts=set(record.get("conflictingMetrics",[]))
    return {k:"conflicting" if k in conflicts else "validated" if k in valid else "missing" for k in sorted(FIELDS)}

def build_catalog(prior, amcs):
    owners={code:name for name,codes in amcs.items() for code in codes}
    schemes={}
    for code,row in prior["schemes"].items():
        if code not in owners:continue
        snapshots={}
        for date,record in {**row.get("history",{}),row["verifiedAsOf"]:row}.items():
            snapshots[date]={"source":record["source"],"benchmark":record["name"],
                "metrics":validate_fields(record.get("metrics",{}),date),
                "metricSources":record.get("metricSources",{}),
                "metricPages":record.get("metricPages",{}),
                "fieldQuality":field_quality(record,date),
                "benchmarkStatus":record.get("benchmarkStatus","validated" if record.get("name") else "missing"),
                "conflictingMetrics":record.get("conflictingMetrics",[])}
        schemes[code]={"amc":owners[code],"isins":row.get("isins",[]),
            "latestReportingDate":row["verifiedAsOf"],"snapshots":snapshots}
    return {"schema":1,"kind":"public-fund-intelligence","schemes":schemes}
