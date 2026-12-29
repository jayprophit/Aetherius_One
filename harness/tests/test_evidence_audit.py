"""Static evidence-integrity audit tests (Stage 48)."""
import json
import unittest
from pathlib import Path

from tools import evidence_audit as EA

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "programme/verification"


class EvidenceAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = json.loads((OUT / "EVIDENCE_AUDIT.v1.json").read_text())

    def test_population_and_counts(self):
        s = self.rep["summary"]
        self.assertEqual(self.rep["population"], 620)
        self.assertEqual(s["requirements"], 620)
        self.assertEqual(s["with_test_citations"], 47)
        self.assertEqual(s["with_acceptance_criteria"], 47)
        self.assertEqual(s["without_test_citation"], 620 - 47)
        self.assertEqual(len(self.rep["records"]), 620)

    def test_audit_is_static_only_and_honest(self):
        self.assertIn("not proof", self.rep["note"].lower())
        # defects are classified, not turned into acceptance claims
        for rec in self.rep["records"]:
            self.assertNotIn("accepted", rec)

    def test_clean_ids_have_evidence_and_no_static_defects(self):
        recs = {r["requirement_id"]: r for r in self.rep["records"]}
        for rid in self.rep["statically_clean_requirement_ids"]:
            r = recs[rid]
            self.assertTrue(r["impl_refs"] and r["test_citations"])
            self.assertEqual(r["static_defects"], [])

    def test_known_defects_are_reported(self):
        codes = self.rep["defect_counts"]
        self.assertIn("no_test_citation", codes)
        self.assertIn("bare_method_test_citation", codes)
        self.assertIn("implementation_symbol_missing", codes)
        self.assertGreaterEqual(codes["no_test_citation"]["count"], 573)
        self.assertIn("INF-006", codes["no_test_citation"]["examples"])

    def test_audit_check_returns_nonzero_when_evidenced_requirements_have_defects(self):
        files = [OUT / "EVIDENCE_AUDIT.v1.json", OUT / "EVIDENCE_AUDIT.v1.md"]
        before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]
        rc = EA.main(["--check"])
        rep = EA.audit()
        cited = {r["requirement_id"] for r in rep["records"] if r["impl_refs"] or r["test_citations"]}
        clean = set(rep["statically_clean_requirement_ids"])
        self.assertEqual(rc, 1 if cited - clean else 0)
        self.assertEqual(before, [(p.read_bytes(), p.stat().st_mtime_ns) for p in files])

    def test_regeneration_is_deterministic_in_shape(self):
        from harness.crosswalk_evolution import BASELINE_SHA, verify
        from hashlib import sha256
        self.assertEqual(self.rep["crosswalk_sha256"], BASELINE_SHA)
        registry = verify(ROOT)
        rep, again = EA.audit(), EA.audit()
        self.assertEqual(rep["summary"], again["summary"])
        self.assertEqual(rep["defect_counts"], again["defect_counts"])
        self.assertEqual(rep["crosswalk_sha256"],
                         sha256((ROOT / "registry/REQUIREMENT_CROSSWALK.json").read_bytes()).hexdigest())
        self.assertEqual(rep["summary"]["requirements"], 620)
        self.assertEqual(rep["summary"]["with_implementation_mapping"],
                         sum(bool(r.get("implementation_evidence")) for r in registry["requirements"]))
        self.assertEqual(rep["summary"]["with_test_citations"],
                         sum(bool(r.get("test_evidence")) for r in registry["requirements"]))
        inf375 = next(r for r in rep["records"] if r["requirement_id"] == "INF-375")
        self.assertNotIn("implementation_symbol_missing:harness/audit_chain.py:AuditChain.verify",
                         inf375["static_defects"])
        self.assertIn("no_acceptance_criteria", inf375["static_defects"])


if __name__ == "__main__":
    unittest.main()
