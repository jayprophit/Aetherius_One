import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.ergynth_adapter import EngineeringService, EngineeringError, ErgynthBackend, SCHEMA, EXPECTED_ERGINTH_REFERENCE

class FakeBackend:
    """Contract fixture only; not genuine AI inference."""
    def __init__(self, files=None, passed=True, total_tokens=100):
        self.files = files or {"backend/app.py": "print('ok')\n", "index.html": "<h1>x</h1>"}
        self.passed = passed; self.total_tokens = total_tokens
    def discover_capabilities(self): return {"backend": "fake-contract-fixture", "available": True}
    def generate_project(self, name, idea, **kw):
        return {"files": self.files, "execution": {"passed": self.passed, "tests_run": 1, "failures": 0, "errors": 0},
                "provenance": {"ai_executed": False, "fixture": True, "usage_total": {"total_tokens": self.total_tokens}}}

class ErgynthAdapterTests(unittest.TestCase):
    def test_versioned_contract_candidate_qualification_promotion_restore_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(), Path(td) / "candidates.json", max_tokens_budget=500)
            svc.grant("agent-token", ["read", "generate_project", "validate_candidate", "promote_candidate", "restore_version"])
            out = svc.dispatch("generate_project", "agent-token", {"name": "Demo", "idea": "build demo", "max_tokens": 200})
            self.assertEqual(out["schema"], SCHEMA); self.assertEqual(out["state"], "UNVALIDATED")
            cid = out["candidate_id"]
            with self.assertRaises(EngineeringError) as unqual:
                svc.dispatch("promote_candidate", "agent-token", {"candidate_id": cid})
            self.assertEqual(unqual.exception.code, "qualification_required")
            q = svc.dispatch("validate_candidate", "agent-token", {"candidate_id": cid})
            self.assertEqual(q["state"], "QUALIFIED")
            self.assertEqual(svc.dispatch("promote_candidate", "agent-token", {"candidate_id": cid})["active"], cid)
            inspected = svc.dispatch("inspect_project", "agent-token", {"version": cid})
            self.assertEqual(inspected["files"]["backend/app.py"], "print('ok')\n")
            prov = svc.dispatch("retrieve_provenance", "agent-token", {"candidate_id": cid})["provenance"]
            self.assertTrue(prov["fixture"])
            out2 = svc.dispatch("generate_project", "agent-token", {"name": "Demo2", "idea": "build demo2", "max_tokens": 100})
            svc.dispatch("validate_candidate", "agent-token", {"candidate_id": out2["candidate_id"]})
            svc.dispatch("promote_candidate", "agent-token", {"candidate_id": out2["candidate_id"]})
            svc.dispatch("restore_version", "agent-token", {"candidate_id": cid})
            self.assertEqual(svc.dispatch("inspect_project", "agent-token", {})["version"], cid)
            budget = svc.dispatch("retrieve_budget", "agent-token")["used_tokens"]
            self.assertEqual(budget, 200)

    def test_s89_f001_failed_mutated_and_unvalidated_candidates_cannot_be_promoted(self):
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "candidates.json"
            svc = EngineeringService(FakeBackend(passed=False), sp, max_tokens_budget=500)
            svc.grant("t", ["read", "generate_project", "validate_candidate", "promote_candidate"])
            out = svc.dispatch("generate_project", "t", {"name": "Bad", "idea": "bad", "max_tokens": 100})
            self.assertEqual(out["state"], "FAILED")
            with self.assertRaises(EngineeringError) as failed:
                svc.dispatch("promote_candidate", "t", {"candidate_id": out["candidate_id"]})
            self.assertEqual(failed.exception.code, "qualification_required")
            failed_prov = svc.dispatch("retrieve_provenance", "t", {"candidate_id": out["candidate_id"]})["provenance"]
            self.assertTrue(failed_prov["fixture"])
            # failed candidate preserved and inspectable
            self.assertEqual(svc.dispatch("inspect_project", "t", {"version": out["candidate_id"]})["state"], "FAILED")
            svc2 = EngineeringService(FakeBackend(passed=True), sp, max_tokens_budget=500)
            svc2.grant("t", ["read", "generate_project", "validate_candidate", "promote_candidate"])
            good = svc2.dispatch("generate_project", "t", {"name": "Good", "idea": "good", "max_tokens": 100})
            svc2.dispatch("validate_candidate", "t", {"candidate_id": good["candidate_id"]})
            # mutate stored files after qualification -> promotion must refuse digest mismatch
            d = json.loads(sp.read_text())
            v = next(x for x in d["versions"] if x["id"] == good["candidate_id"])
            v["files"]["backend/app.py"] = "print('tampered')\n"
            sp.write_text(json.dumps(d, indent=1, sort_keys=True))
            with self.assertRaises(EngineeringError) as mutated:
                svc2.dispatch("promote_candidate", "t", {"candidate_id": good["candidate_id"]})
            self.assertEqual(mutated.exception.code, "candidate_mutated")

    def test_s89_f002_cumulative_budget_persists_and_overrun_is_explicit(self):
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "candidates.json"; bp = Path(td) / "budget.db"
            svc = EngineeringService(FakeBackend(total_tokens=100), sp, max_tokens_budget=50, budget_db_path=bp)
            svc.grant("w", ["read", "generate_project"])
            with self.assertRaises(EngineeringError) as over:
                svc.dispatch("generate_project", "w", {"name": "Over", "idea": "x", "max_tokens": 50})
            self.assertEqual(over.exception.code, "budget_overrun")
            self.assertEqual(over.exception.details["actual"], 100)
            self.assertEqual(over.exception.details["used"], 100)
            snap = svc.dispatch("retrieve_budget", "w")
            self.assertEqual(snap["used_tokens"], 100); self.assertTrue(snap["exhausted"]); self.assertEqual(snap["remaining_tokens"], 0)
            with self.assertRaises(EngineeringError) as exhausted:
                svc.dispatch("generate_project", "w", {"name": "Again", "idea": "x", "max_tokens": 1})
            self.assertEqual(exhausted.exception.code, "budget_exceeded")
            # durable across a new service/process-equivalent instance
            svc2 = EngineeringService(FakeBackend(total_tokens=10), sp, max_tokens_budget=50, budget_db_path=bp)
            svc2.grant("w", ["read", "generate_project"])
            self.assertEqual(svc2.dispatch("retrieve_budget", "w")["used_tokens"], 100)
            with self.assertRaises(EngineeringError) as still:
                svc2.dispatch("generate_project", "w", {"name": "Still", "idea": "x", "max_tokens": 1})
            self.assertEqual(still.exception.code, "budget_exceeded")

    def test_cumulative_reservation_across_multiple_candidates(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(total_tokens=100), Path(td) / "c.json", max_tokens_budget=250)
            svc.grant("w", ["read", "generate_project", "validate_candidate"])
            for i in range(2):
                svc.dispatch("generate_project", "w", {"name": f"P{i}", "idea": "idea", "max_tokens": 125})
            self.assertEqual(svc.dispatch("retrieve_budget", "w")["used_tokens"], 200)
            with self.assertRaises(EngineeringError) as conf:
                svc.dispatch("generate_project", "w", {"name": "Third", "idea": "idea", "max_tokens": 100})
            self.assertEqual(conf.exception.code, "budget_exceeded")
            self.assertEqual(svc.dispatch("retrieve_budget", "w")["reserved_tokens"], 0)

    def test_authz_unsafe_paths_and_unavailable_backend(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(files={"../escape.py": "x"}), Path(td) / "c.json")
            svc.grant("t", ["generate_project"]); svc.grant("readonly", ["read"])
            with self.assertRaises(EngineeringError) as bad:
                svc.dispatch("generate_project", "t", {"name": "x", "idea": "y", "max_tokens": 100})
            self.assertEqual(bad.exception.code, "invalid_output")
            with self.assertRaises(EngineeringError) as forb:
                svc.dispatch("generate_project", "readonly", {"name": "x", "idea": "y", "max_tokens": 10})
            self.assertEqual(forb.exception.code, "forbidden")
            with self.assertRaises(EngineeringError) as unauth:
                svc.dispatch("generate_project", "missing", {"name": "x", "idea": "y", "max_tokens": 10})
            self.assertEqual(unauth.exception.code, "unauthenticated")
        b = ErgynthBackend(root="/nonexistent/ergynth")
        info = b.discover_capabilities()
        self.assertFalse(info["available"]); self.assertFalse(info["live_inference_qualified_here"])
        self.assertEqual(info["expected_reference_commit"], EXPECTED_ERGINTH_REFERENCE)
        self.assertEqual(info["actual_source_revision"], "unknown_not_git_worktree")
        self.assertFalse(info["actual_revision_verified"])
        with self.assertRaises(EngineeringError) as err:
            b.generate_project("Demo", "idea", max_tokens=100)
        self.assertEqual(err.exception.code, "backend_unavailable")

    def test_s89_f003_runtime_provenance_module_digest_and_stale_cache_detection(self):
        with tempfile.TemporaryDirectory() as td:
            def make_root(name, marker):
                root = Path(td) / name; (root / "server").mkdir(parents=True)
                (root / "server" / "__init__.py").write_text("")
                code = (
                    "MARKER = %r\n\n" % marker
                    + "def generate_fullstack_ai(conn, tenant_id, name, idea, *, model=None, max_repair_attempts=3, max_tokens=6000):\n"
                    + "    return {'files': {'backend/app.py': %r}, 'execution': {'passed': True}, 'provenance': {'fixture': True, 'usage_total': {'total_tokens': 10}}}\n" % ("print(" + repr(marker) + ")\n")
                )
                p = root / "server" / "fullstack_ai.py"; p.write_text(code)
                return root, p
            r1, p1 = make_root("root1", "one"); r2, p2 = make_root("root2", "two")
            b1 = ErgynthBackend(root=str(r1), source_revision="old123")
            info = b1.discover_capabilities()
            self.assertTrue(info["available"]); self.assertEqual(info["expected_reference_commit"], EXPECTED_ERGINTH_REFERENCE)
            self.assertEqual(info["actual_source_revision"], "old123"); self.assertFalse(info["actual_revision_verified"])
            self.assertEqual(info["module_digest_sha256"], __import__("hashlib").sha256(p1.read_bytes()).hexdigest())
            self.assertTrue(info["expected_api_compatible"])
            b1._load()
            self.assertEqual(b1.loaded_metadata["module_file"], str(p1.resolve()))
            self.assertIn("api_version", b1.loaded_metadata)
            # switching configured root must not reuse cached module from root1
            b2 = ErgynthBackend(root=str(r2), conn=object(), tenant_id="t", source_revision=EXPECTED_ERGINTH_REFERENCE)
            out = b2.generate_project("X", "Y", max_tokens=10)
            self.assertEqual(b2.loaded_metadata["module_file"], str(p2.resolve()))
            self.assertIn("print('two')", out["files"]["backend/app.py"])
            info2 = b2.discover_capabilities()
            self.assertEqual(info2["loaded_module"]["module_digest_sha256"], __import__("hashlib").sha256(p2.read_bytes()).hexdigest())

if __name__ == "__main__": unittest.main()
