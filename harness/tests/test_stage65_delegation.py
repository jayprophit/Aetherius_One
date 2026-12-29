"""Stage 65: live closed-loop CLI bridge and bounded hierarchical delegation."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import delegation as dg
from harness import production_worker as pw
from harness import worker_results as wr
from tools import live_implementation_cli as licli


def base_task(**over):
    t = {
        "worker_id": "W-LEAD-B",
        "task_id": "LEAD-B-TASK",
        "parent_task_id": "PROGRAMME",
        "batch_id": "stage65-delegation",
        "lead_id": "LEAD-B",
        "repository": "jayprophit/Genesis",
        "base_commit": "b" * 40,
        "scope": "genesis/model-runtime",
        "instruction": "Integrate specialist results.",
        "context": "Bounded delegation qualification.",
        "acceptance_criteria": ["Children persist", "Parent integrates"],
        "tool_permissions": ["inference_only", "propose_text"],
        "resource_budget": {"max_tokens": 600, "max_attempts": 1},
        "evidence_requirements": ["Child output digests"],
        "provider": "opencode-go",
        "model": "glm-5.3-flash",
        "authorised_paths": ["src", "tests"],
    }
    t.update(over)
    return t


def child_task(task_id, worker_id, scope, paths, **over):
    t = base_task(worker_id=worker_id, task_id=task_id, scope=scope,
                  authorised_paths=paths, resource_budget={"max_tokens": 250, "max_attempts": 1})
    t.pop("lead_id", None)
    t["parent_task_id"] = "placeholder"  # overridden by runtime
    t.update(over)
    return t


def response(text, model="glm-5.3-flash"):
    return {"http_status": 200, "model": model, "id": "resp",
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 15, "total_tokens": 45}}


class DelegationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "store"
        self.rt = dg.DelegationRuntime(self.store)
        self.parent = base_task()
        self.children = [
            child_task("DEC-1", "W-SUB-1", "genesis/model", ["src/a.py"]),
            child_task("DEC-2", "W-SUB-2", "tests/model", ["tests/test_a.py"]),
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def test_parent_delegates_two_subtasks_persists_and_integrates(self):
        record = self.rt.delegate(self.parent, self.children)
        self.assertEqual(record["status"], "planned")
        self.assertEqual(record["child_count"] if "child_count" in record else len(record["children"]), 2)
        self.assertEqual(record["lead_id"], "LEAD-B")
        self.assertEqual(record["depth_limit"], 1)
        for c in record["children"]:
            self.assertEqual(c["parent_task_id"], self.parent["task_id"])
            self.assertEqual(c["lead_id"], "LEAD-B")
        v1 = self.rt.run_child(self.parent["task_id"], "DEC-1",
                               lambda p, t: response("subtask one implemented model helper"))
        v2 = self.rt.run_child(self.parent["task_id"], "DEC-2",
                               lambda p, t: response("subtask two added tests"))
        self.assertTrue(v1["published"] and v2["published"])
        self.assertEqual(v1["parent_task_id"], self.parent["task_id"])
        self.assertEqual(v2["parent_task_id"], self.parent["task_id"])
        integrated = self.rt.integrate(self.parent, self.parent["task_id"])
        s = integrated["summary"]
        self.assertTrue(s["published"])
        self.assertEqual(s["structured_deliverable"]["kind"], "delegated_integration")
        self.assertEqual(s["structured_deliverable"]["child_count"], 2)
        self.assertTrue(s["structured_deliverable"]["independent_review_required"])
        self.assertFalse(s["structured_deliverable"]["auto_merge"])
        self.assertEqual(integrated["delegation"]["status"], "completed")
        children = s["structured_deliverable"]["children"]
        self.assertEqual({c["task_id"] for c in children}, {"DEC-1", "DEC-2"})
        self.assertEqual(wr.load_result(self.store, "DEC-1")["output_digest"], v1["output_digest"])
        # Parent integration persisted durably and recoverable.
        parent_loaded = wr.load_result(self.store, self.parent["task_id"])
        self.assertEqual(parent_loaded["output_digest"], s["output_digest"])

    def test_limits_proliferation_scopes_budget_and_identity_rejected(self):
        three = self.children + [child_task("DEC-3", "W-SUB-3", "extra/scope", ["docs/c.md"])]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, three)
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, [])
        # duplicate scope/task/worker
        dup_scope = [self.children[0], child_task("DEC-X", "W-SUB-X", "genesis/model", ["src/b.py"])]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, dup_scope)
        dup_task = [self.children[0], child_task("DEC-1", "W-SUB-Y", "other/scope", ["tests/b.py"])]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, dup_task)
        # overlapping write scopes
        overlap = [child_task("DEC-A", "W-A", "s1", ["src/a.py"]),
                   child_task("DEC-B", "W-B", "s2", ["src/a.py"])]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, overlap)
        # budget sum exceeds parent
        expensive = [child_task("DEC-A", "W-A", "s1", ["src/a.py"], resource_budget={"max_tokens": 400, "max_attempts": 1}),
                     child_task("DEC-B", "W-B", "s2", ["tests/test_b.py"], resource_budget={"max_tokens": 400, "max_attempts": 1})]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, expensive)
        # subtask outside parent authorised paths
        outside = [child_task("DEC-A", "W-A", "s1", ["outside/file.py"])]
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(self.parent, outside)
        # child acting as parent would be recursion depth >1
        delegated_child = dict(self.children[0])
        delegated_child["lead_id"] = "LEAD-B"
        delegated_child["parent_task_id"] = "LEAD-B-TASK"
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(delegated_child, [child_task("DEC-N", "W-N", "s", ["src/n.py"])])
        # non-lead parent rejected
        no_lead = base_task(lead_id="UNKNOWN")
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(no_lead, [child_task("DEC-A", "W-A", "s1", ["src/a.py"])])

    def test_integration_requires_both_durable_children_and_unchanged_digests(self):
        self.rt.delegate(self.parent, self.children)
        self.rt.run_child(self.parent["task_id"], "DEC-1", lambda p, t: response("one"))
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent, self.parent["task_id"])
        self.rt.run_child(self.parent["task_id"], "DEC-2", lambda p, t: response("two"))
        rec = self.rt.load(self.parent["task_id"])
        rec["child_output_digests"]["DEC-1"] = "sha256:" + "0" * 64
        with self.assertRaises(dg.DelegationError):
            self.rt.save_plan(rec, parent_task=self.parent)
        # Simulate damaged persisted state outside the public mutation API.
        # Integration still refuses changed durable result evidence.
        path = self.store / "delegations" / (self.parent["task_id"] + ".json")
        path.write_text(json.dumps(rec))
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent, self.parent["task_id"])

    def test_persistent_four_leads_and_two_slots(self):
        summary = dg.lead_summary()
        self.assertEqual([x["lead_id"] for x in summary], ["LEAD-A", "LEAD-B", "LEAD-C", "LEAD-D"])
        for lead in summary:
            self.assertEqual(lead["max_children"], 2)
            self.assertEqual(lead["depth_limit"], 1)


class LiveImplementationCliTests(unittest.TestCase):
    def _run(self, args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = licli.main(args)
        return rc, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_prepare_isolated_copy_and_tool_apply_finish(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            repo = ws / "repo"
            (repo / "src").mkdir(parents=True)
            (repo / "tests").mkdir()
            (repo / "src/app.py").write_text("VALUE = 1\n")
            (repo / "src/__init__.py").write_text("")
            (repo / "tests/__init__.py").write_text("")
            (repo / "tests/test_app.py").write_text("import unittest\nfrom src.app import VALUE\n"
                                                   "class TestValue(unittest.TestCase):\n"
                                                   "    def test_value(self): self.assertEqual(VALUE, 2)\n")
            task = {
                "worker_id": "W-CLI", "task_id": "CLI-T1", "parent_task_id": "P1", "batch_id": "B1",
                "repository": "x/y", "base_commit": "a" * 64, "scope": "test",
                "instruction": "fix", "context": "c", "acceptance_criteria": ["x"],
                "tool_permissions": ["inspect_repository", "generate_patch", "apply_patch", "run_tests", "request_review"],
                "resource_budget": {"max_tokens": 100, "max_attempts": 1}, "evidence_requirements": ["e"],
                "provider": "opencode-go", "model": "glm-5.3-flash", "authorised_paths": ["src", "tests"],
            }
            state = str(ws / "store/executor_state/CLI-T1.json")
            prep = ws / "prep.json"
            prep.write_text(json.dumps({"workspace_root": str(ws), "repo_dir": str(repo), "work_root": str(ws / "work"),
                                        "store_dir": str(ws / "store"), "state_path": state, "task": task,
                                        "max_steps": 5, "max_tool_calls": 8}))
            rc, out = self._run(["prepare", str(prep)])
            self.assertEqual(rc, 0); self.assertTrue(out["ok"])
            self.assertTrue((ws / "work/src/app.py").is_file())
            # Escape / existing work_root rejected
            bad = dict(json.loads(prep.read_text())); bad["repo_dir"] = str(ws.parent)
            bp = ws / "bad.json"; bp.write_text(json.dumps(bad))
            rc2, o2 = self._run(["prepare", str(bp)])
            self.assertNotEqual(rc2, 0); self.assertFalse(o2["ok"])
            # scope escape action rejected; valid patch then test result then finish
            bad_action = ws / "bad_action.json"
            bad_action.write_text(json.dumps({"action": "tool", "worker_id": "W-CLI", "task_id": "CLI-T1",
                                              "tool": "read_file", "args": {"path": "../outside"}}))
            rcv, ov = self._run(["validate-tool", state, str(bad_action)])
            self.assertFalse(ov["ok"])
            patch = ws / "patch.json"
            patch.write_text(json.dumps({"action": "tool", "worker_id": "W-CLI", "task_id": "CLI-T1",
                                         "tool": "apply_patch", "args": {"path": "src/app.py", "find": "VALUE = 1", "replace": "VALUE = 2"}}))
            rc, applied = self._run(["apply-tool", state, str(patch)])
            self.assertEqual(rc, 0); self.assertTrue(applied["observation"]["ok"])
            self.assertEqual((ws / "work/src/app.py").read_text(), "VALUE = 2\n")
            test = ws / "test.json"
            test.write_text(json.dumps({"action": "tool", "worker_id": "W-CLI", "task_id": "CLI-T1",
                                        "tool": "run_tests", "args": {"target": "tests/test_app.py"}}))
            rc, tested = self._run(["apply-tool", state, str(test)])
            self.assertTrue(tested["observation"]["ok"])
            fin = ws / "fin.json"
            fin.write_text(json.dumps({"summary": "changed VALUE and test passed", "step": 3}))
            rc, finished = self._run(["finish", state, str(fin)])
            self.assertEqual(rc, 0); self.assertTrue(finished["ok"])
            self.assertTrue(finished["summary"]["published"])
            self.assertEqual(finished["summary"]["structured_deliverable"]["changed_files"], ["src/app.py"])

    def test_security_env_strip_and_no_shell_test_path(self):
        src = (ROOT / "tools/live_implementation_cli.py").read_text(encoding="utf-8")
        self.assertIn("_strip_credentials_env()", src)
        self.assertIn("OPENCODE", src)
        self.assertIn("TOKEN", src)
        self.assertIn("signal.alarm(20)", src)
        ext = (ROOT / "extensions/live_workers.ts").read_text(encoding="utf-8")
        self.assertIn("run-test", ext)
        self.assertNotIn("execFile", ext)
        # test child environment must not include provider/repo tokens
        self.assertNotIn("const runApprovedTests", ext)
        self.assertNotIn(".test_result = ", ext)
        test_section = src.split("def _run_approved_test", 1)[1].split("def _require_current_process_tests", 1)[0]
        self.assertIn("subprocess.run", test_section)
        self.assertIn("env=env", test_section)
        self.assertNotIn("OPENCODE_GO_API_KEY", test_section)
        self.assertNotIn("GITHUB_TOKEN", test_section)


if __name__ == "__main__":
    unittest.main()
