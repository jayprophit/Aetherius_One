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

    def _make_pipeline_root(self, td, fail_stage="backend"):
        import hashlib
        root = Path(td) / ("ergynth_" + fail_stage); (root / "server").mkdir(parents=True)
        (root / "server" / "__init__.py").write_text("")
        ai = """CALLS = []
class ProviderError(RuntimeError): pass
def chat(conn, tenant_id, messages, **kwargs):
    text = " ".join(str(m.get("content", "")) for m in messages).lower()
    kind = "architecture" if "architecture" in text else ("backend" if "backend" in text else "frontend")
    CALLS.append({"kind": kind, "max_tokens": kwargs.get("max_tokens")})
    if kind == "%s":
        raise ProviderError("simulated provider failure")
    if kind == "architecture":
        return {"usage": {"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300}, "structured": {}}
    return {"usage": {"prompt_tokens": 80, "completion_tokens": 120, "total_tokens": 200}, "structured": {}}
""" % fail_stage
        (root / "server" / "ai_runtime.py").write_text(ai)
        fs = "\n".join([
            "from . import ai_runtime",
            "def generate_fullstack_ai(conn, tenant_id, name, idea, *, model=None, max_repair_attempts=3, max_tokens=6000):",
            "    ai_runtime.chat(conn, tenant_id, [{'role': 'user', 'content': 'architecture design'}], max_tokens=1800)",
            "    ai_runtime.chat(conn, tenant_id, [{'role': 'user', 'content': 'backend implementation'}], max_tokens=3000)",
            "    ai_runtime.chat(conn, tenant_id, [{'role': 'user', 'content': 'frontend implementation'}], max_tokens=2500)",
            "    return {'files': {'backend/app.py': 'print(1)'}, 'execution': {'passed': True}, 'provenance': {'usage_total': {'total_tokens': 500}}}",
        ]) + "\n"
        (root / "server" / "fullstack_ai.py").write_text(fs)
        return root

    def test_s90_f001_multi_stage_partial_usage_preserved_and_provider_limit_clamped(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            root = self._make_pipeline_root(td, fail_stage="backend")
            bp = Path(td) / "budget.db"; sp = Path(td) / "candidates.json"
            b = ErgynthBackend(root=str(root), conn=object(), tenant_id="tenant-test")
            svc = EngineeringService(b, sp, max_tokens_budget=1000, budget_db_path=bp)
            svc.grant("admin", ["read", "generate_project"])
            with self.assertRaises(EngineeringError) as err:
                svc.dispatch("generate_project", "admin", {"name": "Pipeline", "idea": "build app", "max_tokens": 1000})
            self.assertEqual(err.exception.code, "generation_failed")
            self.assertTrue(err.exception.details.get("partial_usage_preserved"))
            snap = svc.dispatch("retrieve_budget", "admin")
            self.assertEqual(snap["used_tokens"], 300)
            self.assertEqual(snap["remaining_tokens"], 700)
            self.assertEqual(snap["reserved_tokens"], 0)
            con = sqlite3.connect(bp); con.row_factory = sqlite3.Row
            calls = [dict(r) for r in con.execute("SELECT * FROM budget_child_calls ORDER BY seq").fetchall()]; con.close()
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["stage"], "architecture")
            self.assertEqual(calls[0]["stage_source"], "explicit_stage_plan")
            self.assertEqual(calls[0]["requested_limit"], 1800)
            self.assertEqual(calls[0]["reserved_limit"], 1000)  # clamped to remaining authorised capacity
            self.assertEqual(calls[0]["actual_tokens"], 300)
            self.assertEqual(calls[0]["status"], "SETTLED")
            self.assertEqual(calls[1]["stage"], "backend")
            self.assertEqual(calls[1]["stage_source"], "explicit_stage_plan")
            self.assertEqual(calls[1]["reserved_limit"], 700)
            self.assertEqual(calls[1]["actual_tokens"], 0)
            self.assertEqual(calls[1]["status"], "FAILED_AFTER_DISPATCH")
            # no failed candidate created/promoted
            self.assertFalse(sp.exists() and json.loads(sp.read_text()).get("active"))

    def test_s90_f001_frontend_failure_after_two_successful_stages(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._make_pipeline_root(td, fail_stage="frontend")
            b = ErgynthBackend(root=str(root), conn=object(), tenant_id="tenant-test")
            svc = EngineeringService(b, Path(td) / "c.json", max_tokens_budget=1000)
            svc.grant("admin", ["read", "generate_project"])
            with self.assertRaises(EngineeringError) as err:
                svc.dispatch("generate_project", "admin", {"name": "Pipeline", "idea": "build app", "max_tokens": 1000})
            self.assertEqual(err.exception.code, "generation_failed")
            snap = svc.dispatch("retrieve_budget", "admin")
            self.assertEqual(snap["used_tokens"], 500)
            self.assertEqual(snap["remaining_tokens"], 500)
            self.assertEqual(snap["reserved_tokens"], 0)

    def test_s90_f001_recovery_of_outstanding_parent_reservation_after_restart(self):
        with tempfile.TemporaryDirectory() as td:
            bp = Path(td) / "budget.db"; sp = Path(td) / "c.json"
            svc = EngineeringService(FakeBackend(total_tokens=10), sp, max_tokens_budget=1000, budget_db_path=bp)
            svc.grant("admin", ["read", "generate_project", "recover_operations"])
            op = svc.ledger.reserve(500, worker_id="dead-worker", lease_seconds=0)
            cid = svc.ledger.child_reserve(op, 1, "architecture", 400, 400)
            svc.ledger.child_settle(cid, 150)
            # new service instance simulates process restart while parent op still reserved
            svc2 = EngineeringService(FakeBackend(total_tokens=10), sp, max_tokens_budget=1000, budget_db_path=bp)
            svc2.grant("admin", ["read", "generate_project", "recover_operations"])
            before = svc2.dispatch("retrieve_budget", "admin")
            self.assertEqual(before["reserved_tokens"], 500); self.assertEqual(before["used_tokens"], 0)
            recovered = svc2.dispatch("recover_operations", "admin", {"older_than_seconds": 0})
            self.assertEqual(len(recovered["recovered"]), 1)
            after = svc2.dispatch("retrieve_budget", "admin")
            self.assertEqual(after["used_tokens"], 150); self.assertEqual(after["reserved_tokens"], 0); self.assertEqual(after["remaining_tokens"], 850)

    def test_s90_f001_concurrent_parent_reservations_cannot_oversubscribe(self):
        with tempfile.TemporaryDirectory() as td:
            svc = EngineeringService(FakeBackend(total_tokens=100), Path(td) / "c.json", max_tokens_budget=500)
            svc.grant("w1", ["read", "generate_project"]); svc.grant("w2", ["read", "generate_project"])
            svc.ledger.reserve(400)  # another worker owns active parent reservation
            with self.assertRaises(EngineeringError) as over:
                svc.dispatch("generate_project", "w2", {"name": "Other", "idea": "x", "max_tokens": 200})
            self.assertEqual(over.exception.code, "budget_exceeded")
            self.assertEqual(svc.dispatch("retrieve_budget", "w2")["reserved_tokens"], 400)

    def _make_concurrency_root(self, td, workers, fail_one=False):
        root = Path(td) / ("conc_" + str(workers) + "_" + str(fail_one)); (root / "server").mkdir(parents=True)
        (root / "server" / "__init__.py").write_text("")
        ai = """import threading
BARRIER = threading.Barrier(%d)
CALLS = []
class ProviderError(RuntimeError): pass
def chat(conn, tenant_id, messages, **kwargs):
    text = " ".join(str(m.get("content", "")) for m in messages).lower()
    CALLS.append({"max_tokens": kwargs.get("max_tokens"), "text": text})
    BARRIER.wait(timeout=5)
    if "provider fail" in text:
        raise ProviderError("simulated provider failure after barrier")
    return {"usage": {"prompt_tokens": 40, "completion_tokens": 60, "total_tokens": 100}}
""" % workers
        (root / "server" / "ai_runtime.py").write_text(ai)
        fs = "\n".join([
            "from . import ai_runtime",
            "def generate_fullstack_ai(conn, tenant_id, name, idea, *, model=None, max_repair_attempts=3, max_tokens=6000):",
            "    ai_runtime.chat(conn, tenant_id, [{'role': 'user', 'content': idea}], max_tokens=800)",
            "    if 'operation_after_fail' in str(idea).lower():",
            "        raise RuntimeError('operation failed after provider success')",
            "    return {'files': {'backend/app.py': 'print(1)'}, 'execution': {'passed': True}, 'provenance': {'usage_total': {'total_tokens': 100}}}",
        ]) + "\n"
        (root / "server" / "fullstack_ai.py").write_text(fs)
        return root

    def test_s91_f001_overlapping_workers_isolated_accounting_two_and_ten(self):
        from concurrent.futures import ThreadPoolExecutor
        for workers in (2, 10):
            with tempfile.TemporaryDirectory() as td:
                root = self._make_concurrency_root(td, workers)
                b = ErgynthBackend(root=str(root), conn=object(), tenant_id="t")
                svc = EngineeringService(b, Path(td) / "c.json", max_tokens_budget=workers * 1000)
                svc.grant("w", ["read", "generate_project"])
                def run(i):
                    return svc.dispatch("generate_project", "w", {"name": f"W{i}", "idea": f"run task {i} operation_after_fail", "max_tokens": 1000, "stage_plan": ["architecture"]})
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    futures = [ex.submit(run, i) for i in range(workers)]
                    outcomes = [f.exception() for f in futures]
                self.assertTrue(all(isinstance(e, EngineeringError) for e in outcomes))
                snap = svc.dispatch("retrieve_budget", "w")
                self.assertEqual(snap["used_tokens"], workers * 100)
                self.assertEqual(snap["remaining_tokens"], workers * 900)
                self.assertEqual(snap["reserved_tokens"], 0)

    def test_s91_f001_concurrent_mixed_success_and_failure_isolated(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as td:
            root = self._make_concurrency_root(td, 2, fail_one=True)
            b = ErgynthBackend(root=str(root), conn=object(), tenant_id="t")
            svc = EngineeringService(b, Path(td) / "c.json", max_tokens_budget=2000, budget_db_path=Path(td) / "budget.db")
            svc.grant("w", ["read", "generate_project"])
            def run(spec):
                name, idea = spec
                try:
                    return svc.dispatch("generate_project", "w", {"name": name, "idea": idea, "max_tokens": 500, "stage_plan": ["backend"]})
                except EngineeringError as e:
                    return e
            with ThreadPoolExecutor(max_workers=2) as ex:
                results = list(ex.map(run, [("ok", "build success"), ("bad", "provider fail")]))
            snap = svc.dispatch("retrieve_budget", "w")
            # Successful operation consumed 100; failing provider call was before response (usage 0) -> total 100
            self.assertEqual(snap["used_tokens"], 100)
            self.assertEqual(snap["reserved_tokens"], 0)
            self.assertTrue(any(isinstance(r, dict) for r in results))
            self.assertTrue(any(isinstance(r, EngineeringError) for r in results))
            self.assertFalse(any(isinstance(r, EngineeringError) and r.code == "budget_overrun" for r in results))

    def test_s91_f002_uncertain_dispatched_calls_conservatively_charged_on_recovery(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            bp = Path(td) / "budget.db"
            svc = EngineeringService(FakeBackend(), Path(td) / "c.json", max_tokens_budget=2000, budget_db_path=bp)
            svc.grant("admin", ["read", "generate_project", "recover_operations"])
            # parent 1: child dispatched but outcome unknown after crash
            op1 = svc.ledger.reserve(1000, worker_id="dead-1", lease_seconds=0)
            c1 = svc.ledger.child_reserve(op1, 1, "backend", 800, 800, stage_source="explicit_stage_plan")
            svc.ledger.child_mark(c1, "DISPATCHED")
            # parent 2: child never dispatched -> release without charge
            op2 = svc.ledger.reserve(500, worker_id="dead-2", lease_seconds=0)
            c2 = svc.ledger.child_reserve(op2, 1, "architecture", 300, 300, stage_source="explicit_stage_plan")
            # parent 3: active lease still valid -> must not be recovered prematurely
            op3 = svc.ledger.reserve(500, worker_id="live-worker", lease_seconds=300)
            c3 = svc.ledger.child_reserve(op3, 1, "architecture", 300, 300)
            svc.ledger.child_mark(c3, "DISPATCHED")
            svc2 = EngineeringService(FakeBackend(), Path(td) / "c.json", max_tokens_budget=2000, budget_db_path=bp)
            svc2.grant("admin", ["read", "generate_project", "recover_operations"])
            rec = svc2.dispatch("recover_operations", "admin", {"older_than_seconds": 0})
            by_op = {x["op_id"]: x for x in rec["recovered"]}
            self.assertIn(op1, by_op); self.assertNotIn(op3, by_op)
            self.assertEqual(by_op[op1]["consumed"], 800)
            self.assertEqual(by_op[op1]["child_actions"][0]["disposition"], "conservative_charge_uncertain_dispatch")
            if op2 in by_op:
                self.assertEqual(by_op[op2]["consumed"], 0)
                self.assertEqual(by_op[op2]["child_actions"][0]["disposition"], "never_dispatched_released")
            snap = svc2.dispatch("retrieve_budget", "admin")
            self.assertEqual(snap["used_tokens"], 800)
            self.assertGreaterEqual(snap["remaining_tokens"], 200)  # live op 500 reservation remains (and op2 released)
            # idempotent repeated recovery must not double charge
            rec2 = svc2.dispatch("recover_operations", "admin", {"older_than_seconds": 0})
            self.assertEqual(rec2["recovered"], [])
            self.assertEqual(svc2.dispatch("retrieve_budget", "admin")["used_tokens"], 800)
            con = sqlite3.connect(bp); con.row_factory = sqlite3.Row
            row = dict(con.execute("SELECT * FROM budget_child_calls WHERE child_id=?", (c1,)).fetchone()); con.close()
            self.assertEqual(row["status"], "RECOVERED"); self.assertEqual(row["actual_tokens"], 800)

    def test_s91_f003_explicit_stage_metadata_and_heuristic_fallback_label(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            root = self._make_pipeline_root(td, fail_stage="frontend")
            b = ErgynthBackend(root=str(root), conn=object(), tenant_id="t")
            svc = EngineeringService(b, Path(td) / "c.json", max_tokens_budget=1000)
            svc.grant("a", ["read", "generate_project"])
            with self.assertRaises(EngineeringError):
                svc.dispatch("generate_project", "a", {"name": "Attribution", "idea": "x", "max_tokens": 1000, "stage_plan": ["architecture", "backend", "frontend"]})
            con = sqlite3.connect(Path(td) / "c.json.budget.db"); con.row_factory = sqlite3.Row
            rows = [dict(r) for r in con.execute("SELECT * FROM budget_child_calls ORDER BY seq").fetchall()]; con.close()
            self.assertEqual([r["stage"] for r in rows], ["architecture", "backend", "frontend"])
            self.assertTrue(all(r["stage_source"] == "explicit_stage_plan" for r in rows))

if __name__ == "__main__": unittest.main()
