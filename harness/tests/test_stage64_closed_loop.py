"""Stage 64: GLM 5.3 Flash routing, fallback, metrics, closed-loop executor, abrupt recovery."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import production_worker as pw
from harness import worker_results as wr
from harness import implementation_executor as ie
from tools import production_worker as pcli


def make_task(**over):
    task = {
        "worker_id": "W-1",
        "task_id": "T1",
        "parent_task_id": "LEAD-1",
        "batch_id": "stage64-test",
        "repository": "jayprophit/Aetherius_One",
        "base_commit": "a" * 64,
        "scope": "harness/tests",
        "instruction": "Implement the bounded change and add a test.",
        "context": "Stage 64 closed-loop implementation.",
        "acceptance_criteria": ["Change is tested", "Evidence persisted"],
        "tool_permissions": ["inference_only", "propose_text", "inspect_repository",
                             "generate_patch", "apply_patch", "run_tests", "request_review"],
        "resource_budget": {"max_tokens": 256, "max_attempts": 2},
        "evidence_requirements": ["Persist output digest", "Bind task and worker"],
        "provider": "opencode-go",
        "model": "glm-5.3-flash",
        "authorised_paths": ["src", "tests"],
    }
    task.update(over)
    return task


def response(text="Implemented bounded change with regression test.", model="glm-5.3-flash", **over):
    r = {
        "http_status": 200,
        "model": model,
        "id": "resp-stage64",
        "choices": [{"finish_reason": "stop", "message": {"content": text}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140,
                  "completion_tokens_details": {"reasoning_tokens": 0}},
    }
    r.update(over)
    return r


class ModelRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"

    def tearDown(self):
        self.tmp.cleanup()

    def test_glm_53_flash_is_default_and_extension_routes_it(self):
        self.assertEqual(pw.DEFAULT_MODEL, "glm-5.3-flash")
        t = make_task()
        del t["model"]
        norm = pw.validate_task(t)
        self.assertEqual(norm["model"], "glm-5.3-flash")
        t["model"] = "auto"
        self.assertEqual(pw.validate_task(t)["model"], "glm-5.3-flash")
        src = (ROOT / "extensions/live_workers.ts").read_text(encoding="utf-8")
        self.assertIn("glm-5.3-flash", src)
        self.assertIn('DEFAULT_MODEL = "glm-5.3-flash"', src)
        self.assertIn("abrupt_exit_after_first_persist", src)
        self.assertIn("abrupt-save-response", src)

    def test_reasoning_exhaustion_diagnostic_and_model_fallback(self):
        t = make_task(task_id="T1", model="glm-5.3-flash",
                      resource_budget={"max_tokens": 256, "max_attempts": 2})
        empty = response(text="", model="glm-5.3-flash",
                         choices=[{"finish_reason": "length", "message": {"content": ""}}],
                         usage={"prompt_tokens": 100, "completion_tokens": 256, "total_tokens": 356,
                                "completion_tokens_details": {"reasoning_tokens": 256}})
        ok = response(text="GLM fallback to DeepSeek produced a concrete deliverable.", model="deepseek-v4.1-flash")
        result = pw.run_structured_task_with_fallback(
            self.store, t,
            {"glm-5.3-flash": lambda p, task: empty,
             "deepseek-v4.1-flash": lambda p, task: ok},
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["attempts_used"], 2)
        self.assertEqual(result["final_task_id"], "T1-retry1")
        self.assertEqual(result["final_model"], "deepseek-v4.1-flash")
        self.assertTrue(any("reasoning_tokens_exhausted" in r for r in result["attempts"][0]["reasons"]))
        first = wr.load_result(self.store, "T1")
        retry = wr.load_result(self.store, "T1-retry1")
        self.assertEqual(first["validation_status"], "rejected_output")
        self.assertFalse(first["published"])
        self.assertEqual(retry["validation_status"], "validated")
        self.assertTrue(retry["published"])
        self.assertEqual(retry["parent_task_id"], "T1")
        ev = json.loads((self.store / "records" / "T1-retry1.json").read_text())
        pt = ev["evidence_references"][0]
        self.assertEqual(pt["finish_reason"], "stop")
        self.assertEqual(pt["reasoning_tokens"], 0)

    def test_productivity_metrics_count_valid_per_token_and_time(self):
        t = make_task(task_id="TM1", model="glm-5.3-flash")
        pw.execute_worker_task(self.store, t, lambda p, task: response(), started_at=time.time() - 2, completed_at=time.time())
        t2 = make_task(task_id="TM2", model="deepseek-v4.1-flash")
        pw.execute_worker_task(self.store, t2, lambda p, task: response(
            text="", model="deepseek-v4.1-flash",
            choices=[{"finish_reason": "length", "message": {"content": ""}}],
            usage={"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150,
                   "completion_tokens_details": {"reasoning_tokens": 100}}))
        m = pw.productivity_metrics(self.store)
        self.assertEqual(m["totals"]["records"], 2)
        self.assertEqual(m["totals"]["validated_published"], 1)
        self.assertEqual(m["totals"]["rejected_withheld"], 1)
        self.assertEqual(m["totals"]["total_tokens"], 290)
        self.assertGreater(m["totals"]["valid_per_1k_tokens"], 0)
        self.assertGreater(m["totals"]["validated_per_minute"], 0)
        self.assertIn("glm-5.3-flash", m["by_model"])
        self.assertEqual(m["by_model"]["glm-5.3-flash"]["validated_published"], 1)
        self.assertEqual(m["by_model"]["deepseek-v4.1-flash"]["rejected_withheld"], 1)
        out = Path(self.tmp.name) / "metrics.json"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = pcli.main(["metrics", str(self.store), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.read_text())["totals"]["records"], 2)

    def test_abrupt_process_exit_cli_recovers_in_fresh_process(self):
        src = (ROOT / "tools/production_worker.py").read_text(encoding="utf-8")
        self.assertIn("abrupt-save-response", src)
        self.assertIn("os._exit(23)", src)
        payload = Path(self.tmp.name) / "abrupt.json"
        payload.write_text(json.dumps({
            "store_dir": str(self.store),
            "task": make_task(task_id="T-ABRUPT"),
            "response": response(text="abruptly persisted"),
            "started_at_epoch": time.time() - 1,
            "completed_at_epoch": time.time(),
        }))
        try:
            proc = subprocess.run([sys.executable, str(ROOT / "tools/production_worker.py"),
                                   "abrupt-save-response", str(payload)],
                                  capture_output=True, text=True, timeout=30)
        except (OSError, NotImplementedError) as e:
            self.skipTest("subprocess execution unsupported on this runtime: %s" % e)
        self.assertEqual(proc.returncode, 23)
        self.assertEqual(proc.stdout.strip(), "")
        # Genuine fresh process recovery after abrupt worker exit.
        report_path = Path(self.tmp.name) / "recovered.json"
        proc2 = subprocess.run([sys.executable, str(ROOT / "tools/production_worker.py"),
                                "recover", str(self.store), "--out", str(report_path)],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        report = json.loads(report_path.read_text())
        self.assertEqual(report["recovered_count"], 1)
        self.assertEqual(report["results"][0]["task_id"], "T-ABRUPT")
        self.assertEqual(report["results"][0]["validation_status"], "validated")
        self.assertTrue(report["results"][0]["published"])


class ClosedLoopExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "workspace"
        (self.root / "src").mkdir(parents=True)
        (self.root / "tests").mkdir(parents=True)
        (self.root / "src/app.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "tests/test_app.py").write_text("assert True\n", encoding="utf-8")
        (self.root / "outside.txt").write_text("unchanged\n", encoding="utf-8")
        self.store = Path(self.tmp.name) / "store"
        self.task = make_task(task_id="CL-1")
        self.calls = []

        def test_runner(target):
            self.calls.append(target)
            content = (self.root / "src/app.py").read_text(encoding="utf-8")
            ok = "VALUE = 2" in content
            return {"ok": ok, "total": 1, "failed": 0 if ok else 1, "errors": 0, "skipped": 0}

        self.test_runner = test_runner

    def tearDown(self):
        self.tmp.cleanup()

    def _executor(self, **kw):
        return ie.ImplementationExecutor(self.store, self.root, self.task,
                                         test_runner=self.test_runner, **kw)

    def _action(self, tool, args, **over):
        a = {"worker_id": "W-1", "task_id": "CL-1", "action": "tool", "tool": tool, "args": args}
        a.update(over)
        return a

    def test_closed_loop_read_patch_fail_correct_retest_finish_and_persist(self):
        ex = self._executor(max_steps=10)
        script = [
            self._action("list_dir", {"path": "src"}),
            self._action("read_file", {"path": "src/app.py"}),
            self._action("search_text", {"query": "VALUE", "path": "src"}),
            self._action("propose_patch", {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 2"}),
            self._action("run_tests", {"target": "tests/test_app.py"}),  # fails before patch
            self._action("apply_patch", {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 2"}),
            self._action("run_tests", {"target": "tests/test_app.py"}),  # passes after correction
            self._action("request_review", {"summary": "Change applied and test passes; independent review required.",
                                            "evidence": ["tests/test_app.py"]}),
            {"worker_id": "W-1", "task_id": "CL-1", "action": "finish",
             "summary": "Changed src/app.py VALUE 1->2 and verified tests/test_app.py."},
        ]
        idx = {"i": 0}

        def provider(ctx):
            action = script[idx["i"]]
            idx["i"] += 1
            return action

        view = ex.run(provider)
        self.assertEqual((self.root / "src/app.py").read_text(), "VALUE = 2\n")
        self.assertEqual((self.root / "outside.txt").read_text(), "unchanged\n")
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(view["published"])
        self.assertEqual(view["validation_status"], "validated")
        d = view["structured_deliverable"]
        self.assertEqual(d["kind"], "implemented_change")
        self.assertEqual(d["changed_files"], ["src/app.py"])
        self.assertTrue(d["independent_review_required"])
        self.assertFalse(d["auto_merge"])
        self.assertTrue(any(t["target"] == "tests/test_app.py" and t["passed"] for t in d["tests"]))
        self.assertIn("checkpoints/CL-1.jsonl", view["evidence_references"][0]["ref"])
        journal = self.store / "checkpoints" / "CL-1.jsonl"
        self.assertEqual(stat.S_IMODE(journal.stat().st_mode), 0o600)
        lines = [json.loads(l) for l in journal.read_text().splitlines()]
        self.assertGreaterEqual(len(lines), 2 * 8 + 2)
        self.assertTrue(any(l.get("phase") == "intent" for l in lines))
        self.assertTrue(any(l.get("phase") == "result" and l.get("ok") is True for l in lines))
        loaded = wr.load_result(self.store, "CL-1")
        self.assertEqual(loaded["output_digest"], view["output_digest"])

    def test_finish_rejects_changed_files_without_latest_passing_test(self):
        ex = self._executor()
        script = [
            self._action("apply_patch", {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 3"}),
            self._action("run_tests", {"target": "tests/test_app.py"}),  # fails (expects 2)
            {"worker_id": "W-1", "task_id": "CL-1", "action": "finish", "summary": "done"},
        ]
        it = iter(script)
        with self.assertRaises(ie.ExecutorError):
            ex.run(lambda ctx: next(it))
        # no final published result exists
        self.assertFalse((self.store / "records" / "CL-1.json").exists())

    def test_finish_rejects_changed_files_before_any_test(self):
        ex = self._executor()
        script = [
            self._action("apply_patch", {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 2"}),
            {"worker_id": "W-1", "task_id": "CL-1", "action": "finish", "summary": "done"},
        ]
        it = iter(script)
        with self.assertRaises(ie.ExecutorError):
            ex.run(lambda ctx: next(it))

    def test_unauthorised_tool_requests_fail_closed_no_side_effect(self):
        ex = self._executor()
        bads = [
            self._action("read_file", {"path": "src/app.py"}, worker_id="W-OTHER"),
            self._action("read_file", {"path": "src/app.py"}, task_id="OTHER"),
            self._action("shell", {"command": "rm -rf /"}),
            self._action("read_file", {"path": "outside.txt"}),
            self._action("read_file", {"path": "src/../outside.txt"}),
            self._action("read_file", {"path": "/etc/passwd"}),
            self._action("read_file", {"path": "src/app.py", "command": "id"}),
            self._action("apply_patch", {"path": "outside.txt", "find": "unchanged", "replace": "pwned"}),
            self._action("write_file", {"path": "src/app.py", "content": "x" * 60000}),
            self._action("run_tests", {"target": "../outside.py"}),
        ]
        for req in bads:
            with self.subTest(req=req):
                with self.assertRaises(ie.ToolRequestError):
                    ex.validate_request(req)
        self.assertEqual((self.root / "src/app.py").read_text(), "VALUE = 1\n")
        self.assertEqual((self.root / "outside.txt").read_text(), "unchanged\n")

    def test_permission_denied_and_budget_enforced(self):
        t = make_task(task_id="CL-PERM", tool_permissions=["inference_only", "inspect_repository"])
        ex = ie.ImplementationExecutor(self.store, self.root, t, test_runner=self.test_runner)
        with self.assertRaises(ie.ToolRequestError):
            ex.validate_request(self._action("apply_patch", {"path": "src/app.py", "find": "1", "replace": "2"},
                                             task_id="CL-PERM"))
        t2 = make_task(task_id="CL-BUDGET")
        ex2 = ie.ImplementationExecutor(self.store, self.root, t2, test_runner=self.test_runner,
                                        max_steps=2, max_tool_calls=1)
        req = self._action("read_file", {"path": "src/app.py"}, task_id="CL-BUDGET")
        self.assertTrue(ex2.execute_tool(req)["ok"])
        with self.assertRaises(ie.ToolRequestError):
            ex2.execute_tool(req)
        # Step budget exhausted before finish
        ex3 = ie.ImplementationExecutor(self.store, self.root, make_task(task_id="CL-STEPS"),
                                        test_runner=self.test_runner, max_steps=1)
        with self.assertRaises(ie.ExecutorError):
            ex3.run(lambda ctx: self._action("read_file", {"path": "src/app.py"}, task_id="CL-STEPS"))


if __name__ == "__main__":
    unittest.main()
