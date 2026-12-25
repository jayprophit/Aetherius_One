"""ProviderGate ↔ StandingPolicy coordinator with durable intent log and recovery.

Reuses ProviderGate request/one-use authorisation and canonical JsonExecutionStore. Policy
request/token accounting is recorded through StandingPolicy; durable intents track interruption
points. External transport is injected (mocked tests); no live call/retry is performed here.
"""
import time, uuid
from .standing_policy import StandingPolicy, PolicyError

class BridgeError(Exception): pass

class ProviderPolicyBridge:
    DOC = "provider_policy_intents"
    def __init__(self, policy, gate):
        self.policy = policy; self.gate = gate; self.store = policy.store
    def _tx(self, fn):
        def _w(d):
            return fn(d.setdefault(self.DOC, {"schema":"provider-policy-intents/v1","intents":{}}))
        return self.store.transact(_w, internal=True)
    def _new_intent(self, session_id, request_id, state, **kw):
        iid = "ppi-" + uuid.uuid4().hex[:12]
        def _do(store):
            rec = {"id": iid, "session_id": session_id, "request_id": request_id, "state": state,
                   "created_at": time.time(), **kw}
            store.setdefault("intents", {})[iid] = rec; return dict(rec)
        return self._tx(_do)
    def _set_state(self, iid, state, **kw):
        def _do(store):
            r = store["intents"].get(iid)
            if not r: raise BridgeError("unknown intent %s" % iid)
            r.update({"state": state, "updated_at": time.time(), **kw}); return dict(r)
        return self._tx(_do)
    def dispatch(self, session_id, auth, project, task, agent, provider, model, system, user,
                 max_output, transport, approval_id=None):
        if not callable(transport): raise BridgeError("transport callback required")
        # policy request accounting before external authorisation (conservative)
        self.policy.record(session_id, requests=1, tokens=0)
        intent = self._new_intent(session_id, auth.get("request_id") if isinstance(auth,dict) else None,
                                  "authorising", approval_id=approval_id, provider=provider, model=model)
        try:
            req = auth.get("request_id") if isinstance(auth, dict) else None
            if not req: raise BridgeError("authorised request id required")
            self.gate.consume(auth, project, task, agent, provider, model, system, user, max_output, approval=approval_id)
            self.gate.dispatch(req)
            self._set_state(intent["id"], "dispatched", request_id=req)
            raw = transport(req)
            usage = raw.get("usage") if isinstance(raw, dict) else {}
            tokens = int(usage.get("total_tokens", 0)) if isinstance(usage, dict) else 0
            evidence = {"valid": True, "request_id": req, "provider": provider, "model": model}
            rec = self.gate.settle(req, usage={"total_tokens": tokens}, uncertain=False, evidence=evidence)
            self.policy.record(session_id, requests=0, tokens=tokens)
            self._set_state(intent["id"], "settled", tokens=tokens, settlement=rec)
            return {"intent_id": intent["id"], "request_id": req, "state": "settled", "tokens": tokens, "settlement": rec}
        except Exception as e:
            # conservative: never retry ambiguous external request
            try:
                req = auth.get("request_id") if isinstance(auth, dict) else None
                if req:
                    try: self.gate.settle(req, usage=None, uncertain=True)
                    except Exception: pass
                self._set_state(intent["id"], "uncertain_or_failed", error=str(e)[:250])
            except Exception: pass
            raise BridgeError("provider dispatch failed: %s" % e)
    def recover(self):
        recovered = []
        def _do(store):
            for iid, r in (store.get("intents") or {}).items():
                if r.get("state") in ("authorising", "dispatched"):
                    r["state"] = "recovered_uncertain"; r["recovered_at"] = time.time()
                    recovered.append(iid)
        self._tx(_do); return recovered
    def intents(self):
        return self.store.read().get(self.DOC, {"schema":"provider-policy-intents/v1","intents":{}})
