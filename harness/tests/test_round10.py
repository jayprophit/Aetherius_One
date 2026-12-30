"""Round 10 tests: minimal iPad project/task interface ops, evidence-bound crosswalk mapping,
backlog records, and honest attribution vocabulary."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import iface, projects
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestRound10(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name

    def test_project_select_and_task_management_ops(self):
        r = iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)
        self.assertTrue(r["ok"])
        sel = iface.dispatch({"op": "project.select", "args": {"id": "PROJ-PI-AGENT"}}, workspace=self.ws)
        self.assertTrue(sel["ok"]); self.assertEqual(sel["result"]["selected"], "PROJ-PI-AGENT")
        cur = iface.dispatch({"op": "project.selected", "args": {}}, workspace=self.ws)
        self.assertEqual(cur["result"]["project"]["id"], "PROJ-PI-AGENT")
        self.assertFalse(iface.dispatch({"op": "project.select", "args": {"id": "PROJ-NOPE"}}, workspace=self.ws)["ok"])
        c = iface.dispatch({"op": "task.create", "args": {"title": "Review provider gate", "acceptance": ["mocked tests pass"]}}, workspace=self.ws)
        self.assertTrue(c["ok"]); tid = c["result"]["task"]["id"]
        self.assertEqual(c["result"]["task"]["status"], "queued")
        self.assertFalse(iface.dispatch({"op": "task.create", "args": {"title": ""}}, workspace=self.ws)["ok"])
        s = iface.dispatch({"op": "task.start", "args": {"id": tid}}, workspace=self.ws)
        self.assertTrue(s["ok"]); self.assertEqual(s["result"]["task"]["status"], "in_progress")
        lst = iface.dispatch({"op": "task.list", "args": {}}, workspace=self.ws)
        self.assertTrue(any(t["id"] == tid for t in lst["result"]["tasks"]))
        x = iface.dispatch({"op": "task.cancel", "args": {"id": tid, "reason": "owner cancelled"}}, workspace=self.ws)
        self.assertTrue(x["ok"]); self.assertEqual(x["result"]["task"]["status"], "failed")

    def test_crosswalk_evidence_bound_and_unmapped_preserved(self):
        d = json.load(open(os.path.join(REPO, "registry", "REQUIREMENT_CROSSWALK.json"), encoding="utf-8"))
        self.assertEqual(d["counts"]["requirements"], 620)
        reqs = {r["requirement_id"]: r for r in d["requirements"]}
        mapped = [r for r in d["requirements"] if r.get("implementation_evidence")]
        self.assertEqual(len(mapped), sum(1 for r in d["requirements"] if r.get("implementation_evidence")))
        self.assertEqual(len(mapped), d["counts"]["evidence_mapped"])
        required_fields = ["capability_refs", "implementation_evidence", "test_evidence", "known_limitations",
                           "reviewed_source_revision", "evidence_status", "integration_status",
                           "outstanding_blockers", "next_action"]
        for rid in ["INF-001", "INF-002", "INF-004", "INF-008", "INF-017", "INF-022", "INF-023", "INF-024", "INF-025", "INF-026", "INF-027", "INF-028", "INF-047", "INF-049", "INF-140", "INF-296", "INF-357", "INF-064", "INF-003", "INF-138", "INF-161", "INF-176"]:
            self.assertIn(rid, [m["requirement_id"] for m in mapped])
        from harness.crosswalk_evolution import load_baseline, verify
        verified = verify(REPO)
        self.assertEqual(verified, d)
        historical_mapped = {r["requirement_id"]: r for r in load_baseline(REPO)["requirements"]
                             if r.get("implementation_evidence")}
        for m in mapped:
            for f in required_fields:
                self.assertIn(f, m)
            for ip in m["implementation_evidence"]:
                self.assertTrue(os.path.isfile(os.path.join(REPO, ip.split(":", 1)[0])), ip)
            for te in m["test_evidence"]:
                txt = open(os.path.join(REPO, te["path"]), encoding="utf-8").read()
                self.assertIn("def %s(" % te["test"].split(".")[-1], txt)
            self.assertFalse(m["independent_verification"])
            self.assertNotEqual(m["integration_status"], "operational")
            if m["requirement_id"] in historical_mapped:
                self.assertEqual(m["attribution"], historical_mapped[m["requirement_id"]]["attribution"])
                self.assertIn("Pi-assisted", m["attribution"])
            else:
                self.assertTrue(m["attribution"])
                self.assertIn("not autonomous", m["attribution"])
        self.assertEqual(reqs["INF-027"]["integration_status"], "self-tested")
        self.assertEqual(reqs["INF-028"]["evidence_status"], "experimental")
        unmapped = [r for r in d["requirements"] if not r.get("implementation_evidence")]
        self.assertEqual(len(unmapped), 620 - len(mapped))
        self.assertTrue(all(r.get("integration_status") in ("unmapped", "requires_verification") for r in unmapped))

    def test_backlog_and_attribution_files(self):
        b = json.load(open(os.path.join(REPO, "registry", "PI_AGENT_BACKLOG.json"), encoding="utf-8"))
        self.assertGreaterEqual(len(b["tasks"]), 6); self.assertTrue({"PI-001","PI-002","PI-003","PI-004","PI-005","PI-006"} <= {t["task_id"] for t in b["tasks"]})
        for t in b["tasks"]:
            self.assertEqual(t["owner_approval"], "pending")
            for f in ("task_id", "project_id", "acceptance", "allowed_scope", "evidence_requirements", "rollback", "estimated_tokens"):
                self.assertIn(f, t)
        attr = open(os.path.join(REPO, "docs", "ATTRIBUTION_AND_STATUS.md"), encoding="utf-8").read()
        self.assertIn("does not autonomously execute", attr)
        for term in ("Proposed work", "Pi-assisted work", "Implemented change", "Self-tested change", "Independently verified change", "Integrated change", "Operational capability"):
            self.assertIn(term, attr)
        self.assertTrue(os.path.isfile(os.path.join(REPO, "docs", "IPAD_USAGE.md")))
        self.assertTrue(os.path.isfile(os.path.join(REPO, "extensions", "aetherius_app.ts")))
        self.assertTrue(os.path.isfile(os.path.join(REPO, "docs", "CAPABILITY_RECONCILIATION.md")))

if __name__ == "__main__":
    unittest.main()
