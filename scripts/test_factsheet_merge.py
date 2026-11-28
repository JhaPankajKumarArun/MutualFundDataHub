import unittest
from factsheet_merge import merge_candidates

class MergeTests(unittest.TestCase):
    def row(self,metrics,source="a",name="Nifty 50 TRI",date="2026-10-31"):
        return dict(metrics=metrics,source=source,name=name,verifiedAsOf=date)
    def test_complementary(self):
        r=merge_candidates([self.row({"aum":1}),self.row({"beta":2},"b")])
        self.assertEqual(r["metrics"],{"aum":1,"beta":2})
        self.assertEqual(r["metricSources"]["beta"],["b"])
    def test_conflict(self):
        r=merge_candidates([self.row({"aum":1,"beta":2}),self.row({"aum":3},"b")])
        self.assertEqual(r["metrics"],{"beta":2})
        self.assertEqual(r["conflictingMetrics"],["aum"])
    def test_benchmark_conflict(self):
        r=merge_candidates([self.row({"aum":1}),self.row({"beta":2},name="Other")])
        self.assertIsNone(r["name"])
        self.assertEqual(r["metrics"],{"aum":1,"beta":2})
    def test_missing_benchmark(self):
        r=merge_candidates([self.row({"aum":1},name=None)])
        self.assertIsNone(r["name"])
        self.assertEqual(r["metrics"],{"aum":1})
    def test_complementary_benchmark(self):
        r=merge_candidates([self.row({"aum":1},name=None),self.row({"beta":2})])
        self.assertEqual(r["name"],"Nifty 50 TRI")
        self.assertEqual(r["metrics"],{"aum":1,"beta":2})
    def test_no_cross_period(self):
        r=merge_candidates([self.row({"aum":1}),self.row({"beta":2},date="2026-09-30")])
        self.assertEqual(r["metrics"],{"aum":1})
