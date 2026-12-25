"""Round 23 integration/regression tests: Agent Bridge, worker contracts, controlled delegation,
durable job lifecycle, recovery, cancellation/emergency stop and fail-closed isolation."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import (approvals, budgets, dashboard, evidence, iface, projects, schema, storage,
                     tasks, workflow, workers, workspace)
from harness.approvals import Approvals
from harness.budgets import BudgetService, BudgetError
from harness.evidence import EvidenceError
from harness.tasks import TaskBoard
from harness.workers import (AgentBridge, WorkerAuthorizationError, WorkerContractError,
                             WorkerDisabled, WorkerRegistry, WorkerStateError,
                             build_job_spec, validate_job_spec, spec_digest, dispatch_worker)
from harness.workflow import WorkflowEngine, WorkflowStore
from harness.workspace import IsolationUnavailable, WorkspaceRegistry, WorkspaceDenied

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PID = "PROJ-LOCAL-WORK"

class Round23Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = self.tmp.name
        self.st = os.path.join(self.ws, ".harness-state")
        os.makedirs(self.st, exist_ok=True)
        projects.ProjectRegistry(self.st).register(
            {"id": PID, "name": "Local synthetic worker project", "repo": None,
             "access_mode": "local-synthetic", "pending_verification": False})
        self.board = TaskBoard(self.st)
        self.task = self.board.create("worker task", acceptance=["worker tests pass"])
        self.board.start(self.task["id"], "genesis")
        self.budget = BudgetService(self.st)
        self.aps = Approvals(self.st)
        self.bridge = AgentBridge(self.ws, self.st, budget=self.budget, approvals=self.aps)
        self.rev = "sha256:" + "a" * 64

    def submit(self, **kw):
        kw.setdefault("project_id", PID)
        kw.setdefault("task_id", self.task["id"])
        kw.setdefault("revision", self.rev)
        kw.setdefault("commands", ["python3 -m unittest"])
        kw.setdefault("acceptance", ["worker tests pass"])
        kw.setdefault("evidence_expected", ["evidence"])
        kw.setdefault("client_key", "job-key-1")
        return self.bridge.submit_job(**kw)

    def evidence_for(self, job, worker_id="worker-1", name="result.txt", attempt=None, **over):
        root = job["workspace_root"]
        p = os.path.join(root, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write("worker output %s\n" % name)
        rec = evidence.make_record(p, root, project_id=over.get("project_id", job["project_id"]),
                                   workflow_id=over.get("workflow_id", job.get("workflow_id")),
                                   task_id=over.get("task_id", job.get("task_id")),
                                   agent=over.get("agent", worker_id),
                                   repo="synthetic", revision=over.get("revision", job.get("revision")),
                                   workspace=root, attempt=attempt if attempt is not None else job.get("attempts"),
                                   acceptance=["worker tests pass"], kind="worker_evidence")
        return rec

    def result_for(self, job, worker_id="worker-1", rec=None, usage=7, **over):
        rec = rec or self.evidence_for(job, worker_id)
        r = {"schema": "worker-result/v1", "job_id": job["id"], "worker_id": worker_id,
             "revision": job["revision"], "status": "ok", "exit_code": 0,
             "tests": {"total": 2, "failed": 0, "errors": 0, "skipped": 0, "ok": True},
             "evidence": [rec], "artifacts": [], "usage": {"total_tokens": usage}}
        r.update(over)
        return r

    def leased(self, job=None, worker_id="worker-1", lease_seconds=60):
        job = job or self.submit()
        leased = self.bridge.lease_job(job["id"], worker_id, lease_seconds=lease_seconds)
        return leased

class TestWorkerContractsAndIsolation(Round23Base):
    def test_unsupported_and_unauthorised_isolation_fail_closed(self):
        caps = workers.capabilities()
        self.assertFalse(caps["connected_workers"]); self.assertFalse(caps["isolated_worker"])
        self.assertFalse(caps["os_sandbox"]); self.assertFalse(caps["isolation_demonstrated"])
        spec = build_job_spec(PID, None, self.task["id"], self.bridge.workspaces.allocate(PID, revision=self.rev).root,
                              self.rev, commands=["true"], acceptance=["ok"])
        self.assertTrue(validate_job_spec(spec)["ok"])
        with self.assertRaises((WorkerDisabled, IsolationUnavailable)):
            dispatch_worker(spec)
        job = self.submit()
        with self.assertRaises(WorkerDisabled):
            self.bridge.dispatch_job(job["id"])  # no adapter
        class FakeAdapter:
            authorised_isolated_environment = False
        with self.assertRaises(workers.WorkerError):
            self.bridge.dispatch_job(job["id"], adapter=FakeAdapter())
        class ClaimedAdapter:
            authorised_isolated_environment = True
            isolation_proof = "simulated"
        with self.assertRaises(workers.WorkerError):
            self.bridge.dispatch_job(job["id"], adapter=ClaimedAdapter())
        r = iface.dispatch({"op": "worker.dispatch", "args": {"spec": spec}}, workspace=self.ws)
        self.assertFalse(r["ok"])
        cap = iface.dispatch({"op": "runtime.capabilities", "args": {}}, workspace=self.ws)
        self.assertFalse(cap["result"]["capabilities"]["connected_workers"])
        self.assertFalse(cap["result"]["capabilities"]["live_providers"])

    def test_worker_contract_validation_and_authorisation(self):
        root = self.bridge.workspaces.allocate(PID, revision=self.rev).root
        spec = build_job_spec(PID, None, self.task["id"], root, self.rev, commands=["true"])
        self.assertEqual(spec["schema"], "worker-job/v1")
        self.assertEqual(spec_digest(spec), spec_digest(spec))
        self.assertTrue(validate_job_spec(spec)["ok"])
        for bad in (
            dict(spec, schema="worker-job/v0"),
            dict(spec, project_id="BAD"),
            dict(spec, task_id="bad task"),
            dict(spec, limits=dict(spec["limits"], credentials="token")),
            dict(spec, limits=dict(spec["limits"], network=True)),
            dict(spec, secrets={"token": "x"}),
            dict(spec, workspace_root="relative/path"),
        ):
            self.assertFalse(validate_job_spec(bad)["ok"], bad)
        # Unregistered/pending projects are refused.
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.submit_job("PROJ-NOPE", task_id=self.task["id"], revision=self.rev, commands=["true"])
        projects.ProjectRegistry(self.st).register({"id": "PROJ-PENDING", "name": "pending",
                                                     "access_mode": "pending-verification", "pending_verification": True})
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.submit_job("PROJ-PENDING", task_id=self.task["id"], revision=self.rev, commands=["true"])
        # Workspace outside the authorised project workspace refused.
        other = os.path.join(self.ws, "elsewhere"); os.makedirs(other)
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.submit_job(PID, task_id=self.task["id"], revision=self.rev, workspace_root=other, commands=["true"])
        # Credential-like command material refused.
        with self.assertRaises(WorkerContractError):
            self.bridge.submit_job(PID, task_id=self.task["id"], revision=self.rev,
                                   commands=["echo " + "s" + "k-" + "abcdefghijklmnopqrstuvwx"])

class TestDelegationLifecycle(Round23Base):
    def test_controlled_delegation_approval_and_full_job_lifecycle(self):
        wf = WorkflowEngine(self.ws, self.st).create(PID, fixture="demo-inventory", client_key="wf-worker")
        job = self.submit(workflow_id=wf["id"], requires_approval=True)
        self.assertEqual(job["status"], "queued")
        # Duplicate client key returns same durable job.
        again = self.submit(workflow_id=wf["id"], requires_approval=True)
        self.assertEqual(again["id"], job["id"])
        # Dispatch without consumed owner approval is refused.
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.lease_job(job["id"], "worker-1")
        req = self.bridge.request_dispatch_approval(job["id"], agent="genesis")
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.lease_job(job["id"], "worker-1")  # pending approval
        self.aps.decide(req["id"], "owner", True)
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.authorise_dispatch(job["id"], "someone-else", req["id"])
        auth = self.bridge.authorise_dispatch(job["id"], "genesis", req["id"])
        self.assertTrue(auth["authorised"])
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.authorise_dispatch(job["id"], "genesis", req["id"])  # single use
        leased = self.bridge.lease_job(job["id"], "worker-1", lease_seconds=60)
        self.assertEqual(leased["status"], "leased")
        lease_id = leased["lease"]["id"]
        with self.assertRaises(WorkerStateError):
            self.bridge.lease_job(job["id"], "worker-2")  # duplicate dispatch rejected
        hb = self.bridge.heartbeat(job["id"], lease_id, extend_seconds=60)
        self.assertEqual(hb["lease"]["heartbeats"], 1)
        started = self.bridge.start_job(job["id"], lease_id)
        self.assertEqual(started["status"], "running")
        res = self.result_for(started)
        done = self.bridge.complete_job(job["id"], lease_id, "worker-1", res)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(len(done["evidence"]), 1)
        self.assertEqual(done["evidence"][0]["project_id"], PID)
        self.assertEqual(done["evidence"][0]["revision"], self.rev)
        self.assertEqual(done["evidence"][0]["agent"], "worker-1")
        # Task and workflow evidence connected without a competing authority.
        t = TaskBoard(self.st).get(self.task["id"])
        self.assertEqual(t["status"], "awaiting_evidence")
        self.assertTrue(t["evidence"])
        wf_rec = WorkflowStore(self.st).get(wf["id"])
        self.assertTrue(any(e.get("path") == done["evidence"][0]["path"] for e in wf_rec.get("evidence") or []))
        # Unified execution authority recorded the worker usage exactly once.
        doc = storage.JsonExecutionStore(self.st).read()
        self.assertEqual(doc["budgets"]["usage"]["global"], 7)
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "budgets.json")))
        # Duplicate completion is idempotent and never double charges.
        dup = self.bridge.complete_job(job["id"], lease_id, "worker-1", res)
        self.assertTrue(dup.get("already_completed"))
        self.assertEqual(storage.JsonExecutionStore(self.st).read()["budgets"]["usage"]["global"], 7)
        with self.assertRaises(WorkerStateError):
            self.bridge.complete_job(job["id"], lease_id, "worker-1", self.result_for(done, usage=99))

    def test_evidence_binding_to_worker_and_revision_and_invalid_results(self):
        job = self.submit(reservation_id=None)
        # Attach a budget reservation so conservative settlement can be checked.
        rid = self.budget.reserve("worker", self.task["id"], PID, 40)
        self.bridge.registry.update_fields(job["id"], reservation_id=rid)
        leased = self.leased(job)
        lease_id = leased["lease"]["id"]
        self.bridge.start_job(job["id"], lease_id)
        # Wrong revision evidence must be rejected and leave the job uncertain, not completed.
        bad_rec = self.evidence_for(leased, revision="sha256:" + "b" * 64)
        bad_result = self.result_for(leased, rec=bad_rec)
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(job["id"], lease_id, "worker-1", bad_result)
        status = self.bridge.status(job["id"])
        self.assertEqual(status["job"]["status"], "uncertain")
        self.assertTrue(status["uncertain"])
        self.assertEqual(self.budget.status()["usage"]["global"], 40)  # conservative, not released
        # Wrong worker / missing evidence / non-zero success / bad artifact all rejected; each
        # invalid result leaves its job uncertain rather than completed.
        def fresh_job(key):
            j = self.submit(client_key=key)
            l = self.leased(j)
            self.bridge.start_job(j["id"], l["lease"]["id"])
            return j, l
        j_w, l_w = fresh_job("job-key-2")
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(j_w["id"], l_w["lease"]["id"], "worker-1",
                                     self.result_for(l_w, worker_id="worker-other"))
        j_e, l_e = fresh_job("job-key-3")
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(j_e["id"], l_e["lease"]["id"], "worker-1",
                                     self.result_for(l_e, evidence=[]))
        j_x, l_x = fresh_job("job-key-4")
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(j_x["id"], l_x["lease"]["id"], "worker-1",
                                     self.result_for(l_x, exit_code=2))
        j_a, l_a = fresh_job("job-key-5")
        art_path = os.path.join(l_a["workspace_root"], "artifact.txt")
        open(art_path, "w").write("artifact\n")
        bad_art = self.result_for(l_a, artifacts=[{"path": "artifact.txt", "sha256": "sha256:" + "0" * 64}])
        with self.assertRaises(WorkerContractError):
            self.bridge.complete_job(j_a["id"], l_a["lease"]["id"], "worker-1", bad_art)
        self.assertEqual(self.bridge.status(j_a["id"])["job"]["status"], "uncertain")

    def test_duplicate_job_dispatch_and_concurrent_lease_rejection(self):
        job = self.submit()
        barrier = threading.Barrier(2)
        outcomes = []
        def claim(worker):
            barrier.wait(timeout=5)
            try:
                outcomes.append(("ok", self.bridge.lease_job(job["id"], worker)))
            except Exception as e:
                outcomes.append(("err", type(e).__name__))
        ts = [threading.Thread(target=claim, args=("w%d" % i,)) for i in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        oks = [x for x in outcomes if x[0] == "ok"]
        errs = [x for x in outcomes if x[0] == "err"]
        self.assertEqual(len(oks), 1); self.assertEqual(len(errs), 1)
        self.assertEqual(WorkerRegistry(self.st).get(job["id"])["attempts"], 1)

class TestCancellationRecoveryAndControl(Round23Base):
    def test_cancellation_before_and_after_dispatch_and_emergency_stop(self):
        # Cancellation before dispatch releases unused reservation.
        rid = self.budget.reserve("worker", self.task["id"], PID, 30)
        job = self.submit(client_key="cancel-before", reservation_id=rid)
        c = self.bridge.cancel_job(job["id"], "owner cancel")
        self.assertEqual(c["status"], "cancelled")
        bd = self.budget.store.read(self.budget.DOC, {}) or {}
        self.assertEqual(bd["reservations"][rid]["status"], "released")
        self.assertEqual(self.budget.status()["usage"]["global"], 0)
        with self.assertRaises(WorkerStateError):
            self.bridge.lease_job(job["id"], "worker-1")
        # Cancellation after dispatch is conservative and never released as unused.
        rid2 = self.budget.reserve("worker", self.task["id"], PID, 25)
        job2 = self.submit(client_key="cancel-after", reservation_id=rid2)
        leased = self.bridge.lease_job(job2["id"], "worker-1")
        self.bridge.start_job(job2["id"], leased["lease"]["id"])
        c2 = self.bridge.cancel_job(job2["id"], "too late")
        self.assertEqual(c2["status"], "cancelled")
        self.assertTrue(c2["cancel_requested"])
        self.assertEqual(c2["failure_class"], "cancelled-after-dispatch")
        bd2 = self.budget.store.read(self.budget.DOC, {}) or {}
        self.assertEqual(bd2["reservations"][rid2]["status"], "conservative")
        self.assertEqual(self.budget.status()["usage"]["global"], 25)
        with self.assertRaises(WorkerStateError):
            self.bridge.complete_job(job2["id"], leased["lease"]["id"], "worker-1", self.result_for(leased))
        # Emergency stop blocks new delegation and leases.
        job3 = self.submit(client_key="estop")
        self.budget.emergency_stop("test stop")
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.submit_job(PID, task_id=self.task["id"], revision=self.rev, commands=["true"], client_key="estop2")
        with self.assertRaises(WorkerAuthorizationError):
            self.bridge.lease_job(job3["id"], "worker-1")
        self.budget.clear_emergency_stop()

    def test_interrupted_worker_recovery_and_explicit_requeue(self):
        rid = self.budget.reserve("worker", self.task["id"], PID, 35)
        job = self.submit(client_key="recover", reservation_id=rid)
        leased = self.bridge.lease_job(job["id"], "worker-1", lease_seconds=0.01)
        lease_id = leased["lease"]["id"]
        self.bridge.start_job(job["id"], lease_id)
        time.sleep(0.05)
        recovered = self.bridge.recover_expired_leases()
        self.assertIn(job["id"], recovered)
        st = self.bridge.status(job["id"])
        self.assertEqual(st["job"]["status"], "uncertain")
        self.assertTrue(st["recovery_required"])
        self.assertEqual(st["job"]["failure_class"], "lease-expired")
        self.assertEqual(self.budget.status()["usage"]["global"], 35)  # conservative, never silent success
        # Requeue requires a fresh reservation because the prior one was settled conservatively.
        with self.assertRaises(WorkerStateError):
            self.bridge.requeue_job(job["id"])
        rid2 = self.budget.reserve("worker", self.task["id"], PID, 20)
        requeued = self.bridge.requeue_job(job["id"], reason="operator recovery", reservation_id=rid2)
        self.assertEqual(requeued["status"], "queued")
        self.assertEqual(requeued["reservation_id"], rid2)
        leased2 = self.bridge.lease_job(job["id"], "worker-2")
        self.assertEqual(leased2["attempts"], 2)
        self.bridge.start_job(job["id"], leased2["lease"]["id"])
        rec = self.evidence_for(leased2, worker_id="worker-2", name="recovered.txt", attempt=2)
        done = self.bridge.complete_job(job["id"], leased2["lease"]["id"], "worker-2",
                                        self.result_for(leased2, worker_id="worker-2", rec=rec, usage=5))
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.budget.status()["usage"]["global"], 40)

    def test_iface_bridge_ops_schema_and_mission_control_visibility(self):
        # Interface submit/list/status/lease/complete path.
        r = iface.dispatch({"op": "worker.submit", "args": {
            "project_id": PID, "task_id": self.task["id"], "revision": self.rev,
            "commands": ["python3 -m unittest"], "acceptance": ["worker tests pass"],
            "evidence_expected": ["evidence"], "client_key": "iface-job"}}, workspace=self.ws)
        self.assertTrue(r["ok"], r.get("error"))
        jid = r["result"]["job"]["id"]
        lst = iface.dispatch({"op": "worker.list", "args": {}}, workspace=self.ws)
        self.assertTrue(lst["ok"]); self.assertTrue(any(j["id"] == jid for j in lst["result"]["jobs"]))
        stt = iface.dispatch({"op": "worker.status", "args": {"job_id": jid}}, workspace=self.ws)
        self.assertTrue(stt["ok"]); self.assertFalse(stt["result"]["terminal"])
        br = iface.dispatch({"op": "bridge.status", "args": {}}, workspace=self.ws)
        self.assertTrue(br["ok"]); self.assertFalse(br["result"]["capabilities"]["connected_workers"])
        # State schema validation accepts durable worker jobs.
        self.assertTrue(schema.validate_state(self.st)["ok"], schema.validate_state(self.st)["errors"])
        # Mission Control reports worker jobs and honest disabled isolation.
        out = os.path.join(self.ws, "mission.html")
        dashboard.generate(REPO, self.st, out)
        page = open(out, encoding="utf-8").read()
        self.assertIn("Agent Bridge / worker jobs", page)
        self.assertIn(jid, page)
        self.assertIn("connected workers disabled", page)
        snap = json.load(open(os.path.join(self.ws, "mission.json"), encoding="utf-8"))
        self.assertTrue(any(j["id"] == jid for j in snap["workers"]["jobs"]))
        self.assertFalse(snap["workers"]["capabilities"]["connected_workers"])

if __name__ == "__main__":
    unittest.main()
