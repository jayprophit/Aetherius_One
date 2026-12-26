"""Acceptance review register checks (Stage 42, BLK-001 reviewer workstream).

Validates programme/verification/decisions/*.json and the generated register via
tools/acceptance_review.py --check, and enforces non-overclaim invariants.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VER = ROOT / "programme" / "verification"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class AcceptanceReviewTests(unittest.TestCase):
    def setUp(self):
        self.decisions = [json.loads(p.read_text()) for p in sorted((VER / "decisions").glob("*.json"))]
        self.register = json.loads((VER / "ACCEPTANCE_DECISIONS.v1.json").read_text())
        self.packets = {p["requirement_id"]: p for p in json.loads((VER / "REVIEW_PACKETS.v1.json").read_text())["packets"]}

    def test_check_passes(self):
        from tools import acceptance_review
        rc = acceptance_review.main(["--check"])
        self.assertEqual(rc, 0, "acceptance_review --check reported validation problems")
        self.assertTrue(self.register["validation"]["valid"])

    def test_decisions_are_evidence_bound(self):
        self.assertGreaterEqual(len(self.decisions), 4)
        for d in self.decisions:
            ev = d["evidence"]
            self.assertEqual(len(ev["clean_runner_report_sha256"]), 64)
            self.assertIn(len(ev["commit"]), (40, 64))  # Aetherius_One uses SHA-256 object names (64 hex)
            self.assertTrue(ev["implementation_files"])
            self.assertGreaterEqual(len(ev["reviewer_probe"]["sha256"]), 64)
            self.assertIn(d["decision"], ("accepted", "accepted_with_conditions", "returned_for_remediation", "rejected"))

    def test_reviewer_identity_is_honest(self):
        for d in self.decisions:
            rev = d["reviewer"]
            self.assertFalse(rev["human"], "automated reviewer must not claim to be human")
            self.assertTrue(rev["independence_statement"])
            self.assertTrue(rev["conflicts"])

    def test_no_unqualified_acceptance_with_failed_criterion(self):
        for d in self.decisions:
            verdicts = [v["verdict"] for v in d["criteria_evaluation"].values()]
            if d["decision"] == "accepted":
                self.assertTrue(all(v == "pass" for v in verdicts), d["requirement_id"])
            if any(v != "pass" for v in verdicts):
                self.assertNotEqual(d["decision"], "accepted", d["requirement_id"])

    def test_accepted_decisions_have_no_automated_flags(self):
        for d in self.decisions:
            if d["decision"].startswith("accepted"):
                p = self.packets[d["requirement_id"]]
                self.assertEqual(p["automated_flags"], [], d["requirement_id"])
                self.assertEqual(p["clean_runner"]["automated_checks"], "pass")

    def test_returned_requirement_has_remediation(self):
        returned = [d for d in self.decisions if d["decision"] == "returned_for_remediation"]
        self.assertTrue(returned)
        for d in returned:
            self.assertTrue(d["remediation"])
            self.assertTrue(any(v["verdict"] != "pass" for v in d["criteria_evaluation"].values()))

    def test_register_summary_matches_decisions(self):
        s = self.register["summary"]
        self.assertEqual(s["decisions_recorded"], len(self.decisions))
        self.assertEqual(s["accepted_with_conditions"] + s["accepted"] + s["returned_for_remediation"] + s["rejected"], len(self.decisions))
        self.assertEqual(s["requirements_with_criteria"], 35)
        self.assertEqual(s["requirements_total_population"], 620)

    def test_no_human_acceptance_claimed(self):
        raw = (VER / "ACCEPTANCE_DECISIONS.v1.json").read_text()
        self.assertNotIn('"human": true', raw)


if __name__ == "__main__":
    unittest.main()
