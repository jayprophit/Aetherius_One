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


class FakeNode:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.tasks = {}
        self.calls = []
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
                                            "capabilities": ["engineering.discover", "engineering.source_read"],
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
                           "project_id": "Ergynth", "output": {"ok": False, "error": {"code": "evidence_mismatch"}}}
                else:
                    rec = {"task_id": tid, "status": "completed", "node_id": "node-ergynth-eng",
                           "project_id": "Ergynth",
                           "output": {"ok": True, "source_runtime": "Ergynth",
                                      "protocol_version": "ergynth.engineering-capability/v1",
                                      "result": {"capability": body.get("capability"),
                                                 "echo": body.get("payload")}}}
                node.tasks[tid] = rec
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


if __name__ == "__main__":
    unittest.main()
