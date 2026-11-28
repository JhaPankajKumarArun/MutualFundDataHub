"""Discover official monthly portfolio spreadsheet links; no redistribution."""
from urllib.parse import urljoin, urlparse, unquote
import re
import requests
from bs4 import BeautifulSoup

SOURCES = {
    "HSBC": "https://www.assetmanagement.hsbc.co.in/en/mutual-funds/investor-resources/information-library",
    "PPFAS": "https://amc.ppfas.com/downloads/portfolio-disclosure/",
}

def discover(amc, session=None):
    url = SOURCES[amc]
    session = session or requests.Session()
    response = session.get(url, timeout=30)
    response.raise_for_status()
    host = urlparse(url).hostname
    if urlparse(response.url).hostname != host:
        raise ValueError("Unexpected source redirect")
    links = set()
    for anchor in BeautifulSoup(response.text, "html.parser").find_all("a", href=True):
        link = urljoin(response.url, anchor["href"])
        parsed = urlparse(link)
        if parsed.scheme == "https" and parsed.hostname == host and parsed.path.lower().endswith((".xlsx", ".xls", ".zip")):
            label=unquote(parsed.path+" "+anchor.get_text(" ",strip=True)).lower()
            in_portfolios=False
            if amc=="HSBC":
                heading=anchor.find_previous(["h2","h3","h4"])
                in_portfolios=bool(heading and heading.get_text(" ",strip=True).casefold()=="fund portfolios")
            if amc=="HSBC" and (re.search(r"expense|(?:^|[-_ /])ter(?:[-_ /.]|$)|total.exp",label) or not (in_portfolios or re.search(r"portfolio|holdings",label))):
                continue
            if amc=="HSBC" and re.search(r"overlap|proxy.vote|trade.data|weekly|fortnight|half.year",label):
                continue
            links.add(link)
    return sorted(links)

if __name__ == "__main__":
    import argparse
    import json
    parser=argparse.ArgumentParser()
    parser.add_argument("--amc", choices=sorted(SOURCES), default="PPFAS")
    args=parser.parse_args()
    links = discover(args.amc)
    print(json.dumps({"amc":args.amc,"candidateCount":len(links),"links":links}, indent=2))
    if not links:
        raise SystemExit("No official spreadsheet candidates found")
