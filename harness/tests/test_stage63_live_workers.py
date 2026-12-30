"""Stage 63 (S60-F008 production activation): live OpenCode Go workers -> durable go_task_save."""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import production_worker as pw
from harness import worker_results as wr
from tools import production_worker as cli


def make_task(**over):
    task = {
        "worker_id": "W-1",
        "task_id": "T1",
        "parent_task_id": "LEAD-1",
        "batch_id": "stage63-test",
        "repository": "jayprophit/Aetherius_One",
        "base_commit": "a" * 64,
        "scope": "requirements/acceptance",
        "instruction": "Draft a concise remediation checklist for the assigned scope.",
        "context": "Stage 62 verified baseline; Stage 63 activation.",
        "acceptance_criteria": ["Deliverable names concrete files", "Uncertainty is explicit"],
        "tool_permissions": ["inference_only", "propose_text"],
        "resource_budget": {"max_tokens": 128, "max_attempts": 2},
        "evidence_requirements": ["Persist output digest", "Bind task and worker identity"],
        "provider": "opencode-go",
        "model": "deepseek-v4.1-flash",
    }
    task.update(over)
    return task


def live_like_response(text="Concrete deliverable: inspect harness/workers.py and add tests.", **over):
    resp = {
        "http_status": 200,
        "model": "deepseek-v4.1-flash",
        "id": "resp-test-001",
        "choices": [{"message": {"content": text, "reasoning_content": "PRIVATE_PROVIDER_REASONING"}}],
        "usage": {"prompt_tokens": 42, "completion_tokens": 11, "total_tokens": 53},
    }
    resp.update(over)
    return resp


class ProductionWorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"

    def tearDown(self):
        self.tmp.cleanup()

    def test_task_validation_binds_every_required_field(self):
        norm = pw.validate_task(make_task())
        self.assertEqual(norm["session_id"], "stage63-W-1-T1")
        for field in ("worker_id", "task_id", "parent_task_id", "batch_id", "repository",
                      "base_commit", "scope", "instruction", "context", "acceptance_criteria",
                      "tool_permissions", "resource_budget", "evidence_requirements", "provider", "model"):
            self.assertIn(field, norm)
        self.assertIn("Acceptance criteria", pw.build_prompt(norm))
        bads = [
            {"task_id": "../evil"},
            {"repository": "not-a-repo"},
            {"base_commit": "xyz"},
            {"provider": "openrouter"},
            {"model": "unauthorised-model"},
            {"tool_permissions": ["shell_exec"]},
            {"resource_budget": {"max_tokens": 999999}},
            {"resource_budget": {"max_tokens": 10, "unknown": 1}},
            {"acceptance_criteria": []},
            {"evidence_requirements": []},
            {"parent_task_id": ""},
        ]
        for upd in bads:
            with self.subTest(upd=list(upd)):
                with self.assertRaises(pw.ProductionWorkerError):
                    pw.validate_task(make_task(**upd))
        with self.assertRaises(pw.ProductionWorkerError):
            pw.validate_task({k: v for k, v in make_task().items() if k != "parent_task_id"})
        with self.assertRaises(pw.ProductionWorkerError):
            pw.validate_task(make_task(unexpected="field"))

    def test_live_transport_result_is_validated_persisted_and_sanitised(self):
        seen = {}

        def transport(prompt, task):
            seen["prompt"] = prompt
            return live_like_response(headers={"Authorization": "Bearer fake-ordering", "X-Trace": "ok"})

        view = pw.execute_worker_task(self.store, make_task(), transport)
        self.assertTrue(view["persisted_immediately"])
        self.assertTrue(view["validation"]["valid"])
        self.assertTrue(view["published"])
        self.assertEqual(view["validation"]["reasons"], [])
        self.assertIn("Acceptance criteria", seen["prompt"])
        self.assertRegex(view["output_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(view["task_id"], "T1")
        self.assertEqual(view["worker_id"], "W-1")
        self.assertEqual(view["parent_task_id"], "LEAD-1")
        self.assertEqual(view["batch_id"], "stage63-test")
        self.assertEqual(view["repository"], "jayprophit/Aetherius_One")
        self.assertEqual(view["base_commit"], "a" * 64)
        self.assertEqual(view["structured_deliverable"]["kind"], "engineering_proposal")
        self.assertTrue(view["structured_deliverable"]["untrusted_model_output"])
        self.assertEqual(view["evidence_references"][0]["session_id"], "stage63-W-1-T1")
        disk = (self.store / "raw" / "T1.json").read_text() + (self.store / "records" / "T1.json").read_text()
        self.assertNotIn("PRIVATE_PROVIDER_REASONING", disk)
        self.assertNotIn("Authorization", disk)
        self.assertNotIn("fake-ordering", disk)
        self.assertIn("Concrete deliverable", disk)

    def test_invalid_provider_outputs_are_persisted_but_not_published(self):
        cases = [
            ("empty", {"text": "", "http_status": 200, "model": "deepseek-v4.1-flash"}),
            ("http500", {"text": "partial", "http_status": 500, "model": "deepseek-v4.1-flash"}),
            ("wrongmodel", {"text": "text", "http_status": 200, "model": "other-model"}),
            ("oversize", {"text": "x" * 21000, "http_status": 200, "model": "deepseek-v4.1-flash"}),
            ("secretlike", {"text": "leak: " + "s" + "k-" + "1234567890abcdef1234567890",
                            "http_status": 200, "model": "deepseek-v4.1-flash"}),
        ]
        for name, response in cases:
            with self.subTest(case=name):
                task = make_task(task_id="T-" + name)
                view = pw.execute_worker_task(self.store, task, lambda _p, _t, r=response: r)
                self.assertFalse(view["validation"]["valid"], name)
                self.assertFalse(view["published"], name)
                self.assertNotIn("structured_deliverable", view, name)
                self.assertTrue(view["validation"]["reasons"])
                rec = json.loads((self.store / "records" / ("T-" + name + ".json")).read_text())
                self.assertNotIn("structured_deliverable", rec)
                self.assertEqual(rec["validation_status"], "rejected_output")
        # transport exception is also rejected and persisted, never returned as accepted summary
        view = pw.execute_worker_task(self.store, make_task(task_id="T-err"),
                                      lambda _p, _t: (_ for _ in ()).throw(RuntimeError("network down")))
        self.assertFalse(view["validation"]["valid"])
        self.assertFalse(view["published"])

    def test_persistence_is_mandatory_before_summary(self):
        blocker = Path(self.tmp.name) / "not-a-store"
        blocker.write_text("x")
        with self.assertRaises(Exception):
            pw.execute_worker_task(blocker, make_task(), lambda _p, _t: live_like_response())
        self.assertFalse((self.store / "records" / "T1.json").exists())

    def test_idempotent_retry_and_conflicting_duplicate_rejected(self):
        task = make_task()
        first = pw.execute_worker_task(self.store, task, lambda _p, _t: live_like_response())
        second = pw.execute_worker_task(self.store, task, lambda _p, _t: live_like_response())
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["output_digest"], second["output_digest"])
        with self.assertRaises(wr.TaskResultConflict):
            pw.execute_worker_task(self.store, task,
                                   lambda _p, _t: live_like_response(text="different deliverable"))
        fresh = wr.load_result(self.store, "T1")
        self.assertEqual(fresh["output_digest"], first["output_digest"])

    def test_bounded_replenished_batch_persists_each_completion(self):
        tasks = [make_task(task_id=f"T{i}", worker_id=f"W-{i}", scope=f"scope-{i}") for i in range(6)]
        lock = threading.Lock()
        state = {"active": 0, "peak": 0, "calls": 0}

        def transport(_prompt, task):
            with lock:
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
                state["calls"] += 1
            time.sleep(0.03)
            with lock:
                state["active"] -= 1
            return live_like_response(text="deliverable for " + task["task_id"])

        report = pw.run_replenished_batch(self.store, tasks, transport, concurrency=2)
        self.assertEqual(report["tasks_submitted"], 6)
        self.assertEqual(report["tasks_persisted"], 6)
        self.assertEqual(report["errors"], [])
        self.assertLessEqual(report["peak_concurrency"], 2)
        self.assertGreaterEqual(report["peak_concurrency"], 2)
        self.assertEqual(state["calls"], 6)
        self.assertEqual(len(wr.recover_completed(self.store)), 6)

    def test_cli_save_response_and_recover_from_fresh_invocation(self):
        payload = Path(self.tmp.name) / "payload.json"
        payload.write_text(json.dumps({
            "store_dir": str(self.store),
            "task": make_task(task_id="T-CLI"),
            "response": live_like_response(text="cli persisted deliverable"),
            "started_at_epoch": time.time() - 1,
            "completed_at_epoch": time.time(),
        }))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["save-response", str(payload)])
        self.assertEqual(rc, 0)
        out = json.loads([l for l in buf.getvalue().splitlines() if l.startswith("{")][-1])
        self.assertTrue(out["ok"])
        self.assertTrue(out["saved"])
        self.assertEqual(out["summary"]["task_id"], "T-CLI")
        # Recover from a new CLI invocation/store object (represents a fresh process).
        report_path = Path(self.tmp.name) / "recovered.json"
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli.main(["recover", str(self.store), "--out", str(report_path)])
        self.assertEqual(rc2, 0)
        report = json.loads(report_path.read_text())
        self.assertEqual(report["recovered_count"], 1)
        self.assertEqual(report["results"][0]["task_id"], "T-CLI")
        self.assertTrue(report["results"][0]["published"])

    def test_interrupted_production_worker_recovered_fresh_store(self):
        def production_session():
            view = pw.execute_worker_task(self.store, make_task(task_id="T-INT"), lambda _p, _t: live_like_response())
            # Process/session terminates here: the caller never receives/records the returned summary.
            raise RuntimeError("simulated session termination after durable save")
        with self.assertRaises(RuntimeError):
            production_session()
        recovered = pw.recover(self.store)
        self.assertEqual(recovered["recovered_count"], 1)
        self.assertEqual(recovered["results"][0]["task_id"], "T-INT")
        self.assertEqual(recovered["results"][0]["validation_status"], "validated")
        self.assertEqual(recovered["results"][0]["structured_deliverable"]["deliverable"],
                         "Concrete deliverable: inspect harness/workers.py and add tests.")

    def test_production_gateway_extension_is_bounded_and_persists_before_summary(self):
        src = (ROOT / "extensions" / "live_workers.ts").read_text(encoding="utf-8")
        self.assertIn("tools", src)
        self.assertIn("production_worker.py", src)
        self.assertIn("save-response", src)
        self.assertIn("OPENCODE_GO_API_KEY", src)
        self.assertIn("go_task_save", src)
        self.assertIn("interrupt_after_first_persist", src)
        self.assertIn("rmSync", src)
        self.assertIn("Bearer \" + key", src)
        self.assertIn("x-opencode-session", src)
        self.assertNotIn("print(key", src)
        self.assertNotIn("console.log(key", src)


if __name__ == "__main__":
    unittest.main()
