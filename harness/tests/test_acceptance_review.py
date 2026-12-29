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
            if "reviewer_probe" in ev:
                self.assertGreaterEqual(len(ev["reviewer_probe"]["sha256"]), 64)
            else:
                # Stage 47 decision form: in-process re-execution results and/or boolean probe results
                self.assertTrue(ev.get("reviewer_reruns") or ev.get("reviewer_probes"), d["requirement_id"])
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
        # A returned requirement must carry remediation; zero returned is a valid state once remediated.
        for d in returned:
            self.assertTrue(d["remediation"])
            self.assertTrue(any(v["verdict"] != "pass" for v in d["criteria_evaluation"].values()))
        for d in self.decisions:
            if d["decision"].startswith("accepted"):
                self.assertEqual(d.get("outstanding_conditions", []), [])

    def test_register_summary_matches_decisions(self):
        s = self.register["summary"]
        self.assertEqual(s["decisions_recorded"], len(self.decisions))
        self.assertEqual(sum(s["decision_states"].values()), len(self.decisions))
        self.assertEqual(s["historical_accepted_decisions"],
                         sum(d["decision"] in ("accepted", "accepted_with_conditions") for d in self.decisions))
        current = [d for d in self.register["decisions"] if d["state"] == "current"]
        self.assertTrue(all(d["active"] and d["decision"] in ("accepted", "accepted_with_conditions")
                            for d in current))
        self.assertEqual(s["active_accepted"], len(current))
        self.assertEqual(s["accepted"] + s["accepted_with_conditions"], len(current))
        inactive = [d for d in self.register["decisions"] if d["state"] in ("stale", "superseded", "invalid")]
        self.assertTrue(all(not d["active"] for d in inactive))
        self.assertEqual(len(inactive), s["stale_decisions"] + s["superseded_decisions"] + s["invalid_decisions"])
        self.assertEqual(s["requirements_with_criteria"], 47)
        self.assertEqual(s["requirements_total_population"], 620)

    def test_no_human_acceptance_claimed(self):
        raw = (VER / "ACCEPTANCE_DECISIONS.v1.json").read_text()
        self.assertNotIn('"human": true', raw)


if __name__ == "__main__":
    unittest.main()


class AcceptanceEvidenceInfrastructureTests(unittest.TestCase):
    """Stage 43: multi-report evidence, tamper detection, staleness and criteria binding."""

    def setUp(self):
        from tools import acceptance_review as ar
        self.ar = ar
        self.rid = "INF-999"
        self.packet = {"requirement_id": self.rid, "automated_flags": [], "clean_runner": {"automated_checks": "pass"}}
        self.packets = [self.packet]
        self.doc = "registry/REQUIREMENT_CRITERIA.json"
        self.doc_sha = ar.sha256_file(ROOT / self.doc)
        self.reports = {
            "ACCEPTANCE_CHECKS_1.json": {"file": "ACCEPTANCE_CHECKS_1.json", "sha256": "a" * 64, "commit": "1" * 40, "run_id": 1},
            "ACCEPTANCE_CHECKS_2.json": {"file": "ACCEPTANCE_CHECKS_2.json", "sha256": "b" * 64, "commit": "2" * 40, "run_id": 2},
        }
        self.decision = {
            "schema": ar.DECISION_SCHEMA, "requirement_id": self.rid, "decision": "accepted",
            "decided_at": "2026-12-26T00:00:00Z", "criteria_evaluation": {"X-AC01": {"verdict": "pass", "basis": "b"}},
            "outstanding_conditions": [],
            "reviewer": {"identity": "r", "kind": "automated-agent-reviewer", "independence_statement": "s", "human": False},
            "evidence": {
                "assurance_level": "L3", "commit": "1" * 40, "test_run_id": 1,
                "clean_runner_report": "programme/verification/ACCEPTANCE_CHECKS_1.json",
                "clean_runner_report_sha256": "a" * 64,
                "criteria_binding": {"document": self.doc, "sha256": self.doc_sha,
                                     "criteria_digest": "sha256:" + "0" * 64},
                "implementation_files": {"harness/ternary.py": self.ar.sha256_file(ROOT / "harness/ternary.py")},
            },
        }

    def test_multi_report_older_report_remains_valid(self):
        problems, stale = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertEqual(problems, [])
        self.assertEqual(stale, [])

    def test_tampered_report_detected(self):
        self.reports["ACCEPTANCE_CHECKS_1.json"]["sha256"] = "c" * 64
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("digest does not match" in p or "tampered" in p for p in problems))

    def test_missing_bound_report_detected(self):
        del self.reports["ACCEPTANCE_CHECKS_1.json"]
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("not present" in p for p in problems))

    def test_stale_implementation_digest_detected(self):
        self.decision["evidence"]["implementation_files"]["harness/ternary.py"] = "0" * 64
        problems, stale = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("changed since review" in s for s in stale))

    def test_changed_criteria_detected(self):
        self.decision["evidence"]["criteria_binding"]["sha256"] = "0" * 64
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("criteria document digest mismatch" in p for p in problems))

    def test_assurance_level_required_and_enforced(self):
        del self.decision["evidence"]["assurance_level"]
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("assurance_level" in p for p in problems))
        self.decision["evidence"]["assurance_level"] = "L2"
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("below assurance level L3" in p for p in problems))

    def test_accepted_with_outstanding_conditions_rejected(self):
        self.decision["outstanding_conditions"] = ["owner sign-off"]
        problems, _ = self.ar.validate_decisions([self.decision], self.packets, self.reports)
        self.assertTrue(any("outstanding conditions" in p for p in problems))

    def test_returned_requires_remediation(self):
        d = json.loads(json.dumps(self.decision))
        d["decision"] = "returned_for_remediation"
        d["remediation"] = []
        problems, _ = self.ar.validate_decisions([d], self.packets, self.reports)
        self.assertTrue(any("missing remediation" in p for p in problems))
        d["remediation"] = ["extend oracle"]
        problems, _ = self.ar.validate_decisions([d], self.packets, self.reports)
        self.assertEqual(problems, [])
