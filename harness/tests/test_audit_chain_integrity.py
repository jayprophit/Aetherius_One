"""Local hash-chain integrity: fail closed, preserve historical bytes."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.audit_chain import AuditChain, AuditChainError
from harness.store import StateLocked


class AuditChainIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.chain = AuditChain(self.tmp.name)
        self.log = Path(self.tmp.name) / "state/audit.jsonl"
        self.head = Path(self.tmp.name) / "state/audit_chain_head.json"

    def snapshot(self):
        return tuple(p.read_bytes() if p.exists() else None for p in (self.log, self.head))

    def test_reserved_fields_rejected_without_writing(self):
        for field in ("schema", "seq", "at", "prev_digest", "digest", "event_id"):
            with self.subTest(field=field):
                before = self.snapshot()
                with self.assertRaises(AuditChainError):
                    self.chain.append("ordinary", **{field: "forged"})
                self.assertEqual(self.snapshot(), before)
        with self.assertRaises(AuditChainError):
            self.chain.append("ordinary", value=float("nan"))
        self.assertEqual(self.snapshot(), (None, None))

    def test_empty_truncation_with_surviving_head_is_invalid(self):
        self.chain.append("first")
        self.log.write_text("", encoding="utf-8")
        self.assertFalse(self.chain.verify()["ok"])
        before = self.snapshot()
        with self.assertRaises(AuditChainError):
            self.chain.append("second")
        self.assertEqual(self.snapshot(), before)

    def test_corrupt_head_cannot_be_reanchored_by_append(self):
        self.chain.append("first")
        d = json.loads(self.head.read_text())
        d["event_id"] = "changed"
        self.head.write_text(json.dumps(d))
        self.assertFalse(self.chain.verify()["ok"])
        before = self.snapshot()
        with self.assertRaises(AuditChainError):
            self.chain.append("second")
        self.assertEqual(self.snapshot(), before)

    def test_event_identity_is_derived_and_head_matches(self):
        self.chain.append("first")
        row = json.loads(self.log.read_text())
        row["event_id"] = "forged"
        self.log.write_text(json.dumps(row) + "\n")
        head = json.loads(self.head.read_text())
        head["event_id"] = "forged"
        self.head.write_text(json.dumps(head))
        self.assertFalse(self.chain.verify()["ok"])

    def test_corruption_is_structured_and_refuses_append(self):
        for invalid in ("{broken", "null\n", "[]\n", '{"event":"one","event":"two"}\n',
                        '{"event":"bad","value":NaN}\n'):
            with self.subTest(invalid=invalid):
                self.log.write_text(invalid)
                self.assertFalse(self.chain.verify()["ok"])
                before = self.snapshot()
                with self.assertRaises(AuditChainError):
                    self.chain.append("next")
                self.assertEqual(self.snapshot(), before)

    def test_interrupted_head_write_cannot_silently_recover(self):
        self.chain.append("first")
        with patch.object(self.chain.store, "write", side_effect=OSError("fixture interruption")):
            with self.assertRaises(OSError):
                self.chain.append("second")
        self.assertFalse(self.chain.verify()["ok"])
        before = self.snapshot()
        with self.assertRaises(AuditChainError):
            self.chain.append("third")
        self.assertEqual(self.snapshot(), before)

    def test_schema_changed_to_legacy_detected_and_legacy_not_counted(self):
        self.chain.store.append_jsonl("audit", {"at": "legacy", "event": "legacy_view"})
        self.assertTrue(self.chain.verify()["ok"])
        self.chain.append("first")
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        rows[-1]["schema"] = "old"
        self.log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertFalse(self.chain.verify()["ok"])

    def test_verify_refuses_unavailable_snapshot_lock(self):
        with patch.object(self.chain.store, "lock", side_effect=StateLocked("busy")):
            self.assertFalse(self.chain.verify()["ok"])

    def test_canonical_fields_snapshot_and_round_trip(self):
        supplied = {"nested": {2: "two", 10: "ten"}}
        r = self.chain.append("snapshot", payload=supplied)
        supplied["nested"][2] = "mutated"
        self.assertEqual(r["payload"]["nested"]["2"], "two")
        self.assertTrue(self.chain.verify()["ok"])
        self.assertEqual(json.loads(self.log.read_text()), r)

    def test_symlinked_audit_path_refused(self):
        target = Path(self.tmp.name) / "outside.jsonl"
        target.write_text("untouched")
        try:
            self.log.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertFalse(self.chain.verify()["ok"])
        with self.assertRaises(AuditChainError):
            self.chain.append("next")
        self.assertEqual(target.read_text(), "untouched")

    def test_good_chain_with_interleaved_legacy_rows(self):
        first = self.chain.append("first", actor="fixture")
        self.chain.store.append_jsonl("audit", {"at": "legacy", "event": "legacy_view"})
        second = self.chain.append("second", actor="fixture")
        self.assertEqual(second["prev_digest"], first["digest"])
        self.assertEqual(second["seq"], 2)
        result = self.chain.verify()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["events"], 2)
        self.assertEqual(result["head_digest"], second["digest"])


if __name__ == "__main__":
    unittest.main()
