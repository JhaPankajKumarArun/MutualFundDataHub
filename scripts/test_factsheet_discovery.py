"""Regression cases from public monthly AMC downloads."""
import unittest
from datetime import date
from unittest.mock import patch
from factsheet_sources import dated_pdf, discovery_candidates, reporting_month, SOURCES
from factsheet_adapters import adapter_for
from refresh_amc_factsheets import links, scheme_name


class DiscoveryTests(unittest.TestCase):
    def test_wrapped_downloads(self):
        urls = [
            "https://downloads.njmutualfund.com/viewfile.php?file=NJ-Factsheet-October-2026-20261127062500.pdf",
            "https://bandhanmutual.com/investor/v1/dashboard/download-doc?filepath=https%3A%2F%2Fexample.com%2Fbandhan-factsheet-oct-2026.pdf",
            "https://www.franklintempletonindia.com/download/en-in/fund-factsheets/123/Factsheet-as-on-October-30-2026_web.pdf",
            "https://www.taurusmutualfund.com/sites/default/files/downloads/Taurus_Times_Oct_2026.pdf",
            "https://www.mahindramanulife.com/digital-factsheet/October-2026/PDF/19_Fund.pdf",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(dated_pdf(url,"",date(2026,12,1)), (date(2026,10,1),url))
                self.assertIsNone(dated_pdf(url,"",date(2026,10,15)))

    def test_independent_period_checks(self):
        october = date(2026,10,1)
        url = "https://www.trustmf.com/Content/2026/11/TRUSTMF%20Fact_20261117102006.pdf"
        self.assertIsNone(dated_pdf(url, "", date(2026,12,13)))
        self.assertEqual(dated_pdf(url, "October 2026", date(2026,12,13))[0],october)
        self.assertEqual(reporting_month(url,october,"MONTHLY\nFACTSHEET\nOCTOBER 2026"),october)
        self.assertIsNone(reporting_month(url,october,"MONTHLY FACTSHEET SEPTEMBER 2026"))
        mirae="https://www.miraeassetmf.co.in/docs/active-factsheet-nov-2026.pdf"
        self.assertEqual(reporting_month(mirae,date(2026,11,1),"Data as on 31st October, 2026"),october)
        self.assertIsNone(reporting_month(mirae,date(2026,11,1),"Data as on 30 June 2026"))

    @patch("refresh_amc_factsheets.load")
    def test_relative_and_json_downloads(self,load):
        load.return_value.text='<a href="./assests/pdf/ASK_Liquid_fund_factsheet_Nov26.pdf">Read more</a>'
        self.assertTrue(links(SOURCES["ASK"])[0][0].startswith("https://www.askmutualfund.com/assests/"))
        load.return_value.text=r'{\"url\":\"/uploads/Factsheet_November_2026.pdf\"}'
        self.assertEqual(links(SOURCES["The Wealth Company"])[0][0],"https://www.wealthcompanyamc.in/uploads/Factsheet_November_2026.pdf")
        load.return_value.json.return_value={"data":[dict(reporting_month=11, reporting_year=2026, document_id="abc")]}
        rows=links(SOURCES["Lakshya"])
        self.assertEqual(discovery_candidates(rows,date(2026,12,1))[0][0][0],date(2026,11,1))

    def test_scheme_heading_and_units(self):
        for host,name,line in [
            ("www.axismf.com","Axis Large Cap Fund","AUM as on November 30, 2026   ₹ 33,371.92 Cr"),
            ("www.franklintempletonindia.com","Franklin India Large Cap Fund","AUM (latest month end) : ` 7047.53 crores"),
            ("itiamc.com","ITI Multi Cap Fund","AUM (in ` Cr)      1,474.89"),
            ("choicemf.com","Choice Gold ETF","Month-end AUM (₹ crore): 44.93"),
            ("www.mahindramanulife.com","Mahindra Manulife Liquid Fund","Monthly AUM : Rs 44.43 crores"),
            ("bandhanmutual.com","Bandhan Small Cap Fund","AUM as on November 30,\n  ₹ 2,473.86 Crores\n2026"),
        ]:
            with self.subTest(host=host):
                adapter=adapter_for("https://"+host+"/report.pdf")
                page=name+"\n"+line
                if host=="www.axismf.com":
                    page="FACTSHEET\n"+page
                rows=adapter.rows(page,{scheme_name(name)})
                self.assertEqual(rows[0][2]["aum"]["unit"],"Cr")
                self.assertFalse(adapter.rows(page,{"unrelated fund"}))
        self.assertEqual(scheme_name("MahindraManulife Banking & Financial Services Fund"),"mahindra manulife banking financial services fund")

    def test_lakshya_nav_columns_are_not_aum(self):
        page = """Lakshya Overnight Fund
Direct Growth NAV  Regular Growth NAV  Month-end AUM (₹ crore)  Monthly average AUM
(AAUM) (₹ crore)
₹1,010.5102   ₹1,010.2880   26.23   27.13"""
        adapter = adapter_for("https://www.lakshyafunds.com/download")
        names = {"lakshya overnight fund"}
        fields = adapter.rows(page,names)[0][2]
        self.assertEqual(fields["aum"]["value"],26.23)
        self.assertEqual(fields["averageAum"]["value"],27.13)
        self.assertFalse(adapter.rows(page.replace("₹ crore","₹ lakh"),names))

    def test_only_dated_mahindra_pdf_links(self):
        from factsheet_browser import mahindra_documents
        directory="https://www.mahindramanulife.com/digital-factsheet/October-2026/"
        rows=[{"Link":directory+"Equity/Fund.html"},{"Link":"https://example.org/"},{"Link":""}]
        with patch("requests.get") as get:
            get.return_value.content=b'<a href="../PDF/Fund.pdf">Report</a><a href="https://example.org/f.pdf">Other</a>'
            self.assertEqual(mahindra_documents(directory,rows),{directory+"PDF/Fund.pdf"})
            get.assert_called_once_with(rows[0]["Link"],timeout=20)

    def test_issue_month_and_assets(self):
        today = date(2026, 12, 13)
        url = "https://media.bajajamc.com/Bajaj-Finserv-Factsheet_Dec-2026.pdf"
        issue, _ = dated_pdf(url, "", today)
        self.assertEqual(reporting_month(url, issue, "Data as on 30th November 2026"), date(2026,11,1))
        self.assertIsNone(reporting_month(url, issue, "Data as on 30th June 2026"))
        page = "Bajaj Finserv Money Market Fund\nAUM as on November 30,\n₹ 4,111.08 Cr\n2026"
        rows = adapter_for(url).rows(page, {"bajaj finserv money market fund"})
        self.assertEqual(rows[0][2]["aum"]["value"], 4111.08)

    def test_360_fund_document_and_reordered_average(self):
        url = "https://x-docket.360.one/360_ONE_MF_November_2026_e620069c69.pdf"
        today = date(2026,12,13)
        month = date(2026,11,1)
        self.assertEqual(dated_pdf(url, "", today), (month,url))
        self.assertIsNone(dated_pdf(url.replace("_MF_", "_FORM_"), "", today))
        page = ("360 ONE ELSS Fund Fund Facts | November 2026\nMonthly AUM as on\n73.55\n"
                "November 30, 2026 (Rs. in Cr.)\nMonthly AAUM as on\nNovember 30, 2026 (Rs. in Cr.)\n71.19")
        self.assertEqual(reporting_month(url,month,page),month)
        fields = adapter_for(url).rows(page,{"360 one elss fund"})[0][2]
        self.assertEqual(fields["aum"]["value"],73.55)
        self.assertEqual(fields["averageAum"]["value"],71.19)
