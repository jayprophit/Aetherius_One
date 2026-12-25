"""Round 22 structured evidence and completion verification.

Evidence records are bound to project/workflow/task/agent/repository/revision/workspace/attempt/
acceptance-criterion and artefact digests. Missing, forged, stale, mismatched, traversal or
changed evidence is rejected. A generated report alone never establishes completion.
"""
import hashlib
import json
import os
import time

from .workspace import Workspace, WorkspaceDenied

class EvidenceError(Exception):
    pass

class EvidenceBindingError(EvidenceError):
    pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def _norm_hash(value):
    if not isinstance(value, str) or not value:
        return None
    v = value.strip()
    if v.startswith("sha256:"):
        v = v[7:]
    if len(v) != 64 or any(c not in "0123456789abcdefABCDEF" for c in v):
        return None
    return v.lower()

def make_record(path, base_root, project_id=None, workflow_id=None, task_id=None, agent=None,
                repo=None, revision=None, workspace=None, attempt=None, acceptance=None,
                kind="evidence", extra=None):
    """Create a bound evidence record with canonical workspace-relative path and digest."""
    ws = base_root if isinstance(base_root, Workspace) else Workspace(base_root)
    real = ws.assert_contained(path)
    if os.path.islink(os.fspath(path)):
        raise EvidenceBindingError("evidence path must not be a symlink: %s" % path)
    if not os.path.isfile(real):
        raise EvidenceError("evidence file does not exist: %s" % path)
    rel = ws.relative(real)
    rec = {"path": rel, "sha256": "sha256:" + sha256_file(real), "size": os.path.getsize(real),
           "kind": kind, "created_at": _now(),
           "project_id": project_id, "workflow_id": workflow_id, "task_id": task_id,
           "agent": agent, "repo": repo, "revision": revision,
           "workspace": workspace if workspace is not None else ws.root,
           "attempt": attempt, "acceptance": list(acceptance or [])}
    if extra:
        rec.update(extra)
    return rec

def verify_record(record, base_root, expected=None, allow_legacy_hash=False):
    """Validate one evidence record; raise EvidenceError/BindingError on any mismatch."""
    if not isinstance(record, dict):
        raise EvidenceError("evidence record must be an object")
    rel = record.get("path")
    if not isinstance(rel, str) or not rel:
        raise EvidenceError("evidence record missing path")
    if os.path.isabs(rel) or "\\" in rel or any(p == ".." for p in rel.split("/")):
        raise EvidenceBindingError("evidence path traversal/absolute path rejected: %s" % rel)
    ws = base_root if isinstance(base_root, Workspace) else Workspace(base_root)
    try:
        real = ws.resolve(rel, must_exist=False, allow_protected=True)
    except WorkspaceDenied as e:
        raise EvidenceBindingError("evidence path escapes workspace: %s" % e)
    if os.path.islink(os.path.join(ws.root, rel)):
        raise EvidenceBindingError("evidence path must not be a symlink: %s" % rel)
    if not os.path.isfile(real):
        raise EvidenceError("evidence file missing: %s" % rel)
    want = _norm_hash(record.get("sha256"))
    if not want:
        if allow_legacy_hash:
            want = _norm_hash(record.get("sha256") or "")
        if not want:
            raise EvidenceError("evidence record has malformed/missing sha256: %s" % rel)
    if record.get("size") is not None and record.get("size") != os.path.getsize(real):
        raise EvidenceError("evidence size mismatch: %s" % rel)
    if sha256_file(real) != want:
        raise EvidenceError("evidence hash mismatch (changed or stale): %s" % rel)
    if expected:
        for k, v in expected.items():
            if v is None:
                continue
            if k in record and record.get(k) != v:
                raise EvidenceBindingError("evidence binding mismatch for %s: record=%r expected=%r" % (k, record.get(k), v))
            if k not in record and k in ("project_id", "workflow_id", "task_id", "revision"):
                raise EvidenceBindingError("evidence record missing required binding: %s" % k)
    return record

def verify_manifest(records, base_root, expected=None, require_bindings=False, allow_legacy_hash=False):
    if not isinstance(records, list) or not records:
        raise EvidenceError("no evidence recorded")
    seen = set()
    verified = []
    for rec in records:
        path = rec.get("path") if isinstance(rec, dict) else rec
        if not isinstance(path, str) or not path:
            raise EvidenceError("malformed evidence record")
        if path in seen:
            raise EvidenceError("duplicate evidence record: %s" % path)
        seen.add(path)
        if not isinstance(rec, dict):
            raise EvidenceError("evidence record must include a digest object")
        exp = expected
        if require_bindings and expected is None:
            exp = {}
        verified.append(verify_record(rec, base_root, expected=exp, allow_legacy_hash=allow_legacy_hash))
    return {"ok": True, "records": len(verified), "hashes": sorted(r["sha256"] for r in verified),
            "paths": sorted(r["path"] for r in verified)}

def verify_completion(checkpoint, base_root=None, board=None, expected=None, required_acceptance=None,
                      require_evidence=True, approvals=None, approval_id=None, publication=False):
    """Aggregate completion gate: verdict, tests, evidence, bindings, acceptance and approval.
    Returns {"ok": bool, "reasons": [...]} and never raises for ordinary failures."""
    reasons = []
    if not isinstance(checkpoint, dict):
        return {"ok": False, "reasons": ["checkpoint is not an object"]}
    verdict = checkpoint.get("verdict") or {}
    if not verdict.get("PASS"):
        reasons.append("review verdict not PASS")
    checks = verdict.get("checks") or {}
    for name, ok in checks.items():
        if ok is False:
            reasons.append("verdict check failed: %s" % name)
    if checkpoint.get("completion_error"):
        reasons.append(str(checkpoint.get("completion_error")))
    if checkpoint.get("blocked"):
        reasons.append("workflow/task is blocked: %s" % checkpoint.get("blocked"))
    if checkpoint.get("uncertain"):
        reasons.append("workflow/task outcome is uncertain and requires recovery")
    if checkpoint.get("cancelled"):
        reasons.append("workflow/task was cancelled")
    tb = checkpoint.get("tests_before") or {}
    ta = checkpoint.get("tests_after") or {}
    if not (tb.get("total", 0) > 0 and tb.get("skipped", 0) == 0):
        reasons.append("baseline tests did not execute non-zero with no skips")
    if not (ta.get("total", 0) > 0 and ta.get("ok") and ta.get("skipped", 0) == 0):
        reasons.append("acceptance tests did not execute non-zero, passing, with no skips")
    if ta.get("failed", 0) or ta.get("errors", 0):
        reasons.append("acceptance tests reported failures/errors")
    # Bindings expected from caller/workflow.
    exp = dict(expected or {})
    for k in ("project_id", "workflow_id", "task_id", "revision"):
        v = exp.get(k)
        if v is not None:
            got = checkpoint.get(k)
            if k == "revision":
                got = checkpoint.get("reviewed_revision") or checkpoint.get("source_digest")
            if got is not None and got != v:
                reasons.append("checkpoint %s mismatch: %r != %r" % (k, got, v))
    # Evidence records: checkpoint manifest if present, else board task evidence.
    records = checkpoint.get("evidence_manifest")
    if records is not None and base_root is not None:
        try:
            verify_manifest(records, base_root, expected=exp or None, require_bindings=bool(exp),
                            allow_legacy_hash=True)
        except EvidenceError as e:
            reasons.append("evidence verification failed: %s" % e)
    elif require_evidence:
        if board is not None and checkpoint.get("task_id"):
            try:
                t = board.get(checkpoint["task_id"])
                tev = t.get("evidence") or []
                if not tev:
                    reasons.append("no task evidence recorded")
                for e in tev:
                    rec = {"path": e.get("path"), "sha256": e.get("sha256"), "size": e.get("size")}
                    try:
                        verify_record(rec, board.store.root, allow_legacy_hash=True)
                    except EvidenceError as err:
                        reasons.append("task evidence invalid: %s" % err)
            except Exception as e:
                reasons.append("task lookup failed: %s" % e)
        else:
            reasons.append("no evidence manifest available")
    if board is not None and checkpoint.get("task_id"):
        try:
            t = board.get(checkpoint["task_id"])
            if t.get("status") != "verified":
                reasons.append("task is not verified (%s)" % t.get("status"))
            acc = list(t.get("acceptance") or [])
            if not acc:
                reasons.append("task has no measurable acceptance criteria")
            if required_acceptance is not None and list(required_acceptance) != acc:
                reasons.append("acceptance criteria mismatch")
            if t.get("source_revision") != (checkpoint.get("reviewed_revision") or t.get("source_revision")):
                reasons.append("task source revision differs from reviewed revision")
        except Exception as e:
            reasons.append("task verification failed: %s" % e)
    elif required_acceptance is not None:
        acc = list(checkpoint.get("acceptance") or [])
        if list(required_acceptance) != acc:
            reasons.append("acceptance criteria missing or mismatched")
    # Publication / consequential approval gate.
    if publication:
        if approvals is None or not approval_id:
            reasons.append("owner approval required before consequential publication")
        else:
            try:
                items = approvals.all()
                it = next((x for x in items if x.get("id") == approval_id), None)
                if not it or it.get("state") != "approved":
                    reasons.append("publication approval is not approved")
                elif it.get("expires_at") is not None and it["expires_at"] < time.time():
                    reasons.append("publication approval has expired")
            except Exception as e:
                reasons.append("approval validation failed: %s" % e)
    return {"ok": not reasons, "reasons": reasons}
