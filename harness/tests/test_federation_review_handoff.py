"""Read-only local evidence export, no network or independent acceptance."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from harness.federation_orchestration import FederationOrchestrator, OrchestrationError, FEDERATION_PROTOCOL
from harness.programme_control import ProgrammeControlStore
from harness.tests.test_federation_orchestration import make_task

CONTENT = "private fixture café\n"
SHA = hashlib.sha256(CONTENT.encode()).hexdigest()
FIELDS = {"schema", "task_id", "federation_task_id", "capability", "destination_node",
          "destination_runtime", "result_runtime", "result_protocol_version", "evidence_digest",
          "result_sha256", "result_bytes", "scope", "handoff_digest"}

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

class FakeClient:
    def __init__(self):
        self.calls = 0

    def discover(self, endpoint, **kw):
        self.calls += 1
        return {"protocol_version": FEDERATION_PROTOCOL, "node_id": "node-b",
                "project_id": "Ergynth", "capabilities": ["engineering.file_read"]}

    def delegate(self, endpoint, request, **kw):
        self.calls += 1
        return {"task_id": request["task_id"], "status": "completed", "node_id": "node-b",
                "project_id": "Ergynth", "output": {"ok": True, "source_runtime": "Agent-Bridge",
                "protocol_version": "agent-bridge.v1", "path": "manifest.json",
                "content": CONTENT, "bytes": len(CONTENT.encode()), "sha256": SHA}}

class FederationReviewHandoffTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.store = ProgrammeControlStore(self.td.name)
        self.client = FakeClient()
        self.orch = FederationOrchestrator(self.store, "local", client=self.client, clock=lambda: 1000.0)
        self.task = "TASK-REVIEW-HANDOFF"
        self.store.register_task(make_task(self.task), session="local")
        self.orch.register_peer("http://fixture.invalid", "private-token")
        self.verify = {"expected_bytes": len(CONTENT.encode()), "expected_sha256": SHA}
        self.result = self.orch.dispatch_task(self.task, capability="engineering.file_read",
                                             payload={"path": "manifest.json"}, verify=self.verify)
        self.assertTrue(self.result["ok"])
        self.ev = Path(self.orch._evidence_path(self.task))

    def test_exact_read_only_handoff(self):
        calls = self.client.calls
        before = {str(p): p.read_bytes() for p in Path(self.td.name).rglob("*.json")}
        handoff = self.orch.export_review_handoff(self.task)
        self.assertEqual(set(handoff), FIELDS)
        self.assertEqual(handoff["schema"], "aetherius.federation-review-handoff/v1")
        self.assertEqual(handoff["scope"], "verified-local-file-read-not-independent-acceptance")
        self.assertEqual(handoff["result_sha256"], SHA)
        self.assertEqual(handoff["result_bytes"], len(CONTENT.encode()))
        self.assertEqual(handoff["evidence_digest"], self.result["evidence_digest"])
        self.assertEqual(handoff["federation_task_id"], self.result["federation_task_id"])
        self.assertEqual(handoff["handoff_digest"], "sha256:"+hashlib.sha256(canonical(
            {k:v for k,v in handoff.items() if k!="handoff_digest"})).hexdigest())
        serialized = json.dumps(handoff)
        for forbidden in (CONTENT, "manifest.json", "private-token", "fixture.invalid"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(self.client.calls, calls)
        self.assertEqual(before, {str(p): p.read_bytes() for p in Path(self.td.name).rglob("*.json")})

    def test_reject_stale_or_tampered_evidence(self):
        raw = json.loads(self.ev.read_text())
        raw["result"]["content"] = "tampered"
        self.ev.write_text(json.dumps(raw))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)
        # An attacker may rehash the file, but not the authoritative completion.
        raw["evidence_digest"] = "sha256:"+hashlib.sha256(canonical({k:v for k,v in raw.items() if k!="evidence_digest"})).hexdigest()
        self.ev.write_text(json.dumps(raw))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)

    def test_duplicate_json_and_missing_or_uncompleted_task_rejected(self):
        raw = self.ev.read_text()
        self.ev.write_text(raw.replace('"task_id":', '"task_id":"duplicate","task_id":', 1))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)
        pending = "TASK-PENDING"
        self.store.register_task(make_task(pending), session="local")
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(pending)
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff("../malicious")

    def test_duplicate_authoritative_json_refused(self):
        state = Path(self.store.state_path)
        raw = state.read_text()
        state.write_text(raw.replace('"revision":', '"revision":0,"revision":', 1))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)

    def test_duplicate_request_json_refused(self):
        req = Path(self.orch.requests_path)
        raw = req.read_text()
        req.write_text(raw.replace('"state":', '"state":"failed","state":', 1))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)

    def test_self_consistent_but_wrong_result_metadata_refused(self):
        # Rebind a fixture's stored evidence AND authoritative completion to
        # demonstrate that a digest alone cannot bless invalid bytes/type/runtime.
        state_path = Path(self.store.state_path)
        request_path = Path(self.orch.requests_path)
        saved = json.loads(self.ev.read_text())
        state = json.loads(state_path.read_text())
        requests = json.loads(request_path.read_text())
        for change in ({"bytes": True}, {"bytes": 999}, {"sha256": "a"*64},
                       {"source_runtime":"bad"}, {"protocol_version":"bad"}, {"ok": "true"}):
            raw = json.loads(json.dumps(saved))
            raw["result"].update(change)
            digest = "sha256:"+hashlib.sha256(canonical({k:v for k,v in raw.items() if k!="evidence_digest"})).hexdigest()
            raw["evidence_digest"] = digest
            self.ev.write_text(json.dumps(raw))
            state["tasks"][self.task]["body"]["completion"]["evidence_digest"] = digest
            state_path.write_text(json.dumps(state))
            requests["requests"][self.task]["evidence_digest"] = digest
            request_path.write_text(json.dumps(requests))
            with self.subTest(change=change), self.assertRaises(OrchestrationError):
                self.orch.export_review_handoff(self.task)

    def test_stale_request_identity_and_wrong_current_status_refused(self):
        req = Path(self.orch.requests_path)
        raw = json.loads(req.read_text())
        raw["requests"][self.task]["peer_id"] = "other-node"
        req.write_text(json.dumps(raw))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)
        raw["requests"][self.task]["peer_id"] = "node-b"
        req.write_text(json.dumps(raw))
        state = Path(self.store.state_path)
        stored = json.loads(state.read_text())
        stored["tasks"][self.task]["body"]["status"] = "blocked"
        state.write_text(json.dumps(stored))
        with self.assertRaises(OrchestrationError):
            self.orch.export_review_handoff(self.task)
