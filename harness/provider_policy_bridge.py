"""Atomic local ProviderGate ↔ StandingPolicy coordinator.

No provider transport is built here. The trusted Python caller supplies an
injected callback; it is never retried. Policy admission and the irreversible
gate dispatch decision share one durable transaction. Actual/conservative
settlement and both ledgers likewise commit together. Caller-configured policy
status is not independently authenticated owner approval.
"""
import os
import time
import uuid

from .standing_policy import _count, _seconds


class BridgeError(Exception):
    pass


class ProviderPolicyBridge:
    DOC = "provider_policy_intents"

    def __init__(self, policy, gate):
        if os.path.realpath(policy.store.root) != os.path.realpath(gate.exec_store.root):
            raise BridgeError("canonical policy/gate store mismatch")
        self.policy = policy
        self.gate = gate
        self.store = policy.store

    def _intent_store(self, doc):
        state=doc.setdefault(self.DOC,{"schema":"provider-policy-intents/v1","intents":{}})
        if not isinstance(state,dict) or state.get("schema")!="provider-policy-intents/v1" or not isinstance(state.get("intents"),dict):
            raise BridgeError("intent ledger malformed")
        return state["intents"]

    def _prepare(self, sid, doc, budget, req):
        lim,digest=self.policy._configured()
        usage=self.policy._usage_in(doc)
        now=_seconds(time.time())
        self.policy._check_new_work(doc)
        session=self.policy._session(usage,sid,digest,now,lim)
        agg=usage["aggregate"]
        reservations=self.policy._reservations(usage)
        native=budget["reservations"].get(req["reservation"])
        if not native or native.get("status")!="reserved" or native.get("request_id")!=req["id"]:
            raise BridgeError("provider budget reservation missing")
        bound=req.get("reservation_bound")
        if not isinstance(bound,dict):
            raise BridgeError("provider request lacks exact reservation bound")
        estimate=_count(bound.get("estimate"),positive=True)
        input_bound=_count(bound.get("input_bound"),positive=True)
        output_bound=_count(bound.get("output_allowance"),positive=True)
        if estimate!=native.get("estimate") or estimate!=input_bound+output_bound or output_bound!=req.get("max_output"):
            raise BridgeError("provider reservation bound mismatch")
        if input_bound>lim["max_input_tokens_per_request"] or output_bound>lim["max_output_tokens_per_request"]:
            raise BridgeError("standing per-request token limit")
        providers=self.policy.policy.get("providers")
        if providers is not None:
            allowed=providers.get("allowed")
            models=providers.get("models")
            if not isinstance(allowed,list) or not isinstance(models,list) or req["provider"] not in allowed or req["model"] not in models:
                raise BridgeError("standing provider/model scope refused")
        if session["requests"]+1>lim["max_provider_requests_per_session"] or agg["requests"]+1>lim["max_aggregate_provider_requests"]:
            raise BridgeError("standing request limit")
        if agg["tokens"]+self.policy._pending(usage)+estimate>lim["max_aggregate_tokens"]:
            raise BridgeError("standing pending token limit")
        if agg["seconds"]>=lim["max_cumulative_minutes"]*60:
            raise BridgeError("standing cumulative duration limit")
        if req["reservation"] in reservations:
            raise BridgeError("existing policy reservation")
        intents=self._intent_store(doc)
        if any(x.get("request_id")==req["id"] for x in intents.values()):
            raise BridgeError("request already has a durable intent")
        iid="ppi-"+uuid.uuid4().hex
        reservations[req["reservation"]]={"session_id":sid,"project":req["project"],"task":req["task"],
            "estimate":estimate,"status":"reserved","bridge_intent_id":iid,"request_id":req["id"]}
        intents[iid]={"id":iid,"session_id":sid,"request_id":req["id"],"reservation_id":req["reservation"],
            "state":"dispatched","created_at":now,"policy_digest":digest,"provider":req["provider"],"model":req["model"],
            "estimate":estimate}
        session["requests"]+=1
        agg["requests"]+=1
        return iid

    def _settle_in(self, iid, doc, budget, req, receipt, uncertain):
        lim,digest=self.policy._configured()
        usage=self.policy._usage_in(doc)
        intent=self._intent_store(doc).get(iid)
        if not intent or intent.get("state")!="dispatched" or intent.get("policy_digest")!=digest:
            raise BridgeError("durable intent mismatch")
        if intent["request_id"]!=req["id"] or intent["reservation_id"]!=req["reservation"] or req.get("bridge_intent_id")!=iid:
            raise BridgeError("provider intent identity mismatch")
        # Settlement is for already-incurred usage, not new work. Use the
        # persisted dispatch time to avoid a current clock/expiry/close gate
        # dropping accounting after transport.
        session=self.policy._session(usage,intent["session_id"],digest,intent["created_at"],lim,allow_closed=True)
        r=self.policy._reservations(usage).get(req["reservation"])
        native=budget["reservations"].get(req["reservation"])
        if (not r or r.get("status")!="reserved" or r.get("bridge_intent_id")!=iid
                or r.get("session_id")!=intent["session_id"] or r.get("request_id")!=req["id"]
                or not native or native.get("request_id")!=req["id"]):
            raise BridgeError("provider reservation identity mismatch")
        charged=_count(receipt.get("charged"))
        if native.get("charged")!=charged or native.get("status") not in {"reconciled","overrun","conservative"}:
            raise BridgeError("canonical settlement receipt mismatch")
        session["tokens"]+=charged
        usage["aggregate"]["tokens"]+=charged
        r.update(status="settled",tokens=charged,settlement=dict(receipt))
        intent.update(state="uncertain_or_failed" if uncertain else "settled",tokens=charged,
                      settlement=dict(receipt),updated_at=time.time())
        if uncertain:
            intent["error_code"]="transport_or_usage_uncertain"

    def _settle(self, req, iid, tokens=None, uncertain=False):
        return self.gate.settle(req,usage=None if uncertain else {"total_tokens":tokens},
                                uncertain=uncertain,_bridge_intent=iid,
                                _bridge_settle=lambda d,b,r,rec,u:self._settle_in(iid,d,b,r,rec,u))

    def dispatch(self, session_id, auth, project, task, agent, provider, model, system, user,
                 max_output, transport, approval_id=None):
        if not callable(transport):
            raise BridgeError("transport callback required")
        try:
            dispatched=self.gate.consume(auth,project,task,agent,provider,model,system,user,max_output,
                                         approval=approval_id,_bridge_prepare=lambda d,b,r:self._prepare(session_id,d,b,r))
        except Exception:
            # No irreversible dispatch receipt means no callback or settlement.
            raise BridgeError("provider dispatch refused before transport") from None
        req,iid=dispatched["id"],dispatched["bridge_intent_id"]
        try:
            raw=transport(req)
            usage=raw.get("usage") if isinstance(raw,dict) else None
            if not isinstance(usage,dict) or "total_tokens" not in usage:
                raise BridgeError("missing provider usage")
            tokens=_count(usage["total_tokens"])
        except Exception:
            try:
                self._settle(req,iid,uncertain=True)
            except Exception:
                raise BridgeError("transport outcome uncertain; accounting recovery required") from None
            raise BridgeError("transport outcome or usage uncertain") from None
        try:
            receipt=self._settle(req,iid,tokens=tokens)
        except Exception:
            # Never retry transport. The dispatched intent remains durable
            # and explicit confirmed-stopped recovery is conservative.
            raise BridgeError("transport completed; accounting recovery required") from None
        intent=self.intents()["intents"].get(iid)
        if not intent or intent.get("state")!="settled" or intent.get("tokens")!=tokens:
            raise BridgeError("transport result arrived after uncertain recovery; manual review required")
        return {"intent_id":iid,"request_id":req,"state":"settled","tokens":tokens,"settlement":receipt}

    def recover(self, *, confirmed_stopped=False):
        """Conservatively reconcile dispatched work only after caller confirms it stopped.

        Never infer remote cancellation or replay a transport. Legacy unbound
        intents remain untouched and require separate reconciliation.
        """
        if confirmed_stopped is not True:
            raise BridgeError("explicit confirmation that interrupted work stopped is required")
        recovered=[]
        for iid,intent in self.intents()["intents"].items():
            if intent.get("state") not in {"authorising","dispatched"}:
                continue
            if intent.get("state")!="dispatched" or not intent.get("reservation_id") or not intent.get("policy_digest"):
                raise BridgeError("legacy unbound intent requires manual reconciliation")
            self._settle(intent["request_id"],iid,uncertain=True)
            recovered.append(iid)
        return recovered

    def intents(self):
        return self.store.read().get(self.DOC,{"schema":"provider-policy-intents/v1","intents":{}})
