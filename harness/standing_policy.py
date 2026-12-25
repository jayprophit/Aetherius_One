"""Enforceable standing programme policy with aggregate limits in canonical JsonExecutionStore.

Policy usage lives in the single canonical execution document (`standing_policy`), not a separate
JsonStore. Budget reservation/settlement can be bound to RequirementsAuthority so policy and
provider budget cannot diverge. No activation/approval is implied.
"""
import time, uuid
from .storage import JsonExecutionStore

class PolicyError(Exception): pass

DEFAULT_LIMITS = {
    "max_concurrent_workers": 2, "max_provider_requests_per_session": 10,
    "max_aggregate_provider_requests": 30, "max_input_tokens_per_request": 16384,
    "max_output_tokens_per_request": 2048, "max_aggregate_tokens": 200000,
    "max_session_minutes": 30, "max_cumulative_minutes": 90,
    "max_attempts_per_requirement": 3, "max_additional_cost_usd": 0.0,
    "policy_validity_hours": 24,
}

class StandingPolicy:
    DOC = "standing_policy"
    def __init__(self, state_root, policy=None, authority=None):
        self.store = JsonExecutionStore(state_root)
        self.policy = policy or {}
        self.authority = authority
    def _tx(self, fn):
        def _wrap(d):
            return fn(d, d.setdefault("standing_policy", {"schema":"standing-policy-usage/v1","sessions":{},"aggregate":{"requests":0,"tokens":0,"seconds":0.0}}))
        return self.store.transact(_wrap, internal=True)
    def validate(self, policy=None):
        p = policy or self.policy
        reasons = []
        if p.get("status") != "approved": reasons.append("policy is not owner-approved")
        if p.get("policy_id") != "POL-RCE-0001": reasons.append("unexpected policy_id")
        if p.get("paid_fallback") not in (False, None): reasons.append("paid fallback must be disabled")
        if float((p.get("limits") or {}).get("max_additional_cost_usd", 1)) != 0.0: reasons.append("additional cost must be 0.0")
        for k in DEFAULT_LIMITS:
            if k not in (p.get("limits") or {}): reasons.append("missing limit: %s" % k)
        tools = set(p.get("tools") or [])
        if "shell" in tools or "network" in tools: reasons.append("shell/network prohibited")
        return {"ok": not reasons, "reasons": reasons}
    def start_session(self, policy=None):
        p = policy or self.policy
        v = self.validate(p)
        if not v["ok"]: raise PolicyError("policy not enforceable: " + "; ".join(v["reasons"]))
        def _do(d, usage):
            now = time.time(); agg = usage.setdefault("aggregate", {"requests":0,"tokens":0,"seconds":0.0})
            lim = p["limits"]
            if agg["requests"] >= int(lim["max_aggregate_provider_requests"]): raise PolicyError("aggregate provider-request limit reached")
            if agg["tokens"] >= int(lim["max_aggregate_tokens"]): raise PolicyError("aggregate token limit reached")
            if agg["seconds"] >= float(lim["max_cumulative_minutes"]) * 60: raise PolicyError("cumulative execution-time limit reached")
            sid = "sess-" + uuid.uuid4().hex[:12]
            usage.setdefault("sessions", {})[sid] = {"started": now, "requests":0, "tokens":0, "elapsed":0.0, "active": True}
            return sid
        return self._tx(_do)
    def record(self, session_id, requests=0, tokens=0, seconds=0.0, policy=None):
        p = policy or self.policy
        def _do(d, usage):
            s = (usage.get("sessions") or {}).get(session_id)
            if not s or not s.get("active"): raise PolicyError("unknown/closed session")
            lim = p.get("limits") or DEFAULT_LIMITS
            agg = usage.setdefault("aggregate", {"requests":0,"tokens":0,"seconds":0.0})
            nr = s["requests"] + int(requests); nt = s["tokens"] + int(tokens); ns = s["elapsed"] + float(seconds)
            if nr > int(lim["max_provider_requests_per_session"]): raise PolicyError("session request limit")
            if nt > int(lim["max_aggregate_tokens"]): raise PolicyError("token limit")
            if ns > float(lim["max_session_minutes"]) * 60: raise PolicyError("session duration limit")
            if agg["requests"] + int(requests) > int(lim["max_aggregate_provider_requests"]): raise PolicyError("aggregate request limit")
            if agg["tokens"] + int(tokens) > int(lim["max_aggregate_tokens"]): raise PolicyError("aggregate token limit")
            if agg["seconds"] + float(seconds) > float(lim["max_cumulative_minutes"]) * 60: raise PolicyError("cumulative execution limit")
            s.update({"requests": nr, "tokens": nt, "elapsed": ns})
            agg["requests"] += int(requests); agg["tokens"] += int(tokens); agg["seconds"] += float(seconds)
            return {"session": dict(s), "aggregate": dict(agg)}
        return self._tx(_do)
    def reserve_provider_request(self, session_id, project, task, tokens_estimate=256, policy=None):
        """Atomic single-transaction policy request + canonical budget reservation."""
        if not self.authority: raise PolicyError("canonical authority bridge required")
        p = policy or self.policy
        budget = self.authority.budget
        def _do(d):
            usage = d.setdefault("standing_policy", {"schema":"standing-policy-usage/v1","sessions":{},"aggregate":{"requests":0,"tokens":0,"seconds":0.0}})
            b = d.get("budgets")
            if b is None: raise PolicyError("canonical budget state missing")
            budget._validate_budget(b)
            s = (usage.get("sessions") or {}).get(session_id)
            if not s or not s.get("active"): raise PolicyError("unknown/closed session")
            lim = p.get("limits") or DEFAULT_LIMITS
            agg = usage.setdefault("aggregate", {"requests":0,"tokens":0,"seconds":0.0})
            if s["requests"] + 1 > int(lim["max_provider_requests_per_session"]): raise PolicyError("session request limit")
            if agg["requests"] + 1 > int(lim["max_aggregate_provider_requests"]): raise PolicyError("aggregate request limit")
            ri = budget._reserve_in(b, "standing-policy", task, project, int(tokens_estimate), request_id=None, check_registry=False)
            s["requests"] += 1; agg["requests"] += 1
            return {"reservation_id": ri, "session_id": session_id, "aggregate": dict(agg)}
        return self.store.transact(_do, internal=True)
    def settle_provider_request(self, session_id, reservation_id, tokens, policy=None):
        """Atomic single-transaction canonical budget settlement + policy token accounting."""
        if not self.authority: raise PolicyError("canonical authority bridge required")
        p = policy or self.policy
        budget = self.authority.budget
        def _do(d):
            usage = d.setdefault("standing_policy", {"schema":"standing-policy-usage/v1","sessions":{},"aggregate":{"requests":0,"tokens":0,"seconds":0.0}})
            b = d.get("budgets")
            if b is None: raise PolicyError("canonical budget state missing")
            budget._validate_budget(b)
            s = (usage.get("sessions") or {}).get(session_id)
            if not s or not s.get("active"): raise PolicyError("unknown/closed session")
            lim = p.get("limits") or DEFAULT_LIMITS
            agg = usage.setdefault("aggregate", {"requests":0,"tokens":0,"seconds":0.0})
            if s["tokens"] + int(tokens) > int(lim["max_aggregate_tokens"]): raise PolicyError("token limit")
            if agg["tokens"] + int(tokens) > int(lim["max_aggregate_tokens"]): raise PolicyError("aggregate token limit")
            rec = budget._reconcile_in(b, reservation_id, int(tokens))
            s["tokens"] += int(tokens); agg["tokens"] += int(tokens)
            return {"settlement": rec, "aggregate": dict(agg)}
        return self.store.transact(_do, internal=True)
    def close_session(self, session_id):
        def _do(d, usage):
            s = (usage.get("sessions") or {}).get(session_id)
            if not s: raise PolicyError("unknown session")
            s["active"] = False; s["closed"] = time.time(); return dict(s)
        return self._tx(_do)
