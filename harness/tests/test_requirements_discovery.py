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


    def test_exact_test_node_digests_and_nested_standalone_tests(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "harness" / "tests").mkdir(parents=True)
            (root / "harness" / "tests" / "test_sample.py").write_text(
                "def test_standalone():\n    assert True\n\n"
                "class TestOuter:\n    class TestInner:\n        def test_nested(self):\n            assert True\n"
                "    def test_class(self):\n        assert True\n", encoding="utf-8")
            idx = RD.index_repository(root)
            nodes = {t["test"]: t for t in idx["tests"]}
            self.assertIn("test_standalone", nodes)
            self.assertIn("TestOuter.TestInner.test_nested", nodes)
            self.assertIn("TestOuter.test_class", nodes)
            self.assertEqual(len({t["node_digest"] for t in nodes.values()}), 3)
            self.assertEqual(len({t["file_digest"] for t in nodes.values()}), 1)
            self.assertNotEqual(nodes["test_standalone"]["node_digest"], nodes["test_standalone"]["file_digest"])

    def test_multilang_recursive_docs_errors_exclusions_and_revision_binding(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "registry").mkdir()
            (root / "harness").mkdir()
            (root / "web" / "node_modules").mkdir(parents=True)
            (root / "docs" / "nested").mkdir(parents=True)
            (root / "harness" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
            (root / "harness" / "good.py").write_text("class BackupManager:\n    pass\n", encoding="utf-8")
            (root / "web" / "app.ts").write_text("export class DashboardPanel {}\n", encoding="utf-8")
            (root / "web" / "node_modules" / "skip.js").write_text("class Skip {}", encoding="utf-8")
            (root / "docs" / "nested" / "spec.md").write_text("# Nested spec\n", encoding="utf-8")
            cross = {"requirements": [{"requirement_id": "INF-001", "name": "Backup manager",
                                       "implementation_evidence": [], "test_evidence": [], "integration_status": "unmapped"}]}
            (root / "registry" / "REQUIREMENT_CROSSWALK.json").write_text(json.dumps(cross), encoding="utf-8")
            report = RD.discover(root, repository="org/example", commit="a" * 40, tree="b" * 40,
                                 include_roots=["harness", "web", "docs"])
            self.assertEqual(report["repository"], "org/example")
            self.assertEqual(report["commit"], "a" * 40)
            self.assertTrue(report["requirement_registry_digest"].startswith("sha256:"))
            self.assertIn("heuristic_regex:typescript", report["parser_counts"])
            self.assertTrue(any(d["path"] == "docs/nested/spec.md" for d in RD.index_repository(root)["docs"]))
            self.assertTrue(any(e["path"] == "harness/bad.py" for e in report["completeness"]["errors"]))
            self.assertTrue(any("node_modules" in e["path"] for e in report["completeness"]["excluded"]))
            self.assertTrue(RD.is_stale_report(report, root, commit="c" * 40))

    def test_invalid_or_duplicate_requirement_ids_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "registry").mkdir()
            cross = {"requirements": [
                {"requirement_id": "INF-001", "name": "A"}, {"requirement_id": "INF-001", "name": "B"}]}
            (root / "registry" / "REQUIREMENT_CROSSWALK.json").write_text(json.dumps(cross), encoding="utf-8")
            with self.assertRaises(ValueError):
                RD.discover(root)
            cross = {"requirements": [{"requirement_id": "bad", "name": "A"}]}
            (root / "registry" / "REQUIREMENT_CROSSWALK.json").write_text(json.dumps(cross), encoding="utf-8")
            with self.assertRaises(ValueError):
                RD.discover(root)

if __name__ == "__main__":
    unittest.main(verbosity=2)
