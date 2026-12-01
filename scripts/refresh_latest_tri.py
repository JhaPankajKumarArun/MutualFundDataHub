import os, traceback, urllib.error, json, urllib.request, datetime as d, pathlib, math, time
import http.cookiejar, re
today=d.datetime.now(d.timezone(d.timedelta(hours=5,minutes=30))).date()
page="https://www.niftyindices.com/reports/historical-data"
agent="MutualFundDataHub TRI connectivity test/1.0"
opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def warm_session():
    with opener.open(urllib.request.Request(page,headers={"User-Agent":agent,"Accept":"text/html"}),timeout=30) as response:
        print("Session page:",response.status,response.geturl(),flush=True)
        response.read()

root=pathlib.Path(__file__).resolve().parents[1]/'data'/'benchmarks'
root.mkdir(parents=True,exist_ok=True)
urls=["https://www.niftyindices.com/BackPage/getTotalReturnIndexString","https://www.niftyindices.com/Backpage.aspx/getTotalReturnIndexString"]
names={"nifty500":"NIFTY 500","nifty50":"NIFTY 50","midcap150":"NIFTY MIDCAP 150","smallcap250":"NIFTY SMALLCAP 250"}
def fetch_endpoint(url,name,start,end):
    payload={"cinfo":"{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}"%(name,start.strftime("%d-%b-%Y"),end.strftime("%d-%b-%Y"),name)}
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json; charset=UTF-8","X-Requested-With":"XMLHttpRequest","Referer":"https://www.niftyindices.com/reports/historical-data","User-Agent":agent,"Accept":"application/json","Origin":"https://www.niftyindices.com"})
    print(f"Requesting {url}: {name}: {start} to {end}", flush=True)
    try:
        with opener.open(req,timeout=45) as response:
            print(f"HTTP {response.status}; content type {response.headers.get('Content-Type')}", flush=True)
            body=response.read()
            if response.geturl()!=url:
                raise RuntimeError("Unexpected redirect: "+response.geturl())
            try:
                payload_response=json.loads(body)
            except (ValueError,UnicodeError) as exc:
                raise RuntimeError("Response is not valid JSON; content type "+response.headers.get_content_type()) from exc
            raw=payload_response.get("d") if isinstance(payload_response,dict) else payload_response
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{name}: HTTP {exc.code} {exc.reason}") from exc
    rows=json.loads(raw) if isinstance(raw,str) else raw
    out={}
    for row in rows:
        if row["Index Name"].strip().upper()!=name: raise ValueError("Index mismatch")
        date=d.datetime.strptime(row["Date"].replace("-"," "),"%d %b %Y").date()
        value=float(row["TotalReturnsIndex"])
        if not start<=date<=end or not math.isfinite(value) or value<=0: raise ValueError("Invalid TRI")
        out[date.isoformat()]=value
    if len(out)<1: raise ValueError("Insufficient TRI observations")
    return out
def fetch(name,start,end):
    failures=[]
    for url in list(urls):
        try:
            rows=fetch_endpoint(url,name,start,end)
            urls.remove(url)
            urls.insert(0,url)
            print(f"Validated {len(rows)} TRI observations from {url}",flush=True)
            return rows
        except Exception as exc:
            failures.append(f"{url}: {exc}")
            if isinstance(exc.__cause__,urllib.error.HTTPError) and exc.__cause__.code in (401,403,429):
                raise
            print("Endpoint failed:",failures[-1],flush=True)
    raise RuntimeError("; ".join(failures))
# Latest-only snapshot; optional approved index universe supplied by repository variable.
if os.environ.get("TRI_ACCESS_APPROVED") != "true":
    raise SystemExit("TRI retrieval permission required")
extra=json.loads(os.environ.get("TRI_INDEX_NAMES") or "{}")
if not isinstance(extra,dict) or any(not isinstance(k,str) or not re.fullmatch(r"[a-z0-9_-]+",k) or not isinstance(v,str) or not v.strip() for k,v in extra.items()):
    raise ValueError("Invalid TRI index configuration")
names.update({k:v.strip().upper() for k,v in extra.items()})
path=root/"latest.json"
old=json.loads(path.read_text()) if path.exists() else {}
previous={r["id"]:r for r in old.get("indices",[]) if r.get("id") in names}
warm_session()
results=[]
failed=[]
for id,name in names.items():
    try:
        rows=fetch(name,today-d.timedelta(days=7),today)
        date=max(rows)
        prior=previous.get(id)
        if prior and prior.get("name")==name and prior["date"]>date:
            raise ValueError("Older observation than stored snapshot")
        results.append({"id":id,"name":name,"date":date,"tri":rows[date],"status":"validated"})
    except Exception as exc:
        failed.append(id)
        print(id,"FAILED",str(exc),flush=True)
        prior=previous.get(id)
        if prior and prior.get("name")==name:
            results.append(dict(prior,status="retained"))
        else:
            results.append({"id":id,"name":name,"date":None,"tri":None,"status":"unavailable"})
        if isinstance(exc.__cause__,urllib.error.HTTPError) and exc.__cause__.code in (401,403,429):
            raise
    time.sleep(1)
if len(failed)==len(names):
    raise SystemExit("No validated TRI observations; previous snapshot retained")
result={"source":"NSE Indices gross TRI","series":"TRI","checkedAt":d.datetime.now(d.timezone.utc).isoformat(),"indices":results,"failed":failed}
tmp=path.with_suffix(".tmp")
tmp.write_text(json.dumps(result,separators=(",",":"))+"\n")
tmp.replace(path)
print("Validated",len(names)-len(failed),"of",len(names),"indices",flush=True)
