"""Functional IDE workflow regression test (Stage 36)."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from harness.ide_workflow import run_project_workflow  # noqa: E402


class TestIdeWorkflow(unittest.TestCase):
    def test_edit_fail_patch_retest_and_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            out = run_project_workflow(td)
            self.assertTrue(out["ok"])
            self.assertEqual(out["tests_before"]["ok"], False)
            self.assertEqual(out["tests_after"]["ok"], True)
            self.assertEqual(out["tests_after"]["total"], 1)
            self.assertTrue(out["patch"]["changed"])
            self.assertIn("+    return a + b", out["patch"]["diff"])
            self.assertEqual(out["adapted_request"]["action"], "patch")
            self.assertEqual(out["adapted_request"]["principal"], {"kind": "genesis", "id": "genesis-runtime-1"})
            self.assertNotIn("approval", out["proposal"])
            self.assertTrue(out["evidence_digest"].startswith("sha256:"))
            self.assertNotEqual(out["source_before_sha256"], out["source_after_sha256"])
            # tampered digest is rejected by the existing adapter
            bad = dict(out["proposal"]); bad["parameter_digest"] = "0" * 64
            from integration.proposal_adapter import adapt_proposal, ProposalAdapterError
            with self.assertRaises(ProposalAdapterError):
                adapt_proposal(bad, {"find": "x", "replace": "y"}, workspace=td)


if __name__ == "__main__":
    unittest.main()
