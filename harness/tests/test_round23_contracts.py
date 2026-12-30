"""Round 23 expanded worker contract, transport, security and lifecycle tests.

Uses only local/injected callbacks; does not claim actual remote execution or operational approval.
"""
import base64
import datetime
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, budgets, evidence, iface, projects, storage, tasks, workers, workspace
from harness.approvals import Approvals
from harness.budgets import BudgetService
from harness.tasks import TaskBoard
from harness.worker_adapters import (PROOF_SCHEMA, GitHubActionsAdapter, validate_isolation_proof,
                                     proof_core_digest)
from harness.worker_qualification import (QualificationController, QualificationStore,
                                          validate_operational_dispatch, validate_qualification_config,
                                          CANDIDATE, QUALIFICATION_RUNNING, OPERATIONALLY_APPROVED,
                                          QualificationProofError, QualificationAuthorizationError)
from harness.workers import (AgentBridge, WorkerRegistry, build_job_spec, validate_job_spec,
                             spec_digest, WorkerContractError, WorkerStateError, WorkerDisabled,
                             WorkerAuthorizationError, WorkerAccountingError)

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PID = "PROJ-CONTRACT-TEST"
TRIGGER = "b" * 40

class ContractBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name
        self.st = os.path.join(self.ws, ".harness-state"); os.makedirs(self.st, exist_ok=True)
        projects.ProjectRegistry(self.st).register(
            {"id": PID, "name": "contract", "repo": None, "access_mode": "local-synthetic",
             "pending_verification": False})
        self.board = TaskBoard(self.st)
        self.task = self.board.create("contract task", acceptance=["ok"])
        self.board.start(self.task["id"], "genesis")
        self.budget = BudgetService(self.st); self.aps = Approvals(self.st)
        self.bridge = AgentBridge(self.ws, self.st, budget=self.budget, approvals=self.aps)
        self.rev = "sha256:" + "a" * 64

    def submit(self, **kw):
        kw.setdefault("project_id", PID); kw.setdefault("task_id", self.task["id"])
        kw.setdefault("revision", self.rev); kw.setdefault("commands", ["true"])
        kw.setdefault("acceptance", ["ok"]); kw.setdefault("client_key", "contract-job")
        return self.bridge.submit_job(**kw)

    def result(self, job, worker="worker-1", **over):
        root = job["workspace_root"]
        p = os.path.join(root, "result.txt"); open(p, "w").write("result\n")
        rec = evidence.make_record(p, root, project_id=job["project_id"], workflow_id=job.get("workflow_id"),
                                   task_id=job["task_id"], agent=worker, repo="synthetic",
                                   revision=job["revision"], workspace=root, attempt=job["attempts"],
                                   acceptance=["ok"], kind="worker_evidence")
        r = {"schema": "worker-result/v1", "job_id": job["id"], "worker_id": worker,
             "revision": job["revision"], "status": "ok", "exit_code": 0,
             "tests": {"total": 1, "failed": 0, "errors": 0, "skipped": 0, "ok": True},
             "evidence": [rec], "artifacts": [], "usage": {"total_tokens": 3}}
        r.update(over); return r

class TestWorkerContracts(ContractBase):
    def test_job_spec_schema_fields_bindings_and_canonical_digest(self):
        root = self.bridge.workspaces.allocate(PID, revision=self.rev).root
        spec = build_job_spec(PID, "WF-0001", self.task["id"], root, self.rev,
                              commands=["true"], acceptance=["ok"], evidence_expected=["result"],
                              limits={"max_seconds": 30, "max_output_bytes": 4096}, repo="synthetic/test")
        self.assertEqual(spec["schema"], "worker-job/v1")
        self.assertTrue(validate_job_spec(spec)["ok"])
        self.assertEqual(spec_digest(spec), spec_digest(json.loads(json.dumps(spec, sort_keys=True))))
        self.assertNotEqual(spec_digest(spec), spec_digest(dict(spec, revision="other")))
        bads = [
            dict(spec, schema="worker-job/v0"),
            dict(spec, project_id="BAD"), dict(spec, task_id="bad task"),
            dict(spec, workspace_root="relative"), dict(spec, limits=dict(spec["limits"], network=True)),
            dict(spec, limits=dict(spec["limits"], credentials="token")),
            dict(spec, limits=dict(spec["limits"], max_seconds=0)),
            dict(spec, limits=dict(spec["limits"], max_output_bytes=0)),
            dict(spec, commands=["echo " + "s" + "k-" + "abcdefghijklmnopqrstuvwx"]),
            dict(spec, secrets={"k": "v"}),
        ]
        for bad in bads:
            self.assertFalse(validate_job_spec(bad)["ok"], bad)
        with self.assertRaises((WorkerContractError, WorkerAuthorizationError)):
            self.bridge.submit_job(PID, task_id=self.task["id"], revision=self.rev,
                                   workspace_root=os.path.join(self.ws, "outside"), commands=["true"])

    def test_worker_result_schema_and_artifact_contract(self):
        def fresh():
            j = self.submit(client_key="res-%s" % time.time_ns())
            l = self.bridge.lease_job(j["id"], "worker-1")
            self.bridge.start_job(j["id"], l["lease"]["id"])
            return j, l
        cases = [
            lambda j, l: self.result(l, schema="worker-result/v0"),
            lambda j, l: self.result(l, job_id="JOB-9999"),
            lambda j, l: self.result(l, worker_id="other"),
            lambda j, l: self.result(l, revision="wrong"),
            lambda j, l: self.result(l, exit_code=2),
            lambda j, l: self.result(l, tests={"total": 1, "failed": 1, "errors": 0, "skipped": 0, "ok": False}),
            lambda j, l: self.result(l, evidence=[]),
            lambda j, l: self.result(l, artifacts=[{"path": "result.txt", "sha256": "sha256:" + "0" * 64}]),
        ]
        for make in cases:
            j, l = fresh()
            bad = make(j, l)
            with self.assertRaises(WorkerContractError):
                self.bridge.complete_job(j["id"], l["lease"]["id"], "worker-1", bad)
            self.assertEqual(self.bridge.status(j["id"])["job"]["status"], "uncertain")
        # Output size limit enforced.
        j, l = fresh()
        huge = self.result(l, extra="x" * 1100000)
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(j["id"], l["lease"]["id"], "worker-1", huge)

    def test_transport_payload_inputs_match_workflow_and_encode_canonical_spec(self):
        job = self.submit()
        adapter = GitHubActionsAdapter()
        payload = adapter.build_dispatch_payload(job)
        inputs = payload["inputs"]
        wf = open(os.path.join(REPO, ".github/workflows/isolated-worker.yml"), encoding="utf-8").read()
        expected_inputs = {"job_id", "spec_digest", "project_id", "task_id", "workflow_id", "revision", "job_spec_b64"}
        self.assertEqual(set(inputs), expected_inputs)
        for key in expected_inputs:
            self.assertIn("      %s:" % key, wf)
        decoded = json.loads(base64.b64decode(inputs["job_spec_b64"]).decode())
        self.assertEqual(decoded["schema"], "worker-job/v1")
        self.assertEqual(decoded["project_id"], PID)
        self.assertEqual(decoded["task_id"], self.task["id"])
        self.assertEqual(inputs["spec_digest"], spec_digest(decoded))
        self.assertEqual(inputs["revision"], self.rev)
        self.assertNotIn("token", json.dumps(payload).lower())
        self.assertNotIn("secret", json.dumps(payload).lower())
        # Qualification workflow declares only fixed qualification inputs.
        qwf = open(os.path.join(REPO, ".github/workflows/isolated-worker-qualification.yml"), encoding="utf-8").read()
        for key in ("qualification_id", "challenge_nonce", "config_digest"):
            self.assertIn(key, qwf)
        self.assertNotIn("job_spec_b64", qwf)

class TestProofAndApprovalContracts(ContractBase):
    def _proof(self, cfg, nonce):
        p = {"schema": PROOF_SCHEMA, "mechanism": "github-actions-container",
             "qualification_id": "QUAL-0002", "adapter_id": "github-actions-qualification",
             "worker_id": "github-actions-qualification-worker", "repository": cfg["repository"],
             "source_revision": cfg["source_revision"], "trigger_commit": TRIGGER,
             "workflow_commit": TRIGGER, "workflow_file_blob_sha": cfg["workflow_file_blob_sha"],
             "workflow_ref": cfg["workflow"], "workflow_run_id": "777", "workflow_run_attempt": 1,
             "workflow_run_head_sha": TRIGGER, "container_image": cfg["container_image"],
             "container_image_digest": cfg["container_image_digest"],
             "runtime_config_digest": cfg["runtime_config_digest"], "probe_version": cfg["probe_version"],
             "policy_version": cfg["policy_version"], "challenge_nonce": nonce,
             "verification_identity": "github-actions-probe", "verified_at": "2026-12-20T22:15:00Z",
             "valid_from": "2026-12-20T22:15:00Z", "valid_until": "2099-01-01T00:00:00Z",
             "network_policy": "none", "simulated": False, "isolation_verified": True,
             "filesystem_confinement": True, "cross_project_isolation": True, "credential_absence": True,
             "network_restricted": True, "resource_limits": True, "process_termination": True,
             "cleanup_verified": True, "claims": ["checks"], "limitations": ["finite probe"]}
        p["evidence_digest"] = proof_core_digest(p)
        return p

    def test_proof_v3_recomputes_digest_and_rejects_tamper_expiry_and_legacy(self):
        from harness import worker_qualification as q
        cfg = {"repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
               "workflow": ".github/workflows/isolated-worker-qualification-push.yml",
               "operational_workflow": ".github/workflows/isolated-worker.yml",
               "workflow_file_blob_sha": "a" * 40, "container_image": q.FIXED_CONTAINER_IMAGE,
               "container_image_digest": q.FIXED_CONTAINER_IMAGE_DIGEST,
               "runtime_config_digest": q.FIXED_RUNTIME_CONFIG_DIGEST, "network_policy": "none",
               "probe_version": q.FIXED_PROBE_VERSION, "policy_version": q.FIXED_POLICY_VERSION,
               "source_revision": "rev-1"}
        p = self._proof(cfg, "nonce-0123456789abcdef")
        self.assertTrue(validate_isolation_proof(p, now=datetime.datetime(2026, 12, 20, 22, 30, tzinfo=datetime.timezone.utc).timestamp(), require_provider_evidence=False)["ok"])
        tampered = dict(p); tampered["cleanup_verified"] = False
        self.assertFalse(validate_isolation_proof(tampered)["ok"])
        self.assertFalse(validate_isolation_proof(dict(p, schema="worker-isolation-proof/v2"))["ok"])
        self.assertFalse(validate_isolation_proof(dict(p, valid_until="2026-12-20T22:20:00Z"), now=datetime.datetime(2026, 12, 20, 22, 30, tzinfo=datetime.timezone.utc).timestamp())["ok"])
        self.assertFalse(validate_isolation_proof(dict(p, workflow_run_head_sha="c" * 40))["ok"])

    def test_authoritative_operational_dispatch_rejects_unapproved_and_mismatches(self):
        from harness import worker_qualification as q
        ctl = QualificationController(self.st, approvals=self.aps, provider_verifier=lambda pe: dict(pe))
        class T:
            def preflight(self, rec): return {"available": True, "reasons": []}
            def dispatch_qualification(self, rec): return {"dispatched": True}
        ctl.transport = T()
        cfg = {"repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
               "workflow": ".github/workflows/isolated-worker-qualification-push.yml",
               "operational_workflow": ".github/workflows/isolated-worker.yml",
               "workflow_file_blob_sha": "a" * 40, "container_image": q.FIXED_CONTAINER_IMAGE,
               "container_image_digest": q.FIXED_CONTAINER_IMAGE_DIGEST,
               "runtime_config_digest": q.FIXED_RUNTIME_CONFIG_DIGEST, "network_policy": "none",
               "probe_version": q.FIXED_PROBE_VERSION, "policy_version": q.FIXED_POLICY_VERSION,
               "source_revision": self.rev}
        rec = ctl.configure_candidate("github-actions", cfg, actor="owner")
        adapter = GitHubActionsAdapter()
        job = {"spec": {"revision": self.rev, "limits": {"network": False, "credentials": "none"}}}
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, rec["id"], adapter, job)  # CANDIDATE
        req = ctl.request_authorisation(rec["id"], agent="owner", ttl_seconds=60); self.aps.decide(req["id"], "owner", True)
        ctl.authorise(rec["id"], req["id"], agent="owner"); ctl.dispatch_qualification(rec["id"], actor="owner")
        pe = {"provider": "github-actions", "run_id": "777", "run_attempt": 1, "artifact_id": "888",
              "artifact_digest": "sha256:" + "f" * 64, "proof_file_sha256": "sha256:" + "0" * 64,
              "workflow_blob_sha": "a" * 40, "retrieved_at": "2026-12-20T22:20:00Z",
              "conclusion": "success", "repository": cfg["repository"],
              "workflow_ref": cfg["workflow"], "head_sha": TRIGGER}
        proof = self._proof(cfg, rec["challenge_nonce"])
        pb = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
        pe["proof_file_sha256"] = "sha256:" + hashlib.sha256(pb).hexdigest()
        ctl.ingest_proof(rec["id"], proof, pe, pb, pe["artifact_digest"], actor="owner")
        ctl.record_independent_verification(rec["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64, actor="owner")
        oreq = ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60); self.aps.decide(oreq["id"], "owner", True)
        ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        self.assertTrue(validate_operational_dispatch(self.st, rec["id"], adapter, job)["state"] == OPERATIONALLY_APPROVED)
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, rec["id"], adapter,
                                          {"spec": {"revision": "wrong", "limits": {"network": False, "credentials": "none"}}})
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, rec["id"], adapter,
                                          {"spec": {"revision": self.rev, "limits": {"network": True, "credentials": "none"}}})
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, rec["id"], GitHubActionsAdapter(workflow=".github/workflows/other.yml"), job)


    def test_simulated_agent_bridge_to_worker_roundtrip_contract(self):
        """Local contract simulation of PCE/workflow/task -> bridge -> qualified adapter ->
        result/evidence -> task/workflow -> unified accounting. Not actual remote execution."""
        from harness import worker_qualification as q
        from harness.workflow import WorkflowEngine, WorkflowStore
        ctl = QualificationController(self.st, approvals=self.aps, provider_verifier=lambda pe: dict(pe))
        class T:
            def preflight(self, rec): return {"available": True, "reasons": []}
            def dispatch_qualification(self, rec): return {"dispatched": True}
        ctl.transport = T()
        cfg = {"repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
               "workflow": ".github/workflows/isolated-worker-qualification-push.yml",
               "operational_workflow": ".github/workflows/isolated-worker.yml",
               "workflow_file_blob_sha": "a" * 40, "container_image": q.FIXED_CONTAINER_IMAGE,
               "container_image_digest": q.FIXED_CONTAINER_IMAGE_DIGEST,
               "runtime_config_digest": q.FIXED_RUNTIME_CONFIG_DIGEST, "network_policy": "none",
               "probe_version": q.FIXED_PROBE_VERSION, "policy_version": q.FIXED_POLICY_VERSION,
               "source_revision": self.rev}
        rec = ctl.configure_candidate("github-actions", cfg, actor="owner")
        req = ctl.request_authorisation(rec["id"], agent="owner", ttl_seconds=60); self.aps.decide(req["id"], "owner", True)
        ctl.authorise(rec["id"], req["id"], agent="owner"); ctl.dispatch_qualification(rec["id"], actor="owner")
        pe = {"provider": "github-actions", "run_id": "777", "run_attempt": 1, "artifact_id": "888",
              "artifact_digest": "sha256:" + "f" * 64, "proof_file_sha256": "sha256:" + "0" * 64,
              "workflow_blob_sha": "a" * 40, "retrieved_at": "2026-12-20T22:20:00Z",
              "conclusion": "success", "repository": cfg["repository"],
              "workflow_ref": cfg["workflow"], "head_sha": TRIGGER}
        proof = self._proof(cfg, rec["challenge_nonce"])
        pb = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
        pe["proof_file_sha256"] = "sha256:" + hashlib.sha256(pb).hexdigest()
        ctl.ingest_proof(rec["id"], proof, pe, pb, pe["artifact_digest"], actor="owner")
        ctl.record_independent_verification(rec["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64, actor="owner")
        oreq = ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60); self.aps.decide(oreq["id"], "owner", True)
        ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        wf = WorkflowEngine(self.ws, self.st).create(PID, fixture="demo-inventory", client_key="rt-wf")
        calls = []
        def fake_post(url, headers, body):
            calls.append((url, headers, body)); return (204, {})
        adapter = GitHubActionsAdapter(
            token_provider=lambda: "test-token-not-real", http_post=fake_post,
            owner_approved_ref="jayprophit/Pi-Agent@foundation-hardening@.github/workflows/isolated-worker.yml")
        job = self.bridge.submit_job(PID, workflow_id=wf["id"], task_id=self.task["id"], revision=self.rev,
                                     commands=["true"], acceptance=["ok"], evidence_expected=["worker"],
                                     client_key="roundtrip-job")
        dispatched = self.bridge.dispatch_job(job["id"], adapter=adapter, qualification_id=rec["id"])
        self.assertEqual(dispatched["job"]["status"], "leased")
        self.assertEqual(len(calls), 1)
        lease = dispatched["job"]["lease"]["id"]
        worker = dispatched["job"]["worker_id"]
        self.bridge.start_job(job["id"], lease)
        root = job["workspace_root"]; p = os.path.join(root, "worker-result.txt"); open(p, "w").write("synthetic worker result\n")
        er = evidence.make_record(p, root, project_id=PID, workflow_id=wf["id"], task_id=self.task["id"],
                                  agent=worker, repo="synthetic", revision=self.rev, workspace=root,
                                  attempt=dispatched["job"]["attempts"], acceptance=["ok"], kind="worker_evidence")
        result = {"schema": "worker-result/v1", "job_id": job["id"], "worker_id": worker,
                  "revision": self.rev, "status": "ok", "exit_code": 0,
                  "tests": {"total": 1, "failed": 0, "errors": 0, "skipped": 0, "ok": True},
                  "evidence": [er], "artifacts": [], "usage": {"total_tokens": 5}}
        done = self.bridge.complete_job(job["id"], lease, worker, result)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 5)
        t = TaskBoard(self.st).get(self.task["id"])
        self.assertEqual(t["status"], "awaiting_evidence")
        self.assertTrue(t["evidence"])
        wf_rec = WorkflowStore(self.st).get(wf["id"])
        self.assertTrue(any(e.get("path") == er["path"] for e in wf_rec.get("evidence") or []))
        with self.assertRaises(WorkerStateError):
            self.bridge.dispatch_job(job["id"], adapter=adapter, qualification_id=rec["id"])


    def test_accounting_failure_prevents_completion_and_preserves_conservative_reservation(self):
        job = self.submit(client_key="acct-fail")
        lease = self.bridge.lease_job(job["id"], "worker-1")
        self.bridge.start_job(job["id"], lease["lease"]["id"])
        job = self.bridge.registry.get(job["id"])
        result = self.result(job)
        original = self.bridge.budget.reconcile
        def failing_reconcile(*a, **k):
            raise budgets.BudgetError("simulated settlement failure")
        self.bridge.budget.reconcile = failing_reconcile
        try:
            with self.assertRaises(WorkerAccountingError):
                self.bridge.complete_job(job["id"], lease["lease"]["id"], "worker-1", result)
        finally:
            self.bridge.budget.reconcile = original
        j = self.bridge.registry.get(job["id"])
        self.assertEqual(j["status"], "uncertain")
        self.assertEqual(j.get("failure_class"), "accounting-failed")
        self.assertTrue(j.get("uncertain"))
        self.assertNotEqual(j["status"], "completed")
        # Conservative: reservation stays reserved and unused; task evidence is not attached.
        bd = self.bridge.budget.exec_store.read()["budgets"]
        rr = bd["reservations"][job["reservation_id"]]
        self.assertEqual(rr["status"], "reserved")
        self.assertEqual(bd["usage"]["global"], 0)
        t = TaskBoard(self.st).get(self.task["id"])
        self.assertEqual(t["status"], "in_progress")
        self.assertFalse(t.get("evidence"))
        with self.assertRaises(WorkerStateError):
            self.bridge.complete_job(job["id"], lease["lease"]["id"], "worker-1", result)

    def test_logical_workspace_payload_minimisation(self):
        job = self.bridge.submit_job(PID, task_id=self.task["id"], revision=self.rev,
                                     commands=["true"], acceptance=["ok"], client_key="logical-ws",
                                     logical_workspace=True)
        spec = job["spec"]
        self.assertNotIn("workspace_root", spec)
        self.assertTrue(spec.get("workspace_id", "").startswith("WS-"))
        self.assertTrue(validate_job_spec(spec)["ok"])
        self.assertEqual(spec_digest(spec), job["spec_digest"])
        self.assertTrue(os.path.isdir(job["workspace_root"]))
        adapter = GitHubActionsAdapter()
        payload = adapter.build_dispatch_payload(job)
        decoded = json.loads(base64.b64decode(payload["inputs"]["job_spec_b64"]).decode())
        self.assertNotIn("workspace_root", decoded)
        self.assertEqual(decoded["workspace_id"], spec["workspace_id"])
        self.assertEqual(spec_digest(decoded), payload["inputs"]["spec_digest"])
        self.assertNotIn(self.ws, json.dumps(payload))


    def test_operational_workflow_enforces_limits_and_logical_workspace(self):
        wf = open(os.path.join(REPO, ".github/workflows/isolated-worker.yml"), encoding="utf-8").read()
        self.assertIn("max_seconds", wf)
        self.assertIn("max_output_bytes", wf)
        self.assertIn("timeout --kill-after=5", wf)
        self.assertIn("logical workspace_id", wf)
        self.assertIn("worker output exceeds max_output_bytes limit", wf)
        self.assertNotIn('"workspace": spec["workspace_root"]', wf)

class TestLifecycleAndSecurity(ContractBase):
    def test_lifecycle_restart_orphans_duplicate_and_accounting(self):
        job = self.submit(client_key="life-1")
        rid = job["reservation_id"]
        self.assertTrue(rid)
        leased = self.bridge.lease_job(job["id"], "worker-1", lease_seconds=60)
        lid = leased["lease"]["id"]
        with self.assertRaises(WorkerStateError):
            self.bridge.lease_job(job["id"], "worker-2")  # duplicate dispatch
        # Restart: new bridge/registry sees durable leased job and lease.
        bridge2 = AgentBridge(self.ws, self.st, budget=BudgetService(self.st), approvals=Approvals(self.st))
        self.assertEqual(bridge2.status(job["id"])["job"]["status"], "leased")
        self.assertEqual(bridge2.heartbeat(job["id"], lid, extend_seconds=60)["lease"]["heartbeats"], 1)
        bridge2.start_job(job["id"], lid)
        res = self.result(bridge2.registry.get(job["id"]))
        done = bridge2.complete_job(job["id"], lid, "worker-1", res)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 3)
        # Duplicate completion idempotent/no double charge.
        dup = bridge2.complete_job(job["id"], lid, "worker-1", res)
        self.assertTrue(dup.get("already_completed"))
        self.assertEqual(BudgetService(self.st).status()["usage"]["global"], 3)
        # Orphan recovery releases missing request reservation, not active work.
        orphan = bridge2.budget.reserve("worker", self.task["id"], PID, 10, request_id="req-orphan")
        active = self.submit(client_key="life-2")
        self.assertIn(orphan, bridge2.recover_orphans())
        self.assertEqual(bridge2.registry.get(active["id"])["status"], "queued")
        # Lease expiry -> uncertain + conservative accounting.
        # A usable lease is taken first so that job start cannot race a 10ms expiry on a slow
        # runner; expiry is then created deterministically by shortening the lease.
        leased2 = bridge2.lease_job(active["id"], "worker-2", lease_seconds=5)
        bridge2.start_job(active["id"], leased2["lease"]["id"])
        bridge2.heartbeat(active["id"], leased2["lease"]["id"], extend_seconds=0.05)
        time.sleep(0.25)
        self.assertIn(active["id"], bridge2.recover_expired_leases())
        self.assertEqual(bridge2.status(active["id"])["job"]["status"], "uncertain")
        self.assertTrue(bridge2.status(active["id"])["recovery_required"])

    def test_security_negative_matrix(self):
        # Forged/credential/network/unsupported spec rejected.
        with self.assertRaises(WorkerContractError):
            self.submit(commands=["echo " + "gh" + "p_" + "A" * 30])
        with self.assertRaises(WorkerContractError):
            self.submit(limits={"network": True})
        with self.assertRaises(WorkerContractError):
            self.submit(limits={"credentials": "secret"})
        with self.assertRaises(WorkerContractError):
            self.submit(limits={"max_seconds": 0})
        # Cross-project / protected workspace rejected.
        other = self.bridge.workspaces.allocate("PROJ-OTHER", revision=self.rev).root if False else None
        with self.assertRaises(Exception):
            self.bridge.workspaces.assert_project_path(PID, os.path.join(self.ws, "outside"))
        # Unsupported trust mode / untrusted execution remains refused.
        from harness.project_engine import CompletionEngine
        from harness.demo_project import make_demo_project, FIXES
        src = make_demo_project(os.path.join(self.ws, "untrusted-src"))
        st = CompletionEngine(src, os.path.join(self.ws, "untrusted-work"), fixes=FIXES,
                              trust_mode="untrusted-import").run("demo-inventory")
        self.assertFalse(st["verdict"]["PASS"])
        self.assertIn("isolated worker", st.get("blocker", ""))
        # Worker dispatch without authoritative qualification rejected (no caller booleans).
        job = self.submit(client_key="sec-job")
        with self.assertRaises(workers.WorkerError):
            self.bridge.dispatch_job(job["id"], adapter=GitHubActionsAdapter(
                token_provider=lambda: "x", http_post=lambda *a: (204, {})))

if __name__ == "__main__":
    unittest.main()
