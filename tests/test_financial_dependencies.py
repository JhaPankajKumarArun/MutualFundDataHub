import unittest
from scripts.financial_dependencies import evaluate, DEPENDENCIES

class DependencyTests(unittest.TestCase):
    def test_empty_evidence_blocks_every_metric(self):
        self.assertTrue(all(not row["ready"] for row in evaluate({}).values()))

    def test_nav_only(self):
        result = evaluate({"nav_history": "validated"})
        self.assertTrue(result["cagr"]["ready"])
        self.assertFalse(result["beta"]["ready"])

    def test_restricted_benchmark(self):
        result = evaluate({"nav_history": "validated", "benchmark_mapping": "validated", "benchmark_tri": "restricted"})
        self.assertEqual(result["beta"]["blockers"], {"benchmark_tri": "restricted"})

    def test_invalid_status(self):
        self.assertEqual(evaluate({"nav_history": "unknown"})["cagr"]["blockers"], {"nav_history": "missing"})

    def test_all_dependencies(self):
        evidence = {key: "validated" for keys in DEPENDENCIES.values() for key in keys}
        self.assertTrue(all(row["ready"] for row in evaluate(evidence).values()))

    def test_nonvalidated_states(self):
        for state in ("missing", "stale", "conflicting", "restricted", "not_applicable"):
            with self.subTest(state=state):
                self.assertFalse(evaluate({"nav_history": state})["cagr"]["ready"])

if __name__ == "__main__":
    unittest.main()
