import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PUBLISHER = Path(__file__).with_name("publish_tri_api.py").resolve()
SOURCE = {"source": "NSE Indices gross TRI", "series": "TRI"}


class PublishTriTests(unittest.TestCase):
    def publish(self, history, quotes, allowed=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data/benchmarks"
            data.mkdir(parents=True)
            for index, day in history.items():
                (data / f"{index}.json").write_text(json.dumps(dict(
                    SOURCE, id=index, rows=[[day, 100]],
                )))
            if quotes:
                indices = [
                    dict(id=index, date=day, tri=110, status="validated")
                    for index, day in quotes.items()
                ]
                (data / "latest.json").write_text(json.dumps(dict(SOURCE, indices=indices)))
            subprocess.run(
                [sys.executable, str(PUBLISHER)], cwd=root, check=True,
                env=dict(os.environ, TRI_REDISTRIBUTION_ALLOWED=str(allowed).lower()),
            )
            return json.loads((root / "_site/api/tri/latest.json").read_text())

    def test_historical_series_can_supply_latest_on_its_own(self):
        result = self.publish({"nifty50": "2026-12-10"}, {})
        self.assertEqual(result["snapshotSource"], "historical")
        self.assertEqual(result["indices"][0]["tri"], 100)

    def test_uses_newest_observation_independently_for_each_index(self):
        result = self.publish(
            {"nifty50": "2026-12-10", "nifty500": "2026-12-11"},
            {"nifty50": "2026-12-11", "nifty500": "2026-12-10"},
        )
        self.assertEqual(result["snapshotSource"], "mixed")
        self.assertEqual({row["id"]: row["tri"] for row in result["indices"]},
                         {"nifty50": 110, "nifty500": 100})

    def test_history_is_not_published_without_permission(self):
        result = self.publish({"nifty50": "2026-12-10"}, {}, allowed=False)
        self.assertEqual(result["indices"], [])
        self.assertEqual(result["reason"], "redistribution_not_enabled")
