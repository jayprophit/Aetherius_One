"""Local scheduler recovery/failure memory evidence for INF-236."""
import json
import tempfile
import unittest
from harness.engineering_scheduler import EngineeringScheduler, SchedulerError
from harness.programme_control import ProgrammeControlStore
from harness.tests.test_engineering_scheduler import task


class SchedulerFailureMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ProgrammeControlStore(self.tmp.name)
        self.clock = 1000.0
        self.calls = 0
        self.tid = "TASK-FAILURE-MEMORY"
        self.store.register_task(task(self.tid), session="owner")
        self.sched = self.make()

    def make(self, executor=None, retries=2):
        return EngineeringScheduler(
            self.store, "local-worker", executor or self.execute,
            max_retries=retries, lease_seconds=20, now_fn=lambda: self.clock,
        )

    def execute(self, body, ctx):
        self.calls += 1
        return {"ok": False, "classification": "fixture_failure", "detail": "not retained"}

    def advance(self):
        self.clock += 60.0

    def test_failure_memory_survives_restart_and_success(self):
        self.sched.run_one()
        self.advance()
        self.sched.run_one()
        self.advance()
        restarted = self.make(lambda b, c: {"ok": True, "result": {"proof": "fixture"}})
        self.assertTrue(restarted.run_one()["ok"])
        memory = self.make().failure_memory(self.tid)
        self.assertEqual(memory["failure_count"], 2)
        self.assertEqual(memory["last_classification"], "fixture_failure")
        self.assertEqual(memory["last_attempt"], 2)
        self.assertEqual(memory["last_failed_at"], 1060.0)
        self.assertNotIn("not retained", json.dumps(memory))
        memory["failure_count"] = 999
        self.assertEqual(self.make().failure_memory(self.tid)["failure_count"], 2)

    def test_invalid_result_exhaustion_blocks_authoritative_task(self):
        self.sched = self.make(lambda b, c: {"ok": "truthy"}, retries=0)
        outcome = self.sched.run_one()
        self.assertEqual(outcome["classification"], "retry_exhausted")
        self.assertEqual(self.store.get_task(self.tid, now=self.clock)["status"], "blocked")
        self.assertEqual(self.make().failure_memory(self.tid)["last_classification"], "invalid_executor_result")

    def test_invalid_result_payload_does_not_strand_lease(self):
        self.sched = self.make(lambda b, c: {"ok": True, "result": {"bad": object()}})
        result = self.sched.run_one()
        self.assertEqual(result["classification"], "invalid_executor_result")
        self.assertEqual(self.store.get_task(self.tid, now=self.clock)["status"], "queued")
        self.assertEqual(self.make().failure_memory(self.tid)["failure_count"], 1)

    def test_corrupt_counter_fails_closed_before_executor(self):
        state = self.sched._read_state()
        state["actions_used"] = -1
        with open(self.sched.state_path, "w") as f:
            json.dump(state, f)
        with self.assertRaises(SchedulerError) as cm:
            self.sched.run_one()
        self.assertEqual(cm.exception.code, "state_corrupt")
        self.assertEqual(self.calls, 0)

    def test_late_result_is_remembered_without_completion(self):
        def late(b, c):
            self.clock += 30.0
            return {"ok": True, "result": {"late": True}}
        self.sched = self.make(late)
        self.assertEqual(self.sched.run_one()["classification"], "lease_expired")
        self.assertEqual(self.make().failure_memory(self.tid)["last_classification"], "lease_expired")
        self.assertNotEqual(self.store.get_task(self.tid, now=self.clock)["status"], "completed")

    def test_legacy_state_migrates_without_inventing_prior_failures(self):
        state = self.sched._read_state()
        state.pop("failure_memory")
        with open(self.sched.state_path, "w") as f:
            json.dump(state, f)
        restarted = self.make()
        self.assertEqual(restarted.failure_memory(), {})
        self.assertFalse(restarted.run_one()["ok"])
        self.assertEqual(self.make().failure_memory(self.tid)["failure_count"], 1)

    def test_malformed_failure_memory_fails_closed(self):
        state = self.sched._read_state()
        state["failure_memory"] = {self.tid: {"failure_count": False}}
        with open(self.sched.state_path, "w") as f:
            json.dump(state, f)
        with self.assertRaises(SchedulerError) as cm:
            self.make()
        self.assertEqual(cm.exception.code, "state_corrupt")

    def test_nonfinite_result_cannot_be_committed_as_evidence(self):
        self.sched = self.make(lambda b, c: {"ok": True, "result": {"bad": float("nan")}})
        self.assertEqual(self.sched.run_one()["classification"], "invalid_executor_result")
        self.assertEqual(self.make().failure_memory(self.tid)["failure_count"], 1)
        self.assertEqual(self.store.get_task(self.tid, now=self.clock)["status"], "queued")

    def test_failure_summary_outlives_bounded_dispatch_history(self):
        self.sched.run_one()
        with self.sched._tx() as state:
            state["history"].extend({"classification": "unrelated"} for _ in range(105))
        self.assertEqual(len(self.make()._read_state()["history"]), 100)
        self.assertEqual(self.make().failure_memory(self.tid)["failure_count"], 1)
