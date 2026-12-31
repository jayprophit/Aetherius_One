"""Deterministic candidate discovery only; never auto-promotes evidence."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import requirements_discovery as RD


class RequirementsDiscoveryTests(unittest.TestCase):
    def _fixture(self):
        td = tempfile.TemporaryDirectory()
        root = Path(td.name)
        (root / "harness" / "tests").mkdir(parents=True)
        (root / "registry").mkdir()
        (root / "harness" / "backup.py").write_text(
            "\nclass BackupManager:\n    def create_backup(self, path):\n        '''Encrypted backup archive.'''\n        return path\n", encoding="utf-8")
        (root / "harness" / "tests" / "test_backup.py").write_text(
            "\nclass TestBackup:\n    def test_create_backup(self):\n        self.assertTrue(True)\n", encoding="utf-8")
        cross = {"requirements": [
            {"requirement_id": "INF-001", "name": "Encrypted backup manager",
             "implementation_evidence": [], "test_evidence": [], "integration_status": "unmapped",
             "independent_verification": False},
            {"requirement_id": "INF-002", "name": "Already mapped",
             "implementation_evidence": ["harness/x.py:f"], "test_evidence": [], "integration_status": "self-tested",
             "independent_verification": False},
        ]}
        (root / "registry" / "REQUIREMENT_CROSSWALK.json").write_text(json.dumps(cross), encoding="utf-8")
        return td, root

    def test_discovery_covers_all_requirements_and_never_promotes(self):
        td, root = self._fixture()
        self.addCleanup(td.cleanup)
        report = RD.discover(root, max_candidates=3)
        self.assertEqual(report["summary"]["requirements_total"], 2)
        self.assertEqual(report["summary"]["existing_evidence_mapped"], 1)
        self.assertEqual(report["summary"]["unmapped_analysed"], 1)
        self.assertEqual(report["summary"]["unmapped_with_candidates"], 1)
        self.assertIn("never automatically promoted", report["summary"]["promotion_policy"])
        by = {r["requirement_id"]: r for r in report["requirements"]}
        self.assertEqual(by["INF-002"]["candidates"], [])
        self.assertEqual(by["INF-002"]["current_state"], "evidence_mapped_partial")
        self.assertEqual(by["INF-001"]["review_status"], "unreviewed_candidates")
        cands = by["INF-001"]["candidates"]
        self.assertTrue(cands)
        c = cands[0]
        self.assertEqual(c["source_path"], "harness/backup.py")
        self.assertIn("BackupManager", c["symbol"])
        self.assertTrue(c["source_digest"].startswith("sha256:"))
        self.assertEqual(c["confidence"], "lexical_candidate_only")
        self.assertEqual(c["review_status"], "unreviewed_candidate")
        self.assertIn("candidate not automatically mapped or verified", c["missing_evidence"])
        self.assertIsNotNone(c["candidate_test"])
        self.assertEqual(c["candidate_test"]["path"], "harness/tests/test_backup.py")

    def test_token_filtering_ignores_stopwords_and_short_tokens(self):
        self.assertEqual(RD.tokens("The API and the system for data x ab"), {"api"})
        self.assertEqual(RD.tokens(""), set())


if __name__ == "__main__":
    unittest.main(verbosity=2)
