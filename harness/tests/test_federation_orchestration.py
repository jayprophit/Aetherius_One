"""Stage 108 tests: Aetherius ONE ProgrammeControlStore live federation orchestration.

Uses an in-process HTTP node that speaks the aetherius.federation/v1 protocol
(discover, authenticated /task, task-id duplicate suppression) so the adapter is
exercised over real HTTP without subprocesses. The clean-runner qualification
(tools/qualify_stage108_orchestration.py) exercises the same adapter against the
real Agent-Bridge service and independent Hive Mind node processes.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.federation_orchestration import (  # noqa: E402
    FEDERATION_PROTOCOL,
    FederationOrchestrator,
    HttpFederationClient,
    OrchestrationError,
    validate_result,
)
from harness.programme_control import ProgrammeControlStore  # noqa: E402

MANIFEST = json.dumps({"project": "stage108-demo", "marker": "aetherius-one-live-orchestration",
                       "version": 1}, indent=1)


class FakeFederationNode:
    """In-process federation node double with invocation counting and fault modes."""

    def __init__(self, node_id="node-b", project_id="Ergynth",
                 capabilities=("engineering.file_read",), token="token-b", mode="ok"):
        self.node_id = node_id
        self.project_id = project_id
        self.capabilities = sorted(capabilities)
        self.token = token
        self.mode = mode
        self.tasks = {}
        self.invocations = []
        self.requests = []
        node = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, payload):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/discover":
                    return self._send(200, {"protocol_version": FEDERATION_PROTOCOL,
                                            "node_id": node.node_id, "project_id": node.project_id,
                                            "capabilities": list(node.capabilities),
                                            "standalone": True, "transports": ["http"]})
                self._send(404, {"error": "not_found"})

            def do_POST(self):
                if self.path != "/task":
                    return self._send(404, {"error": "not_found"})
                length = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                node.requests.append(body)
                if body.get("trust_token") != node.token:
                    return self._send(403, {"error": "permission_denied", "message": "permission refused"})
                if body.get("capability") not in node.capabilities:
                    return self._send(400, {"error": "capability_unavailable", "message": "capability unavailable"})
                tid = str(body.get("task_id", ""))
                if not tid:
                    return self._send(400, {"error": "invalid_request", "message": "task id required"})
                if tid in node.tasks:
                    rec = dict(node.tasks[tid])
                    rec["duplicate_suppressed"] = True
                    return self._send(200, rec)
                node.invocations.append({"task_id": tid, "capability": body.get("capability")})
                rec = {"task_id": tid, "status": "completed",
                       "node_id": node.node_id, "project_id": node.project_id,
                       "capability": body.get("capability"),
                       "evidence": {"input_sha256": hashlib.sha256(
                           json.dumps(body.get("payload"), sort_keys=True, separators=(",", ":")).encode()).hexdigest()}}
                node.tasks[tid] = rec
                if node.mode == "malformed":
                    return self._send(200, {"status": "completed"})
                if node.mode == "failed_result":
                    rec = dict(rec)
                    rec["status"] = "failed"
                    rec["error"] = {"code": "capability_unavailable", "message": "handler refused"}
                    return self._send(200, rec)
                content, sha, runtime, version = MANIFEST, hashlib.sha256(MANIFEST.encode()).hexdigest(), "Agent-Bridge", "agent-bridge.v1"
                if node.mode == "unexpected_runtime":
                    runtime = "Unknown-Runtime"
                if node.mode == "wrong_digest":
                    sha = "0" * 64
                if node.mode == "http_500":
                    return self._send(500, {"error": "internal"})
                rec["output"] = {"ok": True, "path": "manifest.json", "content": content,
                                 "bytes": len(content.encode("utf-8")), "sha256": sha,
                                 "source_runtime": runtime, "protocol_version": version}
                node.tasks[tid] = rec
                self._send(200, rec)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.endpoint = "http://127.0.0.1:%d" % self.port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def make_task(task_id="TASK-108-0001", **overrides):
    body = {"task_id": task_id,
            "title": "Read and validate authorised engineering manifest",
            "project": "Aetherius-OS", "priority": "P1",
            "acceptance_criteria": ["manifest sha256 matches independent expectation"],
            "evidence_required": ["federation evidence record"],
            "execution_environment": "qualification", "source_refs": ["STAGE108"],
            "federation_payload": {"path": "manifest.json"}}
    body.update(overrides)
    return body


VERIFY = {"expected_source_runtime": "Agent-Bridge",
          "expected_protocol_version": "agent-bridge.v1",
          "expected_node_id": "node-b", "expected_project_id": "Ergynth",
          "expected_bytes": len(MANIFEST.encode("utf-8")),
          "expected_sha256": hashlib.sha256(MANIFEST.encode()).hexdigest(),
          "content_contains": ["aetherius-one-live-orchestration"],
          "require_json_manifest": True,
          "manifest_fields": {"project": "stage108-demo", "version": 1}}


class FederationOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_dir = os.path.join(self.tmp.name, "state")
        self.store = ProgrammeControlStore(self.state_dir)
        self.node = FakeFederationNode()
        self.orch = FederationOrchestrator(self.store, "aetherius-one-session")
        self.orch.register_peer(self.node.endpoint, "token-b", expect_project="Ergynth")
        self.store.register_task(make_task(), session="aetherius-one-session")

    def tearDown(self):
        self.node.stop()
        self.tmp.cleanup()

    def test_capabilities_and_discovery(self):
        caps = self.orch.capabilities()
        self.assertEqual(caps["federation_protocol"], FEDERATION_PROTOCOL)
        self.assertEqual(caps["task_authority"], "ProgrammeControlStore")
        peers = self.orch.peers()
        self.assertIn("node-b", peers)
        self.assertEqual(peers["node-b"]["descriptor"]["project_id"], "Ergynth")
        self.assertEqual(self.orch.capability_map(), {"engineering.file_read": ["node-b"]})
        raw = json.loads(Path(self.orch.peers_path).read_text())
        self.assertEqual(raw["schema"], "aetherius.federation-peer-registration/v1")

    def test_full_dispatch_completes_task_with_verified_evidence(self):
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertTrue(outcome["ok"])
        self.assertEqual(outcome["status"], "completed")
        self.assertEqual(outcome["result_runtime"], "Agent-Bridge")
        task = self.store.get_task("TASK-108-0001")
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["body"]["completion"]["evidence_digest"], outcome["evidence_digest"])
        self.assertEqual(len(self.node.invocations), 1)
        # evidence digest is recomputable from the persisted record and contains no trust token
        ev = self.orch.evidence_for("TASK-108-0001")
        self.assertTrue(ev["digest_valid"])
        self.assertNotIn("token-b", Path(outcome["evidence_path"]).read_text())
        journal = self.store.journal()
        events = [e["event"] for e in journal]
        self.assertIn("task_registered", events)
        self.assertIn("lease_acquired", events)
        self.assertIn("task_completed", events)
        self.assertTrue(all(e["verified"] for e in journal))

    def test_duplicate_dispatch_does_not_call_remote_again(self):
        first = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                        payload={"path": "manifest.json"}, verify=VERIFY)
        second = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                         payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertTrue(second.get("duplicate_suppressed"))
        self.assertEqual(second["evidence_digest"], first["evidence_digest"])
        self.assertEqual(len(self.node.invocations), 1)
        self.assertEqual(len(self.node.requests), 1)

    def test_duplicate_wire_request_suppressed_by_node_measurement(self):
        wire = {"protocol_version": FEDERATION_PROTOCOL, "task_id": "TASK-108-DUP|cap|abc",
                "source_node": "Aetherius_One", "source_project": "Aetherius_One",
                "target_node": "node-b", "target_project": "Ergynth",
                "capability": "engineering.file_read", "payload": {"path": "manifest.json"},
                "trust_token": "token-b"}
        client = HttpFederationClient(timeout=5)
        r1 = client.delegate(self.node.endpoint, wire)
        r2 = client.delegate(self.node.endpoint, wire)
        self.assertEqual(r1["status"], "completed")
        self.assertTrue(r2.get("duplicate_suppressed"))
        self.assertEqual(len(self.node.invocations), 1)
        self.assertEqual(len(self.node.requests), 2)

    def test_conflicting_payload_same_task_refused(self):
        self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                payload={"path": "manifest.json"}, verify=VERIFY)
        with self.assertRaises(OrchestrationError) as ctx:
            self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                    payload={"path": "requirements.md"}, verify=VERIFY)
        self.assertEqual(ctx.exception.code, "conflict")
        self.assertEqual(len(self.node.invocations), 1)

    def test_wrong_digest_is_refused_and_task_not_completed(self):
        verify = dict(VERIFY, expected_sha256="f" * 64)
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=verify)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "evidence_mismatch")
        task = self.store.get_task("TASK-108-0001")
        self.assertNotEqual(task["status"], "completed")
        self.assertEqual(task["status"], "blocked")
        self.assertFalse(Path(self.orch._evidence_path("TASK-108-0001")).exists())

    def test_unexpected_runtime_refused(self):
        verify = dict(VERIFY, expected_source_runtime="Other-Runtime")
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=verify)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "unexpected_runtime")
        self.assertNotEqual(self.store.get_task("TASK-108-0001")["status"], "completed")

    def test_missing_capability_classified(self):
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.shell",
                                          payload={"cmd": "ls"}, verify=VERIFY)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "missing_capability")
        self.assertEqual(len(self.node.requests), 0)

    def test_unknown_peer_classified(self):
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY,
                                          peer_id="node-unknown")
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "unknown_peer")

    def test_invalid_authentication_classified(self):
        with self.assertRaises(OrchestrationError):
            self.orch.register_peer("http://127.0.0.1:9", "x", node_id="node-x")
        # overwrite the stored trust token with a wrong one to force a 403
        data = json.loads(Path(self.orch.peers_path).read_text())
        data["peers"]["node-b"]["trust_token"] = "wrong-token"
        Path(self.orch.peers_path).write_text(json.dumps(data))
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "invalid_authentication")
        self.assertEqual(len(self.node.invocations), 0)

    def test_unavailable_peer_classified(self):
        self.node.stop()
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertFalse(outcome["ok"])
        self.assertIn(outcome["classification"], ("peer_unavailable", "timeout"))
        self.assertNotEqual(self.store.get_task("TASK-108-0001")["status"], "completed")
        # restore the node for tearDown shutdown being safe
        self.node = FakeFederationNode()

    def test_malformed_response_classified(self):
        self.node.mode = "malformed"
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "malformed_response")

    def test_remote_failed_status_classified(self):
        self.node.mode = "failed_result"
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["classification"], "missing_capability")
        self.assertNotEqual(self.store.get_task("TASK-108-0001")["status"], "completed")

    def test_cancel_task(self):
        self.store.acquire_lease("TASK-108-0001", session="aetherius-one-session", lease_seconds=60)
        out = self.orch.cancel_task("TASK-108-0001", reason="operator cancelled")
        self.assertTrue(out["ok"])
        self.assertEqual(self.store.get_task("TASK-108-0001")["status"], "cancelled")
        with self.assertRaises(Exception):
            self.store.acquire_lease("TASK-108-0001", session="aetherius-one-session")

    def test_cached_idempotency_key_cannot_complete_different_task(self):
        first = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                       payload={"path":"manifest.json"}, verify=VERIFY,
                                       idempotency_key="shared-key")
        self.assertTrue(first["ok"])
        self.store.register_task(make_task("TASK-108-0002"), session="aetherius-one-session")
        with self.assertRaises(Exception) as cm:
            self.orch.dispatch_task("TASK-108-0002", capability="engineering.file_read",
                                    payload={"path":"manifest.json"}, verify=VERIFY,
                                    idempotency_key="shared-key")
        self.assertEqual(getattr(cm.exception,"code",None),"conflict")
        self.assertEqual(self.store.get_task("TASK-108-0002")["status"],"queued")
        self.assertEqual(len(self.node.invocations),1)

    def test_restart_recovery_preserves_completed_state_and_evidence(self):
        first = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                        payload={"path": "manifest.json"}, verify=VERIFY)
        # simulate process restart: fresh store and orchestrator over the same state dir
        store2 = ProgrammeControlStore(self.state_dir)
        orch2 = FederationOrchestrator(store2, "restarted-session")
        task = store2.get_task("TASK-108-0001")
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["body"]["completion"]["evidence_digest"], first["evidence_digest"])
        ev = orch2.evidence_for("TASK-108-0001")
        self.assertTrue(ev["digest_valid"])
        today = orch2.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                    payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertTrue(today.get("duplicate_suppressed"))
        self.assertEqual(today["evidence_digest"], first["evidence_digest"])
        self.assertEqual(len(self.node.invocations), 1)

    def test_interrupted_dispatch_recovers_with_same_federation_task_id(self):
        # persist a prepared/dispatched request as if the process died mid-flight
        from harness.federation_orchestration import _sha256_obj
        payload = {"path": "manifest.json"}
        fed_id = "TASK-108-0001|engineering.file_read|%s" % _sha256_obj(payload)[:16]
        state = {"schema": "aetherius.federation-request/v1", "requests": {
            "TASK-108-0001": {"schema": "aetherius.federation-request/v1", "task_id": "TASK-108-0001",
                              "idempotency_key": "TASK-108-0001", "correlation_id": "corr-x",
                              "federation_task_id": fed_id, "capability": "engineering.file_read",
                              "payload": payload, "payload_sha256": _sha256_obj(payload),
                              "source_project": "Aetherius_One", "verify": VERIFY,
                              "state": "dispatched", "attempts": 1, "created_at": time.time(),
                              "updated_at": time.time()}}}
        Path(self.orch.requests_path).write_text(json.dumps(state))
        rec = self.orch.recover()
        self.assertIn("TASK-108-0001", rec["interrupted_requests"])
        outcome = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                          payload=payload, verify=VERIFY)
        self.assertTrue(outcome["ok"])
        self.assertEqual(outcome["federation_task_id"], fed_id)
        self.assertEqual(self.store.get_task("TASK-108-0001")["status"], "completed")
        self.assertEqual(len(self.node.invocations), 1)

    def test_expired_lease_recovered(self):
        self.store.register_task(make_task("TASK-108-0002"), session="aetherius-one-session")
        self.store.acquire_lease("TASK-108-0002", session="dead-worker", lease_seconds=1.0,
                                 now=time.time() - 100)
        rec = self.orch.recover()
        self.assertEqual([x["task_id"] for x in rec["expired_leases"]], ["TASK-108-0002"])
        self.assertEqual(self.store.get_task("TASK-108-0002")["status"], "queued")

    def test_unrelated_local_tasks_continue_after_failure(self):
        self.store.register_task(make_task("TASK-108-0003"), session="aetherius-one-session")
        self.node.mode = "wrong_digest"
        bad = self.orch.dispatch_task("TASK-108-0001", capability="engineering.file_read",
                                      payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertFalse(bad["ok"])
        self.node.mode = "ok"
        good = self.orch.dispatch_task("TASK-108-0003", capability="engineering.file_read",
                                       payload={"path": "manifest.json"}, verify=VERIFY)
        self.assertTrue(good["ok"])
        self.assertEqual(self.store.get_task("TASK-108-0003")["status"], "completed")

    def test_validate_result_unit(self):
        output = {"content": MANIFEST, "bytes": len(MANIFEST.encode()), "sha256": hashlib.sha256(MANIFEST.encode()).hexdigest(),
                  "source_runtime": "Agent-Bridge", "protocol_version": "agent-bridge.v1"}
        resp = {"node_id": "node-b", "project_id": "Ergynth"}
        self.assertEqual(validate_result(output, resp, VERIFY), [])
        bad = validate_result(output, resp, {"expected_bytes": 1})
        self.assertEqual(bad[0]["code"], "evidence_mismatch")


if __name__ == "__main__":
    unittest.main()
