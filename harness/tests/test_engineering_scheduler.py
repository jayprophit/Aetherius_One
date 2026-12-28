"""Stage 109D tests: deterministic continuous scheduler over ProgrammeControlStore."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.engineering_scheduler import EngineeringScheduler  # noqa: E402
from harness.programme_control import ProgrammeControlStore  # noqa: E402

EVID = "sha256:" + hashlib.sha256(b"scheduler-test-evidence").hexdigest()


def task(task_id="TASK-109D-S001", deps=None, **extra):
    body = {"task_id": task_id, "title": "Scheduler fixture task " + task_id, "project": "Aetherius-OS",
            "priority": "P1", "acceptance_criteria": ["executor returns verified evidence"],
            "evidence_required": ["placeholder"], "execution_environment": "synthetic",
            "source_refs": ["STAGE109D"], "dependencies": list(deps or [])}
    body.update(extra)
    return body


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.state_dir = os.path.join(self.td.name, "state")
        self.store = ProgrammeControlStore(self.state_dir)
        self.calls = []
        self.fail_next = 0

        def executor(body, ctx):
            self.calls.append((body["task_id"], ctx["attempt"]))
            if self.fail_next > 0:
                self.fail_next -= 1
                return {"ok": False, "classification": "evidence_mismatch", "detail": "fixture failure"}
            return {"ok": True, "classification": "completed", "evidence_digest": EVID,
                    "summary": "deterministic fixture execution"}

        self.executor = executor
        self.sched = EngineeringScheduler(self.store, "scheduler-session", executor, max_retries=2,
                                          backoff_base=2.0, lease_seconds=30.0)

    def tearDown(self):
        self.td.cleanup()

    def test_empty_queue(self):
        out = self.sched.run_cycle(now=1000.0)
        self.assertEqual(out["processed"], [])
        self.assertEqual(out["stopped_reason"], "no_eligible_tasks")
        self.assertEqual(self.calls, [])

    def test_successful_selection_completion_and_evidence(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        out = self.sched.run_cycle(now=1000.0)
        self.assertEqual(out["processed"], [{"task_id": "TASK-109D-A", "ok": True, "classification": "completed"}])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "completed")
        completion = self.store.get_task("TASK-109D-A")["body"]["completion"]
        self.assertEqual(completion["evidence_digest"], EVID)
        events = [e["event"] for e in self.store.journal()]
        self.assertIn("lease_acquired", events)
        self.assertIn("task_completed", events)
        self.assertTrue(all(e["verified"] for e in self.store.journal()))

    def test_dependency_aware_ordering(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.register_task(task("TASK-109D-B", deps=["TASK-109D-A"]), session="s")
        out = self.sched.run_cycle(now=1000.0)
        # A must complete before B becomes eligible; the bounded cycle advances to B only after A
        self.assertEqual([p["task_id"] for p in out["processed"]], ["TASK-109D-A", "TASK-109D-B"])
        self.assertTrue(all(p["ok"] for p in out["processed"]))
        self.assertEqual(self.store.get_task("TASK-109D-B")["status"], "completed")

    def test_active_lease_held_by_other_worker_is_skipped(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.acquire_lease("TASK-109D-A", session="other-worker", lease_seconds=60.0, now=1000.0)
        out = self.sched.run_cycle(now=1001.0)
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.calls, [])
        # after the other worker's lease expires, recover() returns the task to the queue
        rec = self.sched.recover(now=2000.0)
        self.assertTrue(any(r["task_id"] == "TASK-109D-A" for r in rec["expired_leases_recovered"]))
        out2 = self.sched.run_cycle(now=2001.0)
        self.assertEqual(out2["processed"][0]["ok"], True)

    def test_failure_backoff_retry_then_success(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 1
        out = self.sched.run_cycle(now=1000.0)
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "evidence_mismatch")
        # backoff (2^1 = 2s) blocks immediate retry
        out2 = self.sched.run_cycle(now=1001.0)
        self.assertEqual(out2["processed"], [])
        self.assertEqual(len(self.calls), 1)
        out3 = self.sched.run_cycle(now=1003.0)
        self.assertTrue(out3["processed"][0]["ok"])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "completed")
        self.assertEqual(self.calls, [("TASK-109D-A", 1), ("TASK-109D-A", 2)])

    def test_retry_exhaustion_blocks_task(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 99
        now = 1000.0
        for _ in range(3):
            self.sched.run_cycle(now=now)
            now += 60.0
        out = self.sched.run_cycle(now=now)
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "blocked")
        self.assertIn("retry_exhausted", [h["classification"] for h in self.sched.state["history"]])

    def test_invalid_evidence_digest_treated_as_failure(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.sched.executor = lambda body, ctx: {"ok": True, "evidence_digest": "not-a-digest"}
        out = self.sched.run_cycle(now=1000.0)
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "invalid_evidence")
        self.assertNotEqual(self.store.get_task("TASK-109D-A")["status"], "completed")

    def test_budget_exhaustion(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.register_task(task("TASK-109D-B"), session="s")
        sched = EngineeringScheduler(self.store, "bounded", self.executor, max_actions=1)
        out = sched.run_cycle(now=1000.0)
        self.assertEqual(len(out["processed"]), 1)
        self.assertEqual(out["stopped_reason"], "budget_exhausted")
        self.assertEqual(len(self.calls), 1)

    def test_emergency_stop_and_resume(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.sched.emergency_stop("test")
        out = self.sched.run_cycle(now=1000.0)
        self.assertEqual(out["processed"], [])
        self.assertEqual(out["stopped_reason"], "emergency_stop")
        self.assertEqual(self.calls, [])
        self.sched.resume()
        out2 = self.sched.run_cycle(now=1001.0)
        self.assertTrue(out2["processed"][0]["ok"])

    def test_cancelled_task_never_selected(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.acquire_lease("TASK-109D-A", session="s", lease_seconds=30.0, now=1000.0)
        self.store.release_lease("TASK-109D-A", session="s", status="cancelled", now=1001.0)
        out = self.sched.run_cycle(now=1002.0)
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.calls, [])

    def test_restart_recovery_preserves_budget_and_attempts(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 1
        self.sched.run_cycle(now=1000.0)
        # simulate process restart: new scheduler from the same durable state
        sched2 = EngineeringScheduler(self.store, "scheduler-session-2", self.executor, max_retries=2,
                                      max_actions=2, backoff_base=2.0)
        self.assertEqual(sched2.state["actions_used"], 1)
        self.assertIn("TASK-109D-A", sched2.state["attempts"])
        # lease from crashed scheduler is expired and recoverable
        rec = sched2.recover(now=2000.0)
        self.assertIsInstance(rec["expired_leases_recovered"], list)
        out = sched2.run_cycle(now=2001.0)
        self.assertTrue(out["processed"][0]["ok"])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "completed")

    def test_executor_exception_is_classified_and_does_not_crash_scheduler(self):
        self.store.register_task(task("TASK-109D-A"), session="s")

        def boom(body, ctx):
            raise RuntimeError("boom")

        self.sched.executor = boom
        out = self.sched.run_cycle(now=1000.0)
        self.assertEqual(out["processed"][0]["classification"], "executor_error")
        self.assertNotEqual(self.store.get_task("TASK-109D-A")["status"], "completed")


if __name__ == "__main__":
    unittest.main()
