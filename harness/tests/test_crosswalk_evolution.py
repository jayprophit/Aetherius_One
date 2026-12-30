"""Historical baseline protection and explicit forward-only evidence mappings."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from harness import crosswalk_evolution as evolution, crosswalk

ROOT = Path(__file__).resolve().parents[2]


class CrosswalkEvolutionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for rel in (evolution.BASELINE_PATH, "registry/CAPABILITIES.yaml",
                    "harness/audit_chain.py", "harness/tests/test_audit_chain_integrity.py"):
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, p)
        live = self.root / evolution.LIVE_PATH
        live.write_bytes((self.root / evolution.BASELINE_PATH).read_bytes())
        (self.root / "docs").mkdir()
        self.base = evolution.load_baseline(self.root)
        row = next(r for r in self.base["requirements"] if r["requirement_id"] == "INF-375")
        self.entry = {
            "requirement_id": "INF-375", "baseline_row_sha256": evolution.row_sha(row),
            "reviewed_source_revision": "a" * 64,
            "source_files_sha256": {p: hashlib.sha256((self.root / p).read_bytes()).hexdigest()
                                     for p in ("harness/audit_chain.py", "harness/tests/test_audit_chain_integrity.py")},
            "implementation_evidence": ["harness/audit_chain.py:AuditChain.verify"],
            "test_evidence": [{"path": "harness/tests/test_audit_chain_integrity.py",
                               "test": "AuditChainIntegrityTests.test_empty_truncation_with_surviving_head_is_invalid"}],
            "known_limitations": ["synthetic overlay fixture, local hash chain only"],
            "outstanding_blockers": ["independent review"],
            "next_action": "verify independently", "attribution": "synthetic unit fixture", "capability_refs": []
        }
        self.overlay = {"schema": evolution.SCHEMA, "baseline_sha256": evolution.BASELINE_SHA,
                        "entries": [self.entry]}

    def save_overlay(self):
        (self.root / evolution.OVERLAY_PATH).write_text(json.dumps(self.overlay))

    def test_exact_baseline_and_forward_only_materialization(self):
        evolution.verify(self.root)
        self.save_overlay()
        result = crosswalk.merge(str(self.root))
        self.assertEqual(result, {"mapped": 48, "total": 620, "unmapped": 572})
        current = evolution.verify(self.root)
        for before, after in zip(self.base["requirements"], current["requirements"]):
            self.assertEqual((before["requirement_id"], before["name"]), (after["requirement_id"], after["name"]))
            if before["requirement_id"] == "INF-375":
                self.assertEqual(after["evidence_status"], "partial")
                self.assertFalse(after["independent_verification"])
                self.assertEqual(after["registry_status"], before["registry_status"])
            else:
                self.assertEqual(after, before)
        self.assertEqual(hashlib.sha256((self.root/evolution.BASELINE_PATH).read_bytes()).hexdigest(),
                         evolution.BASELINE_SHA)
        before = (self.root / evolution.LIVE_PATH).read_bytes()
        crosswalk.merge(str(self.root))
        self.assertEqual((self.root / evolution.LIVE_PATH).read_bytes(), before)

    def test_no_unapproved_live_mutation_or_missing_overlay(self):
        live = self.root / evolution.LIVE_PATH
        live.write_bytes(live.read_bytes() + b" ")
        with self.assertRaises(evolution.EvolutionError):
            evolution.verify(self.root)
        self.save_overlay()
        evolution.materialize(self.root)
        data = json.loads(live.read_text())
        data["requirements"][0]["name"] = "substituted"
        live.write_bytes(evolution.encoded(data))
        with self.assertRaises(evolution.EvolutionError):
            evolution.verify(self.root)

    def test_reject_baseline_digest_change(self):
        base = self.root / evolution.BASELINE_PATH
        base.write_bytes(base.read_bytes() + b" ")
        with self.assertRaises(evolution.EvolutionError):
            evolution.verify(self.root)

    def test_reject_existing_mapping_duplicate_and_authority_override(self):
        mutations = [{"requirement_id": "INF-001"}, {"requirement_id": "INF-999"},
                     {"independent_verification": True}, {"evidence_status": "independently_verified"},
                     {"baseline_row_sha256": "0"*64}, {"reviewed_source_revision": "abc"}]
        for changes in mutations:
            with self.subTest(changes=changes):
                candidate = copy.deepcopy(self.overlay)
                candidate["entries"][0].update(changes)
                with self.assertRaises(evolution.EvolutionError):
                    evolution.reconstruct(self.root, candidate)
        candidate = copy.deepcopy(self.overlay)
        candidate["entries"].append(copy.deepcopy(self.entry))
        with self.assertRaises(evolution.EvolutionError):
            evolution.reconstruct(self.root, candidate)

    def test_source_digest_and_test_identity_fail_closed(self):
        wrong = copy.deepcopy(self.overlay)
        wrong["entries"][0]["test_evidence"][0]["test"] = "AuditChainIntegrityTests.missing"
        with self.assertRaises(evolution.EvolutionError):
            evolution.reconstruct(self.root, wrong)
        self.save_overlay()
        evolution.materialize(self.root)
        source = self.root / "harness/audit_chain.py"
        source.write_bytes(source.read_bytes() + b"\n")
        with self.assertRaises(evolution.EvolutionError):
            evolution.verify(self.root)


if __name__ == "__main__":
    unittest.main()
