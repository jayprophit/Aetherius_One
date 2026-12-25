"""Round 13 tests (Phase 1 batch): structural registry/state schema validation and stale-verified task filtering."""
import copy, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import iface, schema
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRound13(unittest.TestCase):
    def test_repo_registries_and_crosswalk_pass_schema(self):
        res = schema.validate_repo(REPO)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(schema.validate_registries(REPO), [])

    def test_schema_rejects_bad_shapes_and_duplicate_ids(self):
        b = json.load(open(os.path.join(REPO, "registry", "PI_AGENT_BACKLOG.json")))
        bad = copy.deepcopy(b); bad["tasks"].append(copy.deepcopy(bad["tasks"][0]))
        errs = schema.validate_json_object("backlog", bad)
        self.assertTrue(any("duplicate backlog task ids" in e for e in errs))
        bad2 = copy.deepcopy(b); bad2["tasks"][0]["acceptance"] = []
        self.assertTrue(any("missing acceptance" in e for e in schema.validate_json_object("backlog", bad2)))
        proj = {"schema": "projects/v1", "projects": {"PROJ-X": {"id": "PROJ-X", "status": "registered", "verification_level": "L0", "tasks": {}, "pending_verification": True, "access_mode": "read-write", "repo": None}}}
        self.assertTrue(any("must not claim an access mode" in e for e in schema.validate_json_object("projects", proj)))
        bud = {"schema": "budgets/v1", "limits": {"global": 100, "max_concurrent": 1}, "usage": {"global": 0}, "reservations": {"r1": {"status": "reconciled", "charged": 50}}}
        self.assertTrue(any("lower than sum" in e for e in schema.validate_json_object("budgets", bud)))
        self.assertTrue(any("unknown object kind" in e for e in schema.validate_json_object("nope", {})))
        self.assertIn("Registry and crosswalk schema validation", open(os.path.join(REPO, ".github", "workflows", "validate.yml")).read())

    def test_workflow_state_validates_and_stale_verified_filtered_from_task_list(self):
        ws = tempfile.mkdtemp(); st = os.path.join(ws, ".harness-state")
        r = iface.dispatch({"op": "workflow.run", "args": {"fixture": "demo-inventory", "repo_root": REPO}}, workspace=ws)
        self.assertTrue(r["ok"], r.get("error")); tid = r["result"]["task_id"]
        self.assertTrue(schema.validate_state(st)["ok"], schema.validate_state(st)["errors"])
        ver = iface.dispatch({"op": "task.list", "args": {"status": "verified"}}, workspace=ws)
        self.assertTrue(any(t["id"] == tid for t in ver["result"]["tasks"]))
        # tamper staging -> verified filter must now exclude the stale task
        open(os.path.join(st, "wf-run-demo-inventory", "staging", "inventory.py"), "a").write("\n# tampered\n")
        ver2 = iface.dispatch({"op": "task.list", "args": {"status": "verified"}}, workspace=ws)
        self.assertFalse(any(t["id"] == tid for t in ver2["result"]["tasks"]))
        got = iface.dispatch({"op": "task.get", "args": {"id": tid}}, workspace=ws)["result"]["task"]
        self.assertEqual(got["effective_status"], "stale-unverified")
        # tampered state file fails schema
        state_tasks = json.load(open(os.path.join(st, "state", "tasks.json")))
        state_tasks["tasks"][tid]["status"] = "made-up"
        json.dump(state_tasks, open(os.path.join(ws, "tmp-state.json"), "w"))
        errs = schema.validate_json_object("tasks", state_tasks)
        self.assertTrue(any("unknown task status" in e for e in errs))

if __name__ == "__main__":
    unittest.main()
