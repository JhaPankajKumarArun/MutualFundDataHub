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

    def test_conflict_survives_refresh(self):
        old=merge_candidates([self.row({"aum":1}),self.row({"aum":2},name="Other")])
        result=merge_candidates([old,self.row({"aum":1})])
        self.assertNotIn("aum",result["metrics"])
        self.assertEqual(result["conflictingMetrics"],["aum"])
        self.assertEqual(result["benchmarkStatus"],"conflicting")
        self.assertIsNone(result["name"])

    def test_page_provenance_survives_refresh(self):
        a=self.row({"aum":1})
        a["metricPages"]={"aum":[{"source":"a","page":7}]}
        b=self.row({"aum":1},"b")
        b["metricPages"]={"aum":[{"source":"b","page":8}]}
        result=merge_candidates([merge_candidates([a,b]),a])
        self.assertEqual(result["metricPages"]["aum"],[{"source":"a","page":7},{"source":"b","page":8}])
        self.assertEqual(result["metricSources"]["aum"],["a","b"])

    def test_field_quality(self):
        from factsheet_catalog import field_quality
        row=self.row({"aum":{"value":1,"unit":"Cr"}})
        row["conflictingMetrics"]=["beta"]
        quality=field_quality(row,row["verifiedAsOf"])
        self.assertEqual(quality["aum"],"validated")
        self.assertEqual(quality["beta"],"conflicting")
        self.assertEqual(quality["sharpe"],"missing")
