"""Read-only completed implementation trace and local checkpoint fencing."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from harness import implementation_executor as ie
from harness.tests.test_stage64_closed_loop import make_task


class ExecutionReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "workspace"
        (self.root / "src").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "src/app.py").write_text("VALUE = 1\n")
        (self.root / "tests/test_app.py").write_text("fixture")
        self.store = Path(self.tmp.name) / "store"
        self.task = make_task(task_id="CL-REPLAY")
        self.calls = []
        self.ex = self.make()

    def make(self):
        return ie.ImplementationExecutor(self.store, self.root, self.task,
             test_runner=lambda target: self.calls.append(target) or {"ok": True, "total": 1})

    def act(self, ex, tool, args):
        return ex.execute_tool({"worker_id": self.task["worker_id"], "task_id": self.task["task_id"], "tool": tool, "args": args})

    def finish(self):
        self.act(self.ex, "read_file", {"path": "src/app.py"})
        self.act(self.ex, "apply_patch", {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 2"})
        self.act(self.ex, "run_tests", {"target": "tests/test_app.py"})
        return self.ex.finish("fixture done")

    def test_restore_is_read_only_and_continues_exact_sequence(self):
        self.act(self.ex, "read_file", {"path": "src/app.py"})
        checkpoint = self.ex.export_state()
        before = self.ex.journal_path.read_bytes()
        resumed = self.make()
        resumed.import_state(checkpoint)
        self.assertEqual(resumed.journal_path.read_bytes(), before)
        self.act(resumed, "read_file", {"path": "src/app.py"})
        rows = [json.loads(line) for line in resumed.journal_path.read_text().splitlines()]
        self.assertEqual([row["seq"] for row in rows], list(range(1, len(rows)+1)))

    def test_stale_checkpoint_cannot_restart_after_new_tool_result(self):
        old = self.ex.export_state()
        self.act(self.ex, "read_file", {"path": "src/app.py"})
        fresh = self.make()
        before = self.ex.journal_path.read_bytes()
        with self.assertRaises(ie.ExecutorError):
            fresh.import_state(old)
        self.assertEqual(self.ex.journal_path.read_bytes(), before)

    def test_completed_journal_cannot_be_reopened_or_mutated(self):
        self.finish()
        before = self.ex.journal_path.read_bytes()
        with self.assertRaises(ie.ExecutorError):
            self.act(self.ex, "read_file", {"path": "src/app.py"})
        with self.assertRaises(ie.ExecutorError):
            self.make()
        self.assertEqual(self.ex.journal_path.read_bytes(), before)

    def test_replay_completed_trace_is_read_only_and_exact(self):
        view = self.finish()
        before = {str(p): p.read_bytes() for p in self.store.rglob("*") if p.is_file()}
        replay = ie.replay_completed_execution(self.store, self.task["task_id"])
        self.assertEqual(replay["schema"], "aetherius.implementation-execution-replay/v1")
        self.assertEqual(replay["journal_sha256"], hashlib.sha256(self.ex.journal_path.read_bytes()).hexdigest())
        self.assertEqual(replay["output_digest"], view["output_digest"])
        self.assertEqual([t["tool"] for t in replay["steps"]], ["read_file", "apply_patch", "run_tests"])
        self.assertTrue(all(t["ok"] for t in replay["steps"]))
        self.assertTrue(replay["read_only"])
        self.assertFalse(replay["independent_acceptance"])
        self.assertEqual(self.calls, ["tests/test_app.py"])
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.store.rglob("*") if p.is_file()})
        self.assertNotIn("VALUE = ", json.dumps(replay))

    def test_replay_refuses_tampered_and_incomplete_journal(self):
        with self.assertRaises(ie.ExecutorError):
            ie.replay_completed_execution(self.store, self.task["task_id"])
        self.finish()
        path = self.ex.journal_path
        path.write_text(path.read_text().replace('"tool": "read_file"', '"tool": "write_file"', 1))
        with self.assertRaises(ie.ExecutorError):
            ie.replay_completed_execution(self.store, self.task["task_id"])

    def test_replay_requires_anchor_in_raw_result(self):
        self.finish()
        record_path = self.store / "records" / (self.task["task_id"]+".json")
        record = json.loads(record_path.read_text())
        path = self.ex.journal_path
        path.write_text(path.read_text().replace('"observation_excerpt":', '"observation_excerpt":"changed","observation_excerpt":', 1))
        for evidence in record["evidence_references"]:
            if evidence["kind"] == "implementation_journal":
                evidence["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        record_path.write_text(json.dumps(record))
        with self.assertRaises(ie.ExecutorError):
            ie.replay_completed_execution(self.store, self.task["task_id"])


    def test_two_restored_instances_cannot_dispatch_from_same_checkpoint(self):
        state = self.ex.export_state()
        a = self.make()
        b = self.make()
        a.import_state(state)
        b.import_state(state)
        self.act(a, "read_file", {"path": "src/app.py"})
        before = a.journal_path.read_bytes()
        with self.assertRaises(ie.ExecutorError):
            self.act(b, "read_file", {"path": "src/app.py"})
        self.assertEqual(a.journal_path.read_bytes(), before)

    def test_tampered_checkpoint_and_uncertain_intent_refused(self):
        state = self.ex.export_state()
        state["changed_files"] = ["src/app.py"]
        reopened = self.make()
        with self.assertRaises(ie.ExecutorError):
            reopened.import_state(state)
        # Model an interruption after a durable intent but before any result.
        self.ex._append_journal({"phase": "intent", "tool": "read_file", "args_summary": {}})
        with self.assertRaises(ie.ExecutorError):
            self.act(self.ex, "read_file", {"path": "src/app.py"})
        with self.assertRaises(ie.ExecutorError):
            self.make()
