"""Approval inbox MVP — owner approvals for actions flagged 'needs_approval' by the policy gate.
Records requests and decisions in state/approvals.json (append to audit). Agents may REQUEST; only
the owner identity ('owner') may APPROVE or DENY. policy.check() result is not changed by this module:
callers must ask the inbox. An approval is scoped: (agent, action, task, expires_after_uses)."""
import time, uuid
from .store import JsonStore

OWNER = "owner"
class ApprovalError(Exception): pass

class Approvals:
    DOC = "approvals"
    def __init__(self, root):
        self.store = JsonStore(root)
        self._d = self.store.read(self.DOC, {"items": {}})
        if "items" not in self._d: self._d = {"items": {}}

    def _now(self): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    def _audit(self, event, **kw):
        rec = {"at": self._now(), "event": event}; rec.update(kw); self.store.append_jsonl("audit", rec)

    def request(self, agent, action, task=None, reason="", uses=1, ttl_seconds=None, resource=None, payload_digest=None, nonce=None):
        """Round 4: request() reloads under the approvals lock so a stale manager can never write
        cached state over a newer decision/consumption. Optional bindings: resource, payload digest,
        unique nonce. uses must be a positive int; ttl_seconds must be finite and > 0."""
        import math, time as _t
        if not action: raise ApprovalError("action required")
        if type(uses) is not int or uses < 1:
            raise ApprovalError("uses must be a positive integer")
        expires = None
        if ttl_seconds is not None:
            if isinstance(ttl_seconds, bool):
                raise ApprovalError("ttl_seconds must be numeric")
            try: ttl = float(ttl_seconds)
            except (TypeError, ValueError, OverflowError): raise ApprovalError("ttl_seconds must be numeric")
            if not math.isfinite(ttl) or ttl <= 0: raise ApprovalError("ttl_seconds must be finite and > 0")
            expires = _t.time() + ttl
        aid = "APR-" + uuid.uuid4().hex[:8]
        lock = self.store.lock("approvals", timeout=10.0)
        try:
            self._d = self.store.read(self.DOC, {"items": {}})
            self._d["items"][aid] = {"id": aid, "agent": agent, "action": action, "task": task, "reason": reason[:400],
                                     "state": "pending", "requested_at": self._now(), "decided_at": None, "decided_by": None,
                                     "expires_at": expires, "uses_left": int(uses), "resource": resource,
                                     "payload_digest": payload_digest, "nonce": nonce}
            self.store.write(self.DOC, self._d); self._audit("approval_requested", id=aid, by=agent, action=action, task=task)
            return self._d["items"][aid]
        finally:
            self.store.unlock(lock)

    def revoke(self, aid, by, reason=""):
        if by != OWNER: raise ApprovalError("only the owner may revoke (got %r)" % by)
        lock = self.store.lock("approvals", timeout=10.0)
        try:
            self._d = self.store.read(self.DOC, {"items": {}})
            it = self._d["items"].get(aid)
            if not it: raise ApprovalError("no such approval %s" % aid)
            it["state"] = "revoked"; it["revoked_at"] = self._now(); it["note"] = reason[:200]
            self.store.write(self.DOC, self._d); self._audit("approval_revoked", id=aid, by=by)
            return it
        finally:
            self.store.unlock(lock)

    def decide(self, aid, by, approve, note=""):
        if by != OWNER: raise ApprovalError("only the owner may approve or deny (got %r)" % by)
        if type(approve) is not bool:
            raise ApprovalError("approval decision must be an explicit boolean")
        lock = self.store.lock("approvals")
        try:
            self._d = self.store.read(self.DOC, {"items": {}})
            it = self._d["items"].get(aid)
            if not it: raise ApprovalError("no such approval %s" % aid)
            if it["state"] != "pending": raise ApprovalError("approval %s already %s" % (aid, it["state"]))
            it["state"] = "approved" if approve else "denied"; it["decided_at"] = self._now(); it["decided_by"] = by; it["note"] = note[:200]
            self.store.write(self.DOC, self._d); self._audit("approval_" + it["state"], id=aid, by=by, action=it["action"], task=it["task"])
            return it
        finally:
            self.store.unlock(lock)

    def consume(self, aid, agent, action, task=None, resource=None, payload_digest=None, nonce=None):
        """ATOMIC single-use consumption (Round 5): every binding stored on the grant is ENFORCED —
        agent, action, exact task, resource, approved payload digest and nonce. Omitted or mismatched
        required bindings are refused; expiry, uses and revoke state validated inside the lock."""
        import time as _t
        lock = self.store.lock("approvals", timeout=10.0)
        try:
            self._d = self.store.read(self.DOC, {"items": {}})
            it = self._d["items"].get(aid)
            if not it or it["state"] != "approved": return False
            if it.get("expires_at") is not None and _t.time() >= it["expires_at"]:
                it["state"] = "expired"; self.store.write(self.DOC, self._d); return False
            if it["agent"] != agent or it["action"] != action: return False
            if task != it.get("task"): return False
            for name, got in (("resource", resource), ("payload_digest", payload_digest), ("nonce", nonce)):
                required = it.get(name)
                if required is not None and got != required:
                    return False
            if it["uses_left"] <= 0: return False
            it["uses_left"] -= 1
            if it["uses_left"] == 0: it["state"] = "consumed"
            self.store.write(self.DOC, self._d); self._audit("approval_consumed", id=aid, by=agent, action=action, task=task)
            return True
        finally:
            self.store.unlock(lock)

    def pending(self):
        return [v for v in self.all() if v["state"] == "pending"]

    def all(self):
        # Atomic replacement provides a coherent read-only snapshot; never use
        # the construction-time cache to display another instance's decisions.
        snapshot = self.store.read(self.DOC, {"items": {}})
        return list(snapshot["items"].values())
