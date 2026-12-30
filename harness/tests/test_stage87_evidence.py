import hashlib, json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import requirement_discovery as discovery


class Stage87EvidenceTests(unittest.TestCase):
    def test_inf027_historical_criteria_preserved_with_separate_current_assessment(self):
        packets = json.loads((ROOT / "programme/verification/REVIEW_PACKETS.v1.json").read_text())["packets"]
        p = next(x for x in packets if x["requirement_id"] == "INF-027")
        self.assertTrue(p["historical_criteria_preserved"])
        hist = [c["text"] for c in p["criteria"]["criteria"]]
        self.assertTrue(any("NOT MET" in t for t in hist))
        self.assertTrue(any("no test cited" in t for t in hist))
        cur = p["current_assessment"]
        self.assertTrue(cur["implementation_present"])
        self.assertGreaterEqual(cur["cited_tests"], 10)
        self.assertGreaterEqual(cur["cited_tests_passed"], 10)
        self.assertEqual(cur["automated_checks"], "pass")
        self.assertEqual(cur["assessment_status"], "historical_criteria_text_outdated_current_evidence_recorded")
        self.assertTrue(cur["historical_criteria_contradictions_detected"])
        self.assertTrue(all(c["current_verdict"] == "satisfied_by_current_evidence" for c in cur["criteria_reassessment"]))
        self.assertIn("not_granted", cur["final_acceptance"])

    def test_requirement_discovery_covers_all_unmapped_without_mutation(self):
        cw = ROOT / "registry/REQUIREMENT_CROSSWALK.json"
        before = hashlib.sha256(cw.read_bytes()).hexdigest()
        rep = discovery.discover(root=ROOT)
        after = hashlib.sha256(cw.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        s = rep["summary"]
        data = json.loads(cw.read_text())
        expected = {r["requirement_id"] for r in data["requirements"] if not r.get("implementation_evidence")}
        self.assertEqual({r["requirement_id"] for r in rep["records"]}, expected)
        self.assertEqual(len(rep["records"]), len(expected))
        self.assertEqual(s["unmapped_investigated"], len(expected))
        self.assertEqual(s["auto_acceptances"], 0)
        self.assertFalse(s["crosswalk_mutated"])
        for r in rep["records"]:
            self.assertFalse(r["automatic_mapping"])
            self.assertFalse(r["automatic_acceptance"])
            self.assertIn("classification", r)


if __name__ == "__main__":
    unittest.main()
