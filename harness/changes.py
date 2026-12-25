"""Round 22 controlled change production.

Builds a reviewable change proposal from a verified PCE checkpoint. Proposals are read-only
artefacts: no direct repository writes, no automatic merges, no release/deployment. Consequential
publication must use the existing repo_batch dry-run + explicit owner approval protocol, and an
approval consumed through the existing Approvals inbox bound to the proposal digest/resource/task.
"""
import hashlib
import json
import os
import time

from .approvals import Approvals, ApprovalError

class ChangeError(Exception):
    pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _sha_bytes(b):
    return "sha256:" + hashlib.sha256(b).hexdigest()

def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return "sha256:" + h.hexdigest()

def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")

def proposal_digest(proposal):
    body = {k: v for k, v in proposal.items() if k != "proposal_digest"}
    return _sha_bytes(_canonical(body))

def _snapshot_map(root):
    from .project_engine import snapshot_digest
    return snapshot_digest(root)[1]

def build_change_proposal(state, source_dir, staging_dir, project_id=None, workflow_id=None,
                          repo=None, acceptance=None, approval_required=True):
    if not isinstance(state, dict):
        raise ChangeError("checkpoint state required")
    src = _snapshot_map(source_dir)
    dst = _snapshot_map(staging_dir) if os.path.isdir(staging_dir) else {}
    added = sorted(k for k in dst if k not in src)
    removed = sorted(k for k in src if k not in dst)
    modified = sorted(k for k in dst if k in src and dst[k] != src[k])
    baseline = state.get("source_digest")
    if not baseline:
        from .project_engine import snapshot_digest
        baseline = snapshot_digest(source_dir)[0]
    tb = state.get("tests_before") or {}
    ta = state.get("tests_after") or {}
    verdict = state.get("verdict") or {}
    checks = verdict.get("checks") or {}
    task_id = state.get("task_id")
    acceptance_criteria = list(acceptance or state.get("acceptance") or
                               (state.get("inspection") or {}).get("requirements") or [])
    test_files_changed = list(state.get("test_files_changed") or [])
    risk_factors = []
    if test_files_changed:
        risk_factors.append("acceptance test files changed: %s" % ", ".join(test_files_changed))
    if state.get("blocked_tasks"):
        risk_factors.append("blocked tasks present")
    if state.get("completion_error"):
        risk_factors.append("completion error present")
    if not verdict.get("PASS"):
        risk_factors.append("reviewer verdict is not PASS")
    risk_level = "high" if any("not PASS" in x or "test files" in x or "completion error" in x for x in risk_factors) else ("medium" if risk_factors else "low")
    evidence_refs = []
    for key in ("evidence_before", "evidence_after"):
        p = state.get(key)
        if p and os.path.isfile(p):
            evidence_refs.append({"kind": key, "path": p, "sha256": _sha_file(p)})
    for rec in (state.get("evidence_manifest") or []):
        if isinstance(rec, dict) and rec.get("path"):
            evidence_refs.append({"kind": rec.get("kind", "evidence"), "path": rec.get("path"),
                                  "sha256": rec.get("sha256"), "bindings": {k: rec.get(k) for k in
                                  ("project_id", "workflow_id", "task_id", "revision", "agent")}})
    remaining = []
    for b in (state.get("blocked_tasks") or []):
        remaining.append(b if isinstance(b, str) else str(b))
    if state.get("completion_error"):
        remaining.append("resolve completion error: %s" % state.get("completion_error"))
    proposal = {
        "schema": "change-proposal/v1",
        "created_at": _now(),
        "project_id": project_id or state.get("project_id"),
        "workflow_id": workflow_id or state.get("workflow_id"),
        "task_id": task_id,
        "repo": repo or (state.get("workspace") or {}).get("repo"),
        "baseline_revision": baseline,
        "repository_baseline_revision": baseline,
        "reviewed_revision": state.get("reviewed_revision"),
        "staging_digest": state.get("staging_digest") or state.get("reviewed_staging_digest"),
        "proposed_changes": {"added": added, "modified": modified, "removed": removed,
                             "files_added": added, "files_modified": modified, "files_removed": removed,
                             "file_count": len(added) + len(modified) + len(removed)},
        "acceptance_criteria": acceptance_criteria,
        "results": {"verdict": bool(verdict.get("PASS")), "checks": checks,
                    "tests_before": {k: tb.get(k) for k in ("total", "failed", "errors", "skipped", "ok")},
                    "tests_after": {k: ta.get(k) for k in ("total", "failed", "errors", "skipped", "ok")},
                    "completion_error": state.get("completion_error")},
        "test_output": {"before_evidence": state.get("evidence_before"),
                        "after_evidence": state.get("evidence_after")},
        "evidence": evidence_refs,
        "patch": {"path": state.get("patch_path"), "digest": state.get("patch_digest"),
                  "bytes": state.get("patch_bytes")},
        "handover": {"path": state.get("handover_path"), "digest": state.get("handover_digest")},
        "known_limitations": [
            "In-process execution is restricted to approved trusted synthetic fixtures.",
            "No OS/process sandbox exists on this runtime; genuine isolated workers are deferred to Round 23.",
            "Change proposal is read-only; publication requires repo_batch dry-run and explicit owner approval.",
        ] + ([state.get("blocker")] if state.get("blocker") else []),
        "risk_assessment": {"level": risk_level, "factors": risk_factors},
        "remaining_tasks": remaining,
        "recovery": {
            "source_snapshot": state.get("source_digest"),
            "staging_directory": staging_dir,
            "checkpoint": os.path.join(os.path.dirname(staging_dir), "checkpoint.json"),
            "instructions": [
                "Do not edit the original project or staging after review.",
                "Resume the PCE checkpoint to revalidate staging/patch/evidence digests.",
                "Use repo_batch dry-run and owner approval for any repository publication.",
            ],
        },
        "recovery_instructions": [
            "Do not edit the original project or staging after review.",
            "Resume the PCE checkpoint to revalidate staging/patch/evidence digests.",
            "Use repo_batch dry-run and owner approval for any repository publication.",
        ],
        "publication": {
            "requires_owner_approval": bool(approval_required),
            "direct_write_permitted": False,
            "automatic_merge_permitted": False,
            "protocol": "repo_batch dry-run -> APPROVE <manifest_digest> -> expected_head (non-forced)",
        },
    }
    proposal["proposal_digest"] = proposal_digest(proposal)
    return proposal

def write_change_proposal(work_dir, proposal):
    os.makedirs(work_dir, exist_ok=True)
    path = os.path.join(work_dir, "CHANGE_PROPOSAL.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(proposal, f, indent=2, sort_keys=True)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)
    digest = proposal.get("proposal_digest") or proposal_digest(proposal)
    return path, digest

def write_completion_report(work_dir, proposal):
    path = os.path.join(work_dir, "COMPLETION_REPORT.md")
    changes = proposal.get("proposed_changes") or {}
    lines = [
        "# Project Completion Report",
        "",
        "- Project: `%s`" % proposal.get("project_id"),
        "- Workflow: `%s`" % proposal.get("workflow_id"),
        "- Task: `%s`" % proposal.get("task_id"),
        "- Baseline revision: `%s`" % proposal.get("baseline_revision"),
        "- Reviewed revision: `%s`" % proposal.get("reviewed_revision"),
        "- Verdict: `%s`" % (proposal.get("results") or {}).get("verdict"),
        "- Proposal digest: `%s`" % proposal.get("proposal_digest"),
        "- Added files: %s" % ", ".join(changes.get("added") or []) or "none",
        "- Modified files: %s" % ", ".join(changes.get("modified") or []) or "none",
        "- Removed files: %s" % ", ".join(changes.get("removed") or []) or "none",
        "- Risk: `%s`" % (proposal.get("risk_assessment") or {}).get("level"),
        "",
        "## Acceptance criteria",
    ]
    for c in proposal.get("acceptance_criteria") or []:
        lines.append("- %s" % c)
    lines += ["", "## Known limitations"]
    for x in proposal.get("known_limitations") or []:
        lines.append("- %s" % x)
    lines += ["", "## Remaining tasks"]
    for x in proposal.get("remaining_tasks") or []:
        lines.append("- %s" % x)
    lines += ["", "## Recovery instructions"]
    for x in (proposal.get("recovery") or {}).get("instructions") or []:
        lines.append("- %s" % x)
    lines += ["", "## Publication"]
    lines.append("- Requires owner approval: %s" % (proposal.get("publication") or {}).get("requires_owner_approval"))
    lines.append("- Direct repository write permitted: %s" % (proposal.get("publication") or {}).get("direct_write_permitted"))
    lines.append("- Protocol: %s" % (proposal.get("publication") or {}).get("protocol"))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)
    return path, _sha_file(path)

def verify_change_proposal(proposal, source_dir=None, expected_baseline=None, expected_digest=None):
    reasons = []
    if not isinstance(proposal, dict) or proposal.get("schema") != "change-proposal/v1":
        return {"ok": False, "reasons": ["invalid change proposal schema"]}
    actual_digest = proposal_digest(proposal)
    if proposal.get("proposal_digest") != actual_digest:
        reasons.append("change proposal digest mismatch")
    if expected_digest and expected_digest not in (actual_digest, proposal.get("proposal_digest")):
        reasons.append("change proposal does not match expected digest")
    if expected_baseline and proposal.get("baseline_revision") != expected_baseline:
        reasons.append("stale change proposal baseline revision")
    if source_dir is not None:
        from .project_engine import snapshot_digest
        current = snapshot_digest(source_dir)[0]
        if proposal.get("baseline_revision") != current:
            reasons.append("stale repository revision: source changed since proposal baseline")
    if not (proposal.get("publication") or {}).get("requires_owner_approval"):
        reasons.append("publication must require owner approval")
    if (proposal.get("publication") or {}).get("direct_write_permitted"):
        reasons.append("direct repository writes are prohibited")
    return {"ok": not reasons, "reasons": reasons, "digest": actual_digest}

def _publication_resource(proposal):
    return "%s@%s" % (proposal.get("repo") or "synthetic", proposal.get("baseline_revision") or "unknown")

def request_publication_approval(approvals, proposal, agent, task=None, ttl_seconds=300, reason=None):
    if not isinstance(approvals, Approvals):
        approvals = Approvals(approvals)
    digest = proposal_digest(proposal)
    resource = _publication_resource(proposal)
    return approvals.request(agent, "publish_change", task=task,
                             reason=reason or "publication of verified change proposal",
                             uses=1, ttl_seconds=ttl_seconds, resource=resource,
                             payload_digest=digest)

def authorise_publication(approvals, proposal, agent, approval_id, task=None):
    """Consume a bound, unexpired owner approval for this exact proposal; never writes a repo."""
    if not isinstance(approvals, Approvals):
        approvals = Approvals(approvals)
    v = verify_change_proposal(proposal)
    if not v["ok"]:
        raise ChangeError("change proposal invalid: " + "; ".join(v["reasons"]))
    digest = v["digest"]
    resource = _publication_resource(proposal)
    ok = approvals.consume(approval_id, agent, "publish_change", task=task,
                           resource=resource, payload_digest=digest)
    if not ok:
        raise ChangeError("publication not authorised: approval missing, expired, consumed or binding mismatch")
    return {"authorised": True, "approval_id": approval_id, "payload_digest": digest,
            "resource": resource, "direct_write_permitted": False,
            "protocol": "repo_batch dry-run -> APPROVE <manifest_digest> -> expected_head"}

def publish_change_proposal(proposal, approval_id=None, approvals=None, agent="genesis", task=None):
    """Refuse direct publication. Consequential repository writes only via repo_batch owner flow."""
    raise ChangeError("direct publication is prohibited; authorised publication requires repo_batch dry-run and explicit owner approval")
