"""Local programme-store lock and persisted-state authority regressions."""
import queue
import threading
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness import programme_control as PC
from harness.tests.test_programme_control import task


class ProgrammeStateSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = PC.ProgrammeControlStore(self.tmp.name)
        self.store.register_task(task(), session="fixture", now=1)
        self.state = Path(self.store.state_path)
        self.journal = Path(self.store.journal_path)

    def snapshot(self):
        return self.state.read_bytes(), self.journal.read_bytes()

    def assert_mutation_denied(self, message):
        before = self.snapshot()
        with self.assertRaisesRegex(PC.ProgrammeControlError, message):
            self.store.acquire_lease("TASK-0001", session="worker", now=2)
        self.assertEqual(self.snapshot(), before)

    def assert_other_thread_can_lease(self):
        result = queue.Queue()
        def run():
            try:
                other = PC.ProgrammeControlStore(self.tmp.name)
                result.put(other.acquire_lease("TASK-0001", session="fresh-worker", now=2))
            except BaseException as exc:
                result.put(exc)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive(), "failed acquisition leaked the local lock")
        outcome = result.get_nowait()
        if isinstance(outcome, BaseException):
            raise outcome
        self.assertEqual(outcome["lease"]["session"], "fresh-worker")

    def test_native_lock_failure_denies_lease_and_allows_recovery(self):
        backend = PC.fcntl if PC.fcntl is not None else PC.msvcrt
        if backend is None:
            self.skipTest("no native lock backend")
        operation = "flock" if PC.fcntl is not None else "locking"
        self.assertTrue(self.store.capabilities()["cross_process_lock"])
        with patch.object(backend, operation, side_effect=OSError("synthetic native lock failure")):
            self.assert_mutation_denied("process lock unavailable")
        # A distinct thread/store must not block on a leaked local lock.
        self.assert_other_thread_can_lease()

    def test_lock_open_failure_denies_mutation_without_leaking_thread_lock(self):
        if not self.store.capabilities()["cross_process_lock"]:
            self.skipTest("no native lock backend")
        with patch.object(PC.os, "open", side_effect=PermissionError("synthetic lock open failure")):
            self.assert_mutation_denied("process lock unavailable")
        self.assert_other_thread_can_lease()

    def test_missing_initialized_state_cannot_reregister_or_issue_fresh_lease(self):
        self.store.acquire_lease("TASK-0001", session="original-worker", now=2)
        original = self.state.read_bytes()
        journal = self.journal.read_bytes()
        self.state.unlink()
        restart = PC.ProgrammeControlStore(self.tmp.name)
        with self.assertRaisesRegex(PC.ProgrammeControlError, "missing with existing journal"):
            restart.register_task(task(), session="replacement", now=3)
        with self.assertRaisesRegex(PC.ProgrammeControlError, "missing with existing journal"):
            restart.list_tasks()
        self.assertFalse(self.state.exists())
        self.assertEqual(self.journal.read_bytes(), journal)
        # Test fixture restores the precise earlier snapshot; never synthesize a lease.
        self.state.write_bytes(original)
        self.assertEqual(restart.get_task("TASK-0001", now=4)["lease"]["session"], "original-worker")
        with self.assertRaises(PC.LeaseConflict):
            restart.acquire_lease("TASK-0001", session="replacement", now=4)

    def test_duplicate_lease_map_must_not_hide_active_lease(self):
        self.store.acquire_lease("TASK-0001", session="original-worker", now=2)
        original = self.state.read_text()
        # Duplicate final empty map used to erase the active lease in parsing.
        self.state.write_text(original[:-1] + ',"leases":{}}')
        self.assert_mutation_denied("duplicate programme state key")
        with self.assertRaisesRegex(PC.ProgrammeControlError, "duplicate programme state key"):
            self.store.get_task("TASK-0001", now=3)

    def test_nested_duplicate_and_nonfinite_state_refused(self):
        original = self.state.read_text()
        for malformed, message in (
            (original.replace('"status":"queued"', '"status":"completed","status":"queued"'),
             "duplicate programme state key"),
            (original[:-1] + ',"extra":NaN}', "non-finite programme state number"),
            (original[:-1] + ',"extra":1e999}', "non-finite programme state number"),
            (original.replace('"revision":1', '"revision":true', 1), "invalid state revision"),
        ):
            with self.subTest(message=message):
                self.state.write_text(malformed)
                self.assert_mutation_denied(message)

    def test_oversized_or_linked_state_refused_without_touching_original(self):
        original = self.snapshot()
        with patch.object(PC, "MAX_CONTROL_STATE_BYTES", 10):
            self.assert_mutation_denied("invalid programme state file")
        target = self.state.with_name("fixture-copy")
        self.state.rename(target)
        try:
            self.state.symlink_to(target)
        except (OSError, NotImplementedError):
            self.state.write_bytes(original[0])
            self.skipTest("symlinks unavailable")
        with self.assertRaisesRegex(PC.ProgrammeControlError, "linked programme state"):
            self.store.acquire_lease("TASK-0001", session="worker", now=2)
        self.assertTrue(self.state.is_symlink())
        self.assertEqual(target.read_bytes(), original[0])
        self.assertEqual(self.journal.read_bytes(), original[1])

    def test_write_size_limit_preserves_initialized_state(self):
        before = self.snapshot()
        with patch.object(PC, "MAX_CONTROL_STATE_BYTES", len(before[0]) + 10):
            with self.assertRaisesRegex(PC.ProgrammeControlError, "exceeds size limit"):
                self.store.register_task(task("TASK-0002", title="x" * 1000), session="worker", now=2)
        self.assertEqual(self.snapshot(), before)
