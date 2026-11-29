import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import pymupdf
from extract_document import extract
from hsbc_sections import index_document
from extract_observations import index
from normalize_observations import process, canonical_label, normalize
from map_amfi_identity import map_sections
from audit_reference import audit
from query_observations import build, query

class PipelineTest(unittest.TestCase):
    def test_metric_label_punctuation(self):
        self.assertEqual(canonical_label('Standard Deviation (%):'), 'standard deviation')
        self.assertEqual(canonical_label('YTM:'), 'yield to maturity')
        self.assertEqual(canonical_label('Benchmark Beta:'), 'benchmark beta')

    def test_explicit_label_units(self):
        base = dict(kind="value_candidate", originalLabel="Standard Deviation (%):",
                    numericText="18.45", schemeCandidates=["HSBC Example Fund"])
        self.assertEqual(normalize(base)["normalizedValue"], "18.45")
        self.assertEqual(normalize(base)["normalizedUnit"], "%")
        self.assertIsNone(normalize(dict(base, unitCandidate="bps"))["normalizedValue"])
        self.assertIsNone(normalize(dict(base, originalLabel="Standard Deviation"))["normalizedValue"])
        self.assertEqual(normalize(dict(base, originalLabel="Modified Duration (years)", unitCandidate="year"))["normalizedUnit"], "years")

    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "sample.pdf"
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_text((50,50),"HSBC Example Fund")
                page.insert_text((50,100),"Standard Deviation: 18.45%")
                page.insert_text((50,130),"Unknown metric: 7")
                doc.save(pdf)
            raw = extract(pdf)
            sections = index_document(raw)
            obs = process(index(raw,sections))
            identities = map_sections(sections,"HSBC Mutual Fund\n123456;INF000000001;-;HSBC Example Fund Direct Plan Growth;10;01-Oct-2026")
            report = audit(raw,sections,obs,identities)
            self.assertFalse(report["missingEvidence"])
            self.assertFalse(report["extraEvidence"])
            self.assertFalse(report["publicationReady"])
            self.assertEqual(identities["coverage"]["matched"],1)
            folder = root / "history" / "2026-10-31" / raw["sha256"] / "1" / "catalog"
            folder.mkdir(parents=True)
            for name,data in (("observations",obs),("identities",identities),("complete",{"reportingDate":"2026-10-31"})):
                (folder / (name+".json")).write_text(json.dumps(data))
            with sqlite3.connect(":memory:") as db:
                build(db,root / "history")
                build(db,root / "history")
                rows = query(db,code="123456",field="standardDeviation",status="normalized_candidate")
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]["observation"]["normalizedValue"],"18.45")
                self.assertFalse(rows[0]["publicationReady"])
                self.assertTrue(any("Unknown metric" in (r["observation"]["originalText"] or "") for r in query(db)))

if __name__ == "__main__":
    unittest.main()
