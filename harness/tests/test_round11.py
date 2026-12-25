"""Round 11 tests (backlog PI-004/PI-005): Mission Control staleness via authoritative gate and CI crosswalk guard."""
import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import crosswalk, dashboard, iface
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRound11(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")

    def test_mission_control_shows_stale_after_staging_change(self):
        r = iface.dispatch({"op": "workflow.run", "args": {"fixture": "demo-inventory", "repo_root": REPO}}, workspace=self.ws)
        self.assertTrue(r["ok"], r.get("error"))
        out = os.path.join(self.st, "mission-check.html")
        dashboard.generate(REPO, self.st, out)
        page = open(out, encoding="utf-8").read()
        self.assertIn("Verification gates", page); self.assertIn("synthetic-task-verified", page)
        self.assertNotIn("stale-unverified", page)
        open(os.path.join(self.st, "wf-run-demo-inventory", "staging", "inventory.py"), "a").write("\n# tampered after review\n")
        dashboard.generate(REPO, self.st, out)
        page2 = open(out, encoding="utf-8").read()
        self.assertIn("stale-unverified", page2)
        self.assertIn("staging changed after review", page2)
        self.assertNotIn(">synthetic-task-verified<", page2)

    def test_crosswalk_ci_guard_passes_on_repo(self):
        res = crosswalk.verify(REPO)
        self.assertTrue(res["ok"], res["reasons"])
        d = json.load(open(os.path.join(REPO, "registry", "REQUIREMENT_CROSSWALK.json"), encoding="utf-8"))
        self.assertEqual(res["total"], 620); self.assertEqual(res["mapped"] + res["unmapped"], 620); self.assertEqual(res["mapped"], d["counts"]["evidence_mapped"])

    def test_crosswalk_guard_fails_on_missing_test_or_fake_operational(self):
        tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "registry"))
        shutil.copy(os.path.join(REPO, "registry", "INFRASTRUCTURE.yaml"), os.path.join(tmp, "registry", "INFRASTRUCTURE.yaml"))
        d = json.load(open(os.path.join(REPO, "registry", "REQUIREMENT_CROSSWALK.json")))
        d["requirements"][0]["test_evidence"] = [{"path": "harness/tests/test_round10.py", "test": "TestRound10.test_does_not_exist"}]
        json.dump(d, open(os.path.join(tmp, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        res = crosswalk.verify(tmp)
        self.assertFalse(res["ok"]); self.assertTrue(any("test missing" in x or "implementation path missing" in x for x in res["reasons"]))
        d2 = json.load(open(os.path.join(REPO, "registry", "REQUIREMENT_CROSSWALK.json")))
        for row in d2["requirements"]:
            if not row.get("implementation_evidence"): row["integration_status"] = "operational"; break
        json.dump(d2, open(os.path.join(tmp, "registry", "REQUIREMENT_CROSSWALK.json"), "w"))
        res2 = crosswalk.verify(tmp)
        self.assertFalse(res2["ok"]); self.assertTrue(any("no evidence but status" in x for x in res2["reasons"]))
        self.assertIn("crosswalk.py --check", open(os.path.join(REPO, ".github", "workflows", "validate.yml")).read())

if __name__ == "__main__":
    unittest.main()
