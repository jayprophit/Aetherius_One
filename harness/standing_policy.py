"""Enforceable standing programme policy with aggregate limits in canonical JsonExecutionStore.

Policy usage lives in the single canonical execution document (`standing_policy`), not a separate
JsonStore. Budget reservation/settlement can be bound to RequirementsAuthority so policy and
provider budget cannot diverge. No activation/approval is implied.
"""
import copy, hashlib, json, math, os, time, uuid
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

def _count(value, positive=False):
    if type(value) is not int or value < (1 if positive else 0) or value > 10**15:
        raise PolicyError("non-negative integer accounting required")
    return value


def _seconds(value, positive=False):
    if type(value) not in (int,float) or value < 0 or value > 10**12 or not math.isfinite(value) or (positive and value == 0):
        raise PolicyError("finite non-negative duration required")
    return float(value)


def _digest(policy):
    try:
        payload = json.dumps(policy, sort_keys=True, separators=(",",":"), allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise PolicyError("policy must be finite JSON") from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class StandingPolicy:
    """Local configured-policy authority only; an approved string is NOT cryptographic owner proof.

    Bind one immutable configured policy to the canonical usage ledger. No automatic
    reset/reapproval/migration of legacy active sessions. Production activation still
    requires a separate trusted approval mechanism.
    """
    DOC = "standing_policy"
    def __init__(self, state_root, policy=None, authority=None):
        self.store = JsonExecutionStore(state_root)
        self._policy = copy.deepcopy(policy if policy is not None else {})
        self.authority = authority
        if authority is not None and os.path.realpath(authority.budget.exec_store.root) != os.path.realpath(self.store.root):
            raise PolicyError("canonical authority store mismatch")

    @property
    def policy(self):
        return copy.deepcopy(self._policy)

    def _usage_in(self, d):
        usage = d.setdefault(self.DOC, {"schema":"standing-policy-usage/v1","sessions":{},
                                       "aggregate":{"requests":0,"tokens":0,"seconds":0.0}})
        if not isinstance(usage,dict) or usage.get("schema") != "standing-policy-usage/v1":
            raise PolicyError("standing policy usage malformed")
        sessions, agg = usage.get("sessions"), usage.get("aggregate")
        if not isinstance(sessions,dict) or not isinstance(agg,dict):
            raise PolicyError("standing policy usage malformed")
        _count(agg.get("requests")); _count(agg.get("tokens")); _seconds(agg.get("seconds"))
        for sid, session in sessions.items():
            if not isinstance(sid,str) or not isinstance(session,dict) or type(session.get("active")) is not bool:
                raise PolicyError("standing session malformed")
            _count(session.get("requests")); _count(session.get("tokens")); _seconds(session.get("elapsed")); _seconds(session.get("started"))
        if (agg["requests"] != sum(s["requests"] for s in sessions.values())
                or agg["tokens"] != sum(s["tokens"] for s in sessions.values())
                or not math.isclose(agg["seconds"],sum(s["elapsed"] for s in sessions.values()),rel_tol=1e-12,abs_tol=1e-9)):
            raise PolicyError("standing aggregate inconsistent with sessions")
        return usage

    def _tx(self, fn):
        return self.store.transact(lambda d: fn(d, self._usage_in(d)), internal=True)

    def validate(self, policy=None):
        p = self._policy if policy is None else policy
        reasons = []
        if not isinstance(p,dict):
            return {"ok":False,"reasons":["policy must be a mapping"]}
        if p.get("schema") != "standing-programme-policy/v1": reasons.append("unexpected policy schema")
        if p.get("status") != "approved": reasons.append("policy is not marked approved")
        if p.get("policy_id") != "POL-RCE-0001": reasons.append("unexpected policy_id")
        if p.get("paid_fallback") is not False: reasons.append("paid fallback must be explicitly disabled")
        if "providers" in p and (not isinstance(p["providers"],dict) or p["providers"].get("paid_fallback") is not False):
            reasons.append("nested provider paid fallback must be explicitly disabled")
        lim=p.get("limits")
        if not isinstance(lim,dict):
            reasons.append("limits must be a mapping")
        else:
            for k in DEFAULT_LIMITS:
                try:
                    v=lim.get(k)
                    if k=="max_additional_cost_usd":
                        if type(v) not in (int,float) or v!=0: raise PolicyError("cost must be zero")
                    elif k in {"max_session_minutes","max_cumulative_minutes","policy_validity_hours"}:
                        _seconds(v,positive=True)
                    else:
                        _count(v,positive=True)
                except PolicyError:
                    reasons.append("invalid or missing limit: "+k)
        tools=p.get("tools")
        if isinstance(tools,dict):
            if tools.get("shell") is not False or tools.get("network") is not False: reasons.append("shell/network must be disabled")
            tools=tools.get("allowed")
        if not isinstance(tools,list) or not all(isinstance(t,str) and t.strip() for t in tools):
            reasons.append("tools must be a string allowlist")
        elif {"shell","network"} & set(tools):
            reasons.append("shell/network prohibited")
        try:
            _digest(p)
        except PolicyError as exc:
            reasons.append(str(exc))
        return {"ok":not reasons,"reasons":reasons}

    def _configured(self, override=None):
        p=self._policy
        v=self.validate(p)
        if not v["ok"]:
            raise PolicyError("policy not enforceable: "+"; ".join(v["reasons"]))
        digest=_digest(p)
        if override is not None and _digest(override)!=digest:
            raise PolicyError("configured policy substitution refused")
        return p["limits"],digest

    def _bind(self, usage, digest, now, create=False, allow_expired=False, limits=None):
        binding=usage.get("policy_binding")
        if binding is None:
            if not create or usage["sessions"] or any(usage["aggregate"].values()):
                raise PolicyError("unbound legacy usage requires explicit migration or review")
            binding={"digest":digest,"first_started":now}
            usage["policy_binding"]=binding
        if not isinstance(binding,dict) or binding.get("digest")!=digest:
            raise PolicyError("persisted policy binding differs")
        start=_seconds(binding.get("first_started"))
        if now<start or (not allow_expired and now-start>=limits["policy_validity_hours"]*3600):
            raise PolicyError("policy expired or clock regressed")
        return binding

    def _session(self, usage, sid, digest, now, lim, allow_closed=False):
        self._bind(usage,digest,now,allow_expired=allow_closed,limits=lim)
        s=usage["sessions"].get(sid) if isinstance(sid,str) else None
        if not s or s.get("policy_digest")!=digest:
            raise PolicyError("unknown/unbound session")
        if not allow_closed:
            if not s["active"] or now<s["started"] or now-s["started"]>=lim["max_session_minutes"]*60:
                raise PolicyError("closed, expired or clock-regressed session")
        return s

    def _reservations(self, usage):
        reservations=usage.setdefault("provider_reservations",{})
        if not isinstance(reservations,dict):
            raise PolicyError("standing reservation ledger malformed")
        for rid,r in reservations.items():
            if (not isinstance(rid,str) or not isinstance(r,dict) or r.get("session_id") not in usage["sessions"]
                    or r.get("status") not in {"reserved","settled"}):
                raise PolicyError("standing reservation malformed")
            _count(r.get("estimate"),positive=True)
            if r["status"]=="settled":
                _count(r.get("tokens"))
                if not isinstance(r.get("settlement"),dict): raise PolicyError("settlement receipt malformed")
        return reservations

    def _pending(self, usage):
        return sum(r["estimate"] for r in self._reservations(usage).values() if r["status"]=="reserved")

    def _check_new_work(self,d):
        if (d.get("budgets") or {}).get("emergency_stop"):
            raise PolicyError("canonical emergency stop active")

    def start_session(self, policy=None):
        lim,digest=self._configured(policy)
        def _do(d,usage):
            now=_seconds(time.time()); agg=usage["aggregate"]
            self._check_new_work(d)
            self._bind(usage,digest,now,create=True,limits=lim)
            if sum(s["active"] for s in usage["sessions"].values())>=lim["max_concurrent_workers"]:
                raise PolicyError("concurrent session limit")
            if agg["requests"]>=lim["max_aggregate_provider_requests"]: raise PolicyError("aggregate request limit")
            if agg["tokens"]+self._pending(usage)>=lim["max_aggregate_tokens"]: raise PolicyError("aggregate token limit")
            if agg["seconds"]>=lim["max_cumulative_minutes"]*60: raise PolicyError("aggregate duration limit")
            sid="sess-"+uuid.uuid4().hex
            usage["sessions"][sid]={"started":now,"requests":0,"tokens":0,"elapsed":0.0,"active":True,"policy_digest":digest}
            return sid
        return self._tx(_do)

    def record(self,session_id,requests=0,tokens=0,seconds=0.0,policy=None):
        lim,digest=self._configured(policy)
        requests=_count(requests); tokens=_count(tokens); seconds=_seconds(seconds)
        def _do(d,usage):
            self._check_new_work(d)
            s=self._session(usage,session_id,digest,_seconds(time.time()),lim)
            agg=usage["aggregate"]
            if s["requests"]+requests>lim["max_provider_requests_per_session"]: raise PolicyError("session request limit")
            if agg["requests"]+requests>lim["max_aggregate_provider_requests"]: raise PolicyError("aggregate request limit")
            if agg["tokens"]+tokens+self._pending(usage)>lim["max_aggregate_tokens"]: raise PolicyError("aggregate token limit")
            if s["elapsed"]+seconds>lim["max_session_minutes"]*60: raise PolicyError("session duration limit")
            if agg["seconds"]+seconds>lim["max_cumulative_minutes"]*60: raise PolicyError("aggregate duration limit")
            s["requests"]+=requests; s["tokens"]+=tokens; s["elapsed"]+=seconds
            agg["requests"]+=requests; agg["tokens"]+=tokens; agg["seconds"]+=seconds
            return {"session":dict(s),"aggregate":dict(agg)}
        return self._tx(_do)

    def reserve_provider_request(self,session_id,project,task,tokens_estimate=256,policy=None):
        """Reserve only in the local accounting fixture, not permission to dispatch externally."""
        if not self.authority: raise PolicyError("canonical authority bridge required")
        lim,digest=self._configured(policy)
        estimate=_count(tokens_estimate,positive=True)
        if estimate>lim["max_input_tokens_per_request"]+lim["max_output_tokens_per_request"]:
            raise PolicyError("combined request estimate limit")
        if not all(isinstance(v,str) and v.strip() for v in (project,task)): raise PolicyError("project and task required")
        budget=self.authority.budget
        def _do(d,usage):
            self._check_new_work(d)
            s=self._session(usage,session_id,digest,_seconds(time.time()),lim)
            agg=usage["aggregate"]; b=d.get("budgets")
            if b is None: raise PolicyError("canonical budget missing")
            budget._validate_budget(b)
            if s["requests"]+1>lim["max_provider_requests_per_session"] or agg["requests"]+1>lim["max_aggregate_provider_requests"]:
                raise PolicyError("request limit")
            if agg["tokens"]+self._pending(usage)+estimate>lim["max_aggregate_tokens"]:
                raise PolicyError("aggregate token reservation limit")
            rid=budget._reserve_in(b,"standing-policy",task,project,estimate,request_id=None,check_registry=False)
            self._reservations(usage)[rid]={"session_id":session_id,"project":project,"task":task,"estimate":estimate,"status":"reserved"}
            s["requests"]+=1; agg["requests"]+=1
            return {"reservation_id":rid,"session_id":session_id,"aggregate":dict(agg)}
        return self._tx(_do)

    def settle_provider_request(self,session_id,reservation_id,tokens,policy=None):
        """Account actual already-incurred usage even after expiry/closure; never permit fresh work."""
        if not self.authority: raise PolicyError("canonical authority bridge required")
        lim,digest=self._configured(policy); tokens=_count(tokens)
        budget=self.authority.budget
        def _do(d,usage):
            s=self._session(usage,session_id,digest,_seconds(time.time()),lim,allow_closed=True)
            agg=usage["aggregate"]; b=d.get("budgets")
            if b is None: raise PolicyError("canonical budget missing")
            budget._validate_budget(b)
            if not isinstance(reservation_id,str) or not reservation_id:
                raise PolicyError("reservation ID required")
            r=self._reservations(usage).get(reservation_id)
            native=b["reservations"].get(reservation_id)
            if (not r or r.get("bridge_intent_id") is not None or r["session_id"]!=session_id or not native or native.get("agent")!="standing-policy"
                    or any(native.get(k)!=r[k] for k in ("project","task","estimate"))):
                raise PolicyError("reservation ownership/authority mismatch")
            if r["status"]=="settled":
                if r["tokens"]!=tokens or native.get("charged")!=tokens or native.get("status") not in {"reconciled","overrun"}:
                    raise PolicyError("settlement replay mismatch")
                return {"settlement":dict(r["settlement"]),"aggregate":dict(agg),"_no_commit":True}
            rec=budget._reconcile_in(b,reservation_id,tokens)
            s["tokens"]+=tokens; agg["tokens"]+=tokens
            r.update(status="settled",tokens=tokens,settlement=dict(rec))
            return {"settlement":rec,"aggregate":dict(agg)}
        return self._tx(_do)

    def close_session(self,session_id):
        def _do(d,usage):
            s=usage["sessions"].get(session_id)
            if not s: raise PolicyError("unknown session")
            if not s["active"]: return dict(s,_no_commit=True)
            s["active"]=False; s["closed"]=_seconds(time.time()); return dict(s)
        return self._tx(_do)
