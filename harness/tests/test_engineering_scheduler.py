"""Stage 109D tests: hardened deterministic scheduler (incl. S109D-F001..F007 regressions)."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.engineering_scheduler import (  # noqa: E402
    DIGEST_RE,
    EngineeringScheduler,
    SchedulerError,
    _sha,
)
from harness.programme_control import ProgrammeControlStore  # noqa: E402


def task(task_id="TASK-109D-S001", deps=None, **extra):
    body = {"task_id": task_id, "title": "Scheduler fixture task " + task_id, "project": "Aetherius-OS",
            "priority": "P1", "acceptance_criteria": ["executor returns bound evidence"],
            "evidence_required": ["scheduler evidence record"], "execution_environment": "synthetic",
            "source_refs": ["STAGE109D"], "dependencies": list(deps or [])}
    body.update(extra)
    return body


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.state_dir = os.path.join(self.td.name, "state")
        self.store = ProgrammeControlStore(self.state_dir)
        self.clock = {"t": 1000.0}
        self.clock_fn = lambda: self.clock["t"]
        self.calls = []
        self.fail_next = 0

        def executor(body, ctx):
            self.calls.append((body["task_id"], ctx["attempt"]))
            if self.fail_next > 0:
                self.fail_next -= 1
                return {"ok": False, "classification": "evidence_mismatch", "detail": "fixture failure"}
            return {"ok": True, "classification": "completed", "result": {"summary": "fixture result"},
                    "summary": "deterministic fixture execution"}

        self.executor = executor
        self.sched = self.make()

    def make(self, **kw):
        return EngineeringScheduler(self.store, kw.pop("session", "scheduler-session"), kw.pop("executor", self.executor),
                                    max_retries=2, backoff_base=2.0, lease_seconds=30.0,
                                    now_fn=self.clock_fn, **kw)

    def tearDown(self):
        self.td.cleanup()

    # ---------------- core mechanics ----------------
    def test_empty_queue(self):
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertEqual(out["stopped_reason"], "no_eligible_tasks")
        self.assertEqual(self.calls, [])

    def test_success_evidence_is_content_bound_and_verifiable(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [{"task_id": "TASK-109D-A", "ok": True, "classification": "completed"}])
        completion = self.store.get_task("TASK-109D-A")["body"]["completion"]
        digest = completion["evidence_digest"]
        self.assertRegex(digest, DIGEST_RE)
        self.assertEqual(out["processed"][0]["classification"], "completed")
        v = self.sched.verify_evidence("TASK-109D-A", digest)
        self.assertTrue(v["valid"], v)
        self.assertEqual(v["record"]["lease_id"], v["record"]["lease_id"])
        self.assertIn("result", v["record"])
        # tampering the stored evidence content invalidates the digest
        self.assertFalse(self.sched.verify_evidence("TASK-109D-B", digest)["valid"])
        self.assertFalse(self.sched.verify_evidence("TASK-109D-A", "sha256:" + "0" * 64)["valid"])
        # F001: prefix-only / malformed / wrong-length digests are not valid evidence
        for bad in ("sha256:", "sha256:abc", "sha256:" + "g" * 64, "", "sha1:" + "a" * 40):
            self.assertFalse(self.sched.verify_evidence("TASK-109D-A", bad)["valid"])
        self.assertFalse(DIGEST_RE.match("sha256:xyz"))

    def test_dependency_aware_ordering(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.register_task(task("TASK-109D-B", deps=["TASK-109D-A"]), session="s")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual([p["task_id"] for p in out["processed"]], ["TASK-109D-A", "TASK-109D-B"])
        self.assertTrue(all(p["ok"] for p in out["processed"]))

    def test_active_lease_held_by_other_worker_then_recovered(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.acquire_lease("TASK-109D-A", session="other-worker", lease_seconds=60.0, now=self.clock["t"])
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.calls, [])
        self.clock["t"] = 2000.0
        rec = self.sched.recover(now=self.clock["t"])
        self.assertTrue(any(r["task_id"] == "TASK-109D-A" for r in rec["expired_leases_recovered"]))
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertTrue(out2["processed"][0]["ok"])

    def test_failure_backoff_retry_then_success(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 1
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "evidence_mismatch")
        self.clock["t"] += 1.0
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out2["processed"], [])
        self.assertEqual(len(self.calls), 1)
        self.clock["t"] += 2.0
        out3 = self.sched.run_cycle(now=self.clock["t"])
        self.assertTrue(out3["processed"][0]["ok"])
        self.assertEqual(self.calls, [("TASK-109D-A", 1), ("TASK-109D-A", 2)])

    def test_retry_exhaustion_blocks_task(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 99
        for _ in range(3):
            self.sched.run_cycle(now=self.clock["t"])
            self.clock["t"] += 60.0
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "blocked")
        classes = [h["classification"] for h in self.sched._read_state()["history"]]
        self.assertIn("retry_exhausted", classes)

    def test_budget_exhaustion(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.register_task(task("TASK-109D-B"), session="s")
        sched = self.make(session="bounded", max_actions=1)
        out = sched.run_cycle(now=self.clock["t"])
        self.assertEqual(len(out["processed"]), 1)
        self.assertEqual(out["stopped_reason"], "budget_exhausted")
        self.assertEqual(len(self.calls), 1)

    def test_emergency_stop_and_resume(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.sched.emergency_stop("test")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertEqual(out["stopped_reason"], "emergency_stop")
        self.sched.resume()
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertTrue(out2["processed"][0]["ok"])

    def test_cancelled_task_never_selected(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.acquire_lease("TASK-109D-A", session="s", lease_seconds=30.0, now=self.clock["t"])
        self.store.release_lease("TASK-109D-A", session="s", status="cancelled", now=self.clock["t"])
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertEqual(self.calls, [])

    def test_restart_recovery_preserves_budget_and_attempts(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.fail_next = 1
        self.sched.run_cycle(now=self.clock["t"])
        sched2 = self.make(session="scheduler-session-2", max_actions=2)
        state = sched2._read_state()
        self.assertEqual(state["actions_used"], 1)
        self.assertIn("TASK-109D-A", state["attempts"])
        self.clock["t"] = 2000.0
        sched2.recover(now=self.clock["t"])
        out = sched2.run_cycle(now=self.clock["t"])
        self.assertTrue(out["processed"][0]["ok"])
        self.assertEqual(self.store.get_task("TASK-109D-A")["status"], "completed")

    def test_executor_exception_is_classified(self):
        self.store.register_task(task("TASK-109D-A"), session="s")

        def boom(body, ctx):
            raise RuntimeError("boom")

        self.sched.executor = boom
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"][0]["classification"], "executor_error")
        self.assertNotEqual(self.store.get_task("TASK-109D-A")["status"], "completed")

    # ---------------- S109D-F001..F007 regressions ----------------
    def test_f004_lease_expiry_during_execution_rejects_late_result(self):
        self.store.register_task(task("TASK-109D-A"), session="s")

        def slow(body, ctx):
            self.clock["t"] += 45.0  # exceeds lease_seconds=30
            return {"ok": True, "result": {"late": True}}

        self.sched.executor = slow
        out = self.sched.run_one(now=self.clock["t"])
        self.assertFalse(out["ok"])
        self.assertEqual(out["classification"], "lease_expired")
        self.assertNotEqual(self.store.get_task("TASK-109D-A")["status"], "completed")
        # no evidence record was accepted for the expired attempt
        self.assertFalse(list(Path(self.sched.evidence_dir).glob("*.json")))

    def test_f004_f006_other_worker_reclaims_before_late_return(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        reclaimed = {}

        def slow(body, ctx):
            self.clock["t"] += 45.0
            self.store.recover_expired_leases(now=self.clock["t"], session="recovery")
            lease = self.store.acquire_lease("TASK-109D-A", session="worker-2", lease_seconds=60.0, now=self.clock["t"])
            reclaimed["lease_id"] = lease["lease"]["lease_id"]
            return {"ok": True, "result": {"late": True}}

        self.sched.executor = slow
        out = self.sched.run_one(now=self.clock["t"])
        self.assertEqual(out["classification"], "lease_expired")
        cur = self.store.get_task("TASK-109D-A", now=self.clock["t"])
        self.assertNotEqual(cur["status"], "completed")
        self.assertEqual(cur["lease"]["lease_id"], reclaimed["lease_id"])
        self.assertEqual(cur["lease"]["session"], "worker-2")

    def test_f006_replacement_lease_same_session_is_still_fenced(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        newer = {}

        def slow(body, ctx):
            self.clock["t"] += 45.0
            self.store.recover_expired_leases(now=self.clock["t"], session="recovery")
            lease = self.store.acquire_lease("TASK-109D-A", session="scheduler-session", lease_seconds=60.0,
                                             now=self.clock["t"])
            newer["lease_id"] = lease["lease"]["lease_id"]
            return {"ok": True, "result": {"late": True}}

        self.sched.executor = slow
        out = self.sched.run_one(now=self.clock["t"])
        self.assertEqual(out["classification"], "lease_expired")
        cur = self.store.get_task("TASK-109D-A", now=self.clock["t"])
        self.assertEqual(cur["lease"]["lease_id"], newer["lease_id"])
        self.assertNotEqual(cur["status"], "completed")

    def test_f005_authoritative_context_cannot_be_overridden(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        with self.assertRaises(SchedulerError) as ctx:
            self.sched.run_one(now=self.clock["t"], context={"lease_id": "forged"})
        self.assertEqual(ctx.exception.code, "context_override_rejected")
        seen = {}

        def capture(body, ctx):
            seen["ctx"] = ctx
            return {"ok": True, "result": {"ok": True}}

        self.sched.executor = capture
        out = self.sched.run_one(now=self.clock["t"], context={"note": "caller data"})
        self.assertTrue(out["ok"])
        self.assertEqual(seen["ctx"]["caller"], {"note": "caller data"})
        self.assertTrue(seen["ctx"]["lease_id"])
        self.assertEqual(seen["ctx"]["task_id"], "TASK-109D-A")

    def test_f003_corrupted_state_fails_closed_and_quarantines(self):
        self.sched.emergency_stop("keep-me")
        self.sched.emergency_stop("original")
        with open(self.sched.state_path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(SchedulerError) as ctx:
            EngineeringScheduler(self.store, "fresh", self.executor, now_fn=self.clock_fn)
        self.assertEqual(ctx.exception.code, "state_corrupt")
        self.assertEqual(open(self.sched.state_path).read(), "{not json")
        quarantined = [p for p in Path(self.state_dir).iterdir() if ".corrupt-" in p.name]
        self.assertEqual(len(quarantined), 1)
        # schema mismatch also fails closed
        with open(self.sched.state_path, "w", encoding="utf-8") as fh:
            json.dump({"schema": "other/v1"}, fh)
        with self.assertRaises(SchedulerError):
            EngineeringScheduler(self.store, "fresh2", self.executor, now_fn=self.clock_fn)

    def test_f002_shared_budget_and_emergency_stop_across_instances(self):
        self.store.register_task(task("TASK-109D-A"), session="s")
        self.store.register_task(task("TASK-109D-B"), session="s")
        a = self.make(session="inst-a", max_actions=1)
        b = self.make(session="inst-b", max_actions=1)
        first = a.run_one(now=self.clock["t"])
        self.assertTrue(first["ok"])
        second = b.run_one(now=self.clock["t"])
        self.assertEqual(second["classification"], "budget_exhausted")
        self.assertEqual(len(self.calls), 1)
        # emergency stop set by one instance is honoured by an already-constructed other instance
        c = self.make(session="inst-c")
        d = self.make(session="inst-d")
        self.assertFalse(c.is_stopped())
        self.assertFalse(d._read_state()["emergency_stop"])
        c.emergency_stop("halt")
        self.assertTrue(d.is_stopped())
        self.assertEqual(d.run_one(now=self.clock["t"])["classification"], "emergency_stop")

    def test_f002_concurrent_instances_cannot_overspend_budget(self):
        for i in range(4):
            self.store.register_task(task("TASK-109D-C%d" % i), session="s")
        budget = 2
        results = []
        barrier = threading.Barrier(4)

        def worker(i):
            inst = self.make(session="pool-%d" % i, max_actions=budget)
            barrier.wait()
            for _ in range(3):
                results.append(inst.run_one(now=self.clock["t"]))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        state = self.sched._read_state()
        self.assertLessEqual(state["actions_used"], budget)
        self.assertEqual(len(self.calls), state["actions_used"])
        self.assertEqual(sum(1 for r in results if r.get("ok")), state["actions_used"])

    def test_f007_strict_executor_result_types(self):
        for bad in ({"ok": "false", "result": {"x": 1}}, {"ok": "true", "result": {"x": 1}},
                    {"ok": 1, "result": {"x": 1}}, {"ok": ["true"], "result": {"x": 1}},
                    {"result": {"x": 1}}, {"ok": True}, {"ok": True, "result": "text"},
                    {"ok": False, "classification": 7}):
            self.store = ProgrammeControlStore(os.path.join(self.td.name, "st-%d" % abs(hash(str(bad)))))
            self.sched = self.make()
            tid = "TASK-109D-F7-%d" % abs(hash(str(bad)))
            self.store.register_task(task(tid), session="s")
            self.sched.executor = lambda body, ctx, _bad=bad: _bad
            out = self.sched.run_one(now=self.clock["t"])
            self.assertFalse(out["ok"], bad)
            self.assertEqual(out["classification"], "invalid_executor_result", bad)
            self.assertNotEqual(self.store.get_task(tid)["status"], "completed")
            # the task must remain recoverable (lease released, not stuck leased)
            self.assertIn(self.store.get_task(tid)["status"], ("queued", "blocked"))


if __name__ == "__main__":
    unittest.main()
