"""Local research queries only; candidates must not enter the validated public API."""
import argparse
import json
import sqlite3
from pathlib import Path

DDL = """
CREATE TABLE IF NOT EXISTS observations (
 snapshot TEXT NOT NULL, id TEXT NOT NULL, reporting_date TEXT NOT NULL,
 scheme TEXT NOT NULL, field TEXT, status TEXT NOT NULL, page INTEGER NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(snapshot,id,scheme)
);
CREATE INDEX IF NOT EXISTS obs_lookup ON observations(scheme,field,reporting_date,status);
CREATE INDEX IF NOT EXISTS obs_date ON observations(reporting_date,page);
CREATE TABLE IF NOT EXISTS variants (
 snapshot TEXT NOT NULL, scheme TEXT NOT NULL, code TEXT NOT NULL,
 PRIMARY KEY(snapshot,scheme,code)
);
CREATE INDEX IF NOT EXISTS variant_code ON variants(code);
"""

def build(db, root):
    db.executescript(DDL)
    with db:
        for marker in sorted(root.glob("*/*/*/*/complete.json")):
            folder = marker.parent
            meta = json.loads(marker.read_text())
            snapshot = str(folder.relative_to(root))
            data = json.loads((folder / "observations.json").read_text())
            identities = json.loads((folder / "identities.json").read_text())
            db.execute("DELETE FROM observations WHERE snapshot=?", (snapshot,))
            db.execute("DELETE FROM variants WHERE snapshot=?", (snapshot,))
            for o in data["observations"]:
                for scheme in sorted(set(o.get("schemeCandidates") or [""])):
                    db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?)",
                        (snapshot,o["id"],meta["reportingDate"],scheme,o.get("canonicalField"),
                         o["status"],o["source"]["page"],json.dumps(o,ensure_ascii=False)))
            for mapping in identities["mappings"]:
                for v in mapping["variants"]:
                    db.execute("INSERT OR IGNORE INTO variants VALUES (?,?,?)",
                               (snapshot,mapping["schemeName"],v["amfiCode"]))

def query(db, scheme=None, code=None, date=None, field=None, status=None, limit=100, offset=0):
    clauses, args = [], []
    for column, value in (("scheme",scheme),("reporting_date",date),("field",field),("status",status)):
        if value is not None:
            clauses.append("o."+column+"=?")
            args.append(value)
    if code is not None:
        clauses.append("EXISTS (SELECT 1 FROM variants v WHERE v.snapshot=o.snapshot AND v.scheme=o.scheme AND v.code=?)")
        args.append(code)
    sql = "SELECT o.snapshot,o.scheme,o.payload FROM observations o"
    if clauses:
        sql += " WHERE "+" AND ".join(clauses)
    sql += " ORDER BY reporting_date DESC,snapshot,page,id,scheme LIMIT ? OFFSET ?"
    args.extend((max(1,min(limit,1000)),max(0,offset)))
    return [{"snapshot":s,"schemeCandidate":n,"observation":json.loads(p),"publicationReady":False}
            for s,n,p in db.execute(sql,args)]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("database",type=Path)
    sub = p.add_subparsers(dest="command",required=True)
    b = sub.add_parser("build")
    b.add_argument("root",type=Path)
    q = sub.add_parser("query")
    for key in ("scheme","code","date","field","status"):
        q.add_argument("--"+key)
    q.add_argument("--limit",type=int,default=100)
    q.add_argument("--offset",type=int,default=0)
    a = p.parse_args()
    with sqlite3.connect(a.database) as db:
        if a.command == "build":
            build(db,a.root)
        else:
            print(json.dumps(query(db,a.scheme,a.code,a.date,a.field,a.status,a.limit,a.offset),ensure_ascii=False,indent=2))
