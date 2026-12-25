"""Regression coverage: crosswalk evidence must refer to actual confined declarations."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from harness import crosswalk
from harness.evidence_paths import implementation_reference_valid, test_reference_valid


class TestEvidencePaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        (self.repo / "impl.py").write_text("class Actual:\n    def run(self): pass\n# def phantom(): pass\n", encoding="utf-8")
        (self.repo / "test_impl.py").write_text(
            'class ActualTests:\n    def test_real(self): pass\n# def test_phantom(): pass\n', encoding="utf-8")
        self.outside = self.base / "outside.py"
        self.outside.write_text("def run(): pass\n", encoding="utf-8")

    def test_real_symbols_not_comments_or_wrong_class(self):
        self.assertTrue(implementation_reference_valid(self.repo, "impl.py:Actual.run"))
        self.assertTrue(implementation_reference_valid(self.repo, "impl.py:run"))
        self.assertFalse(implementation_reference_valid(self.repo, "impl.py:Other.run"))
        self.assertFalse(implementation_reference_valid(self.repo, "impl.py:phantom"))
        self.assertFalse(implementation_reference_valid(self.repo, "impl.py:"))
        self.assertTrue(test_reference_valid(self.repo, "test_impl.py", "ActualTests.test_real"))
        self.assertTrue(test_reference_valid(self.repo, "test_impl.py", "test_real"))
        self.assertFalse(test_reference_valid(self.repo, "test_impl.py", "OtherTests.test_real"))
        self.assertFalse(test_reference_valid(self.repo, "test_impl.py", "test_phantom"))

    def test_absolute_traversal_and_symlink_escape_rejected(self):
        for reference in (str(self.outside) + ":run", "../outside.py:run", "../repo/impl.py:run"):
            self.assertFalse(implementation_reference_valid(self.repo, reference))
        self.assertFalse(test_reference_valid(self.repo, str(self.repo / "test_impl.py"), "test_real"))
        try:
            os.symlink(self.outside, self.repo / "escape.py")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this host")
        self.assertFalse(implementation_reference_valid(self.repo, "escape.py:run"))

    def test_crosswalk_verify_rejects_wrong_class_and_external_reference(self):
        registry = self.repo / "registry"
        registry.mkdir()
        ids = ["INF-%03d" % i for i in range(1, 621)]
        (registry / "INFRASTRUCTURE.yaml").write_text("requirements:\n" + "".join("  - id: %s\n" % rid for rid in ids), encoding="utf-8")
        rows = [{"requirement_id": rid, "implementation_evidence": [], "integration_status": "unmapped"} for rid in ids]
        mapped = rows[0]
        mapped.update(implementation_evidence=["impl.py:Actual.run"], test_evidence=[{"path": "test_impl.py", "test": "ActualTests.test_real"}],
                      capability_refs=[], known_limitations=[], reviewed_source_revision="a" * 40, evidence_status="partial",
                      integration_status="self-tested", outstanding_blockers=[], next_action="review")
        doc = {"requirements": rows, "counts": {"evidence_mapped": 1, "unmapped_or_unverified": 619}}
        path = registry / "REQUIREMENT_CROSSWALK.json"

        def check():
            path.write_text(json.dumps(doc), encoding="utf-8")
            return crosswalk.verify(self.repo)

        self.assertTrue(check()["ok"])
        mapped["test_evidence"][0]["test"] = "OtherTests.test_real"
        self.assertFalse(check()["ok"])
        mapped["test_evidence"][0]["test"] = "ActualTests.test_real"
        mapped["implementation_evidence"] = [str(self.outside) + ":run"]
        self.assertFalse(check()["ok"])

    def test_new_control_mappings_remain_partial_and_revision_bound(self):
        repo = Path(__file__).resolve().parents[2]
        rows = json.loads((repo / "registry/REQUIREMENT_CROSSWALK.json").read_text())["requirements"]
        by_id = {row["requirement_id"]: row for row in rows}
        for rid in ("INF-067", "INF-142", "INF-147"):
            with self.subTest(requirement=rid):
                row = by_id[rid]
                self.assertEqual(row["evidence_status"], "partial")
                self.assertEqual(row["integration_status"], "self-tested")
                self.assertFalse(row["independent_verification"])
                self.assertEqual(row["reviewed_source_revision"], crosswalk.KAI_CONTROL_REVIEWED)
                self.assertTrue(all(implementation_reference_valid(repo, ref) for ref in row["implementation_evidence"]))
                self.assertTrue(all(test_reference_valid(repo, test["path"], test["test"]) for test in row["test_evidence"]))


if __name__ == "__main__":
    unittest.main()
