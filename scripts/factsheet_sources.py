"""Public AMC source registry and dated document discovery."""
import datetime as dt
import calendar
import re
from urllib.parse import urlparse, unquote, parse_qs

DIRECTORY="https://www.amfiindia.com/online-center/download-factsheets"
SOURCES={
    "Abakkus":"https://www.abakkusmf.com/factsheet.html",
    "AlphaGrep":"https://www.alphagrepmf.ai/disclosures",
    "Angel One":"https://www.angelonemf.com/downloads",
    "ASK":"https://www.askmutualfund.com/pages/downloads.html",
    "Capitalmind":"https://capitalmindmf.com/factsheet.html",
    "Choice":"https://choicemf.com/api/document-master-list",
    "Unifi":"https://unifimf.com/factsheet/",
    "The Wealth Company":"https://www.wealthcompanyamc.in/literature-forms/scheme-documents/factsheets/",
    "Carnelian":"https://carnelianmf.com/forms-and-downloads",
    "Monarch":"https://monarchamc.in/forms-downloads/statutory/factsheet",
    "Lakshya":"https://www.lakshyafunds.com/api/ext/fund-documents/fact-sheet/list",
    "Aditya Birla Sun Life":"https://mutualfund.adityabirlacapital.com/forms-and-downloads/factsheets",
    "Bajaj Finserv":"https://www.bajajamc.com/downloads?factsheet",
    "Bank of India":"https://www.boimf.in/investor-corner",
    "Baroda BNP Paribas":"https://www.barodabnpparibasmf.in/downloads/monthly-factsheet",
    "360 ONE":"https://www.360.one/asset/mutual-funds/downloads/",
    "Jio BlackRock":"https://www.jioblackrockamc.com/statutory-disclosure/fund-documents/factsheet",
    "Axis":"https://www.axismf.com/downloads",
    "Bandhan":"https://bandhanmutual.com/downloads/factsheets",
    "Canara Robeco":"https://www.canararobeco.com/documents/forms-downloads/forms-information-documents/information-documents/factsheets/",
    "Quantum":"https://www.quantumamc.com/factsheets/combined/-1/0/0",
    "DSP":"https://www.dspim.com/factsheets",
    "Edelweiss":"https://www.edelweissmf.com/downloads/factsheets",
    "Franklin Templeton":"https://www.franklintempletonindia.com/api/literature/v1/responseLitJson?type=download",
    "Groww":"https://www.growwmf.in/downloads/fact-sheet",
    "Helios":"https://www.heliosmf.in/downloads/",
    "ICICI Prudential":"https://www.archive.icicipruamc.com/downloads/factsheet-and-portfolio",
    "Invesco":"https://www.invescomutualfund.com/literature-and-form?tab=Factsheets",
    "ITI":"https://www.itiamc.com/downloads",
    "JM Financial":"https://www.jmfinancialmf.com/downloads/Factsheet/Factsheet",
    "Kotak":"https://www.kotakmf.com/Information/forms-and-downloads",
    "LIC":"https://www.licmf.com/downloads/factsheet",
    "Mahindra Manulife":"https://www.mahindramanulife.com/downloads#mandatory-disclosures",
    "Motilal Oswal":"https://www.motilaloswalmf.com/downloads/factsheets",
    "Navi":"https://navi.com/mutual-fund/downloads/factsheet",
    "Nippon India":"https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures",
    "NJ":"https://downloads.njmutualfund.com/downloads.php",
    "Old Bridge":"https://www.oldbridgemf.com/factsheet.html",
    "PPFAS":"https://amc.ppfas.com/downloads/factsheet/",
    "PGIM":"https://www.pgimindiamf.com/forms-and-updates/fund-factsheet",
    "quant":"https://quantmutual.com/downloads/factsheet",
    "Samco":"https://www.samcomf.com/downloads",
    "SBI":"https://www.sbimf.com/factsheets",
    "Shriram":"https://www.shriramamc.in/factsheet",
    "Sundaram":"https://www.sundarammutual.com/Downloads",
    "Tata":"https://www.tatamutualfund.com/information-documents",
    "Taurus":"https://www.taurusmutualfund.com/factsheet",
    "Trust":"https://www.trustmf.com/downloads?activeTab=factsheets",
    "Union":"https://unionmf.com/about-us/downloads/factsheets",
    "UTI":"https://www.utimf.com/downloads/fact-sheet",
    "WhiteOak":"https://mf.whiteoakamc.com/download",
    "Zerodha":"https://www.zerodhafundhouse.com/resources/fund-documents/",
    "HDFC":"https://www.hdfcfund.com/investor-services/factsheets",
    "HSBC":"https://www.assetmanagement.hsbc.co.in/en/mutual-funds/investor-resources?Doc=fund-factsheets",
    "Mirae Asset":"https://www.miraeassetmf.co.in/downloads/factsheet",
}
# Official document URLs already referenced by the application; fallback only,
# not a substitute for discovering future monthly publications.
FALLBACKS=[
"https://vatseelabs-s3.kotakmf.com/FAD/Factsheet/Factsheet-for-November-2026/KotakMFFactsheetNovember2026.pdf",
"https://www.boimf.in/docs/default-source/investorcorner/factsheets/factsheet-may-2022.pdf?sfvrsn=3f2c8194_4",
"https://www.dspim.com/media/pages/downloads/33cdbbf589-1791792494/dsp-factsheet-august-2026.pdf",
"https://www.icicipruamc.com/blob/downloads/Files/Historic%20Factsheets/2026-2027/Passive%20Simplified%20October%202026.pdf",
"https://files.hdfcfund.com/s3fs-public/2026-11/HDFC%20MF%20Factsheet%20-%2031st%20Oct%202026.pdf?VersionId=pGNpRf2MGweRjpP8Yizj2OYxoe9liE9G",
"https://www.motilaloswalmf.com/content/dam/motilal-mf/downloads/mf/factsheet/2026/nov/Factsheet%20October%202026%20Active.pdf",
"https://www.pgimindia.com/api/v1/brochure/about-us/image/Factsheet-October2026.pdf",
"https://www.sbimf.com/docs/default-source/scheme-factsheets/all-sbimf-schemes-factsheet-october-2026.pdf",
]
def document_path(url):
    parsed = urlparse(url)
    if (parsed.hostname,parsed.path) == ("www.lakshyafunds.com","/api/ext/fund-documents/fact-sheet/download"):
        return parse_qs(parsed.query).get("download_name",[""])[0]+".pdf"
    if (parsed.hostname,parsed.path) == ("downloads.njmutualfund.com","/viewfile.php"):
        return parse_qs(parsed.query).get("file",[""])[0]
    if (parsed.hostname,parsed.path) == ("bandhanmutual.com","/investor/v1/dashboard/download-doc"):
        return parse_qs(parsed.query).get("filepath",[""])[0]
    return parsed.path


def is_pdf(url):
    return urlparse(url).scheme=="https" and document_path(url).lower().endswith(".pdf")


def dated_pdf(url,title,today):
    if not is_pdf(url):return None
    host = urlparse(url).hostname
    path = unquote(urlparse(url).path)
    if host == "www.barodabnpparibasmf.in":
        match = re.fullmatch(r"/assets/download_documents/BBNPP_MF_Fund_Facts_([A-Za-z]+)_(20\d{2})_\d+\.pdf", path, re.I)
        if match:
            try:
                issue = dt.datetime.strptime(" ".join(match.groups()), "%B %Y").date()
            except ValueError:
                return None
            return (issue, url) if issue < today.replace(day=1) else None
    if host == "www.sundarammutual.com":
        hit = re.fullmatch(r"/uploaddir/consolidated_factsheet/Consolidated_Factsheet_(\d{2})_(20\d{2})_\d+_\d+\.pdf", path, re.I)
        if hit:
            month, year = map(int, hit.groups())
            if not 1 <= month <= 12:
                return None
            issue = dt.date(year, month, 1)
            return (issue, url) if issue <= today else None
    if host == "www.mahindramanulife.com":
        hit = re.fullmatch(r"/digital-factsheet/([A-Za-z]+)-(20\d\d)/PDF/[^/]+\.pdf",path,re.I)
        if not hit:
            return None
        try:
            period = dt.datetime.strptime(" ".join(hit.groups()),"%B %Y").date()
        except ValueError:
            return None
        return (period,url) if period < today.replace(day=1) else None
    if host == "www.trustmf.com":
        # The upload folder is not the reporting date. Require the listing title.
        if not re.fullmatch(r"[A-Za-z]+ 20\d\d",title):
            return None
        try:
            period = dt.datetime.strptime(title,"%B %Y").date()
        except ValueError:
            return None
        return (period,url) if period < today.replace(day=1) else None
    if host == "www.taurusmutualfund.com" and "Taurus_Times_" in path:
        title = "Factsheet " + title
    if urlparse(url).hostname == UTI_HOST:
        period = uti_period(url)
        return (period,url) if period and period < today.replace(day=1) else None
    if urlparse(url).hostname == "www.franklintempletonindia.com":
        hit = re.search(r"/Factsheet-as-on-([a-z]+)-(\d{1,2})-(20\d\d)_web\.pdf$",urlparse(url).path,re.I)
        if hit:
            try:
                day = dt.datetime.strptime(" ".join(hit.groups()), "%B %d %Y").date()
            except ValueError:
                return None
            return (day.replace(day=1),url) if day < today.replace(day=1) else None
    if urlparse(url).hostname == "x-docket.360.one" and re.fullmatch(
            r"/360_ONE_MF_[A-Za-z]+_20\d{2}_[a-f0-9]+\.pdf", urlparse(url).path, re.I):
        title = "Fund Factsheet"
    text=re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=20\d{2}(?!\d))|(?<=20\d{2})(?=Factsheet)"," ",title+" "+unquote(document_path(url).rsplit("/",1)[-1]))
    text=re.sub(r"[_-]+"," ",text)
    if not re.search(r"factsheet|fact sheet|the asset as on|\bnippon fs\b",text,re.I) and not re.search(r"/fact[ _-]?sheets?/",unquote(urlparse(url).path),re.I) and not (urlparse(url).hostname=="www.icicipruamc.com" and re.search(r"/Historic Factsheets/",unquote(urlparse(url).path),re.I) and re.search(r"\b(?:prudent|passive simplified)\b",text,re.I)):return None
    dates=set()
    for m in re.finditer(r"(?i)\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[\s_-]*(?:20)?(\d{2})\b",text):
        month=dt.datetime.strptime(m[1][:3].title(),"%b").month
        year=2000+int(m[2])
        dates.add(dt.date(year,month,1))
    # Numeric reporting dates in link titles or filenames, never directory upload dates.
    for m in re.finditer(r"(?<!\d)(20\d{2})[ ./](0?[1-9]|1[0-2])(?:[ ./](\d{1,2}))?(?!\d|[ ./]\d)",text):
        try:
            d=dt.date(int(m[1]),int(m[2]),int(m[3] or 1))
            dates.add(d.replace(day=1))
        except ValueError:return None
    for m in re.finditer(r"(?<!\d)(\d{1,2})[ ./](\d{1,2})[ ./](20\d{2})(?!\d)",text):
        try:
            d=dt.date(int(m[3]),int(m[2]),int(m[1]))
            dates.add(d.replace(day=1))
        except ValueError:return None
    if len(dates)!=1:return None
    d=dates.pop()
    # Some current issues report the previous month. Confirm in the PDF.
    if urlparse(url).hostname in ("media.bajajamc.com","x-docket.360.one","mutualfund.adityabirlacapital.com","carnelianmf.com","www.miraeassetmf.co.in","www.jmfinancialmf.com") and d == today.replace(day=1):
        return d,url
    return (d,url) if d.replace(day=calendar.monthrange(d.year,d.month)[1])<=today else None


def discovery_candidates(pdfs,today):
    """Deduplicate links and retain bounded evidence for unrecognized dates."""
    unique={}
    for url,title in pdfs:
        unique.setdefault(url,set()).add(title)
    dated=set()
    unknown=[]
    for url,titles in sorted(unique.items()):
        matches={d for title in titles if (d:=dated_pdf(url,title,today))}
        if len(matches)==1:dated.update(matches)
        elif not matches and re.search(r"fact[\s_-]*sheet",url+" "+" ".join(titles),re.I):
            unknown.append({"url":url,"title":sorted(titles)[0][:200]})
    return sorted(dated),unknown[:12]


def directory_sources(html):
    """AMFI's Next.js page embeds the directory before rendering its links."""
    import json
    text = html.replace(r'\"', '"')
    sources = {}
    for row in re.split(r'"mf_name"\s*:\s*"', text)[1:]:
        name = row.partition('"')[0].strip()
        match = re.search(r'"amc_monthly_mf_factsheets"\s*:\s*("[^"]*")', row)
        if not match:
            continue
        try:
            url = json.loads(match[1]).strip().rstrip("#")
            if urlparse(url).scheme == "https" and urlparse(url).hostname:
                sources[name] = url
        except ValueError:
            continue
    return sources


def embedded_pdfs(html):
    """Read quoted HTTPS PDF URLs in serialized page data without running scripts."""
    import html as entities
    text = entities.unescape(html).replace(r'\/', '/').replace(r'\u0026', '&')
    return sorted(set(re.findall(r"""https://[^"'<>\\\s]+?\.pdf(?:\?[^"'<>\\\s]*)?(?=["'<>\\\s]|$)""", text, re.I)))


def reporting_month(url, publication, text):
    """Some AMCs name the file after the issue month, one month after the data."""
    host = urlparse(url).hostname
    if host == UTI_HOST:
        dates = set(re.findall(r"Fund AUM/Folio as on \d{1,2}(?:st|nd|rd|th)? ([A-Za-z]+), (20\d\d)", text))
        return publication if dates == {(publication.strftime("%B"), str(publication.year))} else None
    if host == "www.trustmf.com":
        expected = publication.strftime("%B %Y").upper()
        return publication if "MONTHLY FACTSHEET "+expected in " ".join(text[:500].upper().split()) else None
    if host in ("www.miraeassetmf.co.in","carnelianmf.com"):
        pattern = r"(?:Monthly Factsheet|Data) as on (\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+),? (20\d\d)"
    elif host == "www.barodabnpparibasmf.in":
        if not re.search(r"/BBNPP_MF_Fund_Facts_", urlparse(url).path, re.I):
            return publication
        pattern = r"as on ([A-Za-z]+) (\d{1,2}), (20\d\d) \(Rs\. in Cr\.\)"
    elif host == "www.sundarammutual.com":
        if not urlparse(url).path.lower().startswith("/uploaddir/consolidated_factsheet/"):
            return publication
        pattern = r"AUM for month ([A-Za-z]+) (\d{1,2}), (20\d\d)"
    elif host == "www.boimf.in":
        pattern = r"All data as on ([A-Za-z]+) (\d{1,2}), (20\d\d)"
    elif host == "media.bajajamc.com":
        pattern = r"Data as on (\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+) (20\d\d)"
    elif host == "x-docket.360.one":
        pattern = r"AUM as on ([A-Za-z]+) (\d{1,2}), (20\d\d)"
        if "Monthly AUM as on" in text:
            pattern = r"([A-Za-z]+) (\d{1,2}), (20\d\d) \(Rs\. in Cr\.\)"
    elif host in ("mutualfund.adityabirlacapital.com","www.jmfinancialmf.com"):
        pattern = r"AUM as on ([A-Za-z]+) (\d{1,2}), (20\d\d)"
    else:
        return publication
    dates = []
    for a,b,y in re.findall(pattern, text, re.I):
        day,month = (a,b) if a.isdigit() else (b,a)
        try:
            dates.append(dt.datetime.strptime(f"{day} {month[:3]} {y}", "%d %b %Y").date())
        except ValueError:
            continue
    if not dates:
        return None
    from collections import Counter
    latest,count = Counter(d.replace(day=1) for d in dates).most_common(1)[0]
    if count * 2 <= len(dates):
        return None
    previous = (publication - dt.timedelta(days=1)).replace(day=1)
    return latest if latest in (previous,publication) else None


def kotak_publications(anchors):
    """Use only months advertised by Kotak's official flipbook links."""
    for url,_ in anchors:
        match = re.fullmatch(r"https://www\.kotakmf\.com/documents/factsheet([a-z]+)(20\d{2})/?", url, re.I)
        if not match:
            continue
        month = match[1].title()
        if month not in calendar.month_name:
            continue
        year = match[2]
        yield (f"https://vatseelabs-s3.kotakmf.com/FAD/Factsheet/Factsheet-for-{month}-{year}/"
               f"KotakMFFactsheet{month}{year}.pdf", "")


UTI_HOST = "d3ce1o48hc5oli.cloudfront.net"


def uti_feed_urls(today):
    issue = today.replace(day=1)
    for _ in range(2):
        yield f"https://www.utimf.com/api/get-fact-sheet?year={issue.year}&month={issue:%B}"
        issue = (issue - dt.timedelta(days=1)).replace(day=1)


def uti_period(url):
    """Fund Watch is published in the month after the reporting period."""
    if urlparse(url).hostname != UTI_HOST or not is_pdf(url):
        return None
    match = re.fullmatch(r"/s3fs-public/(20\d\d-\d\d)/uti_fund_watch_(?:active|passive)_([a-z]+_20\d\d)(?:_revised)?\.pdf", urlparse(url).path, re.I)
    if not match:
        return None
    try:
        issue = dt.datetime.strptime(match[2], "%B_%Y").date()
    except ValueError:
        return None
    if issue.strftime("%Y-%m") != match[1]:
        return None
    return (issue - dt.timedelta(days=1)).replace(day=1)


def uti_documents(payload):
    for row in payload.get("rows", []):
        url = row.get("doc")
        if isinstance(url, str) and uti_period(url):
            yield url
