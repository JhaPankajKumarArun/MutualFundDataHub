import unittest
from build_amc_registry import build
from factsheet_sources import dated_pdf
from datetime import date

class RegistryTests(unittest.TestCase):
    def fixture(self):
        return {"amcCount":2,"amcUniverse":[
            {"name":"SBI Mutual Fund","amfiCodes":10,"codesWithMetrics":2,"catalogCodes":3},
            {"name":"Unknown Mutual Fund","amfiCodes":5,"codesWithMetrics":0,"catalogCodes":0}]}
    def test_registry(self):
        result=build(self.fixture())
        self.assertEqual(result["amcCount"],2)
        self.assertEqual(result["configuredSources"],1)
        self.assertEqual(result["amcsWithMetrics"],1)
        self.assertEqual(result["amcs"][0]["sourceStatus"],"configured_unverified")
        self.assertIsNone(result["amcs"][1]["factsheetSource"])
        self.assertEqual(result["amcs"][1]["sourceStatus"],"missing")
    def test_duplicate(self):
        data=self.fixture()
        data["amcUniverse"][1]=data["amcUniverse"][0]
        with self.assertRaises(ValueError): build(data)
    def test_count_mismatch(self):
        data=self.fixture()
        data["amcCount"]=3
        with self.assertRaises(ValueError): build(data)

class ReportingDateTests(unittest.TestCase):
    def test_invalid_numeric_day(self):
        self.assertIsNone(dated_pdf("https://example.com/factsheet-2026-10-123.pdf", "", date(2026,11,28)))
    def test_valid_numeric_day(self):
        url="https://example.com/factsheet-2026-10-31.pdf"
        self.assertEqual(dated_pdf(url, "", date(2026,11,28)), (date(2026,10,1),url))

if __name__=="__main__":
    unittest.main()
