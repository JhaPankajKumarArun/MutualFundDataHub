"""Public factsheet page adapters; no portfolio data or network access."""
import re
from urllib.parse import urlparse
from factsheet_metrics import metrics, hsbc_metrics, hsbc_details, hsbc_performance, profile_metrics, profile_details, expense_metrics, labelled_performance, holdings_metrics, allocation_metrics
def norm(s):
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
def extract(page, names):
    lines=[norm(x) for x in page.splitlines() if x.strip()]
    # Only accept a unique exact scheme heading and an explicit primary benchmark label.
    matches={n for n in names if n in lines}
    if not matches:
        # Layout extraction can place a heading beside another column.
        matches={n for n in names if any(line.startswith(n+" ") for line in lines[:12])}
        matches={n for n in matches if not any(m.startswith(n+" ") for m in matches)}
    if len(matches)!=1:return None
    hits=re.findall(r"(?im)^\s*(?:AMFI\s+)?(?:Tier\s*I\s+)?Benchmark(?:\s+Index)?\s*[:\-]?\s*(Nifty\s+(?:50|500|Next\s+50|Midcap\s+150|Smallcap\s+250)\s*(?:\(\s*TRI\s*\)|TRI|Total Returns Index))\s*$",page)
    values={re.sub(r"\s+(?:\(\s*TRI\s*\)|TRI|Total Returns Index)$"," TRI",v,flags=re.I).strip() for v in hits}
    return next(iter(matches)),next(iter(values)) if len(values)==1 else None
def hsbc_profile(page,names):
    lines=[line.strip() for line in page.splitlines() if line.strip()]
    if not lines:return None
    name=norm(lines[0])
    if not name.startswith("hsbc ") or name not in names:return None
    if not any(line.startswith("Type of Scheme:") for line in lines[:8]):return None
    hits=set()
    for line in lines:
        m=re.match(r"(?i)^Benchmark Name:\s*(.+)$",line)
        if m:
            value=re.split(r"\s{2,}",m[1],maxsplit=1)[0].strip()
            # Accept only complete, explicitly identified TRI labels until other layouts are verified.
            if re.fullmatch(r"(?:Nifty|BSE|MSCI)\s+[A-Za-z0-9 &:/().+%-]+?\s+TRI",value,re.I) and not re.search(r"annualised|returns|benchmark|[+%]",value,re.I):hits.add(value)
    if len(hits)==1:return name,hits.pop()
    return name,None


class GenericAdapter:
    name="generic"
    def rows(self,page,names):
        match=extract(page,names)
        if not match:return []
        if not match[1] and not re.search(r"(?im)^\s*Fund Details\b",page):return []
        fields={**metrics(page),**holdings_metrics(page),**allocation_metrics(page)}
        return [(match[0],match[1],fields)] if match[1] or fields else []

class HSBCAdapter(GenericAdapter):
    name="hsbc"
    def rows(self,page,names):
        rows=super().rows(page,names)
        profile=hsbc_profile(page,names)
        if profile:
            fields={**hsbc_metrics(page),**hsbc_details(page),**profile_details(page),**expense_metrics(page),**holdings_metrics(page),**allocation_metrics(page)}
            performance={**hsbc_performance(page),**labelled_performance(page)}
            if performance:fields["publishedPerformance"]=performance
            rows.append((profile[0],profile[1],fields))
        return rows

class ProfileAdapter(GenericAdapter):
    def __init__(self,name,prefix):
        self.name=name
        self.prefix=prefix
    def rows(self,page,names):
        lines=[line.strip() for line in page.splitlines() if line.strip()]
        if not lines:return []
        name=norm(lines[0])
        if name not in names or not name.startswith(self.prefix+" "):return []
        if not any(re.match(r"Type of Scheme\s*:",line,re.I) for line in lines[:8]):return []
        if not any(re.match(r"Fund Details\b",line,re.I) for line in lines):return []
        hits={}
        for line in lines:
            m=re.match(r"Benchmark (?:Name|Index)\s*:\s*(.+)",line,re.I)
            if not m:continue
            value=re.split(r"\s{2,}",m[1],maxsplit=1)[0].strip()
            value=re.sub(r"\s*\(TRI\)$"," TRI",value,flags=re.I)
            if re.fullmatch(r"(?:Nifty|BSE|MSCI)\s+[A-Za-z0-9 &:/.-]+?\s+TRI",value,re.I) and not re.search(r"annualised|returns|benchmark",value,re.I):
                hits[norm(value)]=value
        benchmark=next(iter(hits.values())) if len(hits)==1 else None
        fields={**profile_metrics(page),**profile_details(page),**expense_metrics(page)}
        performance=labelled_performance(page)
        if performance:fields["publishedPerformance"]=performance
        return [(name,benchmark,fields)] if benchmark or fields else []

class PPFASAdapter(GenericAdapter):
    name="ppfas"
    def rows(self,page,names):
        lines=[line.strip() for line in page.splitlines() if line.strip()]
        if not lines:return []
        name=norm(re.split(r"\s{2,}",lines[0],maxsplit=1)[0])
        if name not in names or not name.startswith("parag parikh "):return []
        if not any(re.match(r"Type of Scheme\s*:",line,re.I) for line in lines[:4]):return []
        if not any(re.fullmatch(r"Fund Details",line,re.I) for line in lines):return []
        hits=set()
        fields={}
        for line in lines:
            m=re.match(r"Benchmark Name:\s*(.+)",line,re.I)
            if m:
                value=re.split(r"\s{2,}|\t+",m[1],maxsplit=1)[0].strip()
                value=re.sub(r"\s*\(TRI\)$"," TRI",value,flags=re.I)
                if re.fullmatch(r"(?:Nifty|BSE)\s+[A-Za-z0-9 &./-]+?\s+TRI",value,re.I):hits.add(value)
            m=re.match(r"AUM as on [A-Za-z]+ \d{1,2}, \d{4}:\s*[\x60₹]?\s*([\d,]+(?:\.\d+)?)\s+Crores?\b",line,re.I)
            if m:fields["aum"]={"value":float(m[1].replace(",","")),"unit":"Cr"}
        benchmark=next(iter(hits)) if len(hits)==1 else None
        from datetime import datetime
        for line in lines:
            m=re.match(r"Date of Inception / Allotment\s+([A-Za-z]+ \d{1,2}, \d{4})\b",line,re.I)
            if m:
                try:fields["inceptionDate"]=datetime.strptime(m[1],"%B %d, %Y").date().isoformat()
                except ValueError:pass
        return [(name,benchmark,fields)] if benchmark or fields else []

class HDFCAdapter(GenericAdapter):
    name="hdfc"
    def rows(self,page,names):
        from datetime import datetime
        lines=[x.strip() for x in page.splitlines() if x.strip()]
        if not lines:return []
        # Page headers can precede the scheme title; require an exact unique catalog match.
        titles={norm(re.split(r"\s{2,}",line)[0]) for line in lines[:6]}
        matches={n for n in titles if n in names and n.startswith("hdfc ")}
        if len(matches)!=1:return []
        name=next(iter(matches))
        if not any(re.match(r"FUND DETAILS\b",x,re.I) for x in lines[:25]):
            # Continuation pages must repeat the exact scheme heading and a known section.
            if not any(re.match(r"(?:Major Changes w\.r\.t previous month|QUANTITATIVE MEASURES|EXPENSE RATIO)\b",x,re.I) for x in lines):return []
            fields={**metrics(page),**expense_metrics(page)}
            return [(name,None,fields)] if fields else []
        hits=[]
        fields={}
        for i,line in enumerate(lines):
            if re.match(r"#Benchmark Name\b",line,re.I) and i+1<len(lines):
                v=re.split(r"\s{2,}",lines[i+1])[0]
                if re.fullmatch(r"(?:Nifty|BSE|CRISIL|IBX)[ A-Za-z0-9&:./+%()-]+\s*\(TRI\)",v,re.I):
                    hits.append(re.sub(r"\s*\(TRI\)$"," TRI",v,flags=re.I))
            if re.match(r"Date Of Inception / Allotment",line,re.I):
                for x in lines[i+1:i+4]:
                    m=re.match(r"([A-Za-z]+ \d{1,2}, \d{4})",x)
                    if m:
                        try:fields["inceptionDate"]=datetime.strptime(m[1],"%B %d, %Y").date().isoformat()
                        except ValueError:pass
                        break
            if re.match(r"Assets Under Management",line,re.I):
                for x in lines[i+1:i+5]:
                    m=re.search(r"₹\s*([\d,]+\.\d+)\s*Cr\.",x)
                    if m:
                        key="averageAum" if x.startswith("Average for Month") else "aum"
                        if key not in fields:fields[key]={"value":float(m[1].replace(",","")),"unit":"Cr"}
        benchmark=hits[0] if len(set(hits))==1 else None
        if len(lines)>1 and lines[1].lower().startswith("an open ended"):
            fields["schemeType"]=re.split(r"\s{2,}",lines[1])[0]
        # Only explicit labels and units; schema validation follows in refresh.
        fields={**metrics(page),**expense_metrics(page),**fields}
        return [(name,benchmark,fields)] if benchmark or fields else []


class ICICIAdapter(GenericAdapter):
    name="icici-prudential"
    def rows(self,page,names):
        lines=[line.strip() for line in page.splitlines() if line.strip()]
        titles={norm(re.split(r"\s{2,}|\s+\(An?\s",line,maxsplit=1,flags=re.I)[0]) for line in lines[:12]}
        matches={n for n in titles if n in names and n.startswith("icici prudential ")}
        if len(matches)!=1 or not re.search(r"\bScheme Details\b",page,re.I):return []
        fields={}
        for key,label in (("aum","Closing AUM"),("averageAum","Monthly AAUM")):
            hits=re.findall(r"\b"+label+r"\s+as on\s+\d{1,2}[- /][A-Za-z]{3,9}[- /]\d{2,4}\s*:\s*(?:Rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*crores?\b",page,re.I)
            values={float(v.replace(",","")) for v in hits}
            if len(values)==1:fields[key]={"value":values.pop(),"unit":"Cr"}
        fields={**metrics(page),**profile_details(page),**expense_metrics(page),**holdings_metrics(page),**allocation_metrics(page),**fields}
        performance=labelled_performance(page)
        if performance:fields["publishedPerformance"]=performance
        return [(next(iter(matches)),None,fields)] if fields else []

ADAPTERS={
    "www.icicipruamc.com":ICICIAdapter(),
    "files.hdfcfund.com":HDFCAdapter(),
    "www.hdfcfund.com":HDFCAdapter(),
    "amc.ppfas.com":PPFASAdapter(),
    "www.assetmanagement.hsbc.co.in":HSBCAdapter(),
    "www.motilaloswalmf.com":ProfileAdapter("motilal-oswal","motilal oswal"),
    "www.pgimindia.com":ProfileAdapter("pgim","pgim india"),
    "www.sbimf.com":ProfileAdapter("sbi","sbi"),
}
def adapter_for(url):
    return ADAPTERS.get(urlparse(url).hostname,GenericAdapter())
