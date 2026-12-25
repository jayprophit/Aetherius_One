"""Round 23 isolated worker adapter contracts for three owner-selectable environments.

All adapters are fail-closed. Operational dispatch requires an authoritative
``OPERATIONALLY_APPROVED`` qualification record (validated by AgentBridge/QualificationController)
with a valid, non-simulated ``worker-isolation-proof/v3``. Caller-supplied booleans, strings or
self-declared proof objects are not accepted as substitutes for the qualification authority.
"""
import base64
import hashlib
import json
import os
import shutil
import time

from .workers import WorkerError, WorkerDisabled, WorkerContractError

PROOF_SCHEMA = "worker-isolation-proof/v3"
LEGACY_PROOF_SCHEMAS = {"worker-isolation-proof/v1", "worker-isolation-proof/v2"}
VALID_MECHANISMS = {
    "github-actions-container", "docker-container", "podman-container",
    "vm", "microvm", "crabbox-linux", "kata-container", "gvisor",
}
REQUIRED_PROOF_FLAGS = ("filesystem_confinement", "cross_project_isolation", "credential_absence",
                        "network_restricted", "resource_limits", "process_termination",
                        "cleanup_verified")
REQUIRED_PROOF_BINDINGS = ("adapter_id", "worker_id", "repository", "source_revision",
                           "trigger_commit", "workflow_commit", "workflow_file_blob_sha",
                           "workflow_ref", "workflow_run_id", "workflow_run_attempt",
                           "workflow_run_head_sha", "container_image", "container_image_digest",
                           "runtime_config_digest", "probe_version", "challenge_nonce",
                           "policy_version", "verification_identity")

def _norm_digest(v):
    if not isinstance(v, str) or not v:
        return None
    s = v[7:] if v.startswith("sha256:") else v
    if len(s) != 64 or any(c not in "0123456789abcdefABCDEF" for c in s):
        return None
    return s.lower()

def _norm_git_blob(v):
    if not isinstance(v, str) or len(v) != 40:
        return None
    if any(c not in "0123456789abcdefABCDEF" for c in v):
        return None
    return v.lower()

def proof_core_digest(proof):
    """Canonical sha256 over raw proof content excluding evidence_digest and injected
    provider_evidence (provider evidence is verified and stored separately)."""
    core = {k: v for k, v in proof.items() if k not in ("evidence_digest", "provider_evidence")}
    return "sha256:" + hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

def validate_isolation_proof(proof, now=None, expected=None, require_provider_evidence=True):
    """Validate a v3 isolation proof, independently recomputing its evidence digest."""
    import datetime
    reasons = []
    if not isinstance(proof, dict):
        return {"ok": False, "reasons": ["isolation proof must be an object"]}
    schema = proof.get("schema")
    if schema in LEGACY_PROOF_SCHEMAS:
        reasons.append("legacy %s proof schema is historical only and not accepted for operational isolation" % schema)
    elif schema != PROOF_SCHEMA:
        reasons.append("isolation proof schema mismatch (expected %s)" % PROOF_SCHEMA)
    mech = proof.get("mechanism")
    if mech not in VALID_MECHANISMS:
        reasons.append("unsupported or simulated isolation mechanism: %r" % (mech,))
    for flag in REQUIRED_PROOF_FLAGS:
        if proof.get(flag) is not True:
            reasons.append("isolation proof missing verified %s=true" % flag)
    if proof.get("isolation_verified") is not True:
        reasons.append("isolation_verified must be true")
    if proof.get("simulated") is True or proof.get("mocked") is True:
        reasons.append("simulated/mocked isolation proof is not acceptable")
    digest = _norm_digest(proof.get("evidence_digest"))
    if not digest:
        reasons.append("isolation proof requires sha256 evidence_digest")
    else:
        # ISO-018: independently recompute the proof content digest.
        if proof_core_digest(proof) != proof.get("evidence_digest"):
            reasons.append("isolation proof evidence_digest does not match proof content")
    if not isinstance(proof.get("verified_at"), str) or not proof.get("verified_at"):
        reasons.append("isolation proof requires verified_at timestamp")
    if proof.get("network_policy") not in ("none", "restricted-allowlist"):
        reasons.append("isolation proof must record an explicit network_policy")
    for key in REQUIRED_PROOF_BINDINGS:
        v = proof.get(key)
        if v is None or v == "":
            reasons.append("isolation proof missing required binding: %s" % key)
    for key in ("container_image_digest", "runtime_config_digest"):
        if proof.get(key) is not None and not _norm_digest(proof.get(key)):
            reasons.append("isolation proof %s must be sha256 digest" % key)
    if proof.get("workflow_file_blob_sha") is not None and not _norm_git_blob(proof.get("workflow_file_blob_sha")):
        reasons.append("isolation proof workflow_file_blob_sha must be a 40-hex git blob SHA")
    # ISO-017: source revision, trigger commit, workflow commit and provider run head are distinct
    # bindings and must be internally consistent.
    if proof.get("workflow_run_head_sha") is not None and proof.get("trigger_commit") is not None:
        if str(proof.get("workflow_run_head_sha")) != str(proof.get("trigger_commit")):
            reasons.append("workflow_run_head_sha must equal trigger_commit for push-triggered qualification")
    if proof.get("workflow_commit") is not None and proof.get("trigger_commit") is not None:
        # For a push-triggered workflow, the workflow file is introduced in the trigger commit.
        if str(proof.get("workflow_commit")) != str(proof.get("trigger_commit")):
            reasons.append("workflow_commit must equal trigger_commit for push-triggered qualification")
    try:
        attempt = int(proof.get("workflow_run_attempt"))
        if attempt < 1:
            reasons.append("workflow_run_attempt must be >= 1")
    except Exception:
        reasons.append("workflow_run_attempt must be integer")
    nonce = proof.get("challenge_nonce")
    if not isinstance(nonce, str) or len(nonce) < 16:
        reasons.append("challenge_nonce must be a strong nonce (>=16 chars)")
    if not isinstance(proof.get("claims"), list) or not proof.get("claims"):
        reasons.append("proof must list what claims it establishes")
    if not isinstance(proof.get("limitations"), list) or not proof.get("limitations"):
        reasons.append("proof must list its limitations")
    pe = proof.get("provider_evidence")
    if not isinstance(pe, dict):
        if require_provider_evidence:
            reasons.append("proof must include provider_evidence binding")
    else:
        if pe.get("provider") != "github-actions":
            reasons.append("provider_evidence provider must be github-actions")
        for k in ("run_id", "run_attempt", "artifact_id", "artifact_digest", "proof_file_sha256",
                  "workflow_blob_sha", "head_sha", "retrieved_at"):
            if pe.get(k) in (None, ""):
                reasons.append("provider_evidence missing %s" % k)
        if pe.get("conclusion") != "success":
            reasons.append("provider_evidence conclusion must be success")
        if pe.get("artifact_digest") is not None and not _norm_digest(pe.get("artifact_digest")):
            reasons.append("provider_evidence artifact_digest must be sha256")
        if pe.get("proof_file_sha256") is not None and not _norm_digest(pe.get("proof_file_sha256")):
            reasons.append("provider_evidence proof_file_sha256 must be sha256")
        if pe.get("workflow_blob_sha") is not None and not _norm_git_blob(pe.get("workflow_blob_sha")):
            reasons.append("provider_evidence workflow_blob_sha must be 40-hex git blob SHA")
        if pe.get("run_id") is not None and proof.get("workflow_run_id") is not None and str(pe.get("run_id")) != str(proof.get("workflow_run_id")):
            reasons.append("provider_evidence run_id does not match workflow_run_id")
        if pe.get("run_attempt") is not None and proof.get("workflow_run_attempt") is not None and str(pe.get("run_attempt")) != str(proof.get("workflow_run_attempt")):
            reasons.append("provider_evidence run_attempt does not match workflow_run_attempt")
        if pe.get("head_sha") is not None and proof.get("trigger_commit") is not None and str(pe.get("head_sha")) != str(proof.get("trigger_commit")):
            reasons.append("provider_evidence head_sha does not match trigger_commit")
        if pe.get("workflow_blob_sha") is not None and proof.get("workflow_file_blob_sha") is not None and str(pe.get("workflow_blob_sha")).lower() != str(proof.get("workflow_file_blob_sha")).lower():
            reasons.append("provider_evidence workflow_blob_sha does not match workflow_file_blob_sha")
    vf = proof.get("valid_from"); vu = proof.get("valid_until")
    def _parse(ts):
        if not isinstance(ts, str) or not ts: return None
        try:
            return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return None
    t_from, t_until = _parse(vf), _parse(vu)
    if not t_from or not t_until:
        reasons.append("proof valid_from/valid_until must be ISO timestamps")
    elif t_until <= t_from:
        reasons.append("proof valid_until must be after valid_from")
    else:
        import math
        if now is None:
            now = time.time()
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            reasons.append("time reference invalid; expiry cannot be established")
        else:
            if now < t_from.timestamp():
                reasons.append("isolation proof is not yet valid")
            if now >= t_until.timestamp():
                reasons.append("isolation proof has expired")
    if expected:
        for k, v in expected.items():
            if v is None:
                continue
            got = proof.get(k)
            if k in ("container_image_digest", "runtime_config_digest", "evidence_digest"):
                if _norm_digest(got) != _norm_digest(v):
                    reasons.append("isolation proof binding mismatch: %s" % k)
            elif k in ("workflow_file_blob_sha",):
                if _norm_git_blob(got) != _norm_git_blob(v):
                    reasons.append("isolation proof binding mismatch: %s" % k)
            elif str(got) != str(v):
                reasons.append("isolation proof binding mismatch: %s" % k)
    return {"ok": not reasons, "reasons": reasons}

def _qualification_reasons(qualification, now=None):
    reasons = []
    if not isinstance(qualification, dict):
        return ["authoritative qualification record required"]
    if qualification.get("state") != "OPERATIONALLY_APPROVED":
        reasons.append("qualification state is not OPERATIONALLY_APPROVED")
    if not qualification.get("operational_approval_id"):
        reasons.append("operational approval id missing")
    pv = validate_isolation_proof(qualification.get("proof"), now=now, require_provider_evidence=True)
    if not pv["ok"]:
        reasons.extend("qualification proof invalid: " + r for r in pv["reasons"])
    return reasons

class IsolatedWorkerAdapter:
    kind = "abstract"
    environment = "abstract"
    adapter_id = "abstract-adapter"
    worker_id = "external-worker"
    lease_seconds = 120

    def __init__(self, authorised_isolated_environment=False, isolation_proof=None, owner_authorisation=None, clock=None):
        # Legacy attributes retained for backwards inspection only; never accepted as authority.
        if clock is not None and not callable(clock):
            raise WorkerDisabled("adapter clock must be callable when explicitly supplied")
        self.clock = clock or time.time
        self.authorised_isolated_environment = bool(authorised_isolated_environment)
        self.isolation_proof = isolation_proof
        self.owner_authorisation = owner_authorisation

    def _decision_now(self, now=None):
        import math
        value = self.clock() if now is None else now
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        return value

    def preflight(self, spec=None, qualification=None, now=None):
        decision_now = self._decision_now(now)
        if decision_now is None:
            return {"available": False, "kind": self.kind, "reasons": ["authoritative clock invalid"]}
        reasons = _qualification_reasons(qualification, now=decision_now)
        if qualification and qualification.get("environment") != self.environment:
            reasons.append("qualification environment does not match adapter")
        return {"available": not reasons, "kind": self.kind, "reasons": reasons}

    def dispatch(self, job, spec=None, qualification=None):
        raise WorkerDisabled("adapter %s is not configured for external dispatch" % self.kind)

    def capabilities(self):
        pf = self.preflight()
        return {"kind": self.kind, "available": pf["available"], "reasons": pf["reasons"],
                "operational_isolation_demonstrated": False}

class GitHubActionsAdapter(IsolatedWorkerAdapter):
    """GitHub Actions ephemeral worker adapter (owner-selected historical preference)."""
    kind = "github-actions"
    environment = "github-actions"
    adapter_id = "github-actions-qualification"
    worker_id = "github-actions-qualification-worker"

    def __init__(self, repo="jayprophit/Pi-Agent", workflow=".github/workflows/isolated-worker.yml",
                 ref="foundation-hardening", token_provider=None, http_post=None,
                 owner_approved_ref=None, authorised_isolated_environment=False,
                 isolation_proof=None, owner_authorisation=None, lease_seconds=120, clock=None):
        super().__init__(authorised_isolated_environment=authorised_isolated_environment,
                         isolation_proof=isolation_proof, owner_authorisation=owner_authorisation, clock=clock)
        self.repo = repo
        self.workflow = workflow
        self.ref = ref
        self.token_provider = token_provider
        self.http_post = http_post
        self.owner_approved_ref = owner_approved_ref
        self.lease_seconds = lease_seconds

    def build_dispatch_payload(self, job):
        spec = job.get("spec") or {}
        # Job spec only: never include credentials/tokens in workflow inputs. Inputs match the
        # operational isolated-worker.yml workflow contract (ISO-020).
        return {"ref": self.ref,
                "inputs": {"job_id": job.get("id"), "spec_digest": job.get("spec_digest"),
                           "project_id": spec.get("project_id"), "task_id": spec.get("task_id"),
                           "workflow_id": spec.get("workflow_id") or "", "revision": spec.get("revision"),
                           "job_spec_b64": base64.b64encode(
                               json.dumps(spec, sort_keys=True).encode("utf-8")).decode("ascii")}}

    def preflight(self, spec=None, qualification=None, now=None):
        pf = super().preflight(spec, qualification, now=now)
        reasons = list(pf["reasons"])
        if self.repo != "jayprophit/Pi-Agent":
            reasons.append("repository not allowlisted")
        if not self.owner_approved_ref or self.owner_approved_ref != "%s@%s@%s" % (self.repo, self.ref, self.workflow):
            reasons.append("workflow ref is not explicitly owner-approved")
        if not callable(self.token_provider):
            reasons.append("owner-scoped token provider not configured")
        if not callable(self.http_post):
            reasons.append("GitHub API dispatcher callback not configured")
        return {"available": not reasons, "kind": self.kind, "reasons": reasons}

    def dispatch(self, job, spec=None, qualification=None, now=None):
        pf = self.preflight(spec, qualification, now=now)
        if not pf["available"]:
            raise WorkerDisabled("GitHub Actions adapter unavailable: " + "; ".join(pf["reasons"]))
        token = self.token_provider()
        if not token:
            raise WorkerDisabled("owner-scoped GitHub token unavailable")
        payload = self.build_dispatch_payload(job)
        url = "https://api.github.com/repos/%s/actions/workflows/%s/dispatches" % (self.repo, self.workflow.split("/")[-1])
        headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"}
        res = self.http_post(url, headers, payload)
        if not res or int(res[0]) not in (200, 201, 204):
            raise WorkerDisabled("GitHub Actions workflow dispatch refused: %r" % (res[0] if res else None,))
        return {"dispatched": True, "kind": self.kind, "workflow": self.workflow, "ref": self.ref,
                "job_id": job.get("id"), "spec_digest": job.get("spec_digest"),
                "status_code": int(res[0])}

    def capabilities(self):
        pf = self.preflight()
        return {"kind": self.kind, "available": pf["available"], "reasons": pf["reasons"],
                "operational_isolation_demonstrated": False,
                "note": "GitHub Actions runner is not accepted as isolation proof until an authorised "
                        "containerised synthetic verification returns validated proof evidence and "
                        "owner operational approval is recorded."}

class CrabboxAdapter(IsolatedWorkerAdapter):
    """Crabbox/Linux worker adapter."""
    kind = "crabbox"
    environment = "crabbox"
    adapter_id = "crabbox-qualification"
    worker_id = "crabbox-qualification-worker"

    def __init__(self, broker_configured=False, runner=None, authorised_isolated_environment=False,
                 isolation_proof=None, owner_authorisation=None, lease_seconds=120, cost_authorised=False):
        super().__init__(authorised_isolated_environment=authorised_isolated_environment,
                         isolation_proof=isolation_proof, owner_authorisation=owner_authorisation)
        self.broker_configured = bool(broker_configured)
        self.runner = runner
        self.cost_authorised = bool(cost_authorised)
        self.lease_seconds = lease_seconds

    def preflight(self, spec=None, qualification=None, now=None):
        pf = super().preflight(spec, qualification, now=now)
        reasons = list(pf["reasons"])
        if not self.broker_configured:
            reasons.append("Crabbox broker is not configured (Settings -> Crabbox required)")
        if not callable(self.runner):
            reasons.append("bounded Crabbox runner callback not configured")
        if not self.cost_authorised:
            reasons.append("owner cost/zero-cost authorisation absent")
        return {"available": not reasons, "kind": self.kind, "reasons": reasons}

    def dispatch(self, job, spec=None, qualification=None, now=None):
        pf = self.preflight(spec, qualification, now=now)
        if not pf["available"]:
            raise WorkerDisabled("Crabbox adapter unavailable: " + "; ".join(pf["reasons"]))
        return self.runner(job, spec)

    def capabilities(self):
        pf = self.preflight()
        return {"kind": self.kind, "available": pf["available"], "reasons": pf["reasons"],
                "operational_isolation_demonstrated": False}

class LocalContainerAdapter(IsolatedWorkerAdapter):
    """Local Docker/Podman/Linux host adapter."""
    kind = "local-container"
    environment = "local-container"
    adapter_id = "local-container-qualification"
    worker_id = "local-container-qualification-worker"

    def __init__(self, runtime=None, runner=None, authorised_isolated_environment=False,
                 isolation_proof=None, owner_authorisation=None, lease_seconds=120, clock=None):
        super().__init__(authorised_isolated_environment=authorised_isolated_environment,
                         isolation_proof=isolation_proof, owner_authorisation=owner_authorisation, clock=clock)
        self.runtime = runtime
        self.runner = runner
        self.lease_seconds = lease_seconds

    def _detect_runtime(self):
        if self.runtime:
            return self.runtime if shutil.which(self.runtime) else None
        for name in ("docker", "podman"):
            if shutil.which(name):
                return name
        return None

    def preflight(self, spec=None, qualification=None, now=None):
        pf = super().preflight(spec, qualification, now=now)
        reasons = list(pf["reasons"])
        if not self._detect_runtime():
            reasons.append("no container runtime (docker/podman) available on this host")
        if not callable(self.runner):
            reasons.append("bounded container runner callback not configured")
        return {"available": not reasons, "kind": self.kind, "reasons": reasons}

    def dispatch(self, job, spec=None, qualification=None, now=None):
        pf = self.preflight(spec, qualification, now=now)
        if not pf["available"]:
            raise WorkerDisabled("local container adapter unavailable: " + "; ".join(pf["reasons"]))
        return self.runner(job, spec)

    def capabilities(self):
        pf = self.preflight()
        return {"kind": self.kind, "available": pf["available"], "reasons": pf["reasons"],
                "runtime": self._detect_runtime(), "operational_isolation_demonstrated": False}

def adapter_capabilities():
    return {
        "github-actions": GitHubActionsAdapter().capabilities(),
        "crabbox": CrabboxAdapter().capabilities(),
        "local-container": LocalContainerAdapter().capabilities(),
        "any_operational_adapter": False,
        "note": "All adapters fail closed until an authoritative OPERATIONALLY_APPROVED "
                "qualification record is supplied by AgentBridge/QualificationController.",
    }

def adapter_for(name, **kwargs):
    name = (name or "").strip().lower()
    if name in ("github-actions", "github", "actions"):
        return GitHubActionsAdapter(**kwargs)
    if name == "crabbox":
        return CrabboxAdapter(**kwargs)
    if name in ("local-container", "docker", "podman", "local-linux"):
        return LocalContainerAdapter(**kwargs)
    raise WorkerError("unknown worker adapter environment: %r" % (name,))
