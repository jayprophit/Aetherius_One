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
        self.assertEqual(s["with_test_citations"], 33)
        self.assertEqual(s["with_acceptance_criteria"], 35)
        self.assertEqual(s["without_test_citation"], 620 - 33)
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
        self.assertGreaterEqual(codes["no_test_citation"]["count"], 585)
        self.assertIn("INF-004", codes["no_test_citation"]["examples"])

    def test_audit_check_returns_nonzero_when_evidenced_requirements_have_defects(self):
        rc = EA.main(["--check"])
        # 35 evidenced requirements, 26 clean → some carry static defects → gate must fail
        self.assertEqual(rc, 1)

    def test_regeneration_is_deterministic_in_shape(self):
        rep = EA.audit()
        self.assertEqual(rep["summary"], self.rep["summary"])
        self.assertEqual(rep["defect_counts"], self.rep["defect_counts"])


if __name__ == "__main__":
    unittest.main()
