"""Stage 109D: scheduler -> federation adapter qualification + F008/F009/F010 regressions."""
import hashlib, json, os, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.engineering_scheduler import EngineeringScheduler, SchedulerError  # noqa: E402
from harness.federation_orchestration import FederationOrchestrator  # noqa: E402
from harness.programme_control import (  # noqa: E402
    LeaseConflict, ProgrammeControlStore,
)
from harness.scheduler_federation_adapter import make_federated_scheduler  # noqa: E402


def _canon_sha(obj):
    return "sha256:" + hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


TEST_PAYLOAD = {"argv": ["python3", "-m", "unittest", "tests.test_app"],
                "include_paths": ["src", "tests"], "timeout_seconds": 60}


def valid_result(capability, payload):
    if capability == "engineering.discover":
        row = {"path": "src/app.py", "bytes": 11, "sha256": hashlib.sha256(b"LIMIT = 10\n").hexdigest()}
        return {"files": [row], "count": 1, "truncated": False,
                "tree_digest": _canon_sha([[row["path"], row["bytes"], row["sha256"]]])}
    if capability == "engineering.source_read":
        content = "LIMIT = 10\n"
        return {"path": "src/app.py", "content": content, "bytes": len(content.encode()),
                "sha256": hashlib.sha256(content.encode()).hexdigest(), "truncated": False}
    if capability == "engineering.test_discover":
        return {"tests": ["tests/test_app.py"], "count": 1, "truncated": False, "tests_digest": _canon_sha(["tests/test_app.py"])}
    if capability == "engineering.plan":
        plan = {"goal": payload["goal"], "acceptance_criteria": payload["acceptance_criteria"], "steps": [
            {"idx": i, "role": r, "action": "a", "depends_on": [] if i == 0 else [i-1]}
            for i, r in enumerate(["requirements_analyst", "backend_engineer", "test_engineer", "independent_reviewer"])]}
        return {"plan": plan, "plan_digest": _canon_sha(plan)}
    if capability == "engineering.work_package":
        return {"work_package_id": "wp_" + "a" * 16, "work_package_digest": "sha256:" + "b" * 64}
    if capability == "engineering.implement":
        before = hashlib.sha256(b"LIMIT = 10\n").hexdigest()
        after = hashlib.sha256(b"LIMIT = 10  # review11\n").hexdigest()
        row = {"path": "src/app.py", "existed": True, "before_sha256": before, "after_sha256": after}
        return {"changed": [row], "files_changed": 1, "diff_digest": _canon_sha([[row["path"], before, after]])}
    if capability == "engineering.test_execute":
        return {"status": "passed", "exit_code": 0, "executed": True, "verified": True,
                "argv_sha256": _canon_sha(payload["argv"][1:])[7:],
                "duration_ms": 20, "stdout_tail": "", "stderr_tail": "\n-----\nRan 1 test in 0.001s\n\nOK\n",
                "sandbox": {"mode": "bwrap", "network": "isolated", "required_isolation": True,
                            "workspace": "copy", "git_dir_absent": True, "aetherius_state_absent": True,
                            "writes_contained": True, "explicit_selection": True,
                            "files_copied": 2, "bytes_copied": 100, "symlinks_skipped": 0,
                            "excluded_credentials": 0}}
    if capability == "engineering.checkpoint":
        return {"checkpoint": {"checkpoint_id": "cp_fixture_1", "digest": "sha256:" + "d" * 64}}
    if capability == "engineering.verify":
        body = {"schema": "ergynth.engineering-checkpoint/v1", "checkpoint_id": "cp_fixture_1",
                "task_id": (payload or {}).get("expected_task_id") or "TASK-CHK", "note": "fixture"}
        checkpoint = dict(body, digest=_canon_sha(body))
        return {"checkpoint_id": "cp_fixture_1", "digest_valid": True, "valid": True,
                "checkpoint": checkpoint}
    return {"echo": payload}


class FakeNode:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.tasks = {}
        self.calls = []
        self.test_execute_status = "passed"
        self.tamper_test_digest = False
        self.tamper_nonexecution_digest = False
        self.verify_valid = True
        self.verify_wrong_task = None
        self.tamper_plan_digest = False
        self.tamper_plan_goal = False
        self.tamper_discovery_digest = False
        self.drop_next_response = False
        self.failure_code = "evidence_mismatch"
        node = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, payload):
                raw = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/discover":
                    return self._send(200, {"protocol_version": "aetherius.federation/v1",
                                            "node_id": "node-ergynth-eng", "project_id": "Ergynth",
                                            "capabilities": ["engineering.discover", "engineering.source_read",
                                                             "engineering.test_discover", "engineering.plan",
                                                             "engineering.work_package", "engineering.implement",
                                                             "engineering.test_execute", "engineering.verify",
                                                             "engineering.checkpoint"],
                                            "standalone": True, "transports": ["http"]})
                self._send(404, {"error": "not_found"})

            def do_POST(self):
                if self.path != "/task":
                    return self._send(404, {"error": "not_found"})
                length = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(length).decode() or "{}")
                if body.get("trust_token") != "node-token":
                    return self._send(403, {"error": "permission_denied"})
                tid = str(body.get("task_id", ""))
                if tid in node.tasks:
                    rec = dict(node.tasks[tid]); rec["duplicate_suppressed"] = True
                    return self._send(200, rec)
                node.calls.append({"task_id": tid, "capability": body.get("capability")})
                if node.mode == "fail":
                    rec = {"task_id": tid, "status": "completed", "node_id": "node-ergynth-eng",
                           "project_id": "Ergynth", "output": {"ok": False, "error": {"code": node.failure_code}}}
                else:
                    cap = body.get("capability")
                    result = valid_result(cap, body.get("payload"))
                    if cap == "engineering.test_execute" and node.test_execute_status != "passed":
                        result = {"status": node.test_execute_status, "exit_code": None, "executed": False,
                                  "verified": False, "stdout_tail": "", "stderr_tail": "",
                                  "argv_sha256": _canon_sha(body["payload"]["argv"][1:])[7:],
                                  "duration_ms": 0,
                                  "sandbox": {"mode": "none", "network": "not_isolated", "workspace": "none",
                                              "required_isolation": True}}
                    if cap == "engineering.test_execute" and ((node.test_execute_status == "passed" and node.tamper_test_digest)
                            or (node.test_execute_status != "passed" and node.tamper_nonexecution_digest)):
                        result["argv_sha256"] = "0" * 64
                    if cap == "engineering.verify" and not node.verify_valid:
                        result = {"checkpoint_id": "cp_fixture_1", "digest_valid": False, "valid": False,
                                  "checkpoint": dict(valid_result(cap, body.get("payload"))["checkpoint"])}
                    if cap == "engineering.verify" and node.verify_wrong_task and node.verify_valid:
                        other = {"schema": "ergynth.engineering-checkpoint/v1",
                                 "checkpoint_id": "cp_other_task_9" if node.verify_wrong_task == "id_mismatch" else "cp_fixture_1",
                                 "task_id": "TASK-OTHER", "note": "other"}
                        checkpoint = dict(other, digest=_canon_sha(other))
                        result = {"checkpoint_id": "cp_fixture_1", "digest_valid": True, "valid": True,
                                  "checkpoint": checkpoint}
                    if cap == "engineering.plan" and node.tamper_plan_digest:
                        result = dict(result, plan_digest="sha256:" + "e" * 64)
                    if cap == "engineering.plan" and node.tamper_plan_goal:
                        altered = dict(result["plan"], goal="Different task with valid digest")
                        result = {"plan": altered, "plan_digest": _canon_sha(altered)}
                    if cap == "engineering.discover" and node.tamper_discovery_digest:
                        result = dict(result, tree_digest="sha256:" + "a" * 64)
                    rec = {"task_id": tid, "status": "completed", "node_id": "node-ergynth-eng",
                           "project_id": "Ergynth",
                           "output": {"ok": True, "source_runtime": "Ergynth",
                                      "protocol_version": "ergynth.engineering-capability/v1",
                                      "result": result}}
                node.tasks[tid] = rec
                if node.drop_next_response:
                    node.drop_next_response = False
                    self.connection.close()  # simulate lost acknowledgement AFTER execution
                    return
                self._send(200, rec)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown(); self.httpd.server_close()


VERIFY = {"expected_source_runtime": "Ergynth",
          "expected_protocol_version": "ergynth.engineering-capability/v1"}


def task(task_id, capability="engineering.discover", deps=None, payload=None):
    return {"task_id": task_id, "title": "Federated scheduler task " + task_id, "project": "Aetherius-OS",
            "priority": "P1", "acceptance_criteria": ["federated result validated"],
            "evidence_required": ["scheduler evidence"], "execution_environment": "qualification",
            "source_refs": ["STAGE109D"], "dependencies": list(deps or []),
            "federation_capability": capability, "federation_payload": payload or {"max_files": 5},
            "federation_verify": dict(VERIFY)}


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.state_dir = os.path.join(self.td.name, "state")
        self.store = ProgrammeControlStore(self.state_dir)
        self.node = FakeNode()
        self.orch = FederationOrchestrator(self.store, "scheduler-federated")
        self.orch.register_peer(self.node.url, "node-token", expect_project="Ergynth")
        self.clock = {"t": 1000.0}
        self.sched = make_federated_scheduler(self.store, self.orch, session="scheduler-federated",
                                              max_retries=2, backoff_base=2.0, lease_seconds=30.0,
                                              now_fn=lambda: self.clock["t"])

    def tearDown(self):
        self.node.stop()
        self.td.cleanup()

    def test_automatically_selected_dependency_chain_completes_through_route(self):
        self.store.register_task(task("TASK-SF-A", "engineering.discover"), session="s")
        self.store.register_task(task("TASK-SF-B", "engineering.source_read", deps=["TASK-SF-A"],
                                      payload={"path": "src/app.py"}), session="s")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual([p["task_id"] for p in out["processed"]], ["TASK-SF-A", "TASK-SF-B"])
        self.assertTrue(all(p["ok"] for p in out["processed"]))
        self.assertEqual([c["capability"] for c in self.node.calls], ["engineering.discover", "engineering.source_read"])
        events = self.store.journal()
        acquired = [e for e in events if e["event"] == "lease_acquired"]
        completed = [e for e in events if e["event"] == "task_completed"]
        self.assertEqual(sorted(e["task_id"] for e in acquired), ["TASK-SF-A", "TASK-SF-B"])
        self.assertEqual(sorted(e["task_id"] for e in completed), ["TASK-SF-A", "TASK-SF-B"])
        self.assertEqual(len(acquired), 2)   # exactly one authoritative lease per task
        self.assertEqual(len(completed), 2)  # exactly one authoritative completion per task
        self.assertEqual(self.store.get_task("TASK-SF-B")["status"], "completed")
        digest = self.store.get_task("TASK-SF-A")["body"]["completion"]["evidence_digest"]
        v = self.sched.verify_evidence("TASK-SF-A", digest)
        self.assertTrue(v["valid"], v)
        self.assertIn("federation_evidence_digest", v["record"]["result"])
        self.assertEqual(v["record"]["lease_id"], v["record"]["lease_id"])
        self.assertTrue(all(e["verified"] for e in events))

    def test_remote_failure_classified_retried_and_isolated_from_other_tasks(self):
        self.store.register_task(task("TASK-SF-FAIL", "engineering.discover"), session="s")
        self.store.register_task(task("TASK-SF-OK", "engineering.discover"), session="s")
        self.node.mode = "fail"
        # make first task fail; second independent task still runs in the same cycle
        results = []
        orig = self.sched.executor

        def flaky(body, ctx):
            if body["task_id"] == "TASK-SF-FAIL":
                return orig(body, ctx)
            self.node.mode = "ok"
            return orig(body, ctx)

        self.sched.executor = flaky
        out = self.sched.run_cycle(now=self.clock["t"])
        by_id = {p["task_id"]: p for p in out["processed"]}
        self.assertFalse(by_id["TASK-SF-FAIL"]["ok"])
        self.assertTrue(by_id["TASK-SF-OK"]["ok"])
        self.assertNotEqual(self.store.get_task("TASK-SF-FAIL")["status"], "completed")
        self.assertEqual(self.store.get_task("TASK-SF-OK")["status"], "completed")

    def test_store_atomic_lease_fencing_f008(self):
        self.store.register_task(task("TASK-SF-FENCE"), session="s")
        l1 = self.store.acquire_lease("TASK-SF-FENCE", session="s", lease_seconds=10.0, now=1000.0)["lease"]["lease_id"]
        self.store.recover_expired_leases(now=1020.0, session="recovery")
        l2 = self.store.acquire_lease("TASK-SF-FENCE", session="s", lease_seconds=10.0, now=1020.0)["lease"]["lease_id"]
        self.assertNotEqual(l1, l2)
        with self.assertRaises(LeaseConflict):
            self.store.complete_task("TASK-SF-FENCE", session="s", evidence_digest="sha256:" + "a" * 64,
                                     now=1021.0, lease_id=l1)
        with self.assertRaises(LeaseConflict):
            self.store.release_lease("TASK-SF-FENCE", session="s", status="blocked", now=1021.0, lease_id=l1)
        self.assertEqual(self.store.get_task("TASK-SF-FENCE", now=1021.0)["lease"]["lease_id"], l2)
        # the current lease holder can complete with the exact lease id
        res = self.store.complete_task("TASK-SF-FENCE", session="s", evidence_digest="sha256:" + "b" * 64,
                                       now=1022.0, lease_id=l2)
        self.assertEqual(res["status"], "completed")
        # backwards compatible completion without lease_id still works for existing callers
        self.store.register_task(task("TASK-SF-COMPAT"), session="s")
        self.store.acquire_lease("TASK-SF-COMPAT", session="s", lease_seconds=10.0, now=1000.0)
        self.store.complete_task("TASK-SF-COMPAT", session="s", evidence_digest="sha256:" + "c" * 64, now=1001.0)

    def test_scheduler_state_disappearance_fails_closed_f009(self):
        self.store.register_task(task("TASK-SF-GONE"), session="s")
        self.sched.emergency_stop("keep")
        self.assertTrue(os.path.exists(self.sched.marker_path))
        os.unlink(self.sched.state_path)
        with self.assertRaises(SchedulerError) as ctx:
            EngineeringScheduler(self.store, "fresh", lambda b, c: {}, now_fn=lambda: 1000.0)
        self.assertEqual(ctx.exception.code, "state_missing")
        self.assertFalse(os.path.exists(self.sched.state_path))  # not silently recreated

    def test_lock_requirement_platform_f0010(self):
        import harness.engineering_scheduler as es
        old = es.fcntl
        try:
            es.fcntl = None
            with self.assertRaises(SchedulerError) as ctx:
                EngineeringScheduler(self.store, "nolock", lambda b, c: {}, now_fn=lambda: 1000.0)
            self.assertEqual(ctx.exception.code, "locking_unavailable")
            os.environ["SCHEDULER_ALLOW_UNLOCKED"] = "1"
            try:
                inst = EngineeringScheduler(self.store, "nolock", lambda b, c: {}, now_fn=lambda: 1000.0)
                self.assertFalse(inst.capabilities()["transactional_state"])
            finally:
                os.environ.pop("SCHEDULER_ALLOW_UNLOCKED", None)
        finally:
            es.fcntl = old

    def test_interprocess_shared_budget_f010(self):
        for i in range(5):
            self.store.register_task(task("TASK-SF-MP%d" % i), session="s")
        child = (
            "import sys, os; sys.path.insert(0, os.environ['A1_ROOT']);"
            "from harness.programme_control import ProgrammeControlStore;"
            "from harness.engineering_scheduler import EngineeringScheduler;"
            "store = ProgrammeControlStore(os.environ['A1_STATE']);"
            "sched = EngineeringScheduler(store, os.environ['A1_SESSION'],"
            " lambda b, c: {'ok': True, 'result': {'x': 1}}, max_retries=2, lease_seconds=30.0, max_actions=2);"
            "out = sched.run_cycle(max_tasks=5);"
            "print(out['processed'].__len__())"
        )
        env_base = dict(os.environ, A1_ROOT=str(ROOT), A1_STATE=self.state_dir, A1_SESSION="")
        procs = []
        try:
            for i in range(2):
                env = dict(env_base, A1_SESSION="proc-%d" % i)
                procs.append(subprocess.Popen([sys.executable, "-c", child], env=env,
                                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        except OSError as exc:
            self.skipTest("child processes unavailable: " + type(exc).__name__)
        for p in procs:
            p.wait(timeout=60)
        state = self.sched._read_state()
        self.assertLessEqual(state["actions_used"], 2)
        completed = [t for t in self.store.list_tasks()["tasks"] if t["status"] == "completed"]
        self.assertEqual(len(completed), state["actions_used"])
        self.assertGreaterEqual(state["actions_used"], 1)

    def test_direct_discovery_digest_cannot_complete_or_release_dependency(self):
        self.store.register_task(task("TASK-DIRECT-D"), session="s")
        self.store.register_task(task("TASK-DIRECT-DDEP", deps=["TASK-DIRECT-D"]), session="s")
        self.node.tamper_discovery_digest = True
        out = self.orch.dispatch_next_eligible(capability="engineering.discover")
        self.assertFalse(out["ok"])
        self.assertEqual(out["classification"], "content_digest_mismatch")
        self.assertNotEqual(self.store.get_task("TASK-DIRECT-D")["status"], "completed")
        self.assertNotIn("TASK-DIRECT-DDEP", [t["task_id"] for t in self.store.eligible_tasks(session="scheduler-federated")])

    def test_scheduler_redigested_wrong_plan_cannot_release_dependency(self):
        payload = {"goal": "Validate a safe fixture", "acceptance_criteria": ["tests pass"]}
        self.store.register_task(task("TASK-SF-WRONG-PLAN", "engineering.plan", payload=payload), session="s")
        self.store.register_task(task("TASK-SF-WRONG-DEP", deps=["TASK-SF-WRONG-PLAN"]), session="s")
        self.node.tamper_plan_goal = True
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "plan_identity_mismatch")
        self.assertNotEqual(self.store.get_task("TASK-SF-WRONG-PLAN")["status"], "completed")
        self.assertNotIn("TASK-SF-WRONG-DEP", [p["task_id"] for p in out["processed"]])

    def test_direct_orchestrator_refuses_unexecuted_test_result(self):
        self.store.register_task(task("TASK-DIRECT-T", "engineering.test_execute",payload=dict(TEST_PAYLOAD)),session="s")
        self.store.register_task(task("TASK-DIRECT-DEP",deps=["TASK-DIRECT-T"]),session="s")
        self.node.test_execute_status="isolation_unavailable"
        outcome=self.orch.dispatch_next_eligible(capability="engineering.test_execute")
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"],"isolation_unavailable")
        self.assertNotEqual(self.store.get_task("TASK-DIRECT-T")["status"],"completed")
        self.assertNotIn("TASK-DIRECT-DEP",[t["task_id"] for t in self.store.eligible_tasks(session="scheduler-federated")])

    def test_direct_orchestrator_refuses_wrong_checkpoint_task(self):
        payload={"checkpoint_id":"cp_fixture_1","expected_task_id":"TASK-CHK"}
        self.store.register_task(task("TASK-DIRECT-V","engineering.verify",payload=payload),session="s")
        self.node.verify_wrong_task="task_mismatch"
        outcome=self.orch.dispatch_next_eligible(capability="engineering.verify")
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"],"checkpoint_identity_mismatch")
        self.assertNotEqual(self.store.get_task("TASK-DIRECT-V")["status"],"completed")

    def test_direct_late_result_cannot_complete_or_release_new_same_session_lease(self):
        self.store.register_task(task("TASK-DIRECT-LATE","engineering.discover"),session="s")
        original=self.orch.client.delegate
        holder={}
        def late(*args,**kwargs):
            response=original(*args,**kwargs)
            time.sleep(0.08)
            self.store.recover_expired_leases(now=time.time(),session="recovery")
            lease=self.store.acquire_lease("TASK-DIRECT-LATE",session=self.orch.session,lease_seconds=60)
            holder["lease_id"]=lease["lease"]["lease_id"]
            return response
        self.orch.client.delegate=late
        outcome=self.orch.dispatch_task("TASK-DIRECT-LATE",capability="engineering.discover",
                                        payload={"max_files":5},verify=dict(VERIFY),lease_seconds=0.04)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"],"lease_expired")
        current=self.store.get_task("TASK-DIRECT-LATE")
        self.assertEqual(current["lease"]["lease_id"],holder["lease_id"])
        self.assertFalse(Path(self.orch._evidence_path("TASK-DIRECT-LATE")).exists())

    def test_direct_wrong_command_receipt_never_completes(self):
        self.store.register_task(task("TASK-WRONG-CMD", "engineering.test_execute",
                                      payload=dict(TEST_PAYLOAD)), session="s")
        self.store.register_task(task("TASK-WRONG-CMD-DEP", deps=["TASK-WRONG-CMD"]), session="s")
        self.node.tamper_test_digest = True
        result = self.orch.dispatch_next_eligible(capability="engineering.test_execute")
        self.assertFalse(result["ok"])
        self.assertEqual(result["classification"], "test_identity_mismatch")
        self.assertNotEqual(self.store.get_task("TASK-WRONG-CMD")["status"], "completed")
        self.assertEqual(self.store.get_task("TASK-WRONG-CMD-DEP")["status"], "queued")

    def test_scheduler_wrong_command_receipt_never_completes(self):
        self.store.register_task(task("TASK-WRONG-CMD", "engineering.test_execute",
                                      payload=dict(TEST_PAYLOAD)), session="s")
        self.store.register_task(task("TASK-WRONG-CMD-DEP", deps=["TASK-WRONG-CMD"]), session="s")
        self.node.tamper_test_digest = True
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "test_identity_mismatch")
        self.assertEqual(len(self.node.calls), 1)
        self.assertNotEqual(self.store.get_task("TASK-WRONG-CMD")["status"], "completed")

    def test_scheduler_unbound_nonexecution_does_not_rotate(self):
        self.store.register_task(task("TASK-NONEXEC", "engineering.test_execute",
                                      payload=dict(TEST_PAYLOAD)), session="s")
        self.node.test_execute_status = "isolation_unavailable"
        self.node.tamper_nonexecution_digest = True
        self.sched.run_cycle(now=self.clock["t"])
        self.clock["t"] += 5
        self.node.test_execute_status = "passed"
        self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(len(self.node.calls), 1)
        self.assertNotEqual(self.store.get_task("TASK-NONEXEC")["status"], "completed")

    def test_unbounded_test_request_never_dispatched(self):
        self.store.register_task(task("TASK-NOSCOPE", "engineering.test_execute",
                                      payload={"argv": TEST_PAYLOAD["argv"]}), session="s")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(out["processed"][0]["ok"])
        self.assertEqual(out["processed"][0]["classification"], "invalid_test_request")
        self.assertEqual(self.node.calls, [])

    def test_direct_orchestrator_accepts_contract_valid_execution(self):
        self.store.register_task(task("TASK-DIRECT-OK","engineering.test_execute",payload=dict(TEST_PAYLOAD)),session="s")
        outcome=self.orch.dispatch_next_eligible(capability="engineering.test_execute")
        self.assertTrue(outcome["ok"])
        self.assertEqual(self.store.get_task("TASK-DIRECT-OK")["status"],"completed")

    def test_f011_isolation_unavailable_never_completes_or_releases_dependent(self):
        self.store.register_task(task("TASK-SF-T", "engineering.test_execute", payload=dict(TEST_PAYLOAD)), session="s")
        self.store.register_task(task("TASK-SF-DEP", "engineering.discover", deps=["TASK-SF-T"]), session="s")
        self.node.test_execute_status = "isolation_unavailable"
        out = self.sched.run_cycle(now=self.clock["t"])
        by_id = {p["task_id"]: p for p in out["processed"]}
        self.assertFalse(by_id["TASK-SF-T"]["ok"])
        self.assertEqual(by_id["TASK-SF-T"]["classification"], "isolation_unavailable")
        self.assertNotIn("TASK-SF-DEP", by_id)
        self.assertEqual(self.store.get_task("TASK-SF-T")["status"], "queued")  # released for retry, not completed
        self.assertEqual(self.store.get_task("TASK-SF-DEP")["status"], "queued")
        self.assertEqual(len(self.node.calls), 1)
        # once isolation is restored, the retry succeeds and only then the dependent task runs
        self.clock["t"] += 5.0
        self.node.test_execute_status = "passed"
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual([p["task_id"] for p in out2["processed"]], ["TASK-SF-T", "TASK-SF-DEP"])
        self.assertTrue(all(p["ok"] for p in out2["processed"]))
        self.assertEqual(self.store.get_task("TASK-SF-DEP")["status"], "completed")

    def test_f011_retry_exhaustion_keeps_dependent_task_permanently_ineligible(self):
        self.store.register_task(task("TASK-SF-T", "engineering.test_execute", payload=dict(TEST_PAYLOAD)), session="s")
        self.store.register_task(task("TASK-SF-DEP", "engineering.discover", deps=["TASK-SF-T"]), session="s")
        self.node.test_execute_status = "isolation_unavailable"
        for _ in range(3):
            self.sched.run_cycle(now=self.clock["t"])
            self.clock["t"] += 10.0
        self.assertEqual(self.store.get_task("TASK-SF-T")["status"], "blocked")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"], [])
        self.assertNotEqual(self.store.get_task("TASK-SF-DEP")["status"], "completed")

    def test_f012_tampered_checkpoint_verification_not_completed(self):
        self.store.register_task(task("TASK-SF-V", "engineering.verify", payload={"checkpoint_id": "cp_fixture_1", "expected_task_id": "TASK-CHK"}), session="s")
        self.store.register_task(task("TASK-SF-DEP2", "engineering.discover", deps=["TASK-SF-V"]), session="s")
        self.node.verify_valid = False
        out = self.sched.run_cycle(now=self.clock["t"])
        by_id = {p["task_id"]: p for p in out["processed"]}
        self.assertFalse(by_id["TASK-SF-V"]["ok"])
        self.assertEqual(by_id["TASK-SF-V"]["classification"], "verification_failed")
        self.assertNotIn("TASK-SF-DEP2", by_id)
        self.assertNotEqual(self.store.get_task("TASK-SF-V")["status"], "completed")
        self.assertNotEqual(self.store.get_task("TASK-SF-DEP2")["status"], "completed")
        # repair node afterwards: verification succeeds on retry and dependent becomes eligible
        self.clock["t"] += 5.0
        self.node.verify_valid = True
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual([p["task_id"] for p in out2["processed"]], ["TASK-SF-V", "TASK-SF-DEP2"])
        self.assertTrue(all(p["ok"] for p in out2["processed"]))

    def test_plan_digest_mismatch_and_unknown_capability_never_complete(self):
        self.store.register_task(task("TASK-SF-P", "engineering.plan",
                                      payload={"goal":"Validate a safe fixture", "acceptance_criteria":["tests pass"]}), session="s")
        self.store.register_task(task("TASK-SF-PDEP", "engineering.discover", deps=["TASK-SF-P"]), session="s")
        self.node.tamper_plan_digest = True
        out = self.sched.run_cycle(now=self.clock["t"])
        by_id = {p["task_id"]: p for p in out["processed"]}
        self.assertFalse(by_id["TASK-SF-P"]["ok"])
        self.assertEqual(by_id["TASK-SF-P"]["classification"], "content_digest_mismatch")
        self.assertNotIn("TASK-SF-PDEP", by_id)
        self.node.tamper_plan_digest = False
        second = make_federated_scheduler(ProgrammeControlStore(self.state_dir), self.orch,
                                          session="scheduler-federated", max_retries=2, lease_seconds=30.0,
                                          now_fn=lambda: self.clock["t"])
        second.store.register_task(task("TASK-SF-UNK", "engineering.shell"), session="s")
        drained = second.run_cycle(max_tasks=5, now=self.clock["t"] + 100.0)
        by = {p["task_id"]: p for p in drained["processed"]}
        self.assertTrue(by["TASK-SF-P"]["ok"] and by["TASK-SF-PDEP"]["ok"], drained)
        self.assertFalse(by["TASK-SF-UNK"]["ok"])
        self.assertIn(by["TASK-SF-UNK"]["classification"], ("missing_capability", "unknown_capability_contract"))
        self.assertNotEqual(self.store.get_task("TASK-SF-UNK")["status"], "completed")

    def test_capability_contracts_unit(self):
        from harness.capability_result_contracts import validate_capability_result as v
        ok, cls, _ = v("engineering.test_execute", {"ok": True, "result": {"status": "isolation_unavailable",
                       "executed": False, "exit_code": None, "verified": False}})
        self.assertFalse(ok); self.assertEqual(cls, "isolation_unavailable")
        ok, cls, _ = v("engineering.test_execute", {"ok": True, "result": valid_result("engineering.test_execute", TEST_PAYLOAD)}, TEST_PAYLOAD)
        self.assertTrue(ok, cls)
        ok, cls, _ = v("engineering.test_execute", {"ok": True, "result": {"status": "passed", "executed": True,
                       "exit_code": 0, "verified": True, "sandbox": {"mode": "workspace-copy", "network": "not_isolated",
                       "required_isolation": False, "workspace": "copy"}}}, TEST_PAYLOAD)
        self.assertFalse(ok); self.assertEqual(cls, "isolation_not_confirmed")
        ok, cls, _ = v("engineering.verify", {"ok": True, "result": {"checkpoint_id": "cp_x", "digest_valid": False}})
        self.assertFalse(ok); self.assertEqual(cls, "verification_failed")
        ok, cls, _ = v("engineering.unknown", {"ok": True, "result": {}})
        self.assertFalse(ok); self.assertEqual(cls, "unknown_capability_contract")
        ok, cls, _ = v("engineering.discover", {"ok": False, "error": {"code": "probe"}})
        self.assertFalse(ok); self.assertEqual(cls, "probe")


    def test_f013_lost_acknowledgement_does_not_duplicate_modification(self):
        self.store.register_task(task("TASK-SF-MUT", "engineering.implement",
                                      payload={"edits": [{"path": "src/app.py", "find": "LIMIT = 10",
                                                          "replace": "LIMIT = 10  # review11"}],
                                               "allowed_paths": ["src"]}), session="s")
        self.store.register_task(task("TASK-SF-DEPM", "engineering.discover", deps=["TASK-SF-MUT"]), session="s")
        self.node.drop_next_response = True
        out = self.sched.run_cycle(now=self.clock["t"])
        by = {p["task_id"]: p for p in out["processed"]}
        self.assertFalse(by["TASK-SF-MUT"]["ok"])
        self.assertIn(by["TASK-SF-MUT"]["classification"], ("peer_unavailable", "timeout", "malformed_response"))
        self.assertEqual(len(self.node.calls), 1)  # node executed the modification once
        self.assertNotIn("TASK-SF-DEPM", by)
        self.assertNotEqual(self.store.get_task("TASK-SF-MUT")["status"], "completed")
        # retry after backoff: same logical operation identity reconciles with the recorded
        # outcome; the modification is NOT executed a second time
        self.clock["t"] += 5.0
        out2 = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual([p["task_id"] for p in out2["processed"]], ["TASK-SF-MUT", "TASK-SF-DEPM"])
        self.assertTrue(all(p["ok"] for p in out2["processed"]))
        mut_calls = [c for c in self.node.calls if c["capability"] == "engineering.implement"]
        self.assertEqual(len(mut_calls), 1, "lost acknowledgement caused duplicate modification")
        self.assertEqual(self.store.get_task("TASK-SF-MUT")["status"], "completed")
        # durable evidence still validates
        digest = self.store.get_task("TASK-SF-MUT")["body"]["completion"]["evidence_digest"]
        self.assertTrue(self.sched.verify_evidence("TASK-SF-MUT", digest)["valid"])

    def test_mutating_failure_never_rotates_identity(self):
        self.store.register_task(task("TASK-SF-UNKNOWN-EFFECT", "engineering.implement"), session="s")
        self.node.mode = "fail"
        self.node.failure_code = "reconcile_required"
        first = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(first["processed"][0]["ok"])
        self.assertEqual(len(self.node.calls), 1)
        self.clock["t"] += 5.0
        second = self.sched.run_cycle(now=self.clock["t"])
        self.assertFalse(second["processed"][0]["ok"])
        self.assertEqual(len(self.node.calls), 1, "new operation identity duplicated uncertain effect")
        self.assertNotEqual(self.store.get_task("TASK-SF-UNKNOWN-EFFECT")["status"], "completed")

    def test_corrupt_operation_identity_state_does_not_dispatch(self):
        self.store.register_task(task("TASK-SF-CORRUPT", "engineering.implement"), session="s")
        path = Path(self.state_dir) / "scheduler-op-identity.json"
        path.write_text("{corrupt", encoding="utf-8")
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"][0]["classification"], "operation_identity_unavailable")
        self.assertEqual(self.node.calls, [])
        self.assertEqual(path.read_text(encoding="utf-8"), "{corrupt")

    def test_deleted_operation_identity_ledger_does_not_redispatch(self):
        self.store.register_task(task("TASK-SF-DELETE-ID", "engineering.implement"), session="s")
        self.node.mode = "fail"
        self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(len(self.node.calls), 1)
        os.unlink(Path(self.state_dir) / "scheduler-op-identity.json")
        self.clock["t"] += 5.0
        out = self.sched.run_cycle(now=self.clock["t"])
        self.assertEqual(out["processed"][0]["classification"], "operation_identity_unavailable")
        self.assertEqual(len(self.node.calls), 1)

    def test_f014_checkpoint_from_another_task_never_completes(self):
        for mode in ("id_mismatch", "task_mismatch"):
            with self.subTest(mode=mode):
                td = tempfile.TemporaryDirectory()
                try:
                    store = ProgrammeControlStore(os.path.join(td.name, "state"))
                    orch = FederationOrchestrator(store, "scheduler-federated")
                    orch.register_peer(self.node.url, "node-token", expect_project="Ergynth")
                    sched = make_federated_scheduler(store, orch, session="scheduler-federated",
                                                     max_retries=2, lease_seconds=30.0,
                                                     now_fn=lambda: self.clock["t"])
                    self.node.verify_wrong_task = mode
                    store.register_task(task("TASK-SF-VX", "engineering.verify",
                                             payload={"checkpoint_id": "cp_fixture_1",
                                                      "expected_task_id": "TASK-CHK"}), session="s")
                    store.register_task(task("TASK-SF-VXDEP", "engineering.discover",
                                             deps=["TASK-SF-VX"]), session="s")
                    out = sched.run_cycle(now=self.clock["t"])
                    by = {p["task_id"]: p for p in out["processed"]}
                    self.assertFalse(by["TASK-SF-VX"]["ok"])
                    self.assertEqual(by["TASK-SF-VX"]["classification"], "checkpoint_identity_mismatch")
                    self.assertNotIn("TASK-SF-VXDEP", by)
                    self.assertNotEqual(store.get_task("TASK-SF-VX")["status"], "completed")
                    self.assertNotEqual(store.get_task("TASK-SF-VXDEP")["status"], "completed")
                finally:
                    self.node.verify_wrong_task = None
                    td.cleanup()

    def test_verify_requires_expected_task_binding(self):
        from harness.capability_result_contracts import validate_capability_result as v
        good = valid_result("engineering.verify", {"expected_task_id": "TASK-CHK"})
        ok, cls, _ = v("engineering.verify", {"ok": True, "result": good}, {"checkpoint_id": "cp_fixture_1", "expected_task_id": "TASK-CHK"})
        self.assertTrue(ok, cls)
        ok, cls, _ = v("engineering.verify", {"ok": True, "result": good}, {"checkpoint_id": "cp_fixture_1"})
        self.assertFalse(ok); self.assertEqual(cls, "checkpoint_identity_mismatch")
        ok, cls, _ = v("engineering.verify", {"ok": True, "result": good}, {"checkpoint_id": "cp_fixture_1", "expected_task_id": "TASK-OTHER"})
        self.assertFalse(ok); self.assertEqual(cls, "checkpoint_identity_mismatch")
        tampered = dict(good, checkpoint=dict(good["checkpoint"], note="tampered"))
        ok, cls, _ = v("engineering.verify", {"ok": True, "result": tampered}, {"checkpoint_id": "cp_fixture_1", "expected_task_id": "TASK-CHK"})
        self.assertFalse(ok); self.assertEqual(cls, "verification_failed")


if __name__ == "__main__":
    unittest.main()
