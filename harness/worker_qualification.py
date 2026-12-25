"""Round 23 isolation qualification lifecycle and restricted bootstrap mechanism.

This module resolves the bootstrap deadlock separately from general worker dispatch:
- General AgentBridge dispatch still requires an already validated, owner-authorised proof.
- A narrowly authorised qualification controller can dispatch ONLY a fixed, reviewed synthetic
  probe workflow/configuration after owner approval; it rejects arbitrary commands, job specs,
  workflow refs and container images.
- Qualification proof is bound to exact configuration, challenge nonce, workflow run evidence,
  image digest and validity period, and must be independently verified before owner operational
  approval. Proofs cannot auto-promote to operational approval.
"""
import hashlib
import json
import os
import secrets
import time

from .worker_adapters import (PROOF_SCHEMA, validate_isolation_proof, VALID_MECHANISMS)
from .workers import WorkerError, WorkerAuthorizationError, WorkerContractError

QUAL_SCHEMA = "worker-qualifications/v1"
FIXED_PROBE_VERSION = "iso-probe-1"
FIXED_POLICY_VERSION = "isolation-policy-1"
FIXED_PROOF_TTL_SECONDS = 86400
FIXED_RUNTIME_CONFIG_DIGEST = "sha256:c74ce9867e6041843627a06c80344ac329833dba8a508293087e50cd91245440"
FIXED_CONTAINER_IMAGE = "python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14"
FIXED_CONTAINER_IMAGE_DIGEST = "sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14"
ALLOWED_ENVIRONMENTS = {"github-actions", "crabbox", "local-container"}
ALLOWED_WORKFLOWS = {"github-actions": {".github/workflows/isolated-worker-qualification.yml",
                                            ".github/workflows/isolated-worker-qualification-push.yml"}}
ALLOWED_IMAGES = {
    "python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14":
        "sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14",
}
ALLOWED_CONFIG_KEYS = {"repository", "ref", "workflow", "operational_workflow", "workflow_file_blob_sha",
                       "container_image", "container_image_digest", "runtime_config_digest",
                       "network_policy", "probe_version", "policy_version", "source_revision"}
ALLOWED_OPERATIONAL_WORKFLOWS = {".github/workflows/isolated-worker.yml"}

UNCONFIGURED = "UNCONFIGURED"
CANDIDATE = "CANDIDATE"
QUALIFICATION_AUTHORISED = "QUALIFICATION_AUTHORISED"
QUALIFICATION_RUNNING = "QUALIFICATION_RUNNING"
QUALIFICATION_FAILED = "QUALIFICATION_FAILED"
PROOF_PENDING_REVIEW = "PROOF_PENDING_REVIEW"
QUALIFIED = "QUALIFIED"
OPERATIONALLY_APPROVED = "OPERATIONALLY_APPROVED"
SUSPENDED = "SUSPENDED"
REVOKED = "REVOKED"
EXPIRED = "EXPIRED"
STATES = {UNCONFIGURED, CANDIDATE, QUALIFICATION_AUTHORISED, QUALIFICATION_RUNNING,
          QUALIFICATION_FAILED, PROOF_PENDING_REVIEW, QUALIFIED, OPERATIONALLY_APPROVED,
          SUSPENDED, REVOKED, EXPIRED}
TRANSITIONS = {
    UNCONFIGURED: {CANDIDATE},
    CANDIDATE: {QUALIFICATION_AUTHORISED, REVOKED, EXPIRED},
    QUALIFICATION_AUTHORISED: {QUALIFICATION_RUNNING, QUALIFICATION_FAILED, REVOKED, EXPIRED},
    QUALIFICATION_RUNNING: {PROOF_PENDING_REVIEW, QUALIFICATION_FAILED, REVOKED, EXPIRED},
    PROOF_PENDING_REVIEW: {QUALIFIED, QUALIFICATION_FAILED, REVOKED, EXPIRED},
    QUALIFIED: {OPERATIONALLY_APPROVED, QUALIFICATION_FAILED, SUSPENDED, REVOKED, EXPIRED},
    OPERATIONALLY_APPROVED: {SUSPENDED, REVOKED, EXPIRED},
    SUSPENDED: {QUALIFIED, REVOKED, EXPIRED},
    QUALIFICATION_FAILED: {CANDIDATE, REVOKED},
    REVOKED: set(), EXPIRED: set(),
}

class QualificationError(WorkerError): pass
class QualificationStateError(QualificationError): pass
class QualificationAuthorizationError(QualificationError): pass
class QualificationProofError(QualificationError): pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")

def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()

def _norm_digest(v):
    if not isinstance(v, str) or not v: return None
    s = v[7:] if v.startswith("sha256:") else v
    if len(s) != 64 or any(c not in "0123456789abcdefABCDEF" for c in s): return None
    return s.lower()

def validate_qualification_config(environment, config):
    """Only fixed reviewed synthetic qualification configuration is allowed; arbitrary payloads,
    commands, workflow refs and images are rejected."""
    reasons = []
    if environment not in ALLOWED_ENVIRONMENTS:
        reasons.append("unsupported qualification environment: %r" % (environment,))
    if not isinstance(config, dict):
        return {"ok": False, "reasons": ["qualification config must be an object"]}
    extra = set(config.keys()) - ALLOWED_CONFIG_KEYS
    if extra:
        reasons.append("arbitrary/unsupported qualification config keys rejected: %s" % sorted(extra))
    for forbidden in ("commands", "job_spec", "project_payload", "script", "env", "secrets"):
        if forbidden in config:
            reasons.append("arbitrary payload key rejected: %s" % forbidden)
    if environment == "github-actions":
        if config.get("repository") != "jayprophit/Pi-Agent":
            reasons.append("qualification repository not allowlisted")
        if config.get("ref") != "foundation-hardening":
            reasons.append("qualification ref must be foundation-hardening")
        if config.get("workflow") not in ALLOWED_WORKFLOWS["github-actions"]:
            reasons.append("qualification workflow ref not allowlisted")
        if config.get("operational_workflow") is not None and config.get("operational_workflow") not in ALLOWED_OPERATIONAL_WORKFLOWS:
            reasons.append("operational workflow ref not allowlisted")
        wf_blob = config.get("workflow_file_blob_sha")
        if not isinstance(wf_blob, str) or len(wf_blob) != 40 or any(c not in "0123456789abcdefABCDEF" for c in wf_blob):
            reasons.append("workflow_file_blob_sha must be a 40-hex git blob SHA")
    elif config.get("workflow") is not None:
        reasons.append("workflow only permitted for github-actions qualification")
    img = config.get("container_image")
    if img not in ALLOWED_IMAGES:
        reasons.append("container image not allowlisted/pinned by digest")
    else:
        if _norm_digest(config.get("container_image_digest")) != _norm_digest(ALLOWED_IMAGES[img]):
            reasons.append("container_image_digest does not match pinned allowlist digest")
    if _norm_digest(config.get("runtime_config_digest")) != _norm_digest(FIXED_RUNTIME_CONFIG_DIGEST):
        reasons.append("runtime_config_digest must match the fixed reviewed runtime configuration digest")
    if config.get("network_policy") != "none":
        reasons.append("qualification network_policy must be none")
    if config.get("probe_version") != FIXED_PROBE_VERSION:
        reasons.append("probe_version must be fixed reviewed version %s" % FIXED_PROBE_VERSION)
    if config.get("policy_version") != FIXED_POLICY_VERSION:
        reasons.append("policy_version must be %s" % FIXED_POLICY_VERSION)
    if not config.get("source_revision"):
        reasons.append("source_revision binding required")
    return {"ok": not reasons, "reasons": reasons}

def prepare_push_qualification_request(qualification_id, source_revision, workflow_path,
                                        workflow_file_blob_sha, publication_changed_files,
                                        publication_blob_shas, baseline_publication_manifest,
                                        challenge_nonce=None, repository="jayprophit/Pi-Agent",
                                        ref="foundation-hardening",
                                        operational_workflow=".github/workflows/isolated-worker.yml"):
    """Build a fresh QUAL-0002-style one-shot push qualification request (ISO-017/ISO-018).

    Must be called after the correction commit is published so source_revision and workflow blob
    bindings are exact; a new nonce is generated unless supplied. Does not trigger anything.
    """
    request_path = ".github/qualification-requests/%s.json" % qualification_id
    cfg = {"repository": repository, "ref": ref, "workflow": workflow_path,
           "operational_workflow": operational_workflow,
           "workflow_file_blob_sha": workflow_file_blob_sha,
           "container_image": FIXED_CONTAINER_IMAGE,
           "container_image_digest": FIXED_CONTAINER_IMAGE_DIGEST,
           "runtime_config_digest": FIXED_RUNTIME_CONFIG_DIGEST,
           "network_policy": "none", "probe_version": FIXED_PROBE_VERSION,
           "policy_version": FIXED_POLICY_VERSION, "source_revision": source_revision}
    v = validate_qualification_config("github-actions", cfg)
    if not v["ok"]:
        raise QualificationContractError("invalid qualification request config: " + "; ".join(v["reasons"]))
    nonce = challenge_nonce or ("qual-" + secrets.token_urlsafe(18))
    if not isinstance(nonce, str) or len(nonce) < 16:
        raise QualificationContractError("challenge_nonce must be >=16 chars")
    scope = sorted(set(publication_changed_files) | {request_path})
    blobs = {k: v for k, v in publication_blob_shas.items() if k in scope and k != request_path}
    if sorted(blobs.keys()) != sorted(p for p in scope if p != request_path):
        raise QualificationContractError("publication_blob_shas must cover every changed file except request")
    if blobs.get(workflow_path) != workflow_file_blob_sha:
        raise QualificationContractError("workflow_file_blob_sha must match publication_blob_shas")
    digest = _digest(cfg)
    return {"schema": "worker-qualification-request/v1", "qualification_id": qualification_id,
            "repository": repository, "ref": ref, "workflow": workflow_path,
            "operational_workflow": operational_workflow,
            "request_path": request_path, "approved_head": source_revision,
            "expected_parent": source_revision, "source_revision": source_revision,
            "baseline_publication_manifest": baseline_publication_manifest,
            "qualification_publication_manifest_binding": "external-repo-batch-manifest-approval",
            "container_image": FIXED_CONTAINER_IMAGE, "container_image_digest": FIXED_CONTAINER_IMAGE_DIGEST,
            "runtime_config_digest": FIXED_RUNTIME_CONFIG_DIGEST, "probe_version": FIXED_PROBE_VERSION,
            "policy_version": FIXED_POLICY_VERSION, "network_policy": "none",
            "challenge_nonce": nonce, "config_digest": digest, "one_shot": True,
            "requested_by": "Pi-Agent Round 23 qualification hardening",
            "owner_approval": "external repo_batch manifest approval required before publication/execution",
            "publication_changed_files": scope,
            "workflow_file_blob_sha": workflow_file_blob_sha,
            "workflow_revision": workflow_file_blob_sha,
            "publication_blob_shas": blobs}

class QualificationStore:
    DOC = "worker_qualifications"
    def __init__(self, state_root):
        from .store import JsonStore
        self.root = os.path.abspath(state_root)
        self.store = JsonStore(state_root)
        self._d = self.store.read(self.DOC, {"schema": QUAL_SCHEMA, "seq": 0, "qualifications": {}, "used_proofs": {}, "used_nonces": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != QUAL_SCHEMA:
            self._d = {"schema": QUAL_SCHEMA, "seq": 0, "qualifications": {}, "used_proofs": {}, "used_nonces": {}}

    def _lock(self): return self.store.lock(self.DOC, timeout=10.0)
    def _reload(self):
        d = self.store.read(self.DOC, {"schema": QUAL_SCHEMA, "seq": 0, "qualifications": {}, "used_proofs": {}, "used_nonces": {}})
        if not isinstance(d, dict) or d.get("schema") != QUAL_SCHEMA:
            d = {"schema": QUAL_SCHEMA, "seq": 0, "qualifications": {}, "used_proofs": {}, "used_nonces": {}}
        self._d = d
    def _save(self):
        self._d["updated_at"] = _now(); self.store.write(self.DOC, self._d)
    def _audit(self, event, **kw):
        rec = {"at": _now(), "event": event}; rec.update(kw); self.store.append_jsonl("audit", rec)

    def create(self, environment, config, config_digest, challenge_nonce, actor="owner", qualification_id=None):
        lock = self._lock()
        try:
            self._reload()
            if qualification_id is not None:
                if not isinstance(qualification_id, str) or not qualification_id.startswith("QUAL-") or not qualification_id[5:].isdigit():
                    raise QualificationContractError("invalid qualification id: %r" % (qualification_id,))
                if qualification_id in (self._d.get("qualifications") or {}):
                    raise QualificationStateError("qualification id already exists: %s" % qualification_id)
                qid = qualification_id
                self._d["seq"] = max(int(self._d.get("seq", 0)), int(qualification_id[5:]))
            else:
                self._d["seq"] = int(self._d.get("seq", 0)) + 1
                qid = "QUAL-%04d" % self._d["seq"]
            now = _now()
            rec = {"id": qid, "schema": QUAL_SCHEMA, "environment": environment,
                   "config": dict(config), "config_digest": config_digest,
                   "challenge_nonce": challenge_nonce, "state": CANDIDATE,
                   "created_at": now, "updated_at": now, "actor": actor,
                   "approval_id": None, "dispatch": None, "proof": None,
                   "proof_digest": None, "provider_evidence": None, "verification": None,
                   "operational_approval_id": None, "failure_reason": None,
                   "history": [{"at": now, "event": "candidate", "by": actor, "state": CANDIDATE}]}
            self._d["qualifications"][qid] = rec
            self._save(); self._audit("qualification_candidate", qualification=qid, environment=environment, by=actor)
            return rec
        finally: self.store.unlock(lock)

    def get(self, qid):
        self._reload()
        rec = self._d["qualifications"].get(qid)
        if not rec: raise QualificationStateError("no such qualification: %s" % qid)
        return rec

    def list(self):
        self._reload()
        return sorted(self._d["qualifications"].values(), key=lambda x: x.get("id", ""))

    def _transition_locked(self, rec, to, actor, reason=None, **fields):
        cur = rec.get("state")
        if to not in TRANSITIONS.get(cur, set()):
            raise QualificationStateError("cannot move qualification %s from %s to %s" % (rec.get("id"), cur, to))
        rec["state"] = to; rec["updated_at"] = _now()
        for k, v in fields.items():
            if k in ("id", "schema", "created_at", "history", "state"):
                continue
            rec[k] = v
        rec.setdefault("history", []).append({"at": _now(), "event": "transition", "from": cur, "to": to, "by": actor, "reason": reason})
        self._save(); self._audit("qualification_transition", qualification=rec.get("id"), from_state=cur, to=to, by=actor)
        return rec

    def transition(self, qid, to, actor="owner", reason=None, **fields):
        lock = self._lock()
        try:
            self._reload(); rec = self._d["qualifications"].get(qid)
            if not rec: raise QualificationStateError("no such qualification: %s" % qid)
            return self._transition_locked(rec, to, actor, reason=reason, **fields)
        finally: self.store.unlock(lock)

    def update_fields(self, qid, actor="owner", **fields):
        lock = self._lock()
        try:
            self._reload(); rec = self._d["qualifications"].get(qid)
            if not rec: raise QualificationStateError("no such qualification: %s" % qid)
            for k, v in fields.items():
                if k in ("id", "schema", "created_at", "history", "state"): continue
                rec[k] = v
            rec["updated_at"] = _now(); self._save(); return rec
        finally: self.store.unlock(lock)

    def mark_used_proof(self, qid, proof_digest, challenge_nonce):
        lock = self._lock()
        try:
            self._reload()
            if proof_digest in (self._d.get("used_proofs") or {}):
                raise QualificationProofError("replayed isolation proof rejected")
            if challenge_nonce in (self._d.get("used_nonces") or {}):
                raise QualificationProofError("replayed qualification challenge nonce rejected")
            self._d.setdefault("used_proofs", {})[proof_digest] = qid
            self._d.setdefault("used_nonces", {})[challenge_nonce] = qid
            self._save(); return True
        finally: self.store.unlock(lock)

    def ingest_proof_record(self, qid, proof, proof_digest, provider_evidence, actor="owner",
                            raw_proof=None, raw_proof_sha256=None, artifact_zip_sha256=None,
                            proof_file_sha256=None):
        lock = self._lock()
        try:
            self._reload(); rec = self._d["qualifications"].get(qid)
            if not rec: raise QualificationStateError("no such qualification: %s" % qid)
            if rec.get("state") != QUALIFICATION_RUNNING:
                raise QualificationStateError("proof only accepted while qualification is running (state=%s)" % rec.get("state"))
            if proof_digest in (self._d.get("used_proofs") or {}):
                raise QualificationProofError("replayed isolation proof rejected")
            nonce = proof.get("challenge_nonce")
            if nonce in (self._d.get("used_nonces") or {}):
                raise QualificationProofError("replayed qualification challenge nonce rejected")
            rec["proof"] = proof; rec["proof_digest"] = proof_digest
            rec["raw_proof"] = raw_proof if raw_proof is not None else {k: v for k, v in proof.items() if k != "provider_evidence"}
            rec["raw_proof_sha256"] = raw_proof_sha256
            rec["artifact_zip_sha256"] = artifact_zip_sha256
            rec["proof_file_sha256"] = proof_file_sha256
            rec["provider_evidence"] = provider_evidence
            self._d.setdefault("used_proofs", {})[proof_digest] = qid
            self._d.setdefault("used_nonces", {})[nonce] = qid
            self._transition_locked(rec, PROOF_PENDING_REVIEW, actor, reason="proof ingested; pending independent review")
            return rec
        finally: self.store.unlock(lock)

class QualificationController:
    def __init__(self, state_root, approvals=None, transport=None, provider_verifier=None, now=None):
        self.st = os.path.abspath(state_root)
        self.store = QualificationStore(self.st)
        self.approvals = approvals
        self.transport = transport
        self.provider_verifier = provider_verifier
        self._now = now

    def _time(self):
        if callable(self._now): return self._now()
        if isinstance(self._now, (int, float)): return self._now
        return time.time()

    def _aps(self):
        from .approvals import Approvals
        return self.approvals if isinstance(self.approvals, Approvals) else Approvals(self.st)

    def configure_candidate(self, environment, config, actor="owner"):
        v = validate_qualification_config(environment, config)
        if not v["ok"]:
            raise QualificationContractError("invalid qualification config: " + "; ".join(v["reasons"]))
        digest = _digest(config)
        nonce = secrets.token_urlsafe(24)
        return self.store.create(environment, config, digest, nonce, actor=actor)

    def bind_push_qualification_request(self, request, actor="owner"):
        """Create/validate a durable qualification record bound to an exact push request.

        The request config, nonce and digest are validated and stored before any external
        publication/execution; the record uses the real CANDIDATE lifecycle.
        """
        if not isinstance(request, dict) or request.get("schema") != "worker-qualification-request/v1":
            raise QualificationContractError("invalid push qualification request schema")
        cfg_keys = ("repository", "ref", "workflow", "operational_workflow", "workflow_file_blob_sha",
                    "container_image", "container_image_digest", "runtime_config_digest",
                    "network_policy", "probe_version", "policy_version", "source_revision")
        cfg = {k: request.get(k) for k in cfg_keys if request.get(k) is not None}
        v = validate_qualification_config("github-actions", cfg)
        if not v["ok"]:
            raise QualificationContractError("invalid push qualification config: " + "; ".join(v["reasons"]))
        if _digest(cfg) != request.get("config_digest"):
            raise QualificationContractError("push qualification config_digest does not match bound configuration")
        qid = request.get("qualification_id")
        nonce = request.get("challenge_nonce")
        if not isinstance(qid, str) or not qid.startswith("QUAL-") or not qid[5:].isdigit():
            raise QualificationContractError("invalid qualification_id in request")
        if not isinstance(nonce, str) or len(nonce) < 16:
            raise QualificationContractError("invalid challenge_nonce in request")
        existing = None
        try:
            existing = self.store.get(qid)
        except Exception:
            existing = None
        if existing:
            if existing.get("config_digest") != request.get("config_digest") or existing.get("challenge_nonce") != nonce:
                raise QualificationStateError("existing qualification %s does not match push request" % qid)
            return existing
        rec = self.store.create("github-actions", cfg, request["config_digest"], nonce, actor=actor,
                                qualification_id=qid)
        self.store.update_fields(qid, actor=actor, push_request_path=request.get("request_path"),
                                 push_request_manifest_binding=request.get("qualification_publication_manifest_binding"))
        return self.store.get(qid)

    def mark_push_qualification_dispatched(self, qid, publication_commit, publication_manifest, actor="owner"):
        rec = self.store.get(qid)
        if rec.get("state") != QUALIFICATION_AUTHORISED:
            raise QualificationStateError("qualification %s must be QUALIFICATION_AUTHORISED before push dispatch" % qid)
        if not publication_commit or not publication_manifest:
            raise QualificationContractError("publication commit and manifest required for push dispatch binding")
        return self.store.transition(qid, QUALIFICATION_RUNNING, actor=actor,
                                     reason="one-shot push qualification publication dispatch",
                                     dispatch={"mode": "push-trigger", "publication_commit": publication_commit,
                                               "publication_manifest": publication_manifest,
                                               "request_path": rec.get("push_request_path")})

    def request_authorisation(self, qid, agent="owner", ttl_seconds=300, reason=None):
        rec = self.store.get(qid)
        if rec.get("state") != CANDIDATE:
            raise QualificationStateError("qualification %s is not CANDIDATE" % qid)
        resource = "%s@%s" % (rec["environment"], rec["config_digest"])
        req = self._aps().request(agent, "qualify_worker_isolation", task=qid,
                                  reason=reason or ("qualification of %s" % qid), uses=1,
                                  ttl_seconds=ttl_seconds, resource=resource,
                                  payload_digest=rec["config_digest"])
        self.store.update_fields(qid, actor=agent, approval_id=req["id"])
        return req

    def authorise(self, qid, approval_id, agent="owner", task=None):
        rec = self.store.get(qid)
        if rec.get("state") != CANDIDATE:
            raise QualificationStateError("qualification %s is not CANDIDATE" % qid)
        resource = "%s@%s" % (rec["environment"], rec["config_digest"])
        ok = self._aps().consume(approval_id, agent, "qualify_worker_isolation",
                                 task=task if task is not None else qid,
                                 resource=resource, payload_digest=rec["config_digest"])
        if not ok:
            raise QualificationAuthorizationError("qualification authorisation missing, expired, consumed or binding mismatch")
        return self.store.transition(qid, QUALIFICATION_AUTHORISED, actor=agent, reason="owner qualification authorisation consumed",
                                     approval_id=approval_id)

    def dispatch_qualification(self, qid, actor="owner"):
        rec = self.store.get(qid)
        if rec.get("state") != QUALIFICATION_AUTHORISED:
            raise QualificationStateError("qualification %s is not QUALIFICATION_AUTHORISED" % qid)
        if self.transport is None:
            raise QualificationError("no restricted qualification transport configured")
        pf = self.transport.preflight(rec) if hasattr(self.transport, "preflight") else {"available": True, "reasons": []}
        if not pf.get("available"):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="transport unavailable: " + "; ".join(pf.get("reasons") or []),
                                  failure_reason="transport-unavailable")
            raise QualificationError("qualification transport unavailable: " + "; ".join(pf.get("reasons") or []))
        try:
            out = self.transport.dispatch_qualification(rec)
        except Exception as e:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason=str(e), failure_reason="dispatch-failed")
            raise
        return self.store.transition(qid, QUALIFICATION_RUNNING, actor=actor, reason="qualification probe dispatched",
                                     dispatch=out)

    def ingest_proof(self, qid, proof, provider_evidence, proof_bytes, artifact_zip_sha256,
                     provider_verifier=None, actor="owner"):
        """Ingest a raw proof artifact with ISO-017/ISO-018 authenticity enforcement.

        - Recomputes the proof content digest (raw proof must not be altered after generation).
        - Binds exact downloaded artifact ZIP SHA-256 and extracted proof bytes SHA-256 to
          independently verified provider metadata.
        - Verifies provider run head/trigger commit, workflow commit/blob and source revision are
          distinct and correctly bound.
        - Preserves raw proof and provider evidence separately.
        """
        rec = self.store.get(qid)
        if rec.get("state") != QUALIFICATION_RUNNING:
            raise QualificationStateError("qualification %s is not QUALIFICATION_RUNNING" % qid)
        if not isinstance(proof_bytes, (bytes, bytearray)):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="exact proof artifact bytes required", failure_reason="missing-proof-bytes")
            raise QualificationProofError("exact downloaded proof artifact bytes are required")
        try:
            proof_from_bytes = json.loads(bytes(proof_bytes).decode("utf-8"))
        except Exception as e:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="proof bytes unreadable: %s" % e, failure_reason="invalid-proof-bytes")
            raise QualificationProofError("downloaded proof bytes are not valid JSON: %s" % e)
        if not isinstance(proof_from_bytes, dict) or proof_from_bytes != proof:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="supplied proof object does not match authenticated proof bytes", failure_reason="proof-bytes-object-mismatch")
            raise QualificationProofError("supplied proof object does not match authenticated downloaded proof bytes")
        proof = proof_from_bytes
        cfg = rec["config"]
        expected = {
            "repository": cfg.get("repository"), "source_revision": cfg.get("source_revision"),
            "workflow_ref": cfg.get("workflow"),
            "workflow_file_blob_sha": cfg.get("workflow_file_blob_sha"),
            "container_image": cfg.get("container_image"),
            "container_image_digest": cfg.get("container_image_digest"),
            "runtime_config_digest": cfg.get("runtime_config_digest"),
            "probe_version": cfg.get("probe_version"), "policy_version": cfg.get("policy_version"),
            "challenge_nonce": rec.get("challenge_nonce"),
        }
        # Raw proof digest is recomputed by validate_isolation_proof (ISO-018).
        v = validate_isolation_proof(proof, now=self._time(), expected=expected, require_provider_evidence=False)
        if not v["ok"]:
            try: self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="invalid proof: " + "; ".join(v["reasons"]), failure_reason="invalid-proof")
            except Exception: pass
            raise QualificationProofError("isolation proof rejected: " + "; ".join(v["reasons"]))
        proof_bytes_sha = hashlib.sha256(bytes(proof_bytes)).hexdigest()
        zip_sha = _norm_digest(artifact_zip_sha256)
        if not zip_sha:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="artifact ZIP sha256 required", failure_reason="missing-artifact-digest")
            raise QualificationProofError("exact downloaded artifact ZIP SHA-256 is required")
        if not isinstance(provider_evidence, dict):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider evidence missing", failure_reason="missing-provider-evidence")
            raise QualificationProofError("independent provider execution evidence required")
        verifier = provider_verifier or self.provider_verifier
        if not callable(verifier):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="independent provider verifier not configured", failure_reason="provider-verifier-unavailable")
            raise QualificationProofError("independent provider execution evidence verifier is required")
        try:
            canonical = verifier(provider_evidence)
        except Exception as e:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider verification failed: %s" % e, failure_reason="provider-verification-failed")
            raise QualificationProofError("provider evidence verification failed: %s" % e)
        if not isinstance(canonical, dict):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider verifier returned invalid evidence", failure_reason="provider-verification-failed")
            raise QualificationProofError("provider verifier returned invalid evidence")
        required = ("provider", "run_id", "run_attempt", "artifact_id", "artifact_digest",
                    "proof_file_sha256", "workflow_blob_sha", "head_sha", "workflow_ref",
                    "repository", "conclusion", "retrieved_at")
        for k in required:
            if canonical.get(k) in (None, "") or str(canonical.get(k)) != str(provider_evidence.get(k)):
                self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider evidence mismatch: %s" % k, failure_reason="provider-evidence-mismatch")
                raise QualificationProofError("provider evidence mismatch or fabricated field: %s" % k)
        if canonical.get("conclusion") != "success":
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider conclusion not success", failure_reason="provider-run-failed")
            raise QualificationProofError("provider execution conclusion is not success")
        if _norm_digest(canonical.get("artifact_digest")) != zip_sha:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="downloaded artifact ZIP digest mismatch", failure_reason="artifact-digest-mismatch")
            raise QualificationProofError("downloaded artifact ZIP SHA-256 does not match verified provider metadata")
        if _norm_digest(canonical.get("proof_file_sha256")) != proof_bytes_sha:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="extracted proof bytes digest mismatch", failure_reason="proof-bytes-digest-mismatch")
            raise QualificationProofError("extracted proof bytes SHA-256 does not match verified provider metadata")
        if canonical.get("workflow_ref") != cfg.get("workflow") or canonical.get("repository") != cfg.get("repository"):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider repository/workflow mismatch", failure_reason="provider-workflow-mismatch")
            raise QualificationProofError("provider repository/workflow mismatch")
        if str(canonical.get("workflow_blob_sha")).lower() != str(cfg.get("workflow_file_blob_sha")).lower():
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider workflow blob mismatch", failure_reason="provider-workflow-blob-mismatch")
            raise QualificationProofError("provider workflow blob SHA does not match approved workflow_file_blob_sha")
        # ISO-017: trigger/workflow commit is the provider run head SHA; source revision is the
        # separately approved baseline under test and legitimately differs.
        if str(proof.get("trigger_commit")) != str(canonical.get("head_sha")) or str(proof.get("workflow_commit")) != str(canonical.get("head_sha")):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="trigger/workflow commit does not match provider run head SHA", failure_reason="provider-head-mismatch")
            raise QualificationProofError("trigger/workflow commit does not match provider run head SHA")
        if str(proof.get("workflow_run_id")) != str(canonical.get("run_id")) or str(proof.get("workflow_run_attempt")) != str(canonical.get("run_attempt")):
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="provider run identity mismatch", failure_reason="provider-run-mismatch")
            raise QualificationProofError("provider run identity does not match proof")
        bound = dict(proof)
        bound["provider_evidence"] = {k: canonical.get(k) for k in ("provider", "run_id", "run_attempt", "artifact_id",
                                                                   "artifact_digest", "proof_file_sha256", "workflow_blob_sha",
                                                                   "head_sha", "workflow_ref", "repository", "retrieved_at", "conclusion")}
        v2 = validate_isolation_proof(bound, now=self._time(), expected=expected, require_provider_evidence=True)
        if not v2["ok"]:
            self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="bound proof invalid: " + "; ".join(v2["reasons"]), failure_reason="invalid-bound-proof")
            raise QualificationProofError("bound isolation proof rejected: " + "; ".join(v2["reasons"]))
        proof_digest = _digest(bound)
        try:
            return self.store.ingest_proof_record(qid, bound, proof_digest, canonical, actor=actor,
                                                  raw_proof=proof, raw_proof_sha256="sha256:" + proof_bytes_sha,
                                                  artifact_zip_sha256="sha256:" + zip_sha,
                                                  proof_file_sha256="sha256:" + proof_bytes_sha)
        except QualificationProofError:
            try: self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="proof replay rejected", failure_reason="replay")
            except Exception: pass
            raise

    def record_independent_verification(self, qid, reviewer_identity, verdict, evidence_digest, actor="owner", notes=None):
        rec = self.store.get(qid)
        if rec.get("state") != PROOF_PENDING_REVIEW:
            raise QualificationStateError("qualification %s is not PROOF_PENDING_REVIEW" % qid)
        if not reviewer_identity or reviewer_identity == actor:
            raise QualificationAuthorizationError("independent reviewer identity must differ from actor/implementer")
        if verdict not in ("PASS", "PASS_WITH_NON_BLOCKING_FINDINGS", "FAIL"):
            raise QualificationError("invalid reviewer verdict")
        if verdict == "FAIL":
            return self.store.transition(qid, QUALIFICATION_FAILED, actor=actor, reason="independent verification FAIL",
                                         verification={"reviewer": reviewer_identity, "verdict": verdict, "evidence_digest": evidence_digest, "notes": notes},
                                         failure_reason="independent-review-failed")
        if not _norm_digest(evidence_digest):
            raise QualificationProofError("review evidence_digest must be sha256")
        return self.store.transition(qid, QUALIFIED, actor=actor, reason="independent verification passed",
                                     verification={"reviewer": reviewer_identity, "verdict": verdict, "evidence_digest": evidence_digest, "notes": notes})

    def request_operational_approval(self, qid, agent="owner", ttl_seconds=300, reason=None):
        rec = self.store.get(qid)
        if rec.get("state") != QUALIFIED:
            raise QualificationStateError("qualification %s is not QUALIFIED" % qid)
        resource = "%s@%s" % (rec["environment"], rec["config_digest"])
        req = self._aps().request(agent, "approve_operational_worker", task=qid,
                                  reason=reason or ("operational approval for %s" % qid), uses=1,
                                  ttl_seconds=ttl_seconds, resource=resource,
                                  payload_digest=rec.get("proof_digest"))
        return req

    def approve_operational(self, qid, approval_id, agent="owner", task=None):
        rec = self.store.get(qid)
        if rec.get("state") != QUALIFIED:
            raise QualificationStateError("qualification %s is not QUALIFIED" % qid)
        v = validate_isolation_proof(rec.get("proof"), now=self._time())
        if not v["ok"]:
            self.store.transition(qid, EXPIRED, actor=agent, reason="proof invalid/expired before operational approval")
            raise QualificationProofError("cannot approve operational worker: " + "; ".join(v["reasons"]))
        resource = "%s@%s" % (rec["environment"], rec["config_digest"])
        ok = self._aps().consume(approval_id, agent, "approve_operational_worker",
                                 task=task if task is not None else qid,
                                 resource=resource, payload_digest=rec.get("proof_digest"))
        if not ok:
            raise QualificationAuthorizationError("operational approval missing, expired, consumed or binding mismatch")
        return self.store.transition(qid, OPERATIONALLY_APPROVED, actor=agent, reason="owner operational approval consumed",
                                     operational_approval_id=approval_id)

    def suspend(self, qid, reason, actor="owner"):
        return self.store.transition(qid, SUSPENDED, actor=actor, reason=reason)

    def revoke(self, qid, reason, actor="owner"):
        return self.store.transition(qid, REVOKED, actor=actor, reason=reason)

    def expire_if_due(self, qid, actor="system"):
        rec = self.store.get(qid)
        proof = rec.get("proof")
        if proof:
            v = validate_isolation_proof(proof, now=self._time())
            if any("expired" in r for r in v["reasons"]):
                if rec.get("state") in (CANDIDATE, QUALIFICATION_AUTHORISED, QUALIFICATION_RUNNING, PROOF_PENDING_REVIEW, QUALIFIED, OPERATIONALLY_APPROVED, SUSPENDED):
                    return self.store.transition(qid, EXPIRED, actor=actor, reason="isolation proof expired")
        return rec

    def invalidate_on_config_change(self, qid, new_config, actor="owner"):
        rec = self.store.get(qid)
        if _digest(new_config) != rec.get("config_digest"):
            if rec.get("state") in (QUALIFICATION_AUTHORISED, QUALIFICATION_RUNNING, PROOF_PENDING_REVIEW, QUALIFIED, OPERATIONALLY_APPROVED, SUSPENDED):
                return self.store.transition(qid, REVOKED, actor=actor, reason="configuration changed; qualification invalidated")
        return rec

    def operational_status(self, qid, config=None):
        rec = self.store.get(qid)
        reasons = []
        if rec.get("state") != OPERATIONALLY_APPROVED:
            reasons.append("qualification state is %s" % rec.get("state"))
        if config is not None and _digest(config) != rec.get("config_digest"):
            reasons.append("configuration changed after qualification")
        v = validate_isolation_proof(rec.get("proof"), now=self._time())
        if not v["ok"]:
            reasons.extend(v["reasons"])
        return {"approved": not reasons, "reasons": reasons, "qualification_id": qid,
                "state": rec.get("state"), "config_digest": rec.get("config_digest")}

    def operational_proof(self, qid, config=None):
        st = self.operational_status(qid, config=config)
        if not st["approved"]:
            raise QualificationProofError("qualification not operationally approved: " + "; ".join(st["reasons"]))
        return self.store.get(qid)["proof"]


def validate_publication_preflight(request, expected, changed_files, before, after, forced=False,
                                   run_attempt=1, request_existed_before=False, head=None,
                                   actual_blob_shas=None):
    """Pure preflight validator for the Option B one-shot push qualification trigger.

    Verifies exact request fields, exact approved publication changed-file scope, exact parent
    and source revision, workflow revision blob binding, one-shot execution and run-attempt=1
    (GitHub re-runs rejected). Unauthorised additional/missing changes are rejected.
    """
    reasons = []
    if not isinstance(request, dict):
        return {"ok": False, "reasons": ["request must be an object"]}
    for k, v in (expected or {}).items():
        if request.get(k) != v:
            reasons.append("request field mismatch: %s" % k)
    if forced is True or str(forced).lower() == "true":
        reasons.append("forced push rejected")
    try:
        if int(run_attempt) != 1:
            reasons.append("workflow re-run attempt rejected (run_attempt must be 1)")
    except Exception:
        reasons.append("invalid run_attempt")
    if before != expected.get("approved_head"):
        reasons.append("parent/before commit does not equal approved_head")
    if head is not None and head != after:
        reasons.append("HEAD does not match push sha")
    if request_existed_before:
        reasons.append("qualification request already existed at parent; repeated execution rejected")
    changed = sorted(set(changed_files or []))
    allowed = sorted(set(expected.get("publication_changed_files") or []))
    if changed != allowed:
        extra = sorted(set(changed) - set(allowed))
        missing = sorted(set(allowed) - set(changed))
        if extra: reasons.append("unauthorised additional changed files: %s" % extra)
        if missing: reasons.append("expected approved changed files missing: %s" % missing)
        if not extra and not missing: reasons.append("changed file scope mismatch")
    # Workflow revision + exact publication content binding (all files except the request itself).
    request_path = expected.get("request_path")
    wf_path = expected.get("workflow")
    scope = list(expected.get("publication_changed_files") or [])
    blob_expected_paths = sorted(p for p in scope if p != request_path)
    req_blobs = request.get("publication_blob_shas")
    if not isinstance(req_blobs, dict):
        reasons.append("request missing publication_blob_shas binding")
    else:
        if sorted(req_blobs.keys()) != blob_expected_paths:
            reasons.append("publication_blob_shas scope mismatch")
        if actual_blob_shas is not None:
            for path in blob_expected_paths:
                if req_blobs.get(path) != actual_blob_shas.get(path):
                    reasons.append("publication blob digest mismatch: %s" % path)
        if wf_path and request.get("workflow_revision") != req_blobs.get(wf_path):
            reasons.append("workflow_revision does not match workflow blob sha")
    if request.get("baseline_publication_manifest") != expected.get("baseline_publication_manifest"):
        reasons.append("baseline publication manifest mismatch")
    if request.get("qualification_publication_manifest_binding") != expected.get("qualification_publication_manifest_binding"):
        reasons.append("qualification publication manifest binding mismatch")
    # For v3 requests carrying workflow_file_blob_sha, recompute config digest using the actual
    # workflow blob at the trigger commit (avoids self-referential digest embedding in workflow).
    if request.get("workflow_file_blob_sha"):
        cfg_keys = ("repository", "ref", "workflow", "operational_workflow", "workflow_file_blob_sha",
                    "container_image", "container_image_digest", "runtime_config_digest",
                    "network_policy", "probe_version", "policy_version", "source_revision")
        cfg = {k: request.get(k) for k in cfg_keys if request.get(k) is not None}
        actual_wf_blob = (actual_blob_shas or {}).get(wf_path)
        if actual_wf_blob is not None:
            cfg["workflow_file_blob_sha"] = actual_wf_blob
        vc = validate_qualification_config("github-actions", cfg)
        if not vc["ok"]:
            reasons.extend("qualification config invalid: " + r for r in vc["reasons"])
        elif request.get("config_digest") != _digest(cfg):
            reasons.append("qualification config_digest does not match bound configuration")
    return {"ok": not reasons, "reasons": reasons}

def validate_operational_dispatch(state_root, qualification_id, adapter, job, now=None):
    """ISO-019 authoritative dispatch gate: retrieve and validate an OPERATIONALLY_APPROVED
    qualification record bound to adapter, worker, environment, workflow, runtime config and job."""
    if not qualification_id:
        raise QualificationAuthorizationError("authoritative qualification_id required for dispatch")
    store = QualificationStore(state_root)
    try:
        rec = store.get(qualification_id)
    except Exception as e:
        raise QualificationAuthorizationError("unknown qualification record: %s" % e)
    reasons = []
    if rec.get("state") != OPERATIONALLY_APPROVED:
        reasons.append("qualification state is %s (requires OPERATIONALLY_APPROVED)" % rec.get("state"))
    if not rec.get("operational_approval_id"):
        reasons.append("operational approval id missing")
    cfg = rec.get("config") or {}
    vc = validate_qualification_config(rec.get("environment"), cfg)
    if not vc["ok"]:
        reasons.extend(vc["reasons"])
    if _digest(cfg) != rec.get("config_digest"):
        reasons.append("qualification configuration changed after approval")
    proof = rec.get("proof")
    expected = {
        "repository": cfg.get("repository"), "source_revision": cfg.get("source_revision"),
        "workflow_ref": cfg.get("workflow"), "workflow_file_blob_sha": cfg.get("workflow_file_blob_sha"),
        "container_image": cfg.get("container_image"), "container_image_digest": cfg.get("container_image_digest"),
        "runtime_config_digest": cfg.get("runtime_config_digest"), "probe_version": cfg.get("probe_version"),
        "policy_version": cfg.get("policy_version"), "challenge_nonce": rec.get("challenge_nonce"),
    }
    vp = validate_isolation_proof(proof, now=now if now is not None else time.time(),
                                  expected=expected, require_provider_evidence=True)
    if not vp["ok"]:
        reasons.extend("qualification proof invalid: " + r for r in vp["reasons"])
    # Bind exact adapter, worker, environment, workflow and runtime configuration.
    env = rec.get("environment")
    if getattr(adapter, "environment", None) != env or getattr(adapter, "kind", None) != env:
        reasons.append("adapter environment does not match qualification")
    if proof is not None:
        if proof.get("adapter_id") != getattr(adapter, "adapter_id", None):
            reasons.append("adapter identity does not match qualification proof")
        if proof.get("worker_id") != getattr(adapter, "worker_id", None):
            reasons.append("worker identity does not match qualification proof")
        if proof.get("runtime_config_digest") != cfg.get("runtime_config_digest"):
            reasons.append("runtime configuration binding mismatch")
    if getattr(adapter, "workflow", None) is not None:
        expected_workflow = cfg.get("operational_workflow") or cfg.get("workflow")
        if adapter.workflow != expected_workflow:
            reasons.append("adapter workflow does not match qualified workflow binding")
    if getattr(adapter, "repo", None) is not None and adapter.repo != cfg.get("repository"):
        reasons.append("adapter repository does not match qualification")
    # Applicable job policy: synthetic job spec only, no network/credentials, qualified revision.
    spec = (job or {}).get("spec") or {}
    if spec.get("revision") != cfg.get("source_revision"):
        reasons.append("job revision does not match qualified source revision")
    if (spec.get("limits") or {}).get("network") not in (False, None):
        reasons.append("job network policy violates qualification")
    if (spec.get("limits") or {}).get("credentials", "none") != "none":
        reasons.append("job credentials policy violates qualification")
    if reasons:
        raise QualificationAuthorizationError("authoritative operational qualification rejected: " + "; ".join(reasons))
    return rec

class QualificationContractError(QualificationError): pass

class GitHubActionsQualificationTransport:
    """Narrow transport for the fixed qualification workflow only.

    workflow_dispatch requires the workflow to exist on the repository default branch per GitHub
    documentation (verified 2026-12-20). This transport therefore refuses unless the owner has
    explicitly recorded default-branch workflow availability; it never modifies main.
    """
    def __init__(self, repo="jayprophit/Pi-Agent", ref="foundation-hardening",
                 workflow=".github/workflows/isolated-worker-qualification.yml",
                 token_provider=None, http_post=None, owner_approved_config_digest=None,
                 default_branch_workflow_authorised=False):
        self.repo = repo; self.ref = ref; self.workflow = workflow
        self.token_provider = token_provider; self.http_post = http_post
        self.owner_approved_config_digest = owner_approved_config_digest
        self.default_branch_workflow_authorised = bool(default_branch_workflow_authorised)

    def preflight(self, rec):
        reasons = []
        if self.repo != "jayprophit/Pi-Agent": reasons.append("repository not allowlisted")
        if self.ref != "foundation-hardening": reasons.append("ref must be foundation-hardening")
        if self.workflow not in ALLOWED_WORKFLOWS["github-actions"]:
            reasons.append("workflow ref not allowlisted")
        if not self.default_branch_workflow_authorised:
            reasons.append("workflow_dispatch requires workflow on default branch main; owner authorisation to place the fixed qualification workflow there is absent (do not merge to main to bypass)")
        if self.owner_approved_config_digest != rec.get("config_digest"):
            reasons.append("owner-approved qualification config digest mismatch")
        if not callable(self.token_provider): reasons.append("owner-scoped token provider not configured")
        if not callable(self.http_post): reasons.append("GitHub API dispatcher callback not configured")
        return {"available": not reasons, "reasons": reasons}

    def dispatch_qualification(self, rec):
        pf = self.preflight(rec)
        if not pf["available"]:
            raise QualificationAuthorizationError("qualification transport unavailable: " + "; ".join(pf["reasons"]))
        token = self.token_provider()
        if not token: raise QualificationAuthorizationError("owner-scoped GitHub token unavailable")
        payload = {"ref": self.ref,
                   "inputs": {"qualification_id": rec["id"],
                              "challenge_nonce": rec["challenge_nonce"],
                              "config_digest": rec["config_digest"]}}
        url = "https://api.github.com/repos/%s/actions/workflows/%s/dispatches" % (self.repo, self.workflow.split("/")[-1])
        headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"}
        res = self.http_post(url, headers, payload)
        if not res or int(res[0]) not in (200, 201, 204):
            raise QualificationError("qualification workflow dispatch refused: %r" % (res[0] if res else None,))
        return {"dispatched": True, "workflow": self.workflow, "ref": self.ref,
                "qualification_id": rec["id"], "config_digest": rec["config_digest"]}
