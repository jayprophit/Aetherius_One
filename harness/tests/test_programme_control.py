"""Regression tests for the Aetherius ONE programme control store (Stage 24)."""
import os
import sys
import tempfile
import threading
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from harness import programme_control as PC  # noqa: E402


def task(task_id="TASK-0001", **overrides):
    t = {"task_id": task_id, "title": "Example task", "project": "Aetherius_One",
         "priority": "P1", "acceptance_criteria": ["criterion"], "evidence_required": ["sha256:test"],
         "execution_environment": "github-actions-linux-x64", "source_refs": ["AUDF-F001"],
         "dependencies": []}
    t.update(overrides)
    return t


class TestProgrammeControl(unittest.TestCase):
    def test_idempotent_registration_and_duplicate_prevention(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            first = store.register_task(task(), session="session-a", now=100)
            self.assertTrue(first["created"])
            again = store.register_task(task(), session="session-b", now=101)
            self.assertFalse(again["created"])
            self.assertEqual(again["revision"], 1)
            with self.assertRaises(PC.TaskExists):
                store.register_task(task(title="Different body"), session="session-b", now=102)
            self.assertEqual(len(store.list_tasks()["tasks"]), 1)
            events = store.journal()
            self.assertEqual([e["event"] for e in events], ["task_registered"])
            self.assertTrue(events[0]["verified"])

    def test_lease_exclusivity_heartbeat_release_and_expiry_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            store.register_task(task(), session="owner", now=100)
            lease = store.acquire_lease("TASK-0001", session="session-a", lease_seconds=30, now=100)
            self.assertEqual(lease["revision"], 2)
            with self.assertRaises(PC.LeaseConflict):
                store.acquire_lease("TASK-0001", session="session-b", lease_seconds=30, now=110)
            # After expiry another session may acquire; the old session cannot heartbeat.
            recovered = store.recover_expired_leases(now=131, session="recovery")
            self.assertEqual(len(recovered["recovered"]), 1)
            with self.assertRaises(PC.LeaseConflict):
                store.heartbeat("TASK-0001", session="session-a", now=132)
            lease_b = store.acquire_lease("TASK-0001", session="session-b", lease_seconds=60, now=133)
            hb = store.heartbeat("TASK-0001", session="session-b", lease_seconds=90, now=140)
            self.assertEqual(hb["lease"]["expires_at"], 230)
            store.release_lease("TASK-0001", session="session-b", now=141, status="blocked")
            self.assertEqual(store.get_task("TASK-0001", now=141)["body"]["status"], "blocked")
            self.assertIn("lease_expired_recovered", [e["event"] for e in store.journal()])

    def test_optimistic_revision_and_completion_with_dependencies(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            store.register_task(task("TASK-0010"), session="owner", now=100)
            store.register_task(task("TASK-0011", dependencies=["TASK-0010"]), session="owner", now=100)
            with self.assertRaises(PC.RevisionConflict):
                store.acquire_lease("TASK-0010", session="session-a", now=101, expected_revision=99)
            with self.assertRaisesRegex(PC.ProgrammeControlError, "dependency not completed"):
                store.acquire_lease("TASK-0011", session="session-a", now=102)
            with self.assertRaises(PC.ProgrammeControlError):
                store.complete_task("TASK-0011", session="session-a", evidence_digest="sha256:" + "a" * 64, now=103)
            self.assertIsNone(store.get_task("TASK-0011", now=104)["lease"])
            # Dependency-aware ordering: only TASK-0010 is ready initially.
            self.assertEqual([t["task_id"] for t in store.eligible_tasks(now=105)], ["TASK-0010"])
            store.acquire_lease("TASK-0010", session="session-a", now=106)
            done = store.complete_task("TASK-0010", session="session-a", evidence_digest="sha256:" + "b" * 64, now=107)
            self.assertEqual(done["status"], "completed")
            self.assertEqual([t["task_id"] for t in store.eligible_tasks(now=108)], ["TASK-0011"])
            with self.assertRaises(PC.ProgrammeControlError):
                store.register_task(task("TASK-0010"), session="owner")  # duplicate, changed content not used here

    def test_concurrent_thread_lease_contention(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            store.register_task(task(), session="owner", now=100)
            results = []
            barrier = threading.Barrier(8)

            def worker(i):
                barrier.wait(timeout=10)
                s = PC.ProgrammeControlStore(td)
                try:
                    s.acquire_lease("TASK-0001", session="worker-%d" % i, lease_seconds=60, now=200)
                    results.append(("won", i))
                except PC.LeaseConflict:
                    results.append(("conflict", i))

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=20)
            self.assertEqual(sum(1 for r in results if r[0] == "won"), 1)
            self.assertEqual(len(results), 8)
            lease = PC.ProgrammeControlStore(td).get_task("TASK-0001", now=210)["lease"]
            self.assertIsNotNone(lease)

    @unittest.skipUnless(hasattr(os, "fork"), "platform does not support fork")
    def test_independent_processes_contend_and_recover(self):
        with tempfile.TemporaryDirectory() as td:
            PC.ProgrammeControlStore(td).register_task(task(), session="owner", now=100)
            children, statuses = [], []
            for i in range(4):
                try:
                    pid = os.fork()
                except (PermissionError, OSError):
                    self.skipTest("process creation not permitted on this platform")
                if pid == 0:
                    try:
                        store = PC.ProgrammeControlStore(td)
                        try:
                            store.acquire_lease("TASK-0001", session="proc-%d" % i, lease_seconds=60, now=300)
                            os._exit(10)
                        except PC.LeaseConflict:
                            os._exit(20)
                    except BaseException:
                        os._exit(30)
                children.append(pid)
            for pid in children:
                _, status = os.waitpid(pid, 0)
                statuses.append(os.waitstatus_to_exitcode(status))
            self.assertEqual(statuses.count(10), 1)
            self.assertEqual(statuses.count(20), 3)
            # The winning process died without releasing: expiry recovery restores the task.
            store = PC.ProgrammeControlStore(td)
            self.assertEqual(len(store.recover_expired_leases(now=361)["recovered"]), 1)
            self.assertEqual(store.get_task("TASK-0001", now=362)["body"]["status"], "queued")
            events = store.journal()
            self.assertTrue(all(e["verified"] for e in events))


class TestBlockerResolution(unittest.TestCase):
    def blocker(self, bid="BLK-TEST-001", **kw):
        b = {"blocker_id": bid, "title": "Missing handoff", "category": "missing_information",
             "affected_projects": ["Aetherius_One"], "severity": "HIGH", "root_cause": "attachment absent",
             "resolution_strategies": ["recover_historical_source"], "selected_strategy": "recover_historical_source",
             "resource_requirements": "original attachment", "authorisation_status": "authorised",
             "closure_criteria": ["digest verified", "published"]}
        b.update(kw); return b

    def test_blocker_registration_classification_and_guarded_closure(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            r = store.register_blocker(self.blocker(), session="session-a", now=10)
            self.assertTrue(r["created"])
            self.assertFalse(store.register_blocker(self.blocker(), session="session-b", now=11)["created"])
            self.assertEqual(store.list_blockers()["blockers"][0]["category"], "missing_information")
            with self.assertRaises(PC.ProgrammeControlError):
                store.update_blocker("BLK-TEST-001", session="session-a", changes={"status": "closed"}, now=12)
            closed = store.update_blocker("BLK-TEST-001", session="session-a",
                                          changes={"status": "closed", "implementation_evidence": "sha256:" + "a" * 64,
                                                   "verification_evidence": "sha256:" + "b" * 64}, now=13)
            self.assertEqual(closed["blocker"]["body"]["status"], "closed")
            with self.assertRaises(PC.ProgrammeControlError):
                store.register_blocker(self.blocker(category="not_a_category"), session="s", now=14)

    def test_blocker_revision_conflict_and_invalid_strategy(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            store.register_blocker(self.blocker("BLK-TEST-002"), session="s", now=1)
            with self.assertRaises(PC.RevisionConflict):
                store.update_blocker("BLK-TEST-002", session="s", changes={"status": "in_progress"}, expected_revision=99, now=2)
            with self.assertRaises(PC.ProgrammeControlError):
                store.update_blocker("BLK-TEST-002", session="s", changes={"selected_strategy": "magic"}, now=3)


if __name__ == "__main__":
    unittest.main()
