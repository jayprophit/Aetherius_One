"""Durable task records with checkpoints, idempotent creation and evidence-gated completion."""
import hashlib, os, time, uuid
from .store import JsonStore
from .policy import Policy

class TaskError(Exception): pass
class EvidenceError(TaskError): pass
class TransitionError(TaskError): pass
class VerificationError(TaskError): pass

STATES = ["queued", "in_progress", "awaiting_evidence", "verified", "failed"]
_ALLOWED = {
    "queued": {"in_progress", "failed"},
    "in_progress": {"awaiting_evidence", "failed"},
    "awaiting_evidence": {"verified", "failed", "in_progress"},
    "verified": set(),
    "failed": {"queued"},
}

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

class TaskBoard:
    DOC = "tasks"
    def __init__(self, root, policy=None):
        self.store = JsonStore(root)
        self.root = os.path.abspath(root)
        self.policy = policy or Policy(root)
        self._data = self.store.read(self.DOC, {"tasks": {}, "client_keys": {}, "seq": 0})
        if "tasks" not in self._data:
            self._data = {"tasks": {}, "client_keys": {}, "seq": 0}

    def _save(self):
        self.store.write(self.DOC, self._data)

    def _locked(self):
        store = self.store
        class _Ctx:
            def __enter__(self_inner):
                self_inner.dir = store.lock("tasks")
                return self
            def __exit__(self_inner, *a):
                store.unlock(self_inner.dir)
                return False
        return _Ctx()

    def _reload(self):
        self._data = self.store.read(self.DOC, {"tasks": {}, "client_keys": {}, "seq": 0})

    def _audit(self, event, **kw):
        rec = {"at": _now(), "event": event}
        rec.update(kw)
        self.store.append_jsonl("audit", rec)

    # --- creation (idempotent) -------------------------------------------------
    def create(self, title, agent="genesis", acceptance=None, client_key=None, budget_tokens=None):
        with self._locked():
            self._reload()
            if client_key and client_key in self._data["client_keys"]:
                return self._data["tasks"][self._data["client_keys"][client_key]]
            self._data["seq"] += 1
            tid = "TASK-%04d" % self._data["seq"]
            t = {
                "id": tid, "title": title, "created_by": agent, "status": "queued",
                "acceptance": acceptance or [], "evidence": [], "verified_by": None,
                "assignee": None, "created_at": _now(), "updated_at": _now(),
                "client_key": client_key, "budget_tokens": budget_tokens, "events": 1,
            }
            self._data["tasks"][tid] = t
            if client_key:
                self._data["client_keys"][client_key] = tid
            self._save()
            self._audit("task_created", task=tid, by=agent)
            return t

    def get(self, tid):
        t = self._data["tasks"].get(tid)
        if not t:
            raise TaskError("no such task %s" % tid)
        if t.get("status") == "verified":
            self._validate_verified(t)
        return t

    def _validate_verified(self, t):
        """A task that claims `verified` must still satisfy its verification record."""
        tid = t.get("id")
        if not t.get("verified_by") or not t.get("verification"):
            raise VerificationError("task %s is marked verified without a verification record" % tid)
        ok, why = self._evidence_ok(t)
        if not ok:
            raise EvidenceError("verified task %s: %s" % (tid, why))
        v = t["verification"]
        cur_manifest = sorted((e.get("path") or e["file"], e["sha256"]) for e in (t.get("evidence") or []))
        if sorted(tuple(x) for x in (v.get("evidence_manifest") or [])) != cur_manifest:
            raise VerificationError("verified task %s: verification does not match evidence manifest" % tid)
        if v.get("acceptance_snapshot") != list(t.get("acceptance") or []):
            raise VerificationError("verified task %s: acceptance criteria changed after verification" % tid)
        if not t.get("source_revision") or v.get("source_revision") != t.get("source_revision"):
            raise VerificationError("verified task %s: source revision missing or changed" % tid)

    def _evidence_ok(self, t):
        """Single canonical evidence validator (Round 5): exact workspace-relative path only —
        never searches alternative directories by basename; validates containment, size, sha256."""
        root = os.path.realpath(self.root)
        ev = t.get("evidence") or []
        if not ev:
            return False, "no evidence recorded"
        for e in ev:
            rel = e.get("path")
            if not rel or os.path.isabs(rel) or ".." in rel.split("/"):
                return False, "evidence record lacks a safe canonical path"
            full = os.path.realpath(os.path.join(root, rel))
            if not (full == root or full.startswith(root + os.sep)):
                return False, "evidence path escapes workspace: %s" % rel
            if not os.path.isfile(full):
                return False, "evidence file missing: %s" % rel
            if os.path.getsize(full) != e.get("size") or sha256_file(full) != e["sha256"]:
                return False, "evidence changed: %s" % rel
        return True, ""

    def list(self, status=None):
        out = []
        for t in self._data["tasks"].values():
            if t.get("status") == "verified":
                try:
                    self._validate_verified(t)
                except (EvidenceError, VerificationError):
                    continue  # stale verified task must not appear as verified
            if status is None or t["status"] == status:
                out.append(t)
        return out

    def _transition(self, tid, to, actor):
        with self._locked():
            self._reload()
            return self._transition_locked(tid, to, actor)

    def _transition_locked(self, tid, to, actor):
        t = self.get(tid)
        decision = self.policy.check(actor, "write_file")  # generic authority to change state
        if decision == "deny":
            raise TransitionError("agent %s not permitted to change task state" % actor)
        if to not in _ALLOWED.get(t["status"], set()):
            raise TransitionError("cannot move %s -> %s from %s" % (tid, to, t["status"]))
        t["status"] = to
        t["updated_at"] = _now()
        t["events"] = t.get("events", 1) + 1
        self._save()
        self._audit("task_transition", task=tid, to=to, by=actor)
        return t

    def start(self, tid, agent="genesis"):
        with self._locked():
            self._reload()
            t = self._transition_locked(tid, "in_progress", agent)
            t["assignee"] = agent
            self._save()
            return t

    # --- checkpoints ------------------------------------------------------------
    def save_checkpoint(self, tid, state, actor="genesis"):
        with self._locked():
            self._reload()
            t = self.get(tid)
            prev = self.store.read("checkpoints", {}) or {}
            n = int(prev.get(tid, {}).get("seq", 0)) + 1
            rec = {"task": tid, "seq": n, "at": _now(), "by": actor, "status": t["status"], "state": state}
            prev[tid] = rec
            self.store.write("checkpoints", prev)
            self._audit("checkpoint_saved", task=tid, seq=n, by=actor)
            return rec

    def load_checkpoint(self, tid):
        prev = self.store.read("checkpoints", {}) or {}
        return prev.get(tid)

    def resume(self, tid, actor="genesis"):
        """Return latest checkpoint state + restore task status as recorded (disconnect recovery)."""
        cp = self.load_checkpoint(tid)
        t = self.get(tid)
        if cp and t["status"] == "in_progress":
            self._audit("task_resumed", task=tid, by=actor, from_checkpoint=cp["seq"])
            return {"task": t, "checkpoint": cp, "state": cp["state"]}
        return {"task": t, "checkpoint": cp, "state": cp["state"] if cp else None}

    # --- evidence-gated completion ---------------------------------------------
    def submit_evidence(self, tid, paths, actor="genesis"):
        with self._locked():
            self._reload()
            return self._submit_evidence_locked(tid, paths, actor)

    def _submit_evidence_locked(self, tid, paths, actor="genesis"):
        t = self.get(tid)
        if t["status"] not in ("in_progress", "awaiting_evidence"):
            raise TransitionError("evidence can only be submitted while in progress (task is %s)" % t["status"])
        if not paths:
            raise EvidenceError("refusing: no evidence supplied")
        recs = []
        root = os.path.realpath(self.root)
        for p in paths:
            ap = self.policy.guard_write(p)  # also blocks authority plane
            if not os.path.isfile(ap):
                raise EvidenceError("evidence file does not exist: %s" % p)
            rp = os.path.realpath(ap)
            rel = os.path.relpath(rp, root)
            if rel.startswith("..") or os.path.isabs(rel):
                raise EvidenceError("evidence path escapes the workspace: %s" % p)
            recs.append({"file": os.path.basename(ap), "path": rel.replace(os.sep, "/"), "sha256": sha256_file(rp), "size": os.path.getsize(rp)})
        t["evidence"] = recs
        t["updated_at"] = _now()
        # Round 3: ANY change to the evidence manifest invalidates previous independent verification.
        t["verified_by"] = None
        t.pop("verification", None)
        if t["status"] == "in_progress":
            self._transition_locked(tid, "awaiting_evidence", actor)
        self._save()
        self._audit("evidence_submitted", task=tid, by=actor, count=len(recs))
        return t

    def _check_evidence(self, tid, t):
        ok, why = self._evidence_ok(t)
        if not ok:
            raise EvidenceError("refusing %s: %s" % (tid, why))

    def complete(self, tid, paths=None, actor="genesis"):
        """Mark verified ONLY when (1) evidence exists and still hashes correctly and (2) an
        independent verifier has recorded verified_by. Idempotent: repeated completion of an
        already-verified task re-checks evidence and returns unchanged (no duplicate side effect
        and tampering after verification is still detected)."""
        with self._locked():
            self._reload()
            t = self.get(tid)
            if paths is not None and t["status"] != "verified":
                self._submit_evidence_locked(tid, paths, actor)
                t = self.get(tid)
            if t["status"] == "verified":
                self._check_evidence(tid, t)  # tamper-after-verify detection
                return t
            if t["status"] != "awaiting_evidence":
                raise EvidenceError("refusing to complete %s without recorded evidence" % tid)
            self._check_evidence(tid, t)
            self._check_verification_current(t)
            t = self._transition_locked(tid, "verified", actor)
            return t

    def fail(self, tid, reason, actor="genesis"):
        with self._locked():
            self._reload()
            t = self._transition_locked(tid, "failed", actor)
            t["failure_reason"] = reason
            self._save()
            self._audit("task_failed", task=tid, by=actor, reason=reason)
            return t

    # --- independent verification ----------------------------------------------
    def set_source_revision(self, tid, revision, actor="genesis"):
        """Record the concrete source revision (e.g. git commit or reproducible snapshot sha256).
        Changing it reopens a verified task and preserves the previous review findings."""
        if not revision or not isinstance(revision, str):
            raise TaskError("source revision must be a non-empty string")
        with self._locked():
            self._reload()
            t = self.get(tid)
            if t.get("source_revision") != revision:
                was = t.get("status")
                if was == "verified":
                    t.setdefault("review_history", []).append({"reopened_at": _now(), "reason": "source revision changed", "previous_verification": t.get("verification"), "previous_verified_by": t.get("verified_by")})
                    t["status"] = "awaiting_evidence" if t.get("evidence") else "in_progress"
                    t["events"] = t.get("events", 1) + 1
                t["source_revision"] = revision
                t["verified_by"] = None
                t.pop("verification", None)
                t["updated_at"] = _now()
                self._save()
                self._audit("source_revision_set", task=tid, by=actor, revision=revision[:80], reopened=(was == "verified"))
            return t

    def set_acceptance(self, tid, acceptance, actor="genesis"):
        with self._locked():
            self._reload()
            t = self.get(tid)
            was = t.get("status")
            if was == "verified":
                t.setdefault("review_history", []).append({"reopened_at": _now(), "reason": "acceptance criteria changed", "previous_verification": t.get("verification"), "previous_verified_by": t.get("verified_by")})
                t["status"] = "awaiting_evidence" if t.get("evidence") else "in_progress"
                t["events"] = t.get("events", 1) + 1
            t["acceptance"] = list(acceptance or [])
            t["verified_by"] = None
            t.pop("verification", None)
            t["updated_at"] = _now()
            self._save()
            self._audit("acceptance_changed", task=tid, by=actor, reopened=(was == "verified"))
            return t

    def _hash_manifest(self, t, paths):
        """Canonical workspace-relative paths + sha256 for the evidence under review, and require it
        to equal the evidence manifest currently submitted for the task."""
        root = os.path.realpath(self.root)
        out = []
        for p in paths:
            self.policy.guard_write(p)
            rp = os.path.realpath(p)
            rel = os.path.relpath(rp, root)
            if rel.startswith("..") or os.path.isabs(rel):
                raise VerificationError("evidence path escapes the workspace: %s" % p)
            out.append({"path": rel.replace(os.sep, "/"), "sha256": sha256_file(rp)})
        submitted = sorted((e.get("path") or e["file"], e["sha256"]) for e in (t.get("evidence") or []))
        supplied = sorted((e["path"], e["sha256"]) for e in out)
        if not submitted or supplied != submitted:
            raise VerificationError("evidence under review does not match the submitted manifest (canonical paths + hashes)")
        for e in out:
            full = os.path.join(root, e["path"])
            if not os.path.isfile(full) or sha256_file(full) != e["sha256"]:
                raise VerificationError("canonical workspace path check failed: %s" % e["path"])
        return out

    def verify(self, tid, verifier, evidence_paths, source_revision=None, authenticator=None):
        """Transactional verify (Round 4): lock + reload for the whole operation so concurrent
        acceptance/revision changes cannot be overwritten by a stale verification."""
        with self._locked():
            self._reload()
            return self._verify_locked(tid, verifier, evidence_paths, source_revision, authenticator)

    def _verify_locked(self, tid, verifier, evidence_paths, source_revision=None, authenticator=None):
        """Independent check bound to the exact evidence manifest, acceptance criteria and source
        revision. `authenticator(claimed_id) -> authenticated_id | None` may be supplied by a trusted
        identity layer; otherwise the policy reviewer registry is used (caller-asserted — documented
        limitation). Self-approval is always rejected."""
        t = self.get(tid)
        if verifier == t.get("created_by") or verifier == t.get("assignee"):
            raise VerificationError("verifier must be independent of author/assignee")
        if verifier == "genesis":
            raise VerificationError("the coordinator cannot verify its own tasks")
        if authenticator is not None:
            if authenticator(verifier) != verifier:
                raise VerificationError("reviewer identity could not be authenticated")
        if not self.policy.is_reviewer(verifier):
            raise VerificationError("reviewer %s is not a registered reviewer" % verifier)
        rev = source_revision or t.get("source_revision")
        if not rev:
            raise VerificationError("source revision is required to bind verification")
        if t.get("source_revision") and source_revision and t["source_revision"] != source_revision:
            raise VerificationError("source revision does not match the recorded task revision")
        if not evidence_paths:
            raise VerificationError("verification requires evidence paths to re-check")
        manifest = self._hash_manifest(t, evidence_paths)
        t["source_revision"] = rev
        t["verified_by"] = verifier
        t["verification"] = {
            "at": _now(), "by": verifier, "rechecked": manifest,
            "evidence_manifest": sorted((e["path"], e["sha256"]) for e in manifest),
            "evidence_hashes": sorted(e["sha256"] for e in manifest),
            "acceptance_snapshot": list(t.get("acceptance") or []),
            "source_revision": rev,
        }
        self._save()
        self._audit("task_verified", task=tid, by=verifier, files=len(manifest))
        return t

    def _check_verification_current(self, t):
        """Completion requires the stored verification to match the CURRENT manifest, acceptance
        criteria and source revision exactly (stale verification is rejected)."""
        v = t.get("verification") or {}
        cur = sorted(e["sha256"] for e in (t.get("evidence") or []))
        if not t.get("verified_by") or not v:
            raise VerificationError("refusing to complete %s: independent verification is required first" % t["id"])
        if v.get("evidence_hashes") != cur:
            raise VerificationError("verification is stale: evidence manifest changed since review")
        if v.get("acceptance_snapshot") != list(t.get("acceptance") or []):
            raise VerificationError("verification is stale: acceptance criteria changed since review")
        if not t.get("source_revision") or v.get("source_revision") != t.get("source_revision"):
            raise VerificationError("verification is stale: source revision missing or changed")
        return True

    # --- export / import portable state ----------------------------------------
    def export_state(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json_dump(self._data, f)
        return path

    def import_state(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), dict):
            raise TaskError("not a task export")
        for k, t in data["tasks"].items():
            if not isinstance(t, dict) or t.get("id") != k or t.get("status") not in STATES or not isinstance(t.get("evidence", []), list):
                raise TaskError("unvalidated task record in state import: %s" % k)
            if t.get("verified_by") or t.get("verification") or t.get("status") == "verified":
                # untrusted state import can never establish trusted completion or carry a trusted review
                t.setdefault("review_history", []).append({"reopened_at": _now(), "reason": "untrusted state import cannot establish verified completion", "previous_verified_by": t.get("verified_by"), "previous_verification": t.get("verification")})
                t["verified_by"] = None
                t.pop("verification", None)
                if t.get("status") == "verified":
                    t["status"] = "awaiting_evidence" if t.get("evidence") else "in_progress"
        self._data = data
        self._save()
        return len(self._data["tasks"])

def json_dump(obj, f):
    import json
    json.dump(obj, f, indent=2, sort_keys=True)

import json  # noqa: E402  (used by import_state)
