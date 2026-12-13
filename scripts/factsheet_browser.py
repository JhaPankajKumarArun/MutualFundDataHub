"""Collect public monthly documents from JavaScript-only AMC pages."""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import urlparse, urljoin

from factsheet_sources import SOURCES, dated_pdf, embedded_pdfs
from datetime import date, timedelta

HOSTS = {
    "Axis": "www.axismf.com", "ITI": "itiamc.com", "Bandhan": "bandhanmutual.com",
    "NJ": "downloads.njmutualfund.com", "JM Financial": "www.jmfinancialmf.com",
    "Trust": "www.trustmf.com", "Navi":"public-assets.prod.navi-tech.in",
    "Tata":"betacms.tatamutualfund.com", "Taurus":"www.taurusmutualfund.com",
    "Mahindra Manulife":"www.mahindramanulife.com",
}


def mahindra_documents(directory, listing):
    from concurrent.futures import ThreadPoolExecutor
    import requests
    from bs4 import BeautifulSoup
    pages = sorted({row["Link"] for row in listing if row.get("Link","").startswith(directory)})
    def read(page):
        try:
            res = requests.get(page,timeout=20)
            res.raise_for_status()
            soup = BeautifulSoup(res.content,"html.parser")
            return [urljoin(page,a["href"]) for a in soup.select('a[href^="../PDF/"]')]
        except requests.RequestException:
            print("::warning::Mahindra scheme page unavailable",page)
            return []
    with ThreadPoolExecutor(max_workers=3) as pool:
        return {u for group in pool.map(read,pages) for u in group if u.startswith(directory+"PDF/")}


async def discover(browser, name, root):
    context = await browser.new_context()
    page = await context.new_page()
    urls = set()
    files = {}
    titles = {}
    received = asyncio.Event()

    async def read_axis(response):
        if response.url.endswith("/cms/latestupdates") and response.ok:
            try:
                urls.update(embedded_pdfs(await response.text()))
            finally:
                received.set()

    async def skip_media(route):
        if route.request.resource_type in ("image","font","media"):
            await route.abort()
        else:
            await route.continue_()
    await page.route("**/*",skip_media)

    def observe(request):
        if urlparse(request.url).hostname == HOSTS[name] and ".pdf" in request.url.lower():
            urls.add(request.url)

    context.on("request", observe)
    if name == "Axis":
        page.on("response", read_axis)
    try:
        await page.goto(SOURCES[name], wait_until="domcontentloaded", timeout=60000)
        if name == "Axis":
            await asyncio.wait_for(received.wait(), 50)
        elif name == "Taurus":
            await page.select_option("select[aria-label='Select Year']",label=str((date.today().replace(day=1)-timedelta(days=1)).year))
            await page.get_by_text("Apply",exact=True).first.evaluate("e=>e.click()")
            await page.locator('a[href*="Taurus_Times_"]').first.wait_for(state="attached")
            urls.update(await page.locator('a[href*="Taurus_Times_"]').evaluate_all("a=>a.map(e=>e.href)"))
        elif name == "Navi":
            period = date.today().replace(day=1)-timedelta(days=1)
            year = period.year - int(period.month < 4)
            await page.locator('select[name=financial_year]').select_option(label=f"{year}-{year+1}",force=True)
            await page.locator('select[name=duration]').select_option(label=period.strftime("%B"),force=True)
            selector='a[href*="Factsheet" i][href$=".pdf" i]'
            await page.locator(selector).first.wait_for(state="attached")
            urls.update(await page.locator(selector).evaluate_all("a=>a.map(e=>e.href)"))
        elif name == "Tata":
            period = date.today().replace(day=1)-timedelta(days=1)
            selector='a[href*="Factsheet" i][href$=".pdf" i]'
            await page.get_by_text("Submit",exact=True).first.wait_for(state="attached")
            await page.wait_for_timeout(4000)
            for _ in range(2):
                urls.update(await page.locator(selector).evaluate_all("a=>a.map(e=>e.href)"))
                if urls:
                    break
                current=page.get_by_text(period.strftime("%B"),exact=True).first
                await current.evaluate("e=>e.click()")
                period=period.replace(day=1)-timedelta(days=1)
                await page.get_by_text(period.strftime("%B"),exact=True).first.evaluate("e=>e.click()")
                await page.get_by_text("Submit",exact=True).first.evaluate("e=>e.click()")
                await page.wait_for_timeout(4000)
            urls.update(await page.locator(selector).evaluate_all("a=>a.map(e=>e.href)"))
        elif name == "Mahindra Manulife":
            # The initial server-rendered link is replaced by the live issue after hydration.
            await page.wait_for_timeout(12000)
            link = page.locator('a[href*="/digital-factsheet/"]').first
            landing = await link.evaluate("e=>e.href")
            if not landing.startswith("https://www.mahindramanulife.com/digital-factsheet/"):
                raise ValueError("Unexpected factsheet host")
            directory = urljoin(landing, "./")
            async with page.expect_response(lambda res:res.url==urljoin(directory,"input.json") and res.ok) as response:
                await page.goto(landing,wait_until="domcontentloaded",timeout=60000)
            listing = await (await response.value).json()
            urls.update(await asyncio.to_thread(mahindra_documents,directory,listing))
        elif name == "ITI":
            await page.locator('[aria-label*="Download Factsheet"]').first.evaluate("e=>e.click()")
            await page.wait_for_timeout(5000)
        else:
            if name == "Trust":
                button = page.locator('#pdf-factsheets button[aria-label^="Download:"]').first
                title = (await button.get_attribute("aria-label")).split(":",1)[1].strip()
                async with page.context.expect_page(timeout=15000) as opened:
                    await button.evaluate("e=>e.click()")
                pdf = await opened.value
                await pdf.wait_for_load_state("domcontentloaded")
                if urlparse(pdf.url).hostname != HOSTS[name]:
                    raise ValueError("Unexpected Trust host")
                titles[pdf.url] = title
                await page.evaluate("""url=>{const a=document.createElement('a');a.id='public-report';
                    a.href=url;document.body.appendChild(a)}""", pdf.url)
                link=page.locator("#public-report")
            elif name == "Bandhan":
                await page.get_by_text("Factsheet", exact=True).first.locator("../..").locator("button").first.evaluate("e=>e.click()")
                link = page.get_by_text(re.compile(r"^[A-Za-z]+ 20\d\d$")).first.locator("../..").locator("button").first
            else:
                selector = {"NJ":'a[href*="viewfile.php?file=NJ-"][href*="factsheet" i]',
                            "JM Financial":'a[href*="Factsheet/Factsheet"][href$=".pdf"]',
                            "Trust":'#pdf-factsheets button[aria-label^="Download:"]'}[name]
                link = page.locator(selector).first
            async with page.expect_download(timeout=80000) as event:
                await link.evaluate("e=>{if(e.tagName==='A')e.download='factsheet.pdf';e.click()}")
            download = await event.value
            if urlparse(download.url).hostname == HOSTS[name]:
                path = root / (name + ".pdf")
                await download.save_as(path)
                with path.open("rb") as pdf:
                    valid = pdf.read(4) == b"%PDF"
                if valid:
                    urls.add(download.url)
                    files[download.url] = path.name
        candidates = [pair for u in urls if urlparse(u).hostname == HOSTS[name]
                      and (pair := dated_pdf(u, titles.get(u,""), date.today()))]
        if not candidates:
            raise ValueError("No dated factsheet")
        latest = max(d for d,u in candidates)
        return {u:{"filename":files.get(u),"title":titles.get(u,"")} for d,u in candidates if d==latest}
    finally:
        await context.close()


async def main(root, executable=None):
    from playwright.async_api import async_playwright
    root.mkdir(exist_ok=True,parents=True)
    result = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=executable)
        limit = asyncio.Semaphore(3)

        async def collect(name):
            async with limit:
                try:
                    records = await asyncio.wait_for(discover(browser,name,root),180)
                    result.update(records)
                    print(name, len(records), "monthly documents",flush=True)
                except Exception as exc:
                    print("::warning::Factsheet discovery failed",name,type(exc).__name__,flush=True)
        await asyncio.gather(*(collect(name) for name in HOSTS))
        await browser.close()
    (root/"documents.json").write_text(json.dumps(result,indent=2))


if __name__ == "__main__":
    import sys
    asyncio.run(main(Path(sys.argv[1])))
