import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from feed_status import build_status, previous_weekday, reporting_target


class FeedStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.day = date(2026, 12, 14)

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content))

    def test_reports_unavailable_separately_from_failed_workflow(self):
        self.put("v1/holdings/coverage.json", {"availableCodes": 0, "status": "no_authorized_data"})
        self.put("tri/status.json", {"reason": "redistribution_not_enabled"})
        feeds = build_status(self.root, self.day, {"tri": {"conclusion": "failure"}})["feeds"]
        self.assertEqual(feeds["tri"]["status"], "unavailable")
        self.assertEqual(feeds["tri"]["lastRun"]["conclusion"], "failure")
        self.assertEqual(feeds["holdings"]["reason"], "no_authorized_data")

    def test_latest_tri_does_not_hide_stale_history(self):
        self.put("tri/status.json", {"historical": ["nifty50"]})
        self.put("tri/nifty50.json", {"rows": [["2026-11-30", 100]]})
        self.put("tri/latest.json", {"indices": [{"id": "nifty50", "date": "2026-12-11", "status": "validated"}]})
        result = build_status(self.root, self.day)["feeds"]["tri"]
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["latestDates"]["nifty50"], "2026-12-11")
        self.assertEqual(result["historicalThrough"]["nifty50"], "2026-11-30")

    def test_stale_or_missing_amcs_prevent_full_fresh_label(self):
        self.put("v1/index.json", {"funds": [{"latestReportingDate": "2026-11-30"}]})
        self.put("v1/coverage.json", {"gaps": {"targetMonth": "2026-11-30", "missingAMCs": ["Example"], "staleAMCs": []}})
        result = build_status(self.root, self.day)["feeds"]["factsheets"]
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["missingAMCs"], 1)

    def test_validator_rejects_mismatched_nav_payload(self):
        self.put("nav/latest.json", {"source": "AMFI", "data": []})
        self.put("nav/status.json", {"schema": 1, "stored": 1})
        with self.assertRaisesRegex(ValueError, "disagree"):
            build_status(self.root, self.day)

    def test_india_reporting_boundaries(self):
        self.assertEqual(previous_weekday(self.day), date(2026, 12, 11))
        self.assertEqual(reporting_target(date(2026, 12, 10)), date(2026, 10, 31))
        self.assertEqual(reporting_target(date(2026, 12, 11)), date(2026, 11, 30))
