"""Discover official monthly portfolio spreadsheet links; no redistribution."""
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

SOURCES = {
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
            links.add(link)
    return sorted(links)

if __name__ == "__main__":
    import json
    links = discover("PPFAS")
    print(json.dumps({"amc":"PPFAS","candidateCount":len(links),"links":links}, indent=2))
    if not links:
        raise SystemExit("No official spreadsheet candidates found")
