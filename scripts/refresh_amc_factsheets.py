"""Conservative public factsheet extraction; no portfolio inputs."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
from hashlib import sha256
import os
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlencode
from factsheet_schema import validate_fields
from factsheet_metrics import shared_metrics
from factsheet_merge import merge_candidates
from factsheet_catalog import build_catalog
from factsheet_adapters import adapter_for, extract, hsbc_profile
import requests
from bs4 import BeautifulSoup

ROOT = Path("data/factsheets/benchmarks.json")
from factsheet_sources import DIRECTORY, SOURCES, FALLBACKS, is_pdf, dated_pdf, discovery_candidates, directory_sources, embedded_pdfs, reporting_month, kotak_publications, uti_feed_urls, uti_documents
HEADERS = {"User-Agent":"PortfolioManagement public factsheet reader/1.0"}
def load(url):
    if urlparse(url).scheme != "https": raise ValueError("HTTPS required")
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=(15,45))
            r.raise_for_status()
            return r
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if isinstance(exc,requests.HTTPError) and exc.response.status_code not in (429,500,502,503,504):raise
            if attempt==2:raise
            print("Retry",attempt+1,url,type(exc).__name__,flush=True)
            time.sleep(2**(attempt+1))
def norm(s):
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
def scheme_name(s):
    s = re.sub(r"^mahindramanulife\b", "Mahindra Manulife", s, flags=re.I)
    return re.sub(r"\s+(?:direct|regular|growth|idcw|dividend(?! yield\b))\b.*$","",norm(s))
def links(url):
    if url == SOURCES.get("Bank of India"):
        response = requests.post(urljoin(url, "/AjaxService.asmx/GetDocuments"),
            json={"pagno": 0, "category": None, "fromDate": None, "toDate": None,
                  "LibraryName": "InvestorCorner", "folderName": "FACTSHEETS", "CategoryValue": "no"},
            timeout=20)
        response.raise_for_status()
        rows = json.loads(response.json()["d"])["Documents"]
        return [(row["FolderUrl"], row["DocName"]) for row in rows
                if re.match(r"https://www\.boimf\.in/docs/default-source/investorcorner/factsheets/",
                            row.get("FolderUrl", ""), re.I)]
    if url == SOURCES.get("Sundaram"):
        html = load(url).text
        route = re.search(r'/ajax/Modules_Forms_Download_Downloads,App_Web_[a-z0-9]+\.ashx', html, re.I)
        if not route:
            return []
        issue = dt.date.today().replace(day=1)
        previous = issue - dt.timedelta(days=1)
        for month in (issue, previous):
            response = requests.post(urljoin(url, route[0]) + "?_method=DownloadArchive&_session=no",
                                     data=f"cat=1\r\nmnth={month:%m/%Y}",
                                     headers={"Content-Type": "text/plain;charset=UTF-8"}, timeout=20)
            if not response.ok:
                continue
            document = response.text.strip().strip("'\"")
            if re.fullmatch(r"https://www\.sundarammutual\.com/uploaddir/consolidated_factsheet/[a-z0-9_]+\.pdf",
                            document, re.I):
                return [(document, f"Factsheet {month:%B %Y}")]
        return []
    if url == SOURCES.get("Mirae Asset"):
        response = requests.post("https://www.miraeassetmf.co.in/AjaxService/GetDownloadsData",
            json={"request":{"modulename":"Factsheet","pgno":1,"pgsize":10}}, timeout=(12,35))
        response.raise_for_status()
        return [(urljoin(url,row["URL"]),row["Title"]) for row in response.json()["Data"]
                if row["URL"].startswith("/docs/") and "factsheet" in row["Title"].lower()]
    if url == SOURCES.get("Lakshya"):
        result = []
        for row in load(url).json()["data"]:
            month = dt.date(int(row["reporting_year"]),int(row["reporting_month"]),1)
            title = f"Lakshya Mutual Fund Factsheet - {month:%B %Y}"
            query = urlencode({"document_id":row["document_id"],"download_name":title})
            result.append((url.rsplit("/",1)[0]+"/download?"+query,title))
        return result
    html = load(url).text
    if url == SOURCES.get("Franklin Templeton"):
        return [("https://www.franklintempletonindia.com/download"+path,"") for path in
                re.findall(r'"literatureHref"\s*:\s*"(/en-in/fund-factsheets/[^"]+\.pdf)"',html)]
    if url == SOURCES.get("Choice"):
        return [(u,"") for u in embedded_pdfs(html) if u.startswith("https://choicemf.com/api/document/")]
    if url == SOURCES.get("ASK"):
        url = "https://www.askmutualfund.com/"
    soup = BeautifulSoup(html, "html.parser")
    anchors = [(urljoin(url, a["href"]), a.get_text(" ", strip=True)) for a in soup.select("a[href]")]
    if url == SOURCES.get("The Wealth Company"):
        anchors.extend((urljoin(url,path),"") for path in re.findall(
            r'"url"\s*:\s*"(/uploads/[^"]+\.pdf)"',html.replace(r'\"','"')))
    if urlparse(url).hostname == "www.kotakmf.com":
        anchors += list(kotak_publications(anchors))
    known = {u for u, _ in anchors}
    return anchors + [(u, "") for u in embedded_pdfs(html) if u not in known]


def coverage_gaps(universe, schemes, today):
    previous = today.replace(day=1) - dt.timedelta(days=1)
    for row in universe:
        dates = [schemes[c]["verifiedAsOf"] for c in row.pop("_codes") if c in schemes]
        row["latestReportingDate"] = max(dates, default=None)
        row["currentCodes"] = sum(d >= previous.isoformat() for d in dates)
        row["missingCodes"] = row["amfiCodes"] - row["catalogCodes"]
        row["staleCodes"] = row["catalogCodes"] - row["currentCodes"]
    return {"targetMonth": previous.isoformat(),
            "missingAMCs": [r["name"] for r in universe if not r["catalogCodes"]],
            "staleAMCs": [r["name"] for r in universe if r["catalogCodes"] and not r["currentCodes"]]}


def changed_document(url, raw, fingerprints):
    """Return a fingerprint for new content, including replacements at the same URL."""
    fingerprint = sha256(raw).hexdigest()
    return fingerprint if fingerprints.get(url) != fingerprint else None


def main():
    cache=ROOT.with_name("amfi-nav-catalog.txt")
    try:
        nav=load("https://www.amfiindia.com/spages/NAVAll.txt").text
        if sum(line.split(";")[0].isdigit() for line in nav.splitlines())<1000:
            raise ValueError("Invalid or incomplete AMFI catalog")
        cache.parent.mkdir(parents=True,exist_ok=True)
        cache.write_text(nav,encoding="utf-8")
        nav_status="live"
    except (requests.RequestException,ValueError) as exc:
        if not cache.exists():raise RuntimeError("AMFI unavailable and no validated cache exists; previous factsheets retained") from exc
        nav=cache.read_text(encoding="utf-8")
        if sum(line.split(";")[0].isdigit() for line in nav.splitlines())<1000:raise ValueError("Invalid cached AMFI catalog")
        nav_status="cached"
        print("AMFI unavailable; using last validated public catalog",flush=True)
    names={}
    amcs={}
    current_amc=None
    for line in nav.splitlines():
        line=line.strip()
        p=[part.strip() for part in line.split(";")]
        if ";" not in line and line:
            if re.search(r"^(?:open ended|close ended|interval fund)",line,re.I):
                current_amc=None
            elif re.search(r"\bMutual Fund(?:\s*\([^)]*\))?\s*$",line,re.I):
                current_amc=line
            else:
                current_amc=None
        if len(p)>=6 and p[0].isdigit():
            if current_amc:amcs.setdefault(current_amc,set()).add(p[0])
            names.setdefault(scheme_name(p[3]),[]).append((p[0],[x for x in p[1:3] if x.startswith("INF")]))
    print("AMFI normalized schemes:",len(names),flush=True)
    print("HSBC catalog names:",[n for n in names if n.startswith("hsbc ")],flush=True)
    prior=json.loads(ROOT.read_text()) if ROOT.exists() else {"schema":1,"schemes":{}}
    fingerprints = prior.setdefault("documentFingerprints", {})
    pending_fingerprints = {}
    checkpoints=prior.setdefault("hsbcHistoricalDocuments",{})
    # Remove legacy checkpoints accidentally keyed by metric name.
    for legacy_key in list(checkpoints):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\|https://.+",legacy_key):
            del checkpoints[legacy_key]
    historical_budget=6
    historical_attempts_by_source={}
    pending_checkpoints={}
    initial_checkpoint_count=len(checkpoints)
    pages=set(SOURCES.values()) | set(FALLBACKS)
    local_pdfs = {}
    document_titles = {}
    browser_sources = set()
    if os.environ.get("AMC_DOWNLOAD_DIR"):
        root = Path(os.environ["AMC_DOWNLOAD_DIR"])
        manifest = root/"documents.json"
        if manifest.exists():
            from factsheet_browser import HOSTS
            for address,entry in json.loads(manifest.read_text()).items():
                if urlparse(address).hostname not in HOSTS.values() or not is_pdf(address):
                    continue
                pages.add(address)
                browser_sources.update(SOURCES[key] for key,host in HOSTS.items()
                                       if urlparse(address).hostname==host and key in SOURCES)
                filename = entry["filename"]
                document_titles[address] = entry["title"]
                if filename and Path(filename).name==filename and (root/filename).is_file():
                    local_pdfs[address] = root/filename
    for feed in uti_feed_urls(dt.date.today()):
        try:
            pages.update(uti_documents(load(feed).json()))
        except (requests.RequestException, ValueError, AttributeError, TypeError) as exc:
            print("::warning::UTI Fund Watch feed unavailable", feed, type(exc).__name__)
    directory = {}
    try:
        html = load(DIRECTORY).text
        directory = directory_sources(html)
        pages.update(directory.values())
        for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
            u = urljoin(DIRECTORY, anchor["href"])
            if "factsheet" in (u+" "+anchor.get_text()).lower() and urlparse(u).hostname!=urlparse(DIRECTORY).hostname and urlparse(u).scheme=="https":
                pages.add(u)
    except requests.RequestException as e:print("Directory unavailable:",e)
    processed = set()
    found={}
    report={"browserSources":sorted(browser_sources),"directorySources":directory,"sources":[],"documents":[],"acceptedCodes":0,"amfiCatalogStatus":nav_status}
    # Listing requests are independent. Bound concurrency and keep PDF parsing ordered.
    def discover(url):
        try:
            candidates = ([(url, document_titles.get(url, ""))] if is_pdf(url)
                          else [(link, title) for link, title in links(url) if is_pdf(link)])
            return candidates, None
        except Exception as exc:
            return [], exc

    ordered_pages = sorted(pages)
    with ThreadPoolExecutor(max_workers=6) as pool:
        listings = dict(zip(ordered_pages, pool.map(discover, ordered_pages), strict=True))
    for url in ordered_pages:
        source={"url":url,"status":"pending","pdfLinks":0,"datedLinks":0,"configuredAMCs":[name for name,source_url in SOURCES.items() if source_url==url]}
        source["directoryAMCs"] = [name for name, address in directory.items() if address == url]
        report['sources'].append(source)
        try:
            pdfs, error = listings[url]
            if error is not None:
                raise error
            dated,unknown=discovery_candidates(pdfs,dt.date.today())
            source['unrecognizedDateSamples']=unknown
            print("Discovery:",url,"PDF links:",len(pdfs),"dated:",len(dated),flush=True)
            source.update(pdfLinks=len(pdfs),datedLinks=len(dated),status='discovered' if dated else 'no_dated_pdf')
            if not dated:continue
            newest=max(d for d,u in dated)
            for date,u in sorted(set(dated),reverse=True):
                historical=date!=newest
                if date>dt.date.today():continue
                if (date,u) in processed:continue
                if historical:
                    if historical_attempts_by_source.get(url,0)>=1:continue
                    document_key=date.isoformat()+"|"+u
                    if document_key in checkpoints or historical_budget<=0:continue
                    historical_budget-=1
                    historical_attempts_by_source[url]=historical_attempts_by_source.get(url,0)+1
                processed.add((date,u))
                print("Processing document:",date,u,flush=True)
                doc={'url':u,'status':'downloading','historical':historical}
                report['documents'].append(doc)
                try:
                    raw=local_pdfs[u].read_bytes() if u in local_pdfs else load(u).content
                    if not raw.startswith(b"%PDF"):
                        doc["status"]="not_pdf"
                        continue
                    fingerprint = changed_document(u, raw, fingerprints)
                    if fingerprint is None:
                        doc["status"] = "unchanged"
                        continue
                    with tempfile.TemporaryDirectory() as tmp:
                        f=Path(tmp)/"factsheet.pdf";f.write_bytes(raw)
                        content=subprocess.check_output(["pdftotext","-layout",str(f),"-"],timeout=90).decode("utf-8",errors="replace")
                    import calendar
                    period = reporting_month(u,date,content)
                    if period is None:
                        doc["status"]="unverified_period"
                        continue
                    asof=period.replace(day=calendar.monthrange(period.year,period.month)[1]).isoformat()
                    if asof>dt.date.today().isoformat():continue
                    print("PDF:",u,"pages:",len(content.split("\f")),"characters:",len(content),flush=True)
                    # Bounded layout evidence for all accessible AMC documents.
                    samples=0
                    for number,page in enumerate(content.split("\f"),1):
                        lines=page.splitlines()
                        relevant=[i for i,line in enumerate(lines) if re.search(r"\b(?:benchmark|fund manager|assets under management|average aum|expense ratio|standard deviation)\b",line,re.I)]
                        if not relevant:continue
                        if samples>=8:break
                        print("Layout sample",urlparse(u).hostname,"page",number,flush=True)
                        indices=set(range(min(10,len(lines))))
                        for i in relevant[:8]:indices.update(range(max(0,i-1),min(len(lines),i+3)))
                        for i in sorted(indices):print(repr(lines[i][:350]),flush=True)
                        samples+=1
                    adapter=adapter_for(u)
                    coverage=set()
                    field_codes={}
                    codes=set()
                    matched_names=set()
                    matched_pages=0
                    rejected_profiles=[]
                    for page_number,page in enumerate(content.split("\f"),1):
                        rows=adapter.rows(page,names)
                        if adapter.name=="hdfc" and not rows:
                            lines=[line.strip() for line in page.splitlines() if line.strip()]
                            titles=[re.split(r"\s{2,}",line)[0] for line in lines[:6]]
                            if any(norm(t).startswith("hdfc ") for t in titles):
                                rejected_profiles.append({"page":page_number,"titles":titles,"exactMatches":[t for t in titles if norm(t) in names],"benchmarkEvidence":[line[:250] for i,line in enumerate(lines) if re.search(r"benchmark name",line,re.I) or (i and re.search(r"benchmark name",lines[i-1],re.I))][:8]})
                        for name,benchmark,fields in rows:
                            matched_names.add(name)
                        shared = shared_metrics(page) if len({row[0] for row in rows}) == 1 else {}
                        for n,value,fields in rows:
                            if shared:
                                fields = {**shared, **fields}
                                if "publishedPerformance" in shared:
                                    fields["publishedPerformance"] = {
                                        **fields.get("publishedPerformance", {}),
                                        **shared["publishedPerformance"],
                                    }
                            validated=validate_fields(fields,asof)
                            if set(fields)-set(validated):print('Rejected fields:',n,sorted(set(fields)-set(validated)),flush=True)
                            fields=validated
                            if not value and not fields:continue
                            coverage.update(fields.keys())
                            matched_pages+=1
                            for code,isins in names[n]:
                                if adapter.name == "sundaram" and asof in prior["schemes"].get(code, {}).get("history", {}):
                                    continue
                                codes.add(code)
                                for key in fields:field_codes.setdefault(key,set()).add(code)
                                found.setdefault(code,[]).append({"name":value,"isins":isins,"source":u,"verifiedAsOf":asof,"metrics":fields,"metricPages":{k:[{"source":u,"page":page_number}] for k in fields}})
                    doc.update(status="extracted" if codes else "no_matches",adapter=adapter.name,reportingMonth=asof,distinctSchemes=len(matched_names),candidateCodes=len(codes),fieldCodeCounts={k:len(v) for k,v in field_codes.items()})
                    if codes:
                        pending_fingerprints[u] = fingerprint
                    if historical and codes and coverage:
                        pending_checkpoints[document_key]=(doc,set(codes))
                    if adapter.name=="hdfc":doc["rejectedProfiles"]=rejected_profiles
                    print("Matched pages:",matched_pages,"adapter:",adapter.name,"distinct schemes:",len(matched_names),"fields:",sorted(coverage),flush=True)
                except (requests.RequestException, subprocess.SubprocessError, OSError, ValueError) as exc:
                    doc.update(status='failed',errorType=type(exc).__name__)
                    print('Document failed:',u,str(exc),flush=True)
                    continue
        except Exception as e:
            source.update(status="failed",errorType=type(e).__name__)
            print("Source failed:",url,str(e),flush=True)
    # The official digital factsheet labels AUM as average and MONTHENDAUM as month end.
    from factsheet_feeds import SUNDARAM_FEED, sundaram_records
    if SOURCES.get("Sundaram"):
        feed = {"url": SUNDARAM_FEED, "status": "loading", "format": "json"}
        report["sources"].append(feed)
        try:
            matched = set()
            response = load(SUNDARAM_FEED)
            fingerprint = changed_document(SUNDARAM_FEED, response.content, fingerprints)
            rows = sundaram_records(response.json(), dt.date.today()) if fingerprint else ()
            for name, asof, fields in rows:
                fields = validate_fields(fields, asof)
                if not fields:
                    continue
                for code, isins in names.get(scheme_name(name), []):
                    archived = prior["schemes"].get(code, {}).get("history", {}).get(asof, {})
                    if "/consolidated_factsheet/" in archived.get("source", "") or any(
                            row["verifiedAsOf"] == asof for row in found.get(code, [])):
                        continue
                    found.setdefault(code, []).append({"name": None, "isins": isins,
                        "source": SUNDARAM_FEED, "verifiedAsOf": asof, "metrics": fields})
                    matched.add(code)
            if matched:
                pending_fingerprints[SUNDARAM_FEED] = fingerprint
            feed.update(status=("extracted" if matched else "no_matches") if fingerprint else "unchanged",
                        candidateCodes=len(matched))
        except (requests.RequestException, ValueError, TypeError) as exc:
            feed.update(status="failed", errorType=type(exc).__name__)
    if SOURCES.get("DSP"):
        from factsheet_feeds import DSP_DIRECTORY, dsp_links, dsp_record

        feed = {"url": DSP_DIRECTORY, "status": "loading", "format": "digital factsheet"}
        report["sources"].append(feed)

        def read_dsp(link):
            url, name = link
            try:
                response = load(url)
                fingerprint = changed_document(url, response.content, fingerprints)
                record = dsp_record(response.text, name, dt.date.today()) if fingerprint else None
                return url, fingerprint, record
            except requests.RequestException:
                return url, None, None

        try:
            directory = requests.post(DSP_DIRECTORY, headers=HEADERS, timeout=20)
            directory.raise_for_status()
            links_to_read = sorted({(url, name) for url, name in dsp_links(directory.json())
                                    if scheme_name(name) in names})
            matched = set()
            with ThreadPoolExecutor(max_workers=4) as pool:
                for url, fingerprint, record in pool.map(read_dsp, links_to_read):
                    if record is None:
                        continue
                    name, asof, fields = record
                    fields = validate_fields(fields, asof)
                    if not fields:
                        continue
                    for code, isins in names.get(scheme_name(name), []):
                        found.setdefault(code, []).append({"name": None, "isins": isins,
                            "source": url, "verifiedAsOf": asof, "metrics": fields})
                        matched.add(code)
                        pending_fingerprints[url] = fingerprint
            feed.update(status="extracted" if matched else "no_matches", candidateCodes=len(matched))
        except (requests.RequestException, ValueError, AttributeError) as exc:
            feed.update(status="failed", errorType=type(exc).__name__)
    accepted=0
    for code,rows in found.items():
        old=prior["schemes"].get(code,{})
        history=dict(old.get("history",{}))
        if old.get("verifiedAsOf"):
            history[old["verifiedAsOf"]]={k:v for k,v in old.items() if k!="history"}
        changed=False
        for month in sorted({x["verifiedAsOf"] for x in rows}):
            candidates=[x for x in rows if x["verifiedAsOf"]==month]
            previous=history.get(month,{})
            if previous:candidates.append(previous)
            chosen=merge_candidates(candidates)
            if not chosen or not chosen["metrics"] and previous.get("metrics"):continue
            history[month]=dict(chosen)
            changed=True
        if changed:
            latest=max(history)
            prior["schemes"][code]={**history[latest],"history":history}
            accepted+=1
    print("Extracted candidates:",len(found),"catalog total:",len(prior["schemes"]))
    report["amcUniverse"]=[{"name":name,"_codes":codes,"amfiCodes":len(codes),
        "catalogCodes":len(codes & set(prior["schemes"])),
        "candidateCodes":len(codes & set(found)),
        "codesWithMetrics":sum(bool(prior["schemes"].get(code,{}).get("metrics")) for code in codes)}
        for name,codes in sorted(amcs.items())]
    report["gaps"]=coverage_gaps(report["amcUniverse"],prior["schemes"],dt.date.today())
    for key in ("missingAMCs","staleAMCs"):
        if report["gaps"][key]:
            print("::warning::"+key+" "+", ".join(report["gaps"][key]))
    # Reconcile HDFC against the actual NAV catalog, not a guessed scheme count.
    hdfc_codes=set().union(*(codes for name,codes in amcs.items() if name.casefold().startswith("hdfc ")))
    report["amcSchemeInventory"]={}
    for amc,amc_codes in sorted(amcs.items()):
        inventory=[]
        for name,entries in sorted(names.items()):
            codes={code for code,_ in entries} & amc_codes
            if not codes:continue
            stored={code for code in codes if prior["schemes"].get(code,{}).get("metrics")}
            inventory.append({"normalizedName":name,"amfiCodes":sorted(codes),"missingCodes":sorted(codes-stored),"fieldCoverage":{code:sorted(prior["schemes"].get(code,{}).get("metrics",{})) for code in sorted(codes)}})
        report["amcSchemeInventory"][amc]=inventory
    report["hdfcSchemeInventory"]=[]
    for name,entries in sorted(names.items()):
        codes={code for code,_ in entries} & hdfc_codes
        if not codes:continue
        extracted=codes & set(found)
        stored={code for code in codes if prior["schemes"].get(code,{}).get("metrics")}
        report["hdfcSchemeInventory"].append({"normalizedName":name,"amfiCodes":sorted(codes),"candidateCodes":sorted(extracted),"codesWithMetrics":sorted(stored),"missingCodes":sorted(codes-stored)})
    for key,(doc,codes) in pending_checkpoints.items():
        month=doc["reportingMonth"]
        persisted=sum(bool(prior["schemes"].get(code,{}).get("history",{}).get(month,{}).get("metrics")) for code in codes)
        doc["persistedMetricCodes"]=persisted
        doc["checkpointSaved"]=persisted>0
        if persisted:
            checkpoints[key]={"reportingMonth":month,"codes":persisted}
    report["hsbcHistoricalCheckpointCount"]=len(checkpoints)
    report["hsbcHistoricalNewCheckpoints"]=len(checkpoints)-initial_checkpoint_count
    report["hsbcHistoricalUncheckpointedAttempts"]=6-historical_budget-len(pending_checkpoints)+sum(not doc["checkpointSaved"] for doc,_ in pending_checkpoints.values())
    report["historicalAttemptsBySource"]=historical_attempts_by_source
    report["hsbcHistoricalAttempts"]=historical_attempts_by_source.get(SOURCES.get("HSBC"),0)
    report["amcCount"]=len(amcs)
    report["unclassifiedAmfiCodes"]=len({code for entries in names.values() for code,_ in entries}-set().union(*amcs.values()))
    report.update(acceptedCodes=accepted,candidateCodes=len(found),catalogCodes=len(prior["schemes"]),amfiCodes=len({code for entries in names.values() for code,_ in entries}))
    ROOT.parent.mkdir(parents=True,exist_ok=True)
    ROOT.with_name("coverage.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    if not accepted:
        print("No unambiguous mappings extracted; prior catalog retained and coverage saved.")
        return
    ROOT.parent.mkdir(parents=True,exist_ok=True)
    fingerprints.update(pending_fingerprints)
    catalog=build_catalog(prior,amcs)
    ROOT.with_name("fund-intelligence.json").write_text(json.dumps(catalog,indent=2,sort_keys=True)+"\n")
    ROOT.write_text(json.dumps(prior,indent=2,sort_keys=True)+"\n")
    ROOT.with_name("coverage.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
if __name__=="__main__":main()
