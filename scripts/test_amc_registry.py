import unittest
from build_amc_registry import build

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

if __name__=="__main__":
    unittest.main()
