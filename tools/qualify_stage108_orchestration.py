#!/usr/bin/env python3
"""Stage 108 clean-runner qualification: live Aetherius ONE programme-control
orchestration through Hive Mind to Agent-Bridge.

Requires:
  AGENT_BRIDGE_DIR  checkout of jayprophit/Agent-Bridge (service.py present)
  STAGE108_HIVE_DIR checkout of jayprophit/hive-mind-rea-template at >= 082d6d8c
                    (federation/node.py, federation/node_process.py)

Starts a real Agent-Bridge service, real independent Hive Mind node processes
and the authoritative ProgrammeControlStore in an isolated temporary state
store. Ephemeral credentials are generated per run and passed to child
processes through the environment only.

Outputs tools output ``stage108-orchestration-report.json`` in the repo root
(or the current directory) and prints a compact JSON summary.
"""
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from harness.federation_orchestration import (  # noqa: E402
    FEDERATION_PROTOCOL,
    FederationOrchestrator,
    OrchestrationError,
    _sha256_obj,
)
from harness.programme_control import ProgrammeControlError, ProgrammeControlStore  # noqa: E402

MANIFEST = json.dumps({"project": "stage108-demo", "marker": "aetherius-one-live-orchestration",
                       "version": 1}, indent=1)
REQUIREMENTS = "# Requirement\n- STAGE108-ENGINEERING-READ\n"
AB_DIR = os.environ.get("AGENT_BRIDGE_DIR", "")
HIVE_DIR = os.environ.get("STAGE108_HIVE_DIR", "")
AB_ROOT = ROOT


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def http_json(url, token=None, timeout=5, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def start_agent_bridge(ws, token, port):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", STAGE108_AB_DIR=AB_DIR,
               STAGE108_AB_PORT=str(port), STAGE108_AB_ROOT=str(ws), STAGE108_AB_TOKEN=token)
    proc = subprocess.Popen([sys.executable, str(HERE / "stage108_agent_bridge_launcher.py")],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    url = "http://127.0.0.1:%d" % port
    deadline = time.time() + 25
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Agent-Bridge exited: " + (proc.stderr.read() or "")[:800])
        try:
            health = http_json(url + "/health", token)
            if health is not None:
                return proc, url
        except Exception:
            time.sleep(0.2)
    proc.kill()
    raise RuntimeError("Agent-Bridge not healthy")


def start_node(*, node_id, project, token, state_file, capabilities, inv_log,
               ab_url="", ab_token="", ab_root=""):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               STAGE108_HIVE_DIR=HIVE_DIR, STAGE108_NODE_ID=node_id,
               STAGE108_NODE_PROJECT=project, STAGE108_NODE_PORT="0",
               STAGE108_NODE_STATE=str(state_file), STAGE108_NODE_TOKEN=token,
               STAGE108_NODE_CAPABILITIES=capabilities, STAGE108_INVOCATION_LOG=str(inv_log))
    if ab_url:
        env.update(STAGE108_AB_URL=ab_url, STAGE108_AB_TOKEN=ab_token, STAGE108_AB_ROOT=ab_root)
    proc = subprocess.Popen([sys.executable, str(HERE / "stage108_hive_node.py")],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline().strip()
    if not line.startswith("READY "):
        err = proc.stderr.read()[:800]
        proc.kill()
        raise RuntimeError("node failed to start: %r %s" % (line, err))
    parts = line.split()
    return proc, int(parts[1]), parts[2]


def count_invocations(inv_log, capability=None):
    path = Path(inv_log)
    if not path.exists():
        return 0
    n = 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if capability is None or entry.get("capability") == capability:
            n += 1
    return n


class FakePeer:
    """In-process federation peer used for malformed-response and timeout tests."""

    def __init__(self, mode):
        self.mode = mode
        self.requests = 0
        node = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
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
                    return self._send(200, {"protocol_version": FEDERATION_PROTOCOL,
                                            "node_id": "node-fake-" + node.mode,
                                            "project_id": "FakePeer",
                                            "capabilities": ["engineering.file_read"],
                                            "standalone": True, "transports": ["http"]})
                self._send(404, {"error": "not_found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                json.loads(self.rfile.read(length).decode() or "{}")
                node.requests += 1
                if node.mode == "slow":
                    time.sleep(1.5)
                    return self._send(200, {"task_id": "x", "status": "completed", "output": {}})
                return self._send(200, {"status": "completed"})  # no task_id -> malformed

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.endpoint = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def task_body(task_id, title, payload, verify):
    return {"task_id": task_id, "title": title, "project": "Aetherius-OS", "priority": "P1",
            "acceptance_criteria": ["returned result passes independent evidence verification"],
            "evidence_required": ["federation evidence record", "programme-completion digest"],
            "execution_environment": "qualification", "source_refs": ["STAGE108"],
            "federation_payload": payload, "federation_verify": verify}


def main():
    if not AB_DIR or not Path(AB_DIR, "service.py").is_file():
        raise SystemExit("AGENT_BRIDGE_DIR checkout required")
    if not HIVE_DIR or not Path(HIVE_DIR, "federation", "node_process.py").is_file():
        raise SystemExit("STAGE108_HIVE_DIR checkout required")
    checks = {}
    details = {}
    procs = []
    fakes = []
    try:
        with tempfile.TemporaryDirectory(prefix="stage108-") as td:
            td = Path(td)
            ws = td / "workspace"
            ws.mkdir()
            (ws / "manifest.json").write_text(MANIFEST)
            (ws / "requirements.md").write_text(REQUIREMENTS)
            manifest_sha = hashlib.sha256(MANIFEST.encode("utf-8")).hexdigest()
            manifest_bytes = len(MANIFEST.encode("utf-8"))
            reqs_sha = hashlib.sha256(REQUIREMENTS.encode("utf-8")).hexdigest()
            reqs_bytes = len(REQUIREMENTS.encode("utf-8"))

            ab_token = secrets.token_hex(16)
            token_a = secrets.token_hex(16)
            token_b = secrets.token_hex(16)

            # 1. real Agent-Bridge service (ephemeral token via environment)
            ab_port = free_port()
            ab_proc, ab_url = start_agent_bridge(ws, ab_token, ab_port)
            procs.append(ab_proc)
            checks["agent_bridge_process_started"] = True

            # 2. independent Hive Mind node processes
            inv_log = td / "invocations.jsonl"
            na, porta, enda = start_node(node_id="node-a", project="Genesis", token=token_a,
                                         state_file=td / "a.json", capabilities="echo.upper",
                                         inv_log=inv_log)
            procs.append(na)
            nb, portb, endb = start_node(node_id="node-b", project="Ergynth", token=token_b,
                                         state_file=td / "b.json",
                                         capabilities="engineering.file_read,echo.upper",
                                         inv_log=inv_log, ab_url=ab_url, ab_token=ab_token,
                                         ab_root=str(ws))
            procs.append(nb)
            desc_a = http_json(enda + "/discover")
            desc_b = http_json(endb + "/discover")
            checks["independent_node_processes_started"] = (
                desc_a.get("project_id") == "Genesis" and desc_b.get("project_id") == "Ergynth")

            # 3-4. actual Aetherius ONE programme control, isolated qualification state store
            state_dir = str(td / "programme-state")
            store = ProgrammeControlStore(state_dir)
            orch = FederationOrchestrator(store, "aetherius-one-stage108")
            session = "aetherius-one-stage108"
            store.register_task(task_body(
                "TASK-108-QUAL-001",
                "Read and validate authorised engineering manifest through Hive Mind and Agent-Bridge",
                {"path": "manifest.json"},
                {"expected_source_runtime": "Agent-Bridge",
                 "expected_protocol_version": "agent-bridge.v1",
                 "expected_node_id": "node-b", "expected_project_id": "Ergynth",
                 "expected_bytes": manifest_bytes, "expected_sha256": manifest_sha,
                 "content_contains": ["aetherius-one-live-orchestration"],
                 "require_json_manifest": True,
                 "manifest_fields": {"project": "stage108-demo", "version": 1}}),
                session=session)
            checks["programme_task_registered"] = (
                store.get_task("TASK-108-QUAL-001")["status"] == "queued")

            # 5. discovery and peer registration
            orch.register_peer(enda, token_a, expect_project="Genesis")
            orch.register_peer(endb, token_b, expect_project="Ergynth")
            capmap = orch.capability_map()
            checks["capability_discovered"] = capmap.get("engineering.file_read") == ["node-b"]

            # 6. lease + delegate (via authoritative eligible queue) + validate + complete
            outcome = orch.dispatch_next_eligible(capability="engineering.file_read")
            details["main_outcome"] = outcome
            checks["delegated_through_hive_to_agent_bridge"] = bool(
                outcome and outcome.get("ok") and outcome.get("peer_id") == "node-b")
            checks["returned_runtime_is_agent_bridge"] = outcome.get("result_runtime") == "Agent-Bridge"
            checks["task_completed_through_programme_control"] = (
                store.get_task("TASK-108-QUAL-001")["status"] == "completed")
            events = [e["event"] for e in store.journal()]
            checks["authoritative_state_transitions"] = ("lease_acquired" in events and "task_completed" in events)
            ev = orch.evidence_for("TASK-108-QUAL-001")
            record = ev["evidence"]
            checks["protocol_version_verified"] = record["result"]["protocol_version"] == "agent-bridge.v1"
            checks["byte_length_verified"] = record["result"]["bytes"] == manifest_bytes
            checks["sha256_matches_independent_expected"] = record["result"]["sha256"] == manifest_sha
            checks["manifest_content_validated"] = json.loads(record["result"]["content"])["marker"] == "aetherius-one-live-orchestration"
            checks["evidence_record_digest_valid"] = ev["digest_valid"]
            checks["evidence_digest_matches_completion"] = (
                store.get_task("TASK-108-QUAL-001")["body"]["completion"]["evidence_digest"] == outcome["evidence_digest"])

            # handler-invocation measurement (not trusting duplicate flags alone)
            inv_after_main = count_invocations(inv_log, "engineering.file_read")
            checks["single_handler_invocation_measured"] = inv_after_main == 1

            # 7. duplicate suppression measured at execution layer
            exact_verify = store.get_task("TASK-108-QUAL-001")["body"]["federation_verify"]
            dup = orch.dispatch_task("TASK-108-QUAL-001", capability="engineering.file_read",
                                     payload={"path": "manifest.json"}, verify=exact_verify)
            try:
                orch.dispatch_task("TASK-108-QUAL-001", capability="engineering.file_read",
                                   payload={"path": "manifest.json"},
                                   verify={"expected_sha256": manifest_sha})
                checks["weakened_verification_replay_refused"] = False
            except OrchestrationError as exc:
                checks["weakened_verification_replay_refused"] = exc.code == "conflict"
            checks["duplicate_dispatch_suppressed_locally"] = bool(dup.get("duplicate_suppressed"))
            checks["duplicate_dispatch_no_second_invocation"] = (
                count_invocations(inv_log, "engineering.file_read") == 1)
            fed_id = outcome["federation_task_id"]
            wire = {"protocol_version": FEDERATION_PROTOCOL, "task_id": fed_id,
                    "source_node": "Aetherius_One", "source_project": "Aetherius_One",
                    "target_node": "node-b", "target_project": "Ergynth",
                    "capability": "engineering.file_read", "payload": {"path": "manifest.json"},
                    "trust_token": token_b}
            raw_dup = http_json(endb + "/task", method="POST", body=wire)
            checks["duplicate_wire_request_suppressed_by_node"] = (
                raw_dup.get("duplicate_suppressed") is True
                and count_invocations(inv_log, "engineering.file_read") == 1)

            # 8. conflicting reuse of task identity with a different payload is refused
            try:
                orch.dispatch_task("TASK-108-QUAL-001", capability="engineering.file_read",
                                   payload={"path": "requirements.md"})
                conflict_refused = False
            except OrchestrationError as exc:
                conflict_refused = exc.code == "conflict"
            checks["conflicting_payload_refused"] = conflict_refused

            # 9. restart recovery: fresh store/orchestrator over the same state store
            store_restarted = ProgrammeControlStore(state_dir)
            orch_restarted = FederationOrchestrator(store_restarted, "restarted-stage108")
            t_after = store_restarted.get_task("TASK-108-QUAL-001")
            ev_after = orch_restarted.evidence_for("TASK-108-QUAL-001")
            checks["programme_control_restart_recovers_completed_task"] = (
                t_after["status"] == "completed"
                and t_after["body"]["completion"]["evidence_digest"] == outcome["evidence_digest"])
            checks["evidence_survives_restart_with_valid_digest"] = ev_after["digest_valid"]
            checks["no_credentials_in_evidence"] = (
                ab_token not in Path(outcome["evidence_path"]).read_text()
                and token_b not in Path(outcome["evidence_path"]).read_text()
                and token_a not in Path(outcome["evidence_path"]).read_text())
            orch = orch_restarted
            store = store_restarted
            session = "restarted-stage108"

            # 10. negative case: incorrect expected digest
            store.register_task(task_body("TASK-108-NEG-DIGEST", "Incorrect digest must be refused",
                                          {"path": "manifest.json"},
                                          {"expected_source_runtime": "Agent-Bridge",
                                           "expected_sha256": "f" * 64}), session=session)
            r = orch.dispatch_task("TASK-108-NEG-DIGEST", capability="engineering.file_read",
                                   payload={"path": "manifest.json"},
                                   verify={"expected_source_runtime": "Agent-Bridge",
                                           "expected_sha256": "f" * 64})
            details["neg_digest"] = r
            checks["incorrect_digest_refused"] = (not r["ok"]) and r["classification"] == "evidence_mismatch"
            checks["failed_task_not_accepted"] = store.get_task("TASK-108-NEG-DIGEST")["status"] != "completed"

            # 11. negative case: invalid task identity (never registered) and unexpected runtime
            r = orch.dispatch_task("TASK-108-NOT-REGISTERED", capability="engineering.file_read",
                                   payload={"path": "manifest.json"},
                                   verify={"expected_sha256": manifest_sha},
                                   idempotency_key="neg-unregistered")
            details["neg_unregistered_task"] = r
            checks["invalid_task_identity_classified"] = (
                (not r["ok"]) and r["classification"] == "invalid_task_identity")

            store.register_task(task_body("TASK-108-NEG-RUNTIME", "Unexpected runtime refused",
                                          {"path": "manifest.json"}, {}), session=session)
            r = orch.dispatch_task("TASK-108-NEG-RUNTIME", capability="engineering.file_read",
                                   payload={"path": "manifest.json"},
                                   verify={"expected_source_runtime": "Not-Agent-Bridge",
                                           "expected_sha256": manifest_sha})
            details["neg_runtime"] = r
            checks["unexpected_runtime_refused"] = (not r["ok"]) and r["classification"] == "unexpected_runtime"

            # 12. negative case: missing capability and unknown peer
            store.register_task(task_body("TASK-108-NEG-CAP", "Missing capability", {"path": "manifest.json"}, {}),
                                session=session)
            r = orch.dispatch_task("TASK-108-NEG-CAP", capability="engineering.shell_execute",
                                   payload={"cmd": "id"})
            checks["missing_capability_refused"] = (not r["ok"]) and r["classification"] == "missing_capability"
            store.register_task(task_body("TASK-108-NEG-PEER", "Unknown peer", {"path": "manifest.json"}, {}),
                                session=session)
            r = orch.dispatch_task("TASK-108-NEG-PEER", capability="engineering.file_read",
                                   payload={"path": "manifest.json"}, peer_id="node-does-not-exist")
            checks["unknown_peer_refused"] = (not r["ok"]) and r["classification"] == "unknown_peer"

            # 13. negative case: invalid authentication (raw request with wrong token -> 403)
            bad_req = urllib.request.Request(
                endb + "/task", method="POST",
                data=json.dumps(dict(wire, task_id="stage108-bad-auth", trust_token="wrong-token")).encode(),
                headers={"Content-Type": "application/json", "Authorization": "Bearer wrong-token"})
            try:
                urllib.request.urlopen(bad_req, timeout=5)
                auth_refused = False
            except urllib.error.HTTPError as exc:
                auth_refused = exc.code == 403
            checks["invalid_authentication_refused_403"] = auth_refused

            # 14. negative case: malformed response and timeout through a fake over real HTTP
            fake_malformed = FakePeer("malformed")
            fakes.append(fake_malformed)
            orch.register_peer(fake_malformed.endpoint, "ephemeral-fake-token", node_id="node-fake-malformed")
            store.register_task(task_body("TASK-108-NEG-MALFORMED", "Malformed response", {"path": "manifest.json"}, {}),
                                session=session)
            r = orch.dispatch_task("TASK-108-NEG-MALFORMED", capability="engineering.file_read",
                                   payload={"path": "manifest.json"}, peer_id="node-fake-malformed")
            checks["malformed_response_classified"] = (not r["ok"]) and r["classification"] == "malformed_response"

            fake_slow = FakePeer("slow")
            fakes.append(fake_slow)
            orch.register_peer(fake_slow.endpoint, "ephemeral-fake-token", node_id="node-fake-slow")
            store.register_task(task_body("TASK-108-NEG-TIMEOUT", "Runtime timeout", {"path": "manifest.json"}, {}),
                                session=session)
            r = orch.dispatch_task("TASK-108-NEG-TIMEOUT", capability="engineering.file_read",
                                   payload={"path": "manifest.json"}, peer_id="node-fake-slow", timeout=0.4)
            details["neg_timeout"] = r
            checks["timeout_classified"] = (not r["ok"]) and r["classification"] == "timeout"

            # 15. cancellation and expired lease
            store.register_task(task_body("TASK-108-NEG-CANCEL", "Cancellation", {"path": "manifest.json"}, {}),
                                session=session)
            store.acquire_lease("TASK-108-NEG-CANCEL", session=session, lease_seconds=60)
            c = orch.cancel_task("TASK-108-NEG-CANCEL", reason="qualification cancellation")
            checks["cancellation_effective"] = (
                c.get("ok") and store.get_task("TASK-108-NEG-CANCEL")["status"] == "cancelled")

            store.register_task(task_body("TASK-108-NEG-LEASE", "Expired lease", {"path": "manifest.json"}, {}),
                                session=session)
            store.acquire_lease("TASK-108-NEG-LEASE", session="interrupted-worker", lease_seconds=0.3)
            time.sleep(0.5)
            rec = orch.recover()
            checks["expired_lease_recovered"] = (
                any(x["task_id"] == "TASK-108-NEG-LEASE" for x in rec["expired_leases"])
                and store.get_task("TASK-108-NEG-LEASE")["status"] == "queued")

            # 16. interrupted partial execution -> recovery via same federation task id
            payload_reqs = {"path": "requirements.md"}
            payload_digest = _sha256_obj(payload_reqs)
            fed_reqs = "TASK-108-QUAL-002|engineering.file_read|%s" % payload_digest[:16]
            verify_reqs = {"expected_source_runtime": "Agent-Bridge",
                           "expected_protocol_version": "agent-bridge.v1",
                           "expected_bytes": reqs_bytes, "expected_sha256": reqs_sha,
                           "content_contains": ["STAGE108-ENGINEERING-READ"]}
            store.register_task(task_body("TASK-108-QUAL-002", "Worker restart and interrupted recovery",
                                          payload_reqs, verify_reqs), session=session)
            requests_file = Path(orch.requests_path)
            requests_data = json.loads(requests_file.read_text())
            requests_data["requests"]["TASK-108-QUAL-002"] = {
                "schema": "aetherius.federation-request/v1", "task_id": "TASK-108-QUAL-002",
                "idempotency_key": "TASK-108-QUAL-002", "correlation_id": "corr-interrupted",
                "federation_task_id": fed_reqs, "capability": "engineering.file_read",
                "payload": payload_reqs, "payload_sha256": payload_digest,
                "source_project": "Aetherius_One", "verify": verify_reqs,
                "state": "dispatched", "attempts": 1, "created_at": time.time(),
                "updated_at": time.time()}
            requests_file.write_text(json.dumps(requests_data))
            rec = orch.recover()
            checks["interrupted_execution_detected"] = "TASK-108-QUAL-002" in rec["interrupted_requests"]

            # 17. worker restart (node-b killed, Agent-Bridge restarted on a new ephemeral port)
            nb.terminate()
            nb.wait(timeout=5)
            ab_proc.terminate()
            ab_proc.wait(timeout=5)
            # unavailable peer while node-b is down
            store.register_task(task_body("TASK-108-NEG-PEERDOWN", "Unavailable peer", {"path": "manifest.json"}, {}),
                                session=session)
            r = orch.dispatch_task("TASK-108-NEG-PEERDOWN", capability="engineering.file_read",
                                   payload={"path": "manifest.json"}, peer_id="node-b",
                                   idempotency_key="TASK-108-NEG-PEERDOWN")
            details["neg_peer_down"] = r
            checks["unavailable_peer_classified"] = (not r["ok"]) and r["classification"] in ("peer_unavailable", "timeout")
            checks["task_survives_peer_failure_not_completed"] = (
                store.get_task("TASK-108-NEG-PEERDOWN")["status"] != "completed")

            # restart Agent-Bridge then node-b with the same persisted node state file
            ab_port2 = free_port()
            ab_proc2, ab_url2 = start_agent_bridge(ws, ab_token, ab_port2)
            procs.append(ab_proc2)
            nb2, portb2, endb2 = start_node(node_id="node-b", project="Ergynth", token=token_b,
                                            state_file=td / "b.json",
                                            capabilities="engineering.file_read,echo.upper",
                                            inv_log=inv_log, ab_url=ab_url2, ab_token=ab_token,
                                            ab_root=str(ws))
            procs.append(nb2)
            health_b = http_json(endb2 + "/health")
            checks["worker_restart_state_persisted"] = health_b.get("tasks", 0) >= 3
            desc_b2 = http_json(endb2 + "/discover")
            orch.register_peer(endb2, token_b, expect_project="Ergynth")
            checks["worker_reconnected"] = desc_b2.get("node_id") == "node-b"

            # 18. recovery following partial completion: same federation task id completes
            r = orch.dispatch_task("TASK-108-QUAL-002", capability="engineering.file_read",
                                   payload=payload_reqs, verify=verify_reqs)
            details["recovered_outcome"] = r
            checks["interrupted_task_recovered_completed"] = (
                r.get("ok") and r.get("federation_task_id") == fed_reqs
                and store.get_task("TASK-108-QUAL-002")["status"] == "completed")

            # 19. unavailable Agent-Bridge: node handler fails, task must not be accepted
            ab_proc2.terminate()
            ab_proc2.wait(timeout=5)
            store.register_task(task_body("TASK-108-NEG-ABDOWN", "Agent-Bridge unavailable",
                                          {"path": "manifest.json"}, {}), session=session)
            r = orch.dispatch_task("TASK-108-NEG-ABDOWN", capability="engineering.file_read",
                                   payload={"path": "manifest.json"}, peer_id="node-b")
            details["neg_ab_down"] = r
            checks["unavailable_agent_bridge_not_accepted"] = (
                (not r["ok"]) and store.get_task("TASK-108-NEG-ABDOWN")["status"] != "completed")

            # 20. local standalone node keeps working with peers failing
            local_node = http_json(enda + "/local", method="POST",
                                   body={"trust_token": token_a, "task_id": "stage108-local-a",
                                         "capability": "echo.upper", "payload": {"text": "local ok"}})
            checks["standalone_node_operates_during_peer_failures"] = (
                local_node.get("status") == "completed" and local_node.get("output") == "LOCAL OK")
            # unrelated local Aetherius ONE programme task still completes through the store
            store.register_task(task_body("TASK-108-QUAL-LOCAL", "Unrelated local programme task",
                                          {"path": "manifest.json"}, {}), session=session)
            store.acquire_lease("TASK-108-QUAL-LOCAL", session=session, lease_seconds=60)
            local_evidence = "sha256:" + hashlib.sha256(b"stage108-local-qualification-evidence").hexdigest()
            store.complete_task("TASK-108-QUAL-LOCAL", session=session, evidence_digest=local_evidence,
                                result_summary="local completion during federation failures")
            checks["unrelated_local_programme_task_completes"] = (
                store.get_task("TASK-108-QUAL-LOCAL")["status"] == "completed")

            # 21. evidence storage contains no ephemeral credential strings
            evidence_dir = Path(orch.evidence_dir)
            leaked = False
            for path in evidence_dir.glob("*.json"):
                text = path.read_text()
                if ab_token in text or token_a in text or token_b in text:
                    leaked = True
            checks["no_ephemeral_credentials_persisted"] = not leaked
            details["handler_invocations_engineering_file_read"] = count_invocations(inv_log, "engineering.file_read")
            details["requests_file_present"] = requests_file.is_file()
    finally:
        for fake in fakes:
            try:
                fake.stop()
            except Exception:
                pass
        for proc in procs:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    report = {"schema": "aetherius.stage108-live-orchestration-qualification/v1",
              "classification": "SAME_HOST_INDEPENDENT_PROCESSES_LIVE_PROGRAMME_CONTROL_TO_AGENT_BRIDGE",
              "protocol_versions": {"hive": FEDERATION_PROTOCOL, "agent_bridge": "agent-bridge.v1"},
              "checks": checks, "details": details, "ok": all(checks.values()),
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out = Path("stage108-orchestration-report.json")
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "failed_checks": sorted(k for k, v in checks.items() if not v),
                      "checks_total": len(checks)}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
