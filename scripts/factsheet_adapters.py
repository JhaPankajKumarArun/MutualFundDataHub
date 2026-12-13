"""Public factsheet page adapters; no portfolio data or network access."""
import re
from urllib.parse import urlparse
from factsheet_metrics import metrics, hsbc_metrics, hsbc_details, hsbc_performance, profile_metrics, profile_details, expense_metrics, labelled_performance, holdings_metrics, allocation_metrics
def norm(s):
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
def extract(page, names):
    lines=[norm(x) for x in page.splitlines() if x.strip()]
    # Only accept a unique exact scheme heading and an explicit primary benchmark label.
    matches={line for line in lines if line in names}
    if not matches:
        # Layout extraction can place a heading beside another column.
        matches=set()
        for line in lines[:12]:
            for boundary in re.finditer(" ",line):
                prefix=line[:boundary.start()]
                if prefix in names:matches.add(prefix)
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
        if re.search(r"(?im)^\s*Fund Details\b",page):
            fields.update(expense_metrics(page))
            performance=labelled_performance(page)
            if performance:fields["publishedPerformance"]=performance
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

class MonthlyAssetsAdapter(GenericAdapter):
    amount = r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?"

    def __init__(self, name):
        self.name = name

    def rows(self, page, names):
        heading = page.strip().split("\n", 1)[0].strip()
        if self.name == "kotak":
            if re.fullmatch(r"Fund Facts \| [A-Za-z]+ 20\d\d", heading, re.I):
                heading += " " + page.strip().partition("\n")[2].strip().partition("\n")[0]
            title = re.fullmatch(r"Fund Facts \| ([A-Za-z]+) (20\d\d)\s+(KOTAK .+)", heading, re.I)
            if not title:
                return super().rows(page, names)
            name = norm(title[3])
            # Exclude the neighbouring performance table in pdftotext -layout.
            column = "\n".join(line[:69].strip(" \x03") for line in page.splitlines() if line[:69].strip())
            date = rf"(?:{title[1]}|{title[1][:3]}) \d{{1,2}}, {title[2]} \(Rs\. in Cr\.\)"
            pattern = rf"^Monthly (AUM|AAUM) as on\n{self.amount}\n{date}$"
        else:
            name = norm(re.split(r"\s+\(erstwhile\b", heading, flags=re.I)[0])
            # The portfolio column can occupy intervening lines.
            offsets = {m.start() for line in page.splitlines()
                       for m in re.finditer(r"\b(?:TOTAL|MONTHLY AVERAGE) AUM\b", line, re.I)}
            if len(offsets) != 1:
                return super().rows(page, names)
            start = offsets.pop()
            cells = (line[start:start+30].strip() for line in page.splitlines())
            column = "\n".join(cell for cell in cells if cell)
            pattern = rf"^(TOTAL AUM|MONTHLY AVERAGE AUM)\n{self.amount} Cr\.$"
        if name not in names or not name.startswith(self.name + " "):
            return super().rows(page, names)
        fields = {}
        hits = re.findall(pattern, column, re.M | re.I)
        for label, whole, fraction in hits:
            key = "aum" if label.upper() in ("AUM", "TOTAL AUM") else "averageAum"
            if key in fields:
                return []
            fields[key] = {"value":float(whole.replace(",", "") + fraction), "unit":"Cr"}
        if not fields:
            return super().rows(page, names)
        rows = super().rows(page, names)
        if rows and rows[0][0] == name:
            rows[0][2].update(fields)
            return rows
        return [(name, None, fields)]

class LabelledAssetsAdapter(GenericAdapter):
    """Only accept explicit crore amounts under an exact AMC scheme heading."""
    amount = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    labels = {
        "bank of india": r"(AA?UM)[ \t]+[`₹]",
        "sundaram": r"(AA?UM) \(Cr\)[ \t]+[\uf156₹`]",
        "jm": r"(AA?UM) as on [A-Za-z]+ \d{1,2}, 20\d\d[ \t]+Rs\.",
        "bandhan": r"(AA?UM) as on [A-Za-z]+ \d{1,2},[^\n]*\n[ \t]*₹",
        "navi": r"(AA?UM)[ \t]+₹",
        "tata": r"(AA?UM) as on [A-Za-z]+ \d{1,2}, 20\d\d[ \t]+₹",
        "mahindra manulife": r"Monthly (AA?UM)[ \t]*:[ \t]*Rs\.?",
        "taurus": r"(Month End AUM|Monthly Average AUM)[ \t]*:[ \t]*`",
        "trustmf": r"(Month end AUM)[ \t]*:?[ \t]*`",
        "axis": r"(AA?UM) as on [A-Za-z]+ \d{1,2}, 20\d\d[ \t]+₹",
        "ask": r"(AA?UM):[ \t]*₹",
        "mirae asset": r"(Net AUM|AAUM):[ \t]*₹",
        "the wealth company": r"(AA?UM) as on \d{1,2}(?:st|rd|nd|th)? [A-Za-z]+[‘’']\d{2}[ \t]*`",
        "franklin": r"(AA?UM) \(latest month end\)\s*:\s*`",
        "nj": r"(AA?UM) as on \d{2}/\d{2}/20\d{2}:[ \t]*₹",
        "aditya birla sun life": r"(AA?UM) as on [A-Za-z]+ \d{1,2}, 20\d\d[ \t]+₹",
        "groww": r"(AA?UM)\s+`",
        "abakkus": r"(AA?UM)\s+\(latest month end\)\s*:\s*`",
        "capitalmind": r"(AA?UM)\s+\(month-end\)\s*₹",
        "angel one": r"(Month End AUM|Monthly Average AUM):\s*Rs\.",
        "unifi": r"(AA?UM)\s+\([A-Za-z]+ (?:\d{1,2}, )?20\d\d\)\s*₹",
        "canara robeco": r"(AA?UM)\s*:\s*\(latest month[^\n]*\n[ \t]*`",
    }

    def __init__(self, prefix):
        self.name = prefix

    def rows(self, page, names):
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        if not lines:
            return []
        if self.name == "bank of india":
            headings = {norm(re.split(r"\s{2,}", line)[0]) for line in lines[:6]}
            matches = {name for name in headings if name.startswith("bank of india ") and name in names}
            if len(matches) != 1:
                return []
            name = matches.pop()
            fields = {}
            left = "\n".join(line[:55].strip() for line in page.splitlines())
            for label, key in (("LATEST AUM", "aum"), ("AVERAGE AUM", "averageAum")):
                values = set(re.findall(r"^" + label + r"\n+[`₹] *" + self.amount + r" Crs?\.", left, re.M))
                if len(values) == 1:
                    fields[key] = {"value": float(values.pop().replace(",", "")), "unit": "Cr"}
            if fields:
                return [(name, None, fields)]
        if self.name == "axis" and lines[0].upper() == "FACTSHEET" and len(lines)>1:
            lines = lines[1:]
        heading = re.split(r"\s{2,}", lines[0])[0]
        if self.name == "360 one":
            heading = heading.split(" Fund Facts |")[0]
        name = norm(heading)
        if name not in names or not name.startswith(self.name + " "):
            return super().rows(page, names)
        if self.name == "choice":
            column = page
            pattern = r"^[ \t]*(Monthly Average AUM|Month-end AUM) \(₹ crore\):[ \t]*" + self.amount + r"(?=\s|$)"
        elif self.name == "iti":
            column = page
            pattern = r"^[ \t]*(AA?UM) \(in ` Cr\)[ \t]+" + self.amount + r"(?=\s|$)"
        elif self.name == "bajaj finserv" and "AUM as on" in page:
            column = "\n".join(line[:52].strip() for line in page.splitlines() if line[:52].strip())
            pattern = (r"^(AA?UM) as on [A-Za-z]+ \d{1,2},\n₹ *" + self.amount +
                       r" Cr\n20\d{2}$")
        elif self.name == "bajaj finserv":
            if not re.search(r"\*AUM \(IN ` CRORE\)", page, re.I):
                return super().rows(page, names)
            column = page
            pattern = r"^[ \t]*(Month end AUM|AAUM)[ \t]+" + self.amount + r"(?=\s|$)"
        elif self.name == "baroda bnp paribas":
            column = "\n".join(line[:62].strip(" \x03") for line in page.splitlines() if line[:62].strip())
            pattern = (r"^Monthly (AA?UM)\n" + self.amount +
                       r"\nas on [A-Za-z]+ \d{1,2}, 20\d\d \(Rs\. in Cr\.\)$")
        elif self.name in ("invesco india", "360 one"):
            width = 62 if self.name == "360 one" else 56
            cells = (line[:width].strip(" \x03") for line in page.splitlines())
            column = "\n".join(cell for cell in cells if cell)
            if self.name == "360 one":
                # Some columns put the date above the average instead of below it.
                column = re.sub(r"^(Monthly AAUM as on)\n([A-Za-z]+ \d{1,2}, 20\d\d \(Rs\. in Cr\.\))\n([\d,.]+)$",
                                r"\1\n\3\n\2", column, flags=re.M)
            pattern = (r"^Monthly (AA?UM) as on\n" + self.amount +
                       r"\n[A-Za-z]+ \d{1,2}, 20\d\d \(Rs\. in Cr\.\)$")
        else:
            column = page
            pattern = (r"^[ \t]*" + self.labels[self.name] + r"[ \t]*" +
                       self.amount + r"[ \t]+(?:Crores?|Crs?)\.?(?=\s|$)")
        values = {}
        for label, value in re.findall(pattern, column, re.I | re.M):
            key = "aum" if label.lower() in ("aum", "month end aum", "month-end aum", "net aum") else "averageAum"
            values.setdefault(key, set()).add(float(value.replace(",", "")))
        fields = {key: {"value":next(iter(v)), "unit":"Cr"} for key,v in values.items() if len(v)==1}
        if not fields:
            return super().rows(page, names)
        # Only read plan values immediately following a Base Expense Ratio header.
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        ratios = {}
        for i,line in enumerate(lines):
            if not re.match(r"^Base Expense Ratio\b", line, re.I):
                continue
            for row in lines[i+1:i+3]:
                hit = re.match(r"^(Direct|Regular) Plan\s*:?\s*(\d+(?:\.\d+)?)%(?=\s|$)", row, re.I)
                if hit:
                    ratios.setdefault(hit[1].lower()+"BER",set()).add(float(hit[2]))
        fields.update({key:{"value":next(iter(v)), "unit":"%"} for key,v in ratios.items() if len(v)==1})
        rows = super().rows(page, names)
        if rows and rows[0][0] == name:
            rows[0][2].update(fields)
            return rows
        return [(name,None,fields)]

class UTIAdapter(GenericAdapter):
    name = "uti"

    def rows(self, page, names):
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        if not lines:
            return []
        offset = int(lines[0] == "Category" and len(lines)>1)
        heading = re.sub(r"^UTI\s+", "UTI ", lines[offset])
        heading = re.split(r"\s{2,}|\s+\(erstwhile\b", heading, flags=re.I)[0]
        if offset:
            heading = re.sub(r" (?:Sectoral|Thematic|Income Plus Arbitrage|Other Schemes -|Exchange Traded|Fund of Fund)$", "", heading)
        name = norm(heading)
        if name not in names:
            name = re.sub(r"\bnifty(?=200\b)", "nifty ", name)
        if not name.startswith("uti ") or name not in names:
            return []
        if not re.search(r"Fund AUM/Folio as on", page, re.I):
            return []
        fields = {}
        for key,label in (("aum","Closing AUM"), ("averageAum","Fund Size Monthly Average")):
            hits = re.findall(r"^[ \t]*"+label+r"[ \t]*:[ \t]*[`₹][ \t]*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?[ \t]+Crore\b",page,re.I|re.M)
            if len(hits)==1:
                whole,frac=hits[0]
                fields[key]={"value":float(whole.replace(",","")+frac),"unit":"Cr"}
        if not fields:
            return []
        column = [line[:55].strip() for line in page.splitlines() if line[:55].strip()]
        headers = [i for i,line in enumerate(column) if line.startswith("Month-end Total Expense Ratio (%)")]
        if len(headers)==1:
            for line in column[headers[0]+1:headers[0]+3]:
                hit = re.fullmatch(r"(Regular|Direct)\s*:\s*(\d+(?:\.\d+)?)",line)
                if hit and 0 < float(hit[2]) <= 10:
                    fields[hit[1].lower()+"TER"]={"value":float(hit[2]),"unit":"%"}
        return [(name,None,fields)]


class MonarchAdapter(GenericAdapter):
    name = "monarch"

    def rows(self, page, names):
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        matches = {norm(line) for line in lines[:5] if norm(line).startswith("monarch ") and norm(line) in names}
        if len(matches) != 1:
            return []
        for i,line in enumerate(lines):
            if re.match(r"Month-end AUM\s+Monthly Average AUM\b",line):
                cells = lines[i+1:i+5]
                if len(cells)!=4 or not all(re.fullmatch(r"[\d,]+\.\d+", cells[j]) for j in (0,2)):
                    continue
                if not all(cells[j].startswith("₹ crore,") for j in (1,3)):
                    continue
                fields = {key:{"value":float(cells[j].replace(",","")), "unit":"Cr"}
                          for key,j in (("aum",0),("averageAum",2))}
                return [(matches.pop(),None,fields)]
        return []


class CarnelianAdapter(GenericAdapter):
    name = "carnelian"

    def rows(self, page, names):
        heading = norm(page.strip().partition("\n")[0])
        if heading not in names or not heading.startswith("carnelian "):
            return []
        # AUM units are missing on some pages. Only read the named TER table.
        column = [line[:52].strip() for line in page.splitlines() if line[:52].strip()]
        if column.count("Expense Ratio") != 1:
            return []
        i = column.index("Expense Ratio")
        fields = {}
        for line in column[i+1:i+3]:
            hit = re.fullmatch(r"(Regular|Direct) Plan: TER\s+(\d+\.\d+)",line)
            if hit and 0 < float(hit[2]) <= 10:
                fields[hit[1].lower()+"TER"] = {"value":float(hit[2]),"unit":"%"}
        return [(heading,None,fields)] if len(fields)==2 else []


class LakshyaAdapter(GenericAdapter):
    name = "lakshya"

    def rows(self, page, names):
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        matches = {norm(x) for x in lines if norm(x).startswith("lakshya ") and norm(x) in names}
        if len(matches)!=1:
            return []
        headers = [i for i,line in enumerate(lines) if re.fullmatch(
            r"Direct Growth NAV\s+Regular Growth NAV\s+Month-end AUM \(₹ crore\)\s+Monthly average AUM",line,re.I)]
        if len(headers)!=1 or headers[0]+2>=len(lines):
            return []
        units,values=lines[headers[0]+1:headers[0]+3]
        hit = re.fullmatch(r"₹[\d,.]+\s+₹[\d,.]+\s+(\d+\.\d+)\s+(\d+\.\d+)",values)
        if not hit or units!="(AAUM) (₹ crore)":
            return []
        return [(matches.pop(),None,{"aum":{"value":float(hit[1]),"unit":"Cr"},
                                     "averageAum":{"value":float(hit[2]),"unit":"Cr"}})]


ADAPTERS={
    "www.lakshyafunds.com":LakshyaAdapter(),
    "www.mahindramanulife.com":LabelledAssetsAdapter("mahindra manulife"),
    "public-assets.prod.navi-tech.in":LabelledAssetsAdapter("navi"),
    "betacms.tatamutualfund.com":LabelledAssetsAdapter("tata"),
    "www.taurusmutualfund.com":LabelledAssetsAdapter("taurus"),
    "www.trustmf.com":LabelledAssetsAdapter("trustmf"),
    "bandhanmutual.com":LabelledAssetsAdapter("bandhan"),
    "www.jmfinancialmf.com":LabelledAssetsAdapter("jm"),
    "www.monarchamc.in":MonarchAdapter(),
    "carnelianmf.com":CarnelianAdapter(),
    "www.axismf.com":LabelledAssetsAdapter("axis"),
    "www.askmutualfund.com":LabelledAssetsAdapter("ask"),
    "www.franklintempletonindia.com":LabelledAssetsAdapter("franklin"),
    "www.wealthcompanyamc.in":LabelledAssetsAdapter("the wealth company"),
    "www.miraeassetmf.co.in":LabelledAssetsAdapter("mirae asset"),
    "choicemf.com":LabelledAssetsAdapter("choice"),
    "itiamc.com":LabelledAssetsAdapter("iti"),
    "downloads.njmutualfund.com":LabelledAssetsAdapter("nj"),
    "d3ce1o48hc5oli.cloudfront.net":UTIAdapter(),
    "mutualfund.adityabirlacapital.com":LabelledAssetsAdapter("aditya birla sun life"),
    "x-docket.360.one":LabelledAssetsAdapter("360 one"),
    "www.sundarammutual.com":LabelledAssetsAdapter("sundaram"),
    "www.barodabnpparibasmf.in":LabelledAssetsAdapter("baroda bnp paribas"),
    "www.boimf.in":LabelledAssetsAdapter("bank of india"),
    "media.bajajamc.com":LabelledAssetsAdapter("bajaj finserv"),
    "assets-netstorage.growwmf.in":LabelledAssetsAdapter("groww"),
    "www.abakkusmf.com":LabelledAssetsAdapter("abakkus"),
    "capitalmindmf.com":LabelledAssetsAdapter("capitalmind"),
    "cms.angelonemf.com":LabelledAssetsAdapter("angel one"),
    "unifimf.com":LabelledAssetsAdapter("unifi"),
    "www.canararobeco.com":LabelledAssetsAdapter("canara robeco"),
    "www.invescomutualfund.com":LabelledAssetsAdapter("invesco india"),
    "vatseelabs-s3.kotakmf.com":MonthlyAssetsAdapter("kotak"),
    "www.dspim.com":MonthlyAssetsAdapter("dsp"),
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
