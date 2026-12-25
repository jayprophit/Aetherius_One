"""Round 23 qualification lifecycle, bootstrap isolation and proof provenance tests.

These tests exercise the restricted qualification state machine and fail-closed transports with
injected callbacks only. They do not execute an external worker or claim operational isolation.
"""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, iface
from harness.approvals import Approvals
from harness import worker_qualification as q
from harness.worker_qualification import (QualificationController, QualificationStore,
                                          QualificationError, QualificationStateError,
                                          QualificationAuthorizationError, QualificationProofError,
                                          QualificationContractError,
                                          GitHubActionsQualificationTransport,
                                          validate_qualification_config, validate_publication_preflight,
                                          CANDIDATE, QUALIFICATION_AUTHORISED, QUALIFICATION_RUNNING,
                                          QUALIFICATION_FAILED, PROOF_PENDING_REVIEW, QUALIFIED,
                                          OPERATIONALLY_APPROVED, SUSPENDED, REVOKED, EXPIRED)
from harness.worker_adapters import PROOF_SCHEMA, validate_isolation_proof, proof_core_digest, GitHubActionsAdapter
from harness.worker_qualification import validate_operational_dispatch

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NOW = datetime.datetime(2026, 12, 20, 22, 30, tzinfo=datetime.timezone.utc).timestamp()

TRIGGER_COMMIT = "b" * 40

def config(**over):
    c = {"repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
         "workflow": ".github/workflows/isolated-worker-qualification.yml",
         "operational_workflow": ".github/workflows/isolated-worker.yml",
         "workflow_file_blob_sha": "a" * 40,
         "container_image": q.FIXED_CONTAINER_IMAGE,
         "container_image_digest": q.FIXED_CONTAINER_IMAGE_DIGEST,
         "runtime_config_digest": q.FIXED_RUNTIME_CONFIG_DIGEST,
         "network_policy": "none", "probe_version": q.FIXED_PROBE_VERSION,
         "policy_version": q.FIXED_POLICY_VERSION, "source_revision": "rev-qual-1"}
    c.update(over)
    return c

def provider_evidence(**over):
    pe = {"provider": "github-actions", "run_id": "777", "run_attempt": 1, "artifact_id": "888",
          "artifact_digest": "sha256:" + "f" * 64, "proof_file_sha256": "sha256:" + "0" * 64,
          "workflow_blob_sha": "a" * 40, "retrieved_at": "2026-12-20T22:20:00Z",
          "conclusion": "success", "repository": "jayprophit/Pi-Agent",
          "workflow_ref": ".github/workflows/isolated-worker-qualification.yml",
          "head_sha": TRIGGER_COMMIT}
    pe.update(over)
    return pe

def proof_for(rec, pe=None, **over):
    pe = pe or provider_evidence()
    p = {"schema": PROOF_SCHEMA, "mechanism": "github-actions-container",
         "qualification_id": rec["id"], "adapter_id": "github-actions-qualification",
         "worker_id": "github-actions-qualification-worker",
         "repository": rec["config"]["repository"], "source_revision": rec["config"]["source_revision"],
         "trigger_commit": pe["head_sha"], "workflow_commit": pe["head_sha"],
         "workflow_file_blob_sha": rec["config"]["workflow_file_blob_sha"],
         "workflow_ref": rec["config"]["workflow"],
         "workflow_run_id": pe["run_id"], "workflow_run_attempt": pe["run_attempt"],
         "workflow_run_head_sha": pe["head_sha"],
         "container_image": rec["config"]["container_image"],
         "container_image_digest": rec["config"]["container_image_digest"],
         "runtime_config_digest": rec["config"]["runtime_config_digest"],
         "probe_version": rec["config"]["probe_version"], "policy_version": rec["config"]["policy_version"],
         "challenge_nonce": rec["challenge_nonce"], "verification_identity": "github-actions-probe",
         "verified_at": "2026-12-20T22:15:00Z", "valid_from": "2026-12-20T22:15:00Z",
         "valid_until": "2026-12-21T22:15:00Z", "network_policy": "none", "simulated": False,
         "isolation_verified": True, "filesystem_confinement": True, "cross_project_isolation": True,
         "credential_absence": True, "network_restricted": True, "resource_limits": True,
         "process_termination": True, "cleanup_verified": True,
         "claims": ["synthetic isolation checks"], "limitations": ["finite probe only"]}
    p.update(over)
    p["evidence_digest"] = proof_core_digest(p)
    return p

class FakeTransport:
    def __init__(self, available=True):
        self.available = available; self.calls = []
    def preflight(self, rec):
        return {"available": self.available, "reasons": [] if self.available else ["owner qualification transport unavailable"]}
    def dispatch_qualification(self, rec):
        self.calls.append({"id": rec["id"], "config_digest": rec["config_digest"],
                           "challenge_nonce": rec["challenge_nonce"]})
        return {"dispatched": True, "run_id": "777", "qualification_id": rec["id"]}

class TestQualificationLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = self.tmp.name
        os.makedirs(self.st, exist_ok=True)
        self.aps = Approvals(self.st)
        self.transport = FakeTransport()
        self.ctl = QualificationController(self.st, approvals=self.aps, transport=self.transport,
                                           provider_verifier=lambda pe: dict(pe), now=NOW)

    def _candidate(self, cfg=None, **kw):
        return self.ctl.configure_candidate("github-actions", cfg or config(), actor="owner")

    def _authorised(self, cfg=None):
        rec = self._candidate(cfg)
        req = self.ctl.request_authorisation(rec["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(req["id"], "owner", True)
        self.ctl.authorise(rec["id"], req["id"], agent="owner")
        return self.ctl.store.get(rec["id"])

    def _running(self, cfg=None):
        rec = self._authorised(cfg)
        self.ctl.dispatch_qualification(rec["id"], actor="owner")
        return self.ctl.store.get(rec["id"])

    def _ingest(self, ctl, qid, proof, pe, **kw):
        import hashlib
        proof_bytes = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode("utf-8")
        pe = dict(pe)
        pe["proof_file_sha256"] = "sha256:" + hashlib.sha256(proof_bytes).hexdigest()
        zip_sha = pe["artifact_digest"]
        return ctl.ingest_proof(qid, proof, pe, proof_bytes, zip_sha, **kw)

    def _pending_review(self):
        rec = self._running()
        pe = provider_evidence()
        return self._ingest(self.ctl, rec["id"], proof_for(rec, pe), pe)

    def test_qualification_config_rejects_arbitrary_payloads_and_unpinned_images(self):
        self.assertTrue(validate_qualification_config("github-actions", config())["ok"])
        bads = [
            config(commands=["rm -rf /"]),
            config(job_spec={"commands": ["evil"]}),
            config(project_payload="arbitrary"),
            config(workflow=".github/workflows/evil.yml"),
            config(ref="main"),
            config(container_image="python:latest"),
            config(container_image_digest="sha256:" + "0" * 64),
            config(network_policy="open"),
            config(probe_version="arbitrary"),
            config(policy_version="v0"),
            config(extra_key="x"),
        ]
        for bad in bads:
            self.assertFalse(validate_qualification_config("github-actions", bad)["ok"], bad)
        with self.assertRaises(QualificationContractError):
            self.ctl.configure_candidate("github-actions", config(commands=["x"]), actor="owner")

    def test_bootstrap_qualification_full_lifecycle_and_separate_operational_approval(self):
        rec = self._candidate()
        self.assertEqual(rec["state"], CANDIDATE)
        req = self.ctl.request_authorisation(rec["id"], agent="owner", ttl_seconds=60)
        with self.assertRaises(QualificationAuthorizationError):
            self.ctl.authorise(rec["id"], req["id"], agent="owner")  # not approved yet
        self.aps.decide(req["id"], "owner", True)
        with self.assertRaises(QualificationAuthorizationError):
            self.ctl.authorise(rec["id"], req["id"], agent="someone-else")
        self.ctl.authorise(rec["id"], req["id"], agent="owner")
        with self.assertRaises(QualificationStateError):
            self.ctl.authorise(rec["id"], req["id"], agent="owner")  # single use / already authorised
        self.ctl.dispatch_qualification(rec["id"], actor="owner")
        self.assertEqual(self.ctl.store.get(rec["id"])["state"], QUALIFICATION_RUNNING)
        pe = provider_evidence()
        pending = self._ingest(self.ctl, rec["id"], proof_for(rec, pe), pe)
        self.assertEqual(pending["state"], PROOF_PENDING_REVIEW)
        # No automatic promotion; independent reviewer required.
        with self.assertRaises(QualificationAuthorizationError):
            self.ctl.record_independent_verification(rec["id"], "owner", "PASS", "sha256:" + "b" * 64, actor="owner")
        qualified = self.ctl.record_independent_verification(rec["id"], "independent-reviewer",
                                                             "PASS", "sha256:" + "b" * 64, actor="owner")
        self.assertEqual(qualified["state"], QUALIFIED)
        self.assertFalse(self.ctl.operational_status(rec["id"])["approved"])
        oreq = self.ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(oreq["id"], "owner", True)
        approved = self.ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        self.assertEqual(approved["state"], OPERATIONALLY_APPROVED)
        st = self.ctl.operational_status(rec["id"])
        self.assertTrue(st["approved"], st["reasons"])
        self.assertEqual(self.ctl.operational_proof(rec["id"])["challenge_nonce"], rec["challenge_nonce"])
        # General worker dispatch still requires the validated proof/owner authorisation separately;
        # qualification does not automatically enable connected workers.

    def test_fabricated_mismatched_expired_and_replayed_proofs_rejected(self):
        rec = self._running()
        pe = provider_evidence()
        # Simulated proof rejected.
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec["id"], proof_for(rec, pe, simulated=True), pe)
        self.assertEqual(self.ctl.store.get(rec["id"])["state"], QUALIFICATION_FAILED)
        # Mismatched workflow run evidence rejected.
        rec2 = self._running()
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec2["id"], proof_for(rec2, pe, workflow_run_id="999"), pe)
        self.assertEqual(self.ctl.store.get(rec2["id"])["state"], QUALIFICATION_FAILED)
        # Missing independent provider verifier rejected.
        rec3 = self._running()
        ctl_no_verifier = QualificationController(self.st, approvals=self.aps, transport=self.transport, now=NOW)
        with self.assertRaises(QualificationProofError):
            self._ingest(ctl_no_verifier, rec3["id"], proof_for(rec3, pe), pe)
        # Expired proof rejected.
        rec4 = self._running()
        expired = proof_for(rec4, pe, valid_until="2026-12-20T22:20:00Z")
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec4["id"], expired, pe)
        self.assertEqual(self.ctl.store.get(rec4["id"])["state"], QUALIFICATION_FAILED)
        # Replay of a used proof digest / nonce rejected at durable store.
        rec5 = self._running()
        p5 = proof_for(rec5, pe)
        done = self._ingest(self.ctl, rec5["id"], p5, pe)
        with self.assertRaises(QualificationProofError):
            self.ctl.store.mark_used_proof(rec5["id"], done["proof_digest"], done["challenge_nonce"])

    def test_proof_legacy_v1_v2_rejected_and_provider_evidence_binding_required(self):
        rec = self._running()
        pe = provider_evidence()
        v1 = proof_for(rec, pe, schema="worker-isolation-proof/v1")
        v2 = proof_for(rec, pe, schema="worker-isolation-proof/v2")
        self.assertFalse(validate_isolation_proof(v1, now=NOW)["ok"])
        self.assertFalse(validate_isolation_proof(v2, now=NOW)["ok"])
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec["id"], v1, pe)
        rec2 = self._running()
        bad_pe = provider_evidence(conclusion="failure")
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec2["id"], proof_for(rec2, pe), bad_pe)
        rec3 = self._running()
        # Provider verifier returns different canonical evidence (fabricated provider evidence).
        ctl = QualificationController(self.st, approvals=self.aps, transport=self.transport,
                                      provider_verifier=lambda e: dict(e, artifact_id="DIFFERENT"), now=NOW)
        with self.assertRaises(QualificationProofError):
            self._ingest(ctl, rec3["id"], proof_for(rec3, pe), pe)

    def test_suspend_revoke_expire_and_config_change_invalidate_operational_approval(self):
        rec = self._pending_review()
        self.ctl.record_independent_verification(rec["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64)
        oreq = self.ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(oreq["id"], "owner", True)
        self.ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        self.assertTrue(self.ctl.operational_status(rec["id"])["approved"])
        # Config change invalidates.
        rec_changed = self.ctl.invalidate_on_config_change(rec["id"], config(source_revision="rev-other"))
        self.assertEqual(rec_changed["state"], REVOKED)
        self.assertFalse(self.ctl.operational_status(rec["id"])["approved"])
        # Suspend / revoke on another approved qualification.
        rec2 = self._pending_review()
        self.ctl.record_independent_verification(rec2["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64)
        oreq2 = self.ctl.request_operational_approval(rec2["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(oreq2["id"], "owner", True)
        self.ctl.approve_operational(rec2["id"], oreq2["id"], agent="owner")
        self.ctl.suspend(rec2["id"], "security review")
        self.assertEqual(self.ctl.store.get(rec2["id"])["state"], SUSPENDED)
        self.assertFalse(self.ctl.operational_status(rec2["id"])["approved"])
        self.ctl.revoke(rec2["id"], "owner revoke")
        self.assertEqual(self.ctl.store.get(rec2["id"])["state"], REVOKED)
        # Proof expiry invalidates an approved qualification.
        rec3 = self._pending_review()
        self.ctl.record_independent_verification(rec3["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64)
        oreq3 = self.ctl.request_operational_approval(rec3["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(oreq3["id"], "owner", True)
        self.ctl.approve_operational(rec3["id"], oreq3["id"], agent="owner")
        later = datetime.datetime(2026, 12, 22, 0, 0, tzinfo=datetime.timezone.utc).timestamp()
        self.ctl._now = later
        self.assertFalse(self.ctl.operational_status(rec3["id"])["approved"])
        self.assertEqual(self.ctl.expire_if_due(rec3["id"])["state"], EXPIRED)

    def test_github_actions_qualification_transport_default_branch_and_fixed_payload(self):
        rec = self._candidate()
        tr = GitHubActionsQualificationTransport()
        pf = tr.preflight(rec)
        self.assertFalse(pf["available"])
        self.assertTrue(any("default branch" in r for r in pf["reasons"]))
        with self.assertRaises(QualificationAuthorizationError):
            tr.dispatch_qualification(rec)
        calls = []
        def fake_post(url, headers, body):
            calls.append((url, headers, body)); return (204, {})
        ok_tr = GitHubActionsQualificationTransport(
            token_provider=lambda: "test-token-not-real", http_post=fake_post,
            owner_approved_config_digest=rec["config_digest"],
            default_branch_workflow_authorised=True)
        self.assertTrue(ok_tr.preflight(rec)["available"])
        out = ok_tr.dispatch_qualification(rec)
        self.assertTrue(out["dispatched"])
        self.assertEqual(set(calls[0][2]["inputs"].keys()),
                         {"qualification_id", "challenge_nonce", "config_digest"})
        self.assertNotIn("commands", json.dumps(calls[0][2]))
        self.assertNotIn("token", json.dumps(calls[0][2]).lower())


    def _git_blob_sha(self, rel):
        import hashlib
        data = open(os.path.join(REPO, rel), "rb").read()
        return hashlib.sha1(("blob %d\0" % len(data)).encode() + data).hexdigest()

    def test_option_b_push_trigger_request_and_workflow_are_bound_and_one_shot(self):
        import hashlib
        req_path = os.path.join(REPO, "docs/qualification-history/QUAL-0001.json")
        req = json.load(open(req_path, encoding="utf-8"))
        self.assertEqual(req["schema"], "worker-qualification-request/v1")
        self.assertEqual(req["qualification_id"], "QUAL-0001")
        self.assertEqual(req["repository"], "jayprophit/Pi-Agent")
        self.assertEqual(req["ref"], "foundation-hardening")
        self.assertEqual(req["workflow"], ".github/workflows/isolated-worker-qualification-push.yml")
        self.assertEqual(req["approved_head"], "4c3c5632fa0592c8caca3186f5c35150fef6ddbd")
        self.assertEqual(req["expected_parent"], req["approved_head"])
        self.assertEqual(req["source_revision"], req["approved_head"])
        self.assertEqual(req["baseline_publication_manifest"], "f3c412c763a1018bf7171cce96aa6f3a8a437e6deb83112dca7c00b687bcd138")
        self.assertEqual(req["qualification_publication_manifest_binding"], "external-repo-batch-manifest-approval")
        self.assertTrue(req["one_shot"])
        # Historical QUAL-0001 request predates v3 config fields; it is immutable evidence and
        # will be retired via a separate approved deletion batch, not revalidated as a new config.
        self.assertEqual(req["config_digest"], "sha256:27f3bc248b1121fdc2ac0a6cb385ed24dd4101a3c645f25dc781f9d5242d3ea9")
        scope = sorted(req["publication_changed_files"])
        self.assertEqual(len(scope), 8)
        self.assertIn(".github/workflows/isolated-worker-qualification-push.yml", scope)
        self.assertIn(".github/qualification-requests/QUAL-0001.json", scope)
        # Blob bindings are a historical snapshot of the authorised trigger publication commit;
        # later unrelated commits may modify docs/code, so validate the request record itself.
        blobs = req["publication_blob_shas"]
        self.assertEqual(sorted(blobs.keys()),
                         sorted(p for p in scope if p != ".github/qualification-requests/QUAL-0001.json"))
        self.assertEqual(req["workflow_revision"], blobs[".github/workflows/isolated-worker-qualification-push.yml"])
        expected = {
            "schema": "worker-qualification-request/v1", "qualification_id": "QUAL-0001",
            "repository": "jayprophit/Pi-Agent", "ref": "foundation-hardening",
            "workflow": ".github/workflows/isolated-worker-qualification-push.yml",
            "request_path": ".github/qualification-requests/QUAL-0001.json",
            "approved_head": "4c3c5632fa0592c8caca3186f5c35150fef6ddbd",
            "expected_parent": "4c3c5632fa0592c8caca3186f5c35150fef6ddbd",
            "source_revision": "4c3c5632fa0592c8caca3186f5c35150fef6ddbd",
            "baseline_publication_manifest": "f3c412c763a1018bf7171cce96aa6f3a8a437e6deb83112dca7c00b687bcd138",
            "qualification_publication_manifest_binding": "external-repo-batch-manifest-approval",
            "container_image": req["container_image"], "container_image_digest": req["container_image_digest"],
            "runtime_config_digest": req["runtime_config_digest"], "probe_version": "iso-probe-1",
            "policy_version": "isolation-policy-1", "network_policy": "none",
            "challenge_nonce": req["challenge_nonce"], "config_digest": req["config_digest"],
            "one_shot": True, "publication_changed_files": scope,
        }
        actual_blobs = dict(req["publication_blob_shas"])
        after = "trigger-sha"
        ok = validate_publication_preflight(req, expected, scope, expected["approved_head"], after,
                                            forced=False, run_attempt=1, request_existed_before=False,
                                            head=after, actual_blob_shas=actual_blobs)
        self.assertTrue(ok["ok"], ok["reasons"])
        bad = validate_publication_preflight(req, expected, scope + ["docs/extra.md"], expected["approved_head"], after,
                                             forced=False, run_attempt=1, request_existed_before=False,
                                             head=after, actual_blob_shas=actual_blobs)
        self.assertFalse(bad["ok"]); self.assertTrue(any("additional changed files" in r for r in bad["reasons"]))
        bad = validate_publication_preflight(req, expected, scope[:-1], expected["approved_head"], after,
                                             forced=False, run_attempt=1, request_existed_before=False,
                                             head=after, actual_blob_shas=actual_blobs)
        self.assertFalse(bad["ok"]); self.assertTrue(any("missing" in r for r in bad["reasons"]))
        bad = validate_publication_preflight(req, expected, scope, expected["approved_head"], after,
                                             forced=False, run_attempt=2, request_existed_before=False,
                                             head=after, actual_blob_shas=actual_blobs)
        self.assertFalse(bad["ok"]); self.assertTrue(any("re-run" in r for r in bad["reasons"]))
        for kw in (dict(forced=True), dict(before="0" * 40), dict(request_existed_before=True),
                   dict(actual_blob_shas=dict(actual_blobs, **{".github/workflows/isolated-worker-qualification-push.yml": "0" * 40}))):
            args = dict(before=expected["approved_head"], after=after, forced=False, run_attempt=1,
                        request_existed_before=False, head=after, actual_blob_shas=actual_blobs)
            args.update(kw)
            res = validate_publication_preflight(req, expected, scope, args["before"], args["after"],
                                                 forced=args["forced"], run_attempt=args["run_attempt"],
                                                 request_existed_before=args["request_existed_before"],
                                                 head=args["head"], actual_blob_shas=args["actual_blob_shas"])
            self.assertFalse(res["ok"], kw)
        # Current one-shot workflow is prepared for QUAL-0002; QUAL-0001 request remains immutable.
        q2_path = os.path.join(REPO, "docs/qualification-history/QUAL-0002.json")
        q2 = json.load(open(q2_path, encoding="utf-8"))
        self.assertEqual(q2["qualification_id"], "QUAL-0002")
        self.assertEqual(q2["source_revision"], "6c45487d656d6bc329c79ede94afd1b22c8b325d")
        self.assertEqual(q2["expected_parent"], q2["source_revision"])
        self.assertNotEqual(q2["challenge_nonce"], req["challenge_nonce"])
        self.assertEqual(q2["baseline_publication_manifest"], "43662791f1180a968a2a8c8e65a83e2dd45163e8de8cd18ea2231d7201638311")
        wf = open(os.path.join(REPO, "docs/qualification-history/isolated-worker-qualification-push.yml"), encoding="utf-8").read()
        for token in ("branches: [foundation-hardening]", "paths:", ".github/qualification-requests/QUAL-0002.json",
                      "approved_head", q2["challenge_nonce"], q2["source_revision"],
                      "validate_publication_preflight", "run_attempt", "publication_changed_files",
                      "actual_blob_shas", "checkout --detach", "--network none", "--read-only", "--cap-drop ALL",
                      "--user 65534:65534", "--memory 256m", "--pids-limit 64", "timeout-minutes: 10",
                      "persist-credentials: false", "permissions:"):
            self.assertIn(token, wf, token)
        self.assertNotIn("${{ secrets.", wf)
        self.assertNotIn("branches: [main]", wf)
        self.assertNotIn("workflow_dispatch", wf)


    def _operational_approved(self):
        rec = self._pending_review()
        self.ctl.record_independent_verification(rec["id"], "independent-reviewer", "PASS", "sha256:" + "b" * 64, actor="owner")
        oreq = self.ctl.request_operational_approval(rec["id"], agent="owner", ttl_seconds=60)
        self.aps.decide(oreq["id"], "owner", True)
        self.ctl.approve_operational(rec["id"], oreq["id"], agent="owner")
        return rec["id"]

    def test_iso017_distinct_source_trigger_workflow_revision_binding(self):
        rec = self._running()
        pe = provider_evidence()
        proof = proof_for(rec, pe)
        self.assertNotEqual(proof["source_revision"], proof["trigger_commit"])
        self.assertEqual(proof["trigger_commit"], pe["head_sha"])
        self.assertEqual(proof["workflow_commit"], pe["head_sha"])
        self.assertEqual(proof["workflow_run_head_sha"], pe["head_sha"])
        self.assertEqual(proof["workflow_file_blob_sha"], rec["config"]["workflow_file_blob_sha"])
        done = self._ingest(self.ctl, rec["id"], proof, pe)
        self.assertEqual(done["state"], PROOF_PENDING_REVIEW)
        # Wrong trigger/workflow commit vs provider head rejected.
        rec2 = self._running()
        bad = proof_for(rec2, pe, trigger_commit="c" * 40, workflow_commit="c" * 40, workflow_run_head_sha="c" * 40)
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec2["id"], bad, pe)
        # Wrong source revision vs approved config rejected.
        rec3 = self._running()
        bad2 = proof_for(rec3, pe, source_revision="wrong-source")
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec3["id"], bad2, pe)

    def test_iso018_proof_content_and_artifact_byte_authenticity(self):
        # Tampered proof content after digest generation rejected.
        rec = self._running(); pe = provider_evidence(); proof = proof_for(rec, pe)
        tampered = dict(proof); tampered["cleanup_verified"] = False
        with self.assertRaises(QualificationProofError):
            self._ingest(self.ctl, rec["id"], tampered, pe)
        self.assertEqual(self.ctl.store.get(rec["id"])["state"], QUALIFICATION_FAILED)
        # Exact proof bytes mismatch vs verified provider metadata rejected.
        rec2 = self._running(); pe2 = provider_evidence(); proof2 = proof_for(rec2, pe2)
        import hashlib
        pb = json.dumps(proof2, sort_keys=True, separators=(",", ":")).encode()
        pe2["proof_file_sha256"] = "sha256:" + hashlib.sha256(pb).hexdigest()
        with self.assertRaises(QualificationProofError):
            self.ctl.ingest_proof(rec2["id"], proof2, pe2, pb + b" ", pe2["artifact_digest"])
        # Substituted artifact ZIP digest rejected.
        rec3 = self._running(); pe3 = provider_evidence(); proof3 = proof_for(rec3, pe3)
        pb3 = json.dumps(proof3, sort_keys=True, separators=(",", ":")).encode()
        pe3["proof_file_sha256"] = "sha256:" + hashlib.sha256(pb3).hexdigest()
        with self.assertRaises(QualificationProofError):
            self.ctl.ingest_proof(rec3["id"], proof3, pe3, pb3, "sha256:" + "9" * 64)
        # Fabricated provider proof hash mismatch rejected.
        rec4 = self._running(); pe4 = provider_evidence(); proof4 = proof_for(rec4, pe4)
        pb4 = json.dumps(proof4, sort_keys=True, separators=(",", ":")).encode()
        pe4["proof_file_sha256"] = "sha256:" + "0" * 64
        with self.assertRaises(QualificationProofError):
            self.ctl.ingest_proof(rec4["id"], proof4, pe4, pb4, pe4["artifact_digest"])

    def test_iso019_authoritative_operational_approval_gate(self):
        qid = self._operational_approved()
        rec = self.ctl.store.get(qid)
        adapter = GitHubActionsAdapter()
        job = {"spec": {"revision": rec["config"]["source_revision"],
                        "limits": {"network": False, "credentials": "none"}}}
        ok = validate_operational_dispatch(self.st, qid, adapter, job, now=NOW)
        self.assertEqual(ok["state"], OPERATIONALLY_APPROVED)
        # Non-approved / suspended / revoked / expired / config-changed records rejected.
        rec2 = self._pending_review()
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, rec2["id"], adapter, job, now=NOW)
        self.ctl.suspend(qid, "test suspend")
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, qid, adapter, job, now=NOW)
        # Fresh approved qualification for revoke/config/expiry tests.
        qid2 = self._operational_approved()
        self.ctl.revoke(qid2, "test revoke")
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, qid2, adapter, job, now=NOW)
        qid3 = self._operational_approved()
        self.ctl.invalidate_on_config_change(qid3, config(source_revision="rev-other"))
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, qid3, adapter, job, now=NOW)
        qid4 = self._operational_approved()
        future = datetime.datetime(2026, 12, 23, tzinfo=datetime.timezone.utc).timestamp()
        with self.assertRaises(QualificationAuthorizationError):
            validate_operational_dispatch(self.st, qid4, adapter, job, now=future)
        # Adapter/worker/environment/workflow/job policy binding mismatches rejected.
        qid5 = self._operational_approved()
        class WrongWorker(GitHubActionsAdapter):
            worker_id = "wrong-worker"
        class WrongEnv(GitHubActionsAdapter):
            environment = "crabbox"; kind = "crabbox"
        class WrongWorkflow(GitHubActionsAdapter):
            def __init__(self):
                super().__init__(workflow=".github/workflows/other.yml")
        for bad_adapter in (WrongWorker(), WrongEnv(), WrongWorkflow()):
            with self.assertRaises(QualificationAuthorizationError):
                validate_operational_dispatch(self.st, qid5, bad_adapter, job, now=NOW)
        for bad_job in ({"spec": {"revision": "wrong", "limits": {"network": False, "credentials": "none"}}},
                        {"spec": {"revision": rec["config"]["source_revision"], "limits": {"network": True, "credentials": "none"}}},
                        {"spec": {"revision": rec["config"]["source_revision"], "limits": {"network": False, "credentials": "token"}}}):
            with self.assertRaises(QualificationAuthorizationError):
                validate_operational_dispatch(self.st, qid5, adapter, bad_job, now=NOW)


    def test_final_preflight_proof_object_must_equal_authenticated_bytes(self):
        import hashlib
        # ISO-018 strengthening: both proof object and proof bytes have valid independent digests
        # but differ -> must reject.
        rec = self._running(); pe = provider_evidence()
        proof_a = proof_for(rec, pe)
        proof_b = proof_for(rec, pe, verification_identity="different-identity")
        self.assertNotEqual(proof_a, proof_b)
        self.assertEqual(proof_a["evidence_digest"], proof_core_digest(proof_a))
        self.assertEqual(proof_b["evidence_digest"], proof_core_digest(proof_b))
        bytes_b = json.dumps(proof_b, sort_keys=True, separators=(",", ":")).encode()
        pe = dict(pe)
        pe["proof_file_sha256"] = "sha256:" + hashlib.sha256(bytes_b).hexdigest()
        with self.assertRaises(QualificationProofError):
            self.ctl.ingest_proof(rec["id"], proof_a, pe, bytes_b, pe["artifact_digest"])
        self.assertEqual(self.ctl.store.get(rec["id"])["state"], QUALIFICATION_FAILED)

    def test_final_preflight_qual0002_scope_and_no_circular_digest(self):
        req = json.load(open(os.path.join(REPO, "docs/qualification-history/QUAL-0002.json"), encoding="utf-8"))
        wf_path = ".github/workflows/isolated-worker-qualification-push.yml"
        wf_text = open(os.path.join(REPO, "docs/qualification-history/isolated-worker-qualification-push.yml"), encoding="utf-8").read()
        # No self-referential config digest constant embedded in workflow.
        self.assertNotIn(req["config_digest"], wf_text)
        scope = sorted(req["publication_changed_files"])
        self.assertEqual(len(scope), 10)
        expected = {
            "schema": "worker-qualification-request/v1", "qualification_id": "QUAL-0002",
            "repository": req["repository"], "ref": req["ref"], "workflow": req["workflow"],
            "request_path": req["request_path"], "approved_head": req["approved_head"],
            "expected_parent": req["expected_parent"], "source_revision": req["source_revision"],
            "baseline_publication_manifest": req["baseline_publication_manifest"],
            "qualification_publication_manifest_binding": req["qualification_publication_manifest_binding"],
            "container_image": req["container_image"], "container_image_digest": req["container_image_digest"],
            "runtime_config_digest": req["runtime_config_digest"], "probe_version": req["probe_version"],
            "policy_version": req["policy_version"], "network_policy": req["network_policy"],
            "challenge_nonce": req["challenge_nonce"], "one_shot": True,
            "publication_changed_files": scope,
        }
        blobs = dict(req["publication_blob_shas"])
        after = "trigger-sha"
        ok = validate_publication_preflight(req, expected, scope, req["approved_head"], after,
                                            forced=False, run_attempt=1, request_existed_before=False,
                                            head=after, actual_blob_shas=blobs)
        self.assertTrue(ok["ok"], ok["reasons"])
        # Additional unauthorised changed file rejected.
        bad = validate_publication_preflight(req, expected, scope + ["docs/extra.md"], req["approved_head"], after,
                                             forced=False, run_attempt=1, request_existed_before=False,
                                             head=after, actual_blob_shas=blobs)
        self.assertFalse(bad["ok"])
        # Circular/digest mismatch: changing actual workflow blob invalidates config digest binding.
        bad_blobs = dict(blobs); bad_blobs[wf_path] = "0" * 40
        bad2 = validate_publication_preflight(req, expected, scope, req["approved_head"], after,
                                              forced=False, run_attempt=1, request_existed_before=False,
                                              head=after, actual_blob_shas=bad_blobs)
        self.assertFalse(bad2["ok"])

    def test_final_preflight_qual0002_binds_real_durable_controller_record(self):
        req = json.load(open(os.path.join(REPO, "docs/qualification-history/QUAL-0002.json"), encoding="utf-8"))
        ctl = QualificationController(self.st, approvals=self.aps, provider_verifier=lambda pe: dict(pe), now=NOW)
        rec = ctl.bind_push_qualification_request(req, actor="owner")
        self.assertEqual(rec["id"], "QUAL-0002")
        self.assertEqual(rec["state"], CANDIDATE)
        self.assertEqual(rec["challenge_nonce"], req["challenge_nonce"])
        self.assertEqual(rec["config_digest"], req["config_digest"])
        self.assertEqual(rec["config"]["source_revision"], req["source_revision"])
        # Re-binding same request is idempotent; mismatched request rejected.
        self.assertEqual(ctl.bind_push_qualification_request(req, actor="owner")["id"], "QUAL-0002")
        bad_req = dict(req, challenge_nonce="other-nonce-0123456789")
        with self.assertRaises(QualificationStateError):
            ctl.bind_push_qualification_request(bad_req, actor="owner")
        with self.assertRaises(QualificationStateError):
            ctl.mark_push_qualification_dispatched("QUAL-0002", "commit", "manifest")
        areq = ctl.request_authorisation("QUAL-0002", agent="owner", ttl_seconds=60)
        self.aps.decide(areq["id"], "owner", True)
        ctl.authorise("QUAL-0002", areq["id"], agent="owner")
        self.assertEqual(ctl.store.get("QUAL-0002")["state"], QUALIFICATION_AUTHORISED)
        running = ctl.mark_push_qualification_dispatched("QUAL-0002", "trigger-commit-sha",
                                                         "trigger-manifest-digest", actor="owner")
        self.assertEqual(running["state"], QUALIFICATION_RUNNING)
        self.assertEqual(running["dispatch"]["mode"], "push-trigger")
        self.assertEqual(running["dispatch"]["publication_manifest"], "trigger-manifest-digest")

    def test_workflow_files_pin_image_and_harden_container(self):
        for rel in (".github/workflows/isolated-worker.yml",
                    ".github/workflows/isolated-worker-qualification.yml"):
            text = open(os.path.join(REPO, rel), encoding="utf-8").read()
            self.assertIn("python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14", text)
            for token in ("--network none", "--read-only", "--cap-drop ALL", "--user 65534:65534",
                          "no-new-privileges", "--memory 256m", "--pids-limit 64", "--cpus 1",
                          "persist-credentials: false", "permissions:"):
                self.assertIn(token, text, (rel, token))
            self.assertNotIn("${{ secrets.", text)
        qual = open(os.path.join(REPO, ".github/workflows/isolated-worker-qualification.yml"), encoding="utf-8").read()
        for key in ("qualification_id", "challenge_nonce", "config_digest"):
            self.assertIn(key, qual)
        self.assertNotIn("job_spec:", qual)
        self.assertNotIn("commands:", qual)

if __name__ == "__main__":
    unittest.main()
