"""Actual local journal integrity and programme sync failure regressions."""
import json
from pathlib import Path
import tempfile
import unittest

from harness import programme_control as PC, programme_sync as SYNC
from harness.tests.test_programme_control import task


class ProgrammeJournalAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = PC.ProgrammeControlStore(str(self.root))
        self.store.register_task(task("TASK-A"), session="fixture", now=1)
        self.state = Path(self.store.state_path)
        self.journal = Path(self.store.journal_path)
        self.registry = self.root / "registry.json"
        self.registry.write_text(json.dumps({"tasks": [task("TASK-A"), task("TASK-B")]}), encoding="utf-8")
        self.receipt = self.root / "receipt.json"

    def apply(self, **kwargs):
        return SYNC.apply_sync(str(self.root), str(self.registry), receipt_path=str(self.receipt), **kwargs)

    def assert_preflight_denied(self):
        before = self.state.read_bytes(), self.journal.read_bytes() if self.journal.exists() else None
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                result = self.apply(dry_run=dry_run)
                self.assertFalse(result["applied"])
                self.assertIn("journal preflight failed", result["error"])
                self.assertEqual(result["task_register_calls"], 0)
                self.assertEqual(result["registered_tasks"], [])
                self.assertEqual(result["receipt_digest"], SYNC._sha256({k: v for k, v in result.items() if k != "receipt_digest"}))
                self.assertEqual((self.state.read_bytes(), self.journal.read_bytes() if self.journal.exists() else None), before)

    def test_duplicate_event_key_cannot_verify_or_sync(self):
        raw = self.journal.read_text().strip()
        self.journal.write_text('{"event":"corrupt",' + raw[1:] + "\n")
        with self.assertRaisesRegex(PC.ProgrammeControlError, "duplicate"):
            self.store.journal()
        self.assert_preflight_denied()

    def test_invalid_digest_cannot_register_new_work(self):
        entry = json.loads(self.journal.read_text())
        entry["digest"] = "sha256:" + "0" * 64
        self.journal.write_text(json.dumps(entry) + "\n")
        self.assertFalse(self.store.journal()[0]["verified"])
        self.assert_preflight_denied()

    def test_torn_truncated_missing_or_duplicate_journal_denied(self):
        original = self.journal.read_bytes()
        self.store.acquire_lease("TASK-A", session="fixture", now=2)
        complete = self.journal.read_bytes()
        for corrupt in (complete[:-1], original, b"", complete + original, None):
            with self.subTest(corrupt=corrupt is None):
                if corrupt is None:
                    self.journal.unlink()
                else:
                    self.journal.write_bytes(corrupt)
                self.assert_preflight_denied()

    def test_strict_registry_json_rejects_ambiguous_fields(self):
        original = self.state.read_bytes(), self.journal.read_bytes()
        body = json.dumps({"tasks": [task("TASK-A"), task("TASK-B")]})
        for corrupt in ('{"tasks":[],' + body[1:], body[:-1] + ',"extra":NaN}', body[:-1] + ',"extra":1e999}'):
            with self.subTest(corrupt=corrupt[:40]):
                self.registry.write_text(corrupt)
                with self.assertRaisesRegex(SYNC.SyncError, "invalid programme registry JSON"):
                    self.apply()
                self.assertEqual((self.state.read_bytes(), self.journal.read_bytes()), original)

    def test_legacy_and_current_multi_task_expiry_group_reconciles(self):
        self.store.register_task(task("TASK-B"), session="fixture", now=2)
        self.store.acquire_lease("TASK-A", session="fixture", now=3, lease_seconds=1)
        self.store.acquire_lease("TASK-B", session="fixture", now=3, lease_seconds=1)
        self.store.recover_expired_leases(now=5, session="recovery")
        self.assertTrue(self.store.journal_health()["ok"])
        events = self.store.journal()
        self.assertEqual([e["extra"]["revision"] for e in events[-2:]], [5, 5])
        # Preserve compatibility with prior multi-event recovery rows lacking revision.
        for e in events:
            e.pop("verified")
            if e["event"] == "lease_expired_recovered":
                e["extra"].pop("revision")
                e["digest"] = PC._digest({k: v for k, v in e.items() if k != "digest"})
        self.journal.write_text("".join(json.dumps(e) + "\n" for e in events))
        self.assertTrue(self.store.journal_health()["ok"])
        self.store.acquire_lease("TASK-A", session="fresh", now=6)
        self.assertTrue(self.store.journal_health()["ok"])

    def test_post_state_corruption_reports_partial_not_applied(self):
        class CorruptAfterRegister(PC.ProgrammeControlStore):
            def register_task(self, *args, **kwargs):
                result = super().register_task(*args, **kwargs)
                if result["created"]:
                    p = Path(self.journal_path)
                    p.write_bytes(p.read_bytes()[:-1])
                return result
        result = self.apply(store=CorruptAfterRegister(str(self.root)))
        self.assertFalse(result["applied"])
        self.assertEqual(result["registered_tasks"], ["TASK-B"])
        self.assertIn("journal post-state check failed", result["error"])
        self.assertFalse(result["verified"]["journal_valid"])
        self.assertEqual(self.store.get_task("TASK-B")["status"], "queued")

    def test_valid_journal_sync_is_idempotent(self):
        self.assertTrue(self.apply()["applied"])
        before = self.state.read_bytes(), self.journal.read_bytes()
        result = self.apply()
        self.assertTrue(result["applied"])
        self.assertTrue(result["verified"]["journal_valid"])
        self.assertEqual(result["registered_tasks"], [])
        self.assertEqual((self.state.read_bytes(), self.journal.read_bytes()), before)

    def test_rehashed_nonfinite_or_wrong_revision_does_not_qualify_journal(self):
        original = self.journal.read_text()
        event = json.loads(original)
        event["extra"]["revision"] = 2
        event["digest"] = PC._digest({k: v for k, v in event.items() if k != "digest"})
        self.journal.write_text(json.dumps(event) + "\n")
        self.assertTrue(self.store.journal()[0]["verified"])
        self.assert_preflight_denied()
        self.journal.write_text(original.strip()[:-1] + ',"other":1e999}\n')
        self.assert_preflight_denied()

    def test_linked_journal_refused_without_touching_target(self):
        original = self.journal.read_bytes()
        target = self.root / "fixture-journal-copy"
        self.journal.rename(target)
        try:
            self.journal.symlink_to(target)
        except (OSError, NotImplementedError):
            self.journal.write_bytes(original)
            self.skipTest("symlinks unavailable")
        self.assert_preflight_denied()
        self.assertTrue(self.journal.is_symlink())
        self.assertEqual(target.read_bytes(), original)
