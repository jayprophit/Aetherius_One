"""Round 23 isolated-worker adapter contract tests (fail-closed; no genuine external execution).

These tests exercise adapter configuration/validation and dispatch wiring with injected test
callbacks only. They do not claim operational isolation; genuine isolation proof must come from an
owner-authorised real environment run.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, budgets, evidence, iface, projects, storage, tasks, workers, workspace
from harness.worker_adapters import (PROOF_SCHEMA, GitHubActionsAdapter, CrabboxAdapter,
                                     LocalContainerAdapter, adapter_capabilities, adapter_for,
                                     validate_isolation_proof, proof_core_digest)
from harness.workers import (AgentBridge, WorkerAuthorizationError, WorkerDisabled, WorkerStateError)
from harness.approvals import Approvals
from harness.budgets import BudgetService
from harness.tasks import TaskBoard
from harness.workspace import WorkspaceRegistry
from harness.worker_qualification import (QualificationController, QualificationStore,
                                          QualificationAuthorizationError, validate_operational_dispatch)

PID = "PROJ-ADAPTER-TEST"
import datetime
NOW = datetime.datetime(2026, 12, 20, 22, 30, tzinfo=datetime.timezone.utc).timestamp()

TRIGGER = "b" * 40

def valid_proof(**over):
    p = {"schema": PROOF_SCHEMA, "mechanism": "github-actions-container",
         "filesystem_confinement": True, "cross_project_isolation": True,
         "credential_absence": True, "network_restricted": True, "resource_limits": True,
         "process_termination": True, "cleanup_verified": True, "isolation_verified": True,
         "verified_at": "2026-12-20T22:00:00Z",
         "valid_from": "2026-12-20T22:00:00Z", "valid_until": "2026-12-21T22:00:00Z",
         "network_policy": "none", "simulated": False,
         "adapter_id": "github-actions-qualification", "worker_id": "github-actions-qualification-worker",
         "repository": "jayprophit/Pi-Agent", "source_revision": "rev-1",
         "trigger_commit": TRIGGER, "workflow_commit": TRIGGER,
         "workflow_file_blob_sha": "a" * 40,
         "workflow_ref": ".github/workflows/isolated-worker-qualification.yml",
         "workflow_run_id": "123456", "workflow_run_attempt": 1,
         "workflow_run_head_sha": TRIGGER,
         "container_image": "python:3.12-slim@sha256:" + "d" * 64,
         "container_image_digest": "sha256:" + "d" * 64,
         "runtime_config_digest": "sha256:" + "e" * 64,
         "probe_version": "iso-probe-1", "policy_version": "isolation-policy-1",
         "challenge_nonce": "nonce-0123456789abcdef", "verification_identity": "github-actions-probe",
         "claims": ["synthetic isolation checks"], "limitations": ["finite probe only"],
         "provider_evidence": {"provider": "github-actions", "run_id": "123456", "run_attempt": 1,
                               "artifact_id": "999", "artifact_digest": "sha256:" + "f" * 64,
                               "proof_file_sha256": "sha256:" + "0" * 64,
                               "workflow_blob_sha": "a" * 40, "head_sha": TRIGGER,
                               "workflow_ref": ".github/workflows/isolated-worker-qualification.yml",
                               "repository": "jayprophit/Pi-Agent",
                               "retrieved_at": "2026-12-20T22:01:00Z", "conclusion": "success"}}
    p.update(over)
    if "evidence_digest" not in over:
        p["evidence_digest"] = proof_core_digest(p)
    return p

def qualification_record(proof=None):
    return {"id": "QUAL-TEST", "state": "OPERATIONALLY_APPROVED",
            "operational_approval_id": "APR-TEST", "environment": "github-actions",
            "proof": proof or valid_proof()}

class TestAdapterContracts(unittest.TestCase):
    def test_isolation_proof_validation_rejects_simulated_and_incomplete(self):
        self.assertTrue(validate_isolation_proof(valid_proof(), now=NOW)["ok"])
        tampered = valid_proof(); tampered["cleanup_verified"] = False
        bads = [
            tampered,
            valid_proof(mechanism="simulated"),
            valid_proof(mechanism="github-actions-container", simulated=True),
            valid_proof(network_restricted=False),
            valid_proof(cleanup_verified=False),
            valid_proof(evidence_digest="not-a-digest"),
            valid_proof(network_policy="open"),
            valid_proof(isolation_verified=False),
            {"mechanism": "github-actions-container"},
        ]
        for bad in bads:
            self.assertFalse(validate_isolation_proof(bad, now=NOW)["ok"], bad)

    def test_github_actions_adapter_fails_closed_and_builds_safe_payload(self):
        a = GitHubActionsAdapter()
        pf = a.preflight()
        self.assertFalse(pf["available"])
        self.assertTrue(any("owner" in r for r in pf["reasons"]))
        with self.assertRaises(WorkerDisabled):
            a.dispatch({"id": "JOB-0001", "spec": {"project_id": PID}})
        payload = a.build_dispatch_payload({"id": "JOB-0001", "spec_digest": "sha256:" + "b" * 64,
                                            "spec": {"project_id": PID, "task_id": "TASK-0001",
                                                     "revision": "rev-1", "commands": ["true"]}})
        self.assertEqual(payload["ref"], "foundation-hardening")
        self.assertEqual(payload["inputs"]["job_id"], "JOB-0001")
        self.assertNotIn("token", json.dumps(payload).lower())
        self.assertNotIn("authorization", json.dumps(payload).lower())
        calls = []
        def fake_post(url, headers, body):
            calls.append((url, headers, body))
            return (204, {})
        qual = qualification_record()
        configured = GitHubActionsAdapter(
            token_provider=lambda: "test-token-not-real", http_post=fake_post, clock=lambda: NOW,
            owner_approved_ref="jayprophit/Pi-Agent@foundation-hardening@.github/workflows/isolated-worker.yml")
        self.assertTrue(configured.preflight(qualification=qual)["available"])
        res = configured.dispatch({"id": "JOB-0001", "spec_digest": "sha256:" + "b" * 64,
                                   "spec": {"project_id": PID}}, {"project_id": PID}, qualification=qual)
        self.assertTrue(res["dispatched"])
        self.assertEqual(len(calls), 1)
        self.assertIn("/actions/workflows/isolated-worker.yml/dispatches", calls[0][0])
        self.assertEqual(calls[0][1]["Authorization"], "Bearer test-token-not-real")
        # Caller booleans/self-declared proof without authoritative qualification record refused.
        noqual = GitHubActionsAdapter(
            token_provider=lambda: "test-token-not-real", http_post=fake_post,
            owner_approved_ref="jayprophit/Pi-Agent@foundation-hardening@.github/workflows/isolated-worker.yml",
            authorised_isolated_environment=True, isolation_proof=valid_proof(),
            owner_authorisation={"by": "owner"})
        self.assertFalse(noqual.preflight()["available"])
        sim = GitHubActionsAdapter(
            token_provider=lambda: "test-token-not-real", http_post=fake_post,
            owner_approved_ref="jayprophit/Pi-Agent@foundation-hardening@.github/workflows/isolated-worker.yml")
        self.assertFalse(sim.preflight(qualification=qualification_record(valid_proof(simulated=True)))["available"])

    def test_crabbox_and_local_container_adapters_fail_closed_on_ipad(self):
        cr = CrabboxAdapter()
        self.assertFalse(cr.preflight()["available"])
        self.assertTrue(any("Crabbox broker is not configured" in r for r in cr.preflight()["reasons"]))
        with self.assertRaises(WorkerDisabled):
            cr.dispatch({"id": "JOB-0001", "spec": {}})
        loc = LocalContainerAdapter(runtime="definitely-no-such-container-runtime")
        self.assertFalse(loc.preflight()["available"])
        with self.assertRaises(WorkerDisabled):
            loc.dispatch({"id": "JOB-0001", "spec": {}})
        caps = adapter_capabilities()
        self.assertFalse(caps["any_operational_adapter"])
        for k in ("github-actions", "crabbox", "local-container"):
            self.assertFalse(caps[k]["available"])
            self.assertFalse(caps[k]["operational_isolation_demonstrated"])
        with self.assertRaises(workers.WorkerError):
            adapter_for("unknown-env")
        r = iface.dispatch({"op": "worker.adapters", "args": {}}, workspace=tempfile.mkdtemp())
        self.assertTrue(r["ok"], r.get("error"))
        self.assertFalse(r["result"]["adapters"]["any_operational_adapter"])


    def test_general_worker_adapter_inputs_match_workflow_contract(self):
        a = GitHubActionsAdapter()
        payload = a.build_dispatch_payload({"id": "JOB-0001", "spec_digest": "sha256:" + "b" * 64,
                                            "spec": {"project_id": PID, "task_id": "TASK-0001",
                                                     "workflow_id": None, "revision": "rev-1"}})
        wf = open(os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
                               ".github/workflows/isolated-worker.yml"), encoding="utf-8").read()
        for key in payload["inputs"]:
            self.assertIn("      %s:" % key, wf, key)
        self.assertEqual(set(payload["inputs"]),
                         {"job_id", "spec_digest", "project_id", "task_id", "workflow_id", "revision", "job_spec_b64"})

    def _operational_qual(self, st, revision):
        import hashlib, json as _json
        from harness import worker_qualification as wq
        from harness.worker_adapters import proof_core_digest as pcd
        ctl = QualificationController(st, approvals=Approvals(st), provider_verifier=lambda pe: dict(pe), now=NOW)
        class T:
            def preflight(self, rec): return {"available": True, "reasons": []}
            def dispatch_qualification(self, rec): return {"dispatched": True}
        ctl.transport = T()
        cfg = {"repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
               "workflow": ".github/workflows/isolated-worker-qualification.yml",
               "operational_workflow": ".github/workflows/isolated-worker.yml",
               "workflow_file_blob_sha": "a" * 40,
               "container_image": wq.FIXED_CONTAINER_IMAGE,
               "container_image_digest": wq.FIXED_CONTAINER_IMAGE_DIGEST,
               "runtime_config_digest": wq.FIXED_RUNTIME_CONFIG_DIGEST,
               "network_policy": "none", "probe_version": wq.FIXED_PROBE_VERSION,
               "policy_version": wq.FIXED_POLICY_VERSION, "source_revision": revision}
        rec = ctl.configure_candidate("github-actions", cfg, actor="owner")
        areq = ctl.request_authorisation(rec["id"], agent="owner", ttl_seconds=60)
        ctl._aps().decide(areq["id"], "owner", True)
        ctl.authorise(rec["id"], areq["id"], agent="owner")
        ctl.dispatch_qualification(rec["id"], actor="owner")
        pe = {"provider": "github-actions", "run_id": "123456", "run_attempt": 1, "artifact_id": "999",
              "artifact_digest": "sha256:" + "f" * 64, "proof_file_sha256": "sha256:" + "0" * 64,
              "workflow_blob_sha": "a" * 40, "retrieved_at": "2026-12-20T22:01:00Z",
              "conclusion": "success", "repository": "jayprophit/Pi-Agent",
              "workflow_ref": ".github/workflows/isolated-worker-qualification.yml",
              "head_sha": TRIGGER}
        proof = {"schema": PROOF_SCHEMA, "mechanism": "github-actions-container",
                 "qualification_id": rec["id"], "adapter_id": "github-actions-qualification",
                 "worker_id": "github-actions-qualification-worker",
                 "repository": "jayprophit/Pi-Agent", "source_revision": revision,
                 "trigger_commit": TRIGGER, "workflow_commit": TRIGGER,
                 "workflow_file_blob_sha": "a" * 40,
                 "workflow_ref": ".github/workflows/isolated-worker-qualification.yml",
                 "workflow_run_id": "123456", "workflow_run_attempt": 1,
                 "workflow_run_head_sha": TRIGGER,
                 "container_image": wq.FIXED_CONTAINER_IMAGE,
                 "container_image_digest": wq.FIXED_CONTAINER_IMAGE_DIGEST,
                 "runtime_config_digest": wq.FIXED_RUNTIME_CONFIG_DIGEST,
                 "probe_version": wq.FIXED_PROBE_VERSION, "policy_version": wq.FIXED_POLICY_VERSION,
                 "challenge_nonce": rec["challenge_nonce"], "verification_identity": "github-actions-probe",
                 "verified_at": "2026-12-20T22:15:00Z", "valid_from": "2026-12-20T22:15:00Z",
                 "valid_until": "2026-12-21T22:00:00Z", "network_policy": "none", "simulated": False,
                 "isolation_verified": True, "filesystem_confinement": True, "cross_project_isolation": True,
                 "credential_absence": True, "network_restricted": True, "resource_limits": True,
                 "process_termination": True, "cleanup_verified": True,
                 "claims": ["synthetic isolation checks"], "limitations": ["finite probe only"]}
        proof["evidence_digest"] = pcd(proof)
        pb = _json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
        pe["proof_file_sha256"] = "sha256:" + hashlib.sha256(pb).hexdigest()
        ctl.ingest_proof(rec["id"], proof, pe, pb, pe["artifact_digest"], actor="owner")
        ctl.record_independent_verification(rec["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64, actor="owner")
        oreq = ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60)
        ctl._aps().decide(oreq["id"], "owner", True)
        ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        return rec["id"]

    def test_bridge_dispatch_requires_valid_proof_and_owner_authorisation(self):
        tmp = tempfile.TemporaryDirectory(); ws = tmp.name; st = os.path.join(ws, ".harness-state")
        os.makedirs(st, exist_ok=True)
        projects.ProjectRegistry(st).register({"id": PID, "name": "adapter test", "repo": None,
                                               "access_mode": "local-synthetic", "pending_verification": False})
        board = TaskBoard(st); t = board.create("adapter task", acceptance=["ok"])
        budget = BudgetService(st); aps = Approvals(st)
        bridge = AgentBridge(ws, st, budget=budget, approvals=aps, clock=lambda: NOW)
        rev = "sha256:" + "c" * 64
        job = bridge.submit_job(PID, task_id=t["id"], revision=rev, commands=["true"],
                                acceptance=["ok"], client_key="adapter-job")
        with self.assertRaises(WorkerDisabled):
            bridge.dispatch_job(job["id"])
        # Caller booleans/self-declared proof cannot substitute for authoritative qualification.
        class FakeAdapter:
            kind = "github-actions"; environment = "github-actions"
            adapter_id = "github-actions-qualification"; worker_id = "github-actions-qualification-worker"
            authorised_isolated_environment = True; isolation_proof = valid_proof()
            owner_authorisation = {"by": "owner"}; lease_seconds = 60
            def dispatch(self, j, s, qualification=None): raise AssertionError("must not dispatch")
        with self.assertRaises(QualificationAuthorizationError):
            bridge.dispatch_job(job["id"], adapter=FakeAdapter())
        qid = self._operational_qual(st, rev)
        calls = []
        def fake_post(url, headers, body):
            calls.append(body); return (204, {})
        adapter = GitHubActionsAdapter(
            token_provider=lambda: "test-token-not-real", http_post=fake_post,
            owner_approved_ref="jayprophit/Pi-Agent@foundation-hardening@.github/workflows/isolated-worker.yml", clock=lambda: NOW)
        out = bridge.dispatch_job(job["id"], adapter=adapter, qualification_id=qid)
        self.assertEqual(out["job"]["status"], "leased")
        self.assertEqual(out["qualification_id"], qid)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(WorkerStateError):
            bridge.dispatch_job(job["id"], adapter=adapter, qualification_id=qid)  # duplicate dispatch rejected

if __name__ == "__main__":
    unittest.main()
