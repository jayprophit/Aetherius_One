import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.ergynth_adapter import EngineeringService, EngineeringError, ErgynthBackend, SCHEMA

class FakeBackend:
    """Contract fixture only; not genuine AI inference."""
    def __init__(self, files=None): self.files = files or {"backend/app.py": "print('ok')\n", "index.html": "<h1>x</h1>"}
    def discover_capabilities(self): return {"backend": "fake-contract-fixture", "available": True}
    def generate_project(self, name, idea, **kw):
        return {"files": self.files, "execution": {"passed": True}, "provenance": {"ai_executed": False, "fixture": True, "usage_total": {"total_tokens": 100}}}

class ErgynthAdapterTests(unittest.TestCase):
    def test_versioned_contract_candidates_promotion_restore_and_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(), Path(td) / "candidates.json", max_tokens_budget=500)
            svc.grant("agent-token", ["read", "generate_project", "promote_candidate", "restore_version"])
            out = svc.dispatch("generate_project", "agent-token", {"name": "Demo", "idea": "build demo", "max_tokens": 200})
            self.assertEqual(out["schema"], SCHEMA); self.assertEqual(out["files"], ["backend/app.py", "index.html"])
            cid = out["candidate_id"]
            inspected = svc.dispatch("inspect_project", "agent-token", {"version": cid})
            self.assertEqual(inspected["files"]["backend/app.py"], "print('ok')\n")
            self.assertEqual(svc.dispatch("promote_candidate", "agent-token", {"candidate_id": cid})["active"], cid)
            self.assertEqual(svc.dispatch("restore_version", "agent-token", {"candidate_id": cid})["active"], cid)
            prov = svc.dispatch("retrieve_provenance", "agent-token", {"candidate_id": cid})["provenance"]
            self.assertTrue(prov["fixture"])
            out2 = svc.dispatch("generate_project", "agent-token", {"name": "Demo2", "idea": "build demo2", "max_tokens": 100})
            svc.dispatch("promote_candidate", "agent-token", {"candidate_id": out2["candidate_id"]})
            svc.dispatch("restore_version", "agent-token", {"candidate_id": cid})
            self.assertEqual(svc.dispatch("inspect_project", "agent-token", {})["version"], cid)

    def test_authz_budget_and_structured_errors(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(), Path(td) / "c.json", max_tokens_budget=100)
            with self.assertRaises(EngineeringError) as unauth:
                svc.dispatch("generate_project", "missing", {"name": "x", "idea": "y", "max_tokens": 10})
            self.assertEqual(unauth.exception.code, "unauthenticated")
            svc.grant("readonly", ["read"])
            with self.assertRaises(EngineeringError) as forb:
                svc.dispatch("generate_project", "readonly", {"name": "x", "idea": "y", "max_tokens": 10})
            self.assertEqual(forb.exception.code, "forbidden")
            svc.grant("worker", ["generate_project"])
            with self.assertRaises(EngineeringError) as budget:
                svc.dispatch("generate_project", "worker", {"name": "x", "idea": "y", "max_tokens": 200})
            self.assertEqual(budget.exception.code, "budget_exceeded")
            with self.assertRaises(EngineeringError) as unsupported:
                svc.dispatch("modify_project", "worker", {})
            self.assertEqual(unsupported.exception.code, "forbidden")

    def test_rejects_unsafe_generated_paths(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(files={"../escape.py": "x"}), Path(td) / "c.json")
            svc.grant("t", ["generate_project"])
            with self.assertRaises(EngineeringError) as bad:
                svc.dispatch("generate_project", "t", {"name": "x", "idea": "y", "max_tokens": 100})
            self.assertEqual(bad.exception.code, "invalid_output")

    def test_ergynth_backend_reports_unavailable_without_live_dependency(self):
        b = ErgynthBackend(root="/nonexistent/ergynth")
        info = b.discover_capabilities()
        self.assertFalse(info["available"]); self.assertFalse(info["live_inference_qualified_here"])
        with self.assertRaises(EngineeringError) as err:
            b.generate_project("Demo", "idea", max_tokens=100)
        self.assertEqual(err.exception.code, "backend_unavailable")

if __name__ == "__main__": unittest.main()
