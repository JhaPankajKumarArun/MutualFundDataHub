import unittest
from datetime import date

from factsheet_adapters import adapter_for, GenericAdapter
from factsheet_sources import dated_pdf


class MonthlyAssetTests(unittest.TestCase):
    def test_kotak_layout(self):
        adapter = adapter_for("https://vatseelabs-s3.kotakmf.com/file.pdf")
        page = """Fund Facts | November 2026
                 KOTAK LARGE CAP FUND
 Monthly AUM as on                                                        Other column
                                                     11,758.22            Other column
 November 30, 2026 (Rs. in Cr.)
 Monthly AAUM as on
                                                     11,333.23
 November 30, 2026 (Rs. in Cr.)\x03"""
        names = {"kotak large cap fund"}
        fields = adapter.rows(page, names)[0][2]
        self.assertEqual(fields["aum"], {"value": 11758.22, "unit": "Cr"})
        self.assertEqual(fields["averageAum"]["value"], 11333.23)
        self.assertFalse(adapter.rows(page.replace("November 30", "October 31"), names))

    def test_dsp_layout(self):
        adapter = adapter_for("https://www.dspim.com/file.pdf")
        page = """DSP Flexi Cap Fund (Erstwhile known as DSP Equity Fund)
TOTAL AUM                                        Company
12,500 Cr.
MONTHLY AVERAGE AUM                              Finance
                                                 Other company
12,518 Cr.                                       Company"""
        names = {"dsp flexi cap fund"}
        fields = adapter.rows(page, names)[0][2]
        self.assertEqual(fields["aum"]["value"], 12500)
        self.assertEqual(fields["averageAum"]["value"], 12518)
        shifted = page.replace("\n", "\n" + " " * 140)
        self.assertEqual(adapter.rows(shifted, names)[0][2], fields)
        self.assertFalse(adapter.rows(page.replace("Cr.", "Lakhs"), names))
        self.assertFalse(adapter.rows(page + "\nTOTAL AUM\n100 Cr.", names))

    def test_generic_plan_metrics(self):
        page = """Example Fund
Fund Details
Expense Ratio
    BER~           TER~
Regular Plan    1.20%    1.50%
Direct Plan    0.40%    0.60%
Fund Performance (CAGR)
Period    Regular Plan    Benchmark    Direct Plan
3 Years    10%    11%    12%"""
        fields = GenericAdapter().rows(page, {"example fund"})[0][2]
        self.assertEqual(fields["directTER"]["value"], 0.6)
        self.assertEqual(fields["publishedPerformance"]["3Y"]["regular"], 10)
        self.assertFalse(GenericAdapter().rows(page + "\nOther Fund", {"example fund", "other fund"}))

    def test_samco_dates(self):
        for filename, month in [("FactsheetAugust2025_1756654934", 8), ("June2025Factsheet_1719983821", 6)]:
            url = "https://media.samcomf.com/" + filename + ".pdf"
            self.assertEqual(dated_pdf(url, "", date(2026, 1, 1)), (date(2025, month, 1), url))
            self.assertIsNone(dated_pdf(url, "March 2025", date(2026, 1, 1)))


class SourceTests(unittest.TestCase):
    def test_embedded_sources(self):
        from factsheet_sources import directory_sources, embedded_pdfs
        page = r'{\"mf_name\":\"Example Mutual Fund\",\"amc_monthly_mf_factsheets\":\"https://example.org/a?x=1\u0026y=2\"}'
        self.assertEqual(directory_sources(page), {"Example Mutual Fund":"https://example.org/a?x=1&y=2"})
        self.assertFalse(directory_sources(page.replace("https:", "http:")))
        self.assertEqual(embedded_pdfs(r'{"url":"https:\/\/example.org\/a.pdf?v=3"}'), ["https://example.org/a.pdf?v=3"])

    def test_issue_month(self):
        from factsheet_sources import reporting_month
        issue = date(2026,7,1)
        url = "https://media.bajajamc.com/file.pdf"
        self.assertEqual(reporting_month(url,issue,"Data as on 30th June 2026"),date(2026,6,1))
        self.assertIsNone(reporting_month(url,issue,"Data as on 30th June 2024"))

    def test_groww(self):
        adapter = adapter_for("https://assets-netstorage.growwmf.in/a.pdf")
        page = "GROWW Multicap Fund\nAAUM   ` 2059.35 Cr.\nAUM   ` 2153.37 Cr.\nBase Expense Ratio (BER)\nRegular Plan   1.74%\nDirect Plan   0.34%"
        fields = adapter.rows(page, {"groww multicap fund"})[0][2]
        self.assertEqual(fields["aum"]["value"],2153.37)
        self.assertEqual(fields["directBER"]["value"],0.34)
        self.assertNotIn("directTER",fields)
        self.assertFalse(adapter.rows(page, {"other fund"}))

    def test_expense_identity_and_conflicts(self):
        from amfi_expenses import merge_disclosures
        row = {"TER_Date":"2026-11-30", "Scheme_Name":"Test Fund","NSDLSchemeCode":"ABC/123","D_TER":"0.35","R_TER":"1.5"}
        rows = [(row,"url"),({**row,"D_TER":"0.4"},"url")]
        nav = "Owner Mutual Fund\n123456;INF109K012R6;-;Test Fund;Direct;Growth"
        out = {}
        for owner in ("Wrong Mutual Fund","Owner Mutual Fund"):
            count = merge_disclosures(out,{owner:rows},date(2026,11,30),nav)
            self.assertEqual(count,int(owner.startswith("Owner")))
        self.assertEqual(out["123456"]["history"]["2026-11-30"]["metrics"],{"regularTER":{"value":1.5,"unit":"%"}})

    def test_coverage_rollover(self):
        from refresh_amc_factsheets import coverage_gaps
        rows=[{"name":"Test","_codes":{"1","2"},"catalogCodes":1,"amfiCodes":2}]
        gaps=coverage_gaps(rows,{"1":{"verifiedAsOf":"2025-11-30"}},date(2026,1,2))
        self.assertEqual(gaps["targetMonth"],"2025-12-31")
        self.assertEqual(gaps["staleAMCs"],["Test"])
        self.assertEqual(rows[0]["missingCodes"],1)

    def test_absl_publication_lag(self):
        from factsheet_sources import dated_pdf, reporting_month
        url="https://mutualfund.adityabirlacapital.com/absl-sebi-factsheet_december-2026.pdf"
        issue,_=dated_pdf(url,"",date(2026,12,13))
        page="Aditya Birla Sun Life Large Cap Fund\nAUM as on November 30, 2026   ₹ 31,439.85 Cr"
        self.assertEqual(reporting_month(url,issue,page),date(2026,11,1))
        self.assertIsNone(reporting_month(url,issue,"No reporting date"))
        rows=adapter_for(url).rows(page,{"aditya birla sun life large cap fund"})
        self.assertEqual(rows[0][2]["aum"]["value"],31439.85)

    def test_missing_or_zero_expenses(self):
        from amfi_expenses import merge_disclosures
        row = {"TER_Date":"2026-11-30","Scheme_Name":"Test ETF","NSDLSchemeCode":"ABC/123","D_TER":"0.0","R_TER":"0.15"}
        nav = "Owner Mutual Fund\n123456;INF109K012R6;-;Test ETF;;;100"
        data = {}
        merge_disclosures(data,{"Owner Mutual Fund":[(row,"url")]},date(2026,11,30),nav)
        self.assertNotIn("directTER",data["123456"]["history"]["2026-11-30"]["metrics"])

    def test_kotak_monthly_link(self):
        from factsheet_sources import FALLBACKS, kotak_publications
        links=[("https://www.kotakmf.com/documents/factsheetnovember2026",""),
               ("https://other.example/documents/factsheetnovember2026","")]
        self.assertEqual(list(kotak_publications(links)),[(FALLBACKS[0],"")])

    def test_uti_fund_watch(self):
        from factsheet_sources import uti_feed_urls, uti_documents, reporting_month
        from refresh_amc_factsheets import scheme_name
        url="https://d3ce1o48hc5oli.cloudfront.net/s3fs-public/2026-12/uti_fund_watch_active_december_2026.pdf?VersionId=x"
        self.assertIn("year=2026&month=December",list(uti_feed_urls(date(2027,1,2)))[1])
        self.assertEqual(list(uti_documents({"rows":[{"doc":url},{"doc":url.replace("2026-12","2026-11")}]})),[url])
        month = dated_pdf(url,"",date(2026,12,13))[0]
        page = """Category
UTI DIVIDEND YIELD FUND Thematic
Fund AUM/Folio as on 30th November, 2026
Fund Size Monthly Average : ` 12,442.10 Crore
Closing AUM : ` 12,891.62 Crore
Month-end Total Expense Ratio (%)*
Regular : 1.85
Direct : 1.00"""
        self.assertEqual(reporting_month(url,month,page),date(2026,11,1))
        self.assertIsNone(reporting_month(url,month,page.replace("November","October")))
        name=scheme_name("UTI - Dividend Yield Fund")
        self.assertEqual(name,"uti dividend yield fund")
        fields=adapter_for(url).rows(page,{name})[0][2]
        self.assertEqual(fields["aum"]["value"],12891.62)
        self.assertEqual(fields["averageAum"]["value"],12442.10)
        self.assertEqual(fields["directTER"]["value"],1.0)
        self.assertFalse(adapter_for(url).rows(page,{"uti"}))
