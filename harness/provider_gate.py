"""Authoritative provider request lifecycle (Round 9, unified transaction boundary Round 21).
Every Aetherius-managed Python model request must acquire a bound, one-use authorisation before
transport.  All budget and request state lives in one ``JsonExecutionStore`` document; each public
operation is one atomic transaction and the store lock is never held across transport execution.
This is separate from the ordinary Pi conversation provider, which this ledger does not and cannot
control. No live requests are enabled by this module.

Explicit request state machine:
    requested -> authorised -> reserved -> dispatch-ready -> dispatched
              -> result-received -> settled -> verified
plus terminal/exceptional states expired, cancelled, failed and uncertain.
"""
import hashlib
import secrets
import time

from .budgets import BudgetService, BudgetError
from .storage import StorageError


class ProviderGateError(Exception):
    pass


ALLOWED = {"opencode-go": {"deepseek-v4.1-flash", "deepseek-v4-pro"},
           "openrouter-free": {"openrouter/free", "google/gemma-4-26b-a4b-it:free"}}

REQUEST_STATUSES = {"requested", "authorised", "reserved", "dispatch-ready", "consumed",
                    "dispatched", "result-received", "settled", "verified",
                    "expired", "cancelled", "failed", "uncertain"}


# Explicit wire/template allowance for chat framing not represented in JSON text.
# Byte-level BPE emits at most one token per UTF-8 byte; provider chat templates add a bounded
# number of role/framing tokens.  Tool declarations are counted both in serialized bytes and
# in this allowance.  Unknown/unsupported request content fails closed instead of guessing.
CHAT_PROTOCOL_ALLOWANCE = 256
TOOL_PROTOCOL_ALLOWANCE = 64


def payload_digest(system, user, max_output, tools=None, request_options=None):
    import json
    doc = {"system": system, "user": user, "max_output": int(max_output)}
    if tools is not None:
        doc["tools"] = tools
    if request_options is not None:
        doc["request_options"] = request_options
    raw = json.dumps(doc, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


ALLOWED_REQUEST_OPTIONS = {"temperature", "reasoning", "response_format", "tool_choice"}

def _validate_request_options(request_options):
    if request_options is None:
        return
    if not isinstance(request_options, dict):
        raise ProviderGateError("request_options must be an object")
    unknown = sorted(set(request_options) - ALLOWED_REQUEST_OPTIONS)
    if unknown:
        raise ProviderGateError("unsupported provider request fields: %s" % ", ".join(unknown))

def reservation_estimate(system, user, max_output, tools=None, request_options=None):
    """Return a fail-closed reservation bound for the complete provider request.

    The bound uses UTF-8 bytes of the canonical semantic request (not characters), an explicit
    chat-template allowance, tool-schema framing, and the full maximum completion/reasoning
    allowance.  Byte-level tokenizers cannot emit more tokens than input bytes; a fixed protocol
    allowance covers hidden role/BOS framing.  Invalid or unserialisable input is rejected.
    """
    import json
    if not isinstance(system, str) or not isinstance(user, str):
        raise ProviderGateError("provider request system/user must be strings")
    if not isinstance(max_output, int) or isinstance(max_output, bool) or max_output <= 0:
        raise ProviderGateError("provider max_output must be a positive integer")
    if tools is not None and not isinstance(tools, list):
        raise ProviderGateError("provider tools must be a list when supplied")
    if tools is not None:
        for t in tools:
            if not isinstance(t, dict) or t.get("type") != "function" or not isinstance(t.get("function"), dict) or not isinstance(t["function"].get("name"), str) or not t["function"].get("name"):
                raise ProviderGateError("provider tool declaration malformed")
    _validate_request_options(request_options)
    doc = {"messages": [{"role": "system", "content": system},
                        {"role": "user", "content": user}],
           "max_tokens": max_output}
    if tools is not None:
        doc["tools"] = tools
    if request_options is not None:
        doc["request_options"] = request_options
    try:
        raw = json.dumps(doc, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProviderGateError("provider request is not conservatively serialisable: %s" % exc)
    tool_count = len(tools or [])
    input_bound = len(raw) + CHAT_PROTOCOL_ALLOWANCE + TOOL_PROTOCOL_ALLOWANCE * tool_count
    return {"input_bound": input_bound, "output_allowance": max_output,
            "estimate": input_bound + max_output, "serialized_bytes": len(raw),
            "tool_count": tool_count, "protocol_allowance": CHAT_PROTOCOL_ALLOWANCE}


def _default_requests():
    return {"schema": "provider-requests/v1", "requests": {}}


def _history(r, state):
    h = r.get("history")
    if not isinstance(h, list):
        h = []
    h.append({"state": state, "at": time.time()})
    r["history"] = h[-32:]


class ProviderGate:
    DOC = "provider_requests"

    def __init__(self, root, owner_key=None):
        self.root = root
        self.budget = BudgetService(root, owner_key=owner_key, require_registry=True, strict_owner=True)
        self.store = self.budget.store
        self.exec_store = self.budget.exec_store
        self.budget.trusted_settler = self
        legacy = self.store.raw.read("provider_requests", None)
        doc = self.exec_store.read()
        if legacy is not None and not (doc.get("migration") or {}).get("completed"):
            raise ProviderGateError("legacy provider_requests.json present; run migrate_legacy before using the unified store")

        def _init(d):
            prs = d.get("provider_requests")
            if prs is None:
                d["provider_requests"] = _default_requests()
                return True
            self._validate_prs(prs)
            return {"_no_commit": True}

        self.exec_store.transact(_init, internal=True)

    # ---- validation --------------------------------------------------------
    def _validate_prs(self, prs):
        if not isinstance(prs, dict) or prs.get("schema") != "provider-requests/v1":
            raise ProviderGateError("invalid provider request state: unsupported/malformed schema")
        if not isinstance(prs.get("requests"), dict):
            raise ProviderGateError("invalid provider request state: malformed requests")
        for rid, r in prs["requests"].items():
            if not isinstance(r, dict):
                raise ProviderGateError("invalid provider request state: malformed request %s" % rid)
            if r.get("status") not in REQUEST_STATUSES:
                raise ProviderGateError("invalid provider request state: unknown status %r" % (r.get("status"),))
            if "state" in r and r.get("state") not in REQUEST_STATUSES:
                raise ProviderGateError("invalid provider request state: unknown state %r" % (r.get("state"),))
        return prs

    def _tx(self, fn):
        def _wrapped(d):
            b = d.get("budgets")
            if b is None:
                raise ProviderGateError("budget state missing")
            self.budget._validate_budget(b)
            prs = d.get("provider_requests")
            if prs is None:
                raise ProviderGateError("provider request state missing")
            self._validate_prs(prs)
            result = fn(d, b, prs)
            self.budget._validate_budget(b)
            self._validate_prs(prs)
            return result
        return self.exec_store.transact(_wrapped, internal=True)

    def _load(self):
        return self.store.read(self.DOC, _default_requests())

    # ---- internal atomic helpers (caller holds transaction lock) -----------
    def _recover_orphans_in(self, b, prs):
        released = []
        for rid, rr in list(b["reservations"].items()):
            if rr.get("status") != "reserved":
                continue
            reqid = rr.get("request_id")
            if not reqid:
                continue
            req = prs["requests"].get(reqid)
            if req is None:
                rel = self.budget._release_unused_in(b, prs, rid, reason="orphan reservation without persisted request")
                if rel.get("released"):
                    released.append(rid)
                continue
            status = req.get("status")
            if status in ("dispatched", "result-received", "settled", "verified", "uncertain") or req.get("dispatched_at"):
                continue  # dispatched/uncertain work is conservative and never released as unused
            if status in ("expired", "cancelled", "failed"):
                rel = self.budget._release_unused_in(b, prs, rid, reason="request terminal without release")
                if rel.get("released"):
                    released.append(rid)
            # authorised/consumed/dispatch-ready/requested = active work; do not release
        return released

    def _evidence_error(self, r, request_id, evidence):
        if not isinstance(evidence, dict) or not evidence:
            return "verification evidence required"
        if evidence.get("valid") is False:
            return "verification evidence invalid"
        if evidence.get("request_id") is not None and evidence.get("request_id") != request_id:
            return "verification evidence request binding mismatch"
        if evidence.get("payload_digest") is not None and evidence.get("payload_digest") != r.get("payload_digest"):
            return "verification evidence payload digest mismatch"
        return None

    def _validate_settlement_in(self, d, rid, request_id):
        prs = d.get("provider_requests") or {"requests": {}}
        r = (prs.get("requests") or {}).get(request_id)
        if not r or r.get("reservation") != rid:
            raise ProviderGateError("unknown or mismatched request record for settlement")
        if r.get("status") not in ("dispatched", "result-received", "uncertain", "settled", "verified"):
            raise ProviderGateError("request not dispatched; settlement refused")
        return True

    # ---- public API --------------------------------------------------------
    def authorise(self, project, task, agent, provider, model, system, user, max_output=700,
                  ttl=300, scope="model.chat", identity=None, approval=None, tools=None,
                  request_options=None):
        if provider not in ALLOWED or model not in ALLOWED[provider]:
            raise ProviderGateError("provider/model not allowlisted")
        if provider == "openrouter-free" and not (model == "openrouter/free" or model.endswith(":free")):
            raise ProviderGateError("OpenRouter model is not verified zero-cost")
        bound = reservation_estimate(system, user, max_output, tools=tools,
                                     request_options=request_options)
        estimate = bound["estimate"]
        req = "req-" + secrets.token_hex(12)
        nonce = secrets.token_urlsafe(24)
        digest = payload_digest(system, user, max_output, tools=tools,
                                request_options=request_options)
        self.recover_orphans()
        now = time.time()
        attempt_scope = "%s:%s" % (agent, task)

        def _do(d, b, prs):
            if provider in (b.get("cooldowns") or {}) and b["cooldowns"][provider] > time.time():
                raise BudgetError("provider %s in cooldown; request refused before reservation" % provider)
            rid = self.budget._reserve_in(b, agent, task, project, bound["input_bound"], max_output=max_output,
                                          request_id=req, check_registry=True)
            # Retry accounting is in the same commit; a refusal rolls back the reservation too and
            # preserves the retry allowance (no attempt is consumed by a refused request).
            self.budget._record_attempt_in(b, attempt_scope)
            record = {"id": req, "reservation": rid, "nonce_hash": hashlib.sha256(nonce.encode()).hexdigest(),
                      "project": project, "task": task, "agent": agent, "provider": provider, "model": model,
                      "payload_digest": digest, "max_output": int(max_output), "scope": scope,
                      "reservation_bound": bound, "tools_bound": tools is not None,
                      "request_options_bound": request_options is not None,
                      "expires": now + ttl, "status": "authorised", "state": "reserved",
                      "created_at": now, "attempt_scope": attempt_scope,
                      "identity": identity, "approval": approval, "retry_count": 0,
                      "evidence": None, "history": [
                          {"state": "requested", "at": now},
                          {"state": "authorised", "at": now},
                          {"state": "reserved", "at": now}]}
            prs["requests"][req] = record
            return rid

        rid = self._tx(_do)
        return {"request_id": req, "token": nonce, "reservation_id": rid,
                "payload_digest": digest, "estimate_input": estimate, "max_output": max_output,
                "reservation_bound": bound}

    def consume(self, auth, project, task, agent, provider, model, system, user, max_output,
                identity=None, approval=None, tools=None, request_options=None, _bridge_prepare=None):
        if not isinstance(auth, dict):
            raise ProviderGateError("authoritative request authorisation required")
        req, token = auth.get("request_id"), auth.get("token")
        if not isinstance(req,str) or not isinstance(token,str) or not token:
            raise ProviderGateError("authoritative request authorisation required")
        if _bridge_prepare is not None and not callable(_bridge_prepare):
            raise ProviderGateError("invalid internal bridge callback")
        candidate_bound=reservation_estimate(system,user,max_output,tools=tools,request_options=request_options)

        def _do(d, b, prs):
            r = prs["requests"].get(req)
            if not r:
                raise ProviderGateError("fabricated or unknown request authorisation")
            if r.get("status") != "authorised":
                raise ProviderGateError("request authorisation already used or invalid")
            if r.get("expires", 0) < time.time():
                r["status"] = "expired"
                r["state"] = "expired"
                r["expired_at"] = time.time()
                _history(r, "expired")
                rel = self.budget._release_unused_in(b, prs, r.get("reservation"), reason="request authorisation expired")
                return {"_error": "request authorisation expired", "_released": rel}
            if hashlib.sha256(str(token).encode()).hexdigest() != r.get("nonce_hash"):
                raise ProviderGateError("request authorisation token mismatch")
            actual = {"project": project, "task": task, "agent": agent, "provider": provider, "model": model,
                      "payload_digest": payload_digest(system, user, max_output, tools=tools,
                                                        request_options=request_options),
                      "max_output": int(max_output), "scope": "model.chat"}
            for k, v in actual.items():
                if r.get(k) != v:
                    raise ProviderGateError("request binding mismatch: %s" % k)
            if r.get("reservation_bound") is not None and r["reservation_bound"] != candidate_bound:
                raise ProviderGateError("request reservation bound mismatch")
            if r.get("identity") is not None or identity is not None:
                if r.get("identity") != identity:
                    raise ProviderGateError("request binding mismatch: identity")
            if r.get("approval") is not None or approval is not None:
                if r.get("approval") != approval:
                    raise ProviderGateError("request binding mismatch: approval")
            # Revalidate authoritative budget/policy immediately before transport, same commit.
            err = None
            if b.get("emergency_stop"):
                err = "emergency stop active: transport refused"
            rr = (b.get("reservations") or {}).get(r.get("reservation")) or {}
            if not err and rr.get("status") != "reserved":
                err = "reservation is not active/reserved"
            if not err:
                for f in ("project", "task", "agent"):
                    if rr.get(f) != r.get(f):
                        err = "reservation binding mismatch: %s" % f
                if not err and rr.get("request_id") != req:
                    err = "reservation request binding mismatch"
            if not err and r.get("provider") in (b.get("cooldowns") or {}) and b["cooldowns"][r["provider"]] > time.time():
                err = "provider cooldown active: transport refused"
            if err:
                r["status"] = "cancelled"
                r["state"] = "cancelled"
                r["cancel_reason"] = err
                r["cancelled_at"] = time.time()
                _history(r, "cancelled")
                rel = self.budget._release_unused_in(b, prs, r.get("reservation"), reason=err)
                return {"_error": err, "_released": rel}
            r["status"] = "consumed"
            r["state"] = "dispatch-ready"
            r["consumed_at"] = time.time()
            _history(r, "dispatch-ready")
            if _bridge_prepare is not None:
                # Internal trusted local coordinator only. Policy preflight, intent
                # creation and irreversible gate dispatch share this transaction.
                iid=_bridge_prepare(d,b,r)
                if not isinstance(iid,str) or not iid:
                    raise ProviderGateError("invalid internal bridge intent")
                r["bridge_intent_id"]=iid
                self._mark_dispatched_in(r,req)
            return dict(r)

        res = self._tx(_do)
        if "_error" in res:
            raise ProviderGateError(res["_error"])
        return res

    def _mark_dispatched_in(self, r, request_id):
        now = time.time()
        r["status"] = "dispatched"
        r["state"] = "dispatched"
        r["dispatched_at"] = now
        r["dispatch_decision"] = {"request_id": request_id, "reservation": r.get("reservation"),
                                  "payload_digest": r.get("payload_digest"), "at": now,
                                  "irreversible": True}
        _history(r, "dispatched")

    def dispatch(self, request_id):
        """Synchronised dispatch boundary: re-check stop/cancel/cooldown/reservation immediately before
        transport, and persist the irreversible dispatch decision in the same commit."""
        def _do(d, b, prs):
            r = prs["requests"].get(request_id)
            if not r or r.get("status") != "consumed":
                raise ProviderGateError("request not dispatch-eligible (status=%s)" % (r or {}).get("status"))
            err = None
            if time.time() > r.get("expires", 0):
                err = "request authorisation expired before dispatch"
            elif b.get("emergency_stop"):
                err = "emergency stop active"
            elif r.get("provider") in (b.get("cooldowns") or {}) and b["cooldowns"][r["provider"]] > time.time():
                err = "provider cooldown active"
            else:
                rr = (b.get("reservations") or {}).get(r.get("reservation")) or {}
                if rr.get("status") != "reserved" or rr.get("request_id") != request_id:
                    err = "reservation not active or mismatched"
            if err:
                r["status"] = "cancelled"
                r["state"] = "cancelled"
                r["cancel_reason"] = err
                r["cancelled_at"] = time.time()
                _history(r, "cancelled")
                rel = self.budget._release_unused_in(b, prs, r.get("reservation"), reason=err)
                return {"_error": err, "_released": rel}
            self._mark_dispatched_in(r,request_id)
            return dict(r)

        res = self._tx(_do)
        if "_error" in res:
            raise ProviderGateError("transport refused before dispatch: " + res["_error"])
        return res

    def recover_orphans(self):
        """Atomically release reserved ledger entries whose request was never persisted (or whose
        request is already terminal), never mistaking active/dispatched/uncertain work for an orphan."""
        def _do(d, b, prs):
            return self._recover_orphans_in(b, prs)
        return self._tx(_do)

    def validate_settlement(self, rid, request_id):
        d = self.exec_store.read()
        self.budget._validate_budget(d.get("budgets") or {})
        self._validate_prs(d.get("provider_requests") or {})
        return self._validate_settlement_in(d, rid, request_id)

    def settle(self, request_id, usage=None, uncertain=False, evidence=None, *, _bridge_intent=None, _bridge_settle=None):
        def _do(d, b, prs):
            r = prs["requests"].get(request_id)
            if not r:
                raise ProviderGateError("request is not dispatched; settlement refused")
            bridge_id=r.get("bridge_intent_id")
            if bridge_id is not None:
                if _bridge_intent != bridge_id or not callable(_bridge_settle):
                    raise ProviderGateError("bridge-owned settlement requires atomic policy accounting")
                if r.get("status") == "uncertain" and r.get("reconciliation") is not None:
                    rec0=dict(r["reconciliation"]); rec0["already_settled"]=True
                    return rec0
            elif _bridge_intent is not None or _bridge_settle is not None:
                raise ProviderGateError("request is not owned by bridge")
            if r.get("status") in ("settled", "verified"):
                rec0 = dict(r.get("reconciliation") or {})
                rec0["already_settled"] = True
                return rec0
            if r.get("status") not in ("dispatched", "uncertain"):
                raise ProviderGateError("request is not dispatched; settlement refused")
            # Provider response is accepted only from the transport wrapper that consumed this request.
            tokens = None if uncertain else (usage or {}).get("total_tokens")
            if tokens is not None and (not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0):
                tokens = None
            rr = b["reservations"].get(r.get("reservation")) or {}
            if not rr:
                raise ProviderGateError("unknown reservation for request")
            if rr.get("request_id") != request_id:
                raise ProviderGateError("reservation request binding mismatch")
            # Accounting and request transition commit together (idempotent; never double charge).
            rec = self.budget._reconcile_in(b, r["reservation"], tokens, request_id=request_id)
            if not uncertain:
                self.budget._reset_attempts_in(b, r.get("attempt_scope") or "")
            now = time.time()
            r["result_received_at"] = r.get("result_received_at") or now
            _history(r, "result-received")
            if uncertain:
                r["status"] = "uncertain"
                r["state"] = "uncertain"
                r["uncertain_at"] = now
                _history(r, "uncertain")
            else:
                r["status"] = "settled"
                r["state"] = "settled"
                r["settled_at"] = now
                _history(r, "settled")
            r["reconciliation"] = rec
            if bridge_id is not None:
                _bridge_settle(d,b,r,rec,uncertain)
            if evidence is not None:
                r["evidence"] = evidence
                if not uncertain and self._evidence_error(r, request_id, evidence) is None:
                    rr_now = b["reservations"].get(r.get("reservation")) or {}
                    if rr_now.get("status") in ("reconciled", "overrun"):
                        r["status"] = "verified"
                        r["state"] = "verified"
                        r["verified_at"] = now
                        _history(r, "verified")
            return rec

        return self._tx(_do)

    def verify(self, request_id, evidence):
        """Verification only after successful accounting and evidence validation."""
        if not isinstance(evidence, dict) or not evidence:
            raise ProviderGateError("verification evidence required")
        if evidence.get("valid") is False:
            raise ProviderGateError("verification evidence invalid")

        def _do(d, b, prs):
            r = prs["requests"].get(request_id)
            if not r:
                raise ProviderGateError("unknown request")
            if r.get("status") == "verified":
                return {"request_id": request_id, "verified": True, "already_verified": True}
            if r.get("status") != "settled":
                raise ProviderGateError("request must be settled before verification (status=%s)" % r.get("status"))
            err = self._evidence_error(r, request_id, evidence)
            if err:
                raise ProviderGateError(err)
            rr = b["reservations"].get(r.get("reservation")) or {}
            if rr.get("status") not in ("reconciled", "overrun"):
                raise ProviderGateError("successful accounting required before verification (reservation=%s)" % rr.get("status"))
            now = time.time()
            r["status"] = "verified"
            r["state"] = "verified"
            r["verified_at"] = now
            r["evidence"] = evidence
            _history(r, "verified")
            return {"request_id": request_id, "verified": True, "reconciliation": r.get("reconciliation")}

        return self._tx(_do)

    def cancel(self, request_id, reason="cancelled"):
        """Cancel a not-yet-dispatched request and release its unused reservation atomically."""
        def _do(d, b, prs):
            r = prs["requests"].get(request_id)
            if not r:
                raise ProviderGateError("unknown request")
            if r.get("status") in ("dispatched", "result-received", "settled", "verified", "uncertain") or r.get("dispatched_at"):
                raise ProviderGateError("dispatched/uncertain request cannot be cancelled as unused")
            if r.get("status") in ("cancelled", "expired"):
                return {"request_id": request_id, "status": r["status"], "already_terminal": True}
            r["status"] = "cancelled"
            r["state"] = "cancelled"
            r["cancel_reason"] = reason
            r["cancelled_at"] = time.time()
            _history(r, "cancelled")
            rel = self.budget._release_unused_in(b, prs, r.get("reservation"), reason=reason)
            return {"request_id": request_id, "status": "cancelled", "released": rel}

        return self._tx(_do)

    def expire_due(self, now=None):
        """Expire all outstanding pre-dispatch authorisations and release their reservations in one commit."""
        now = time.time() if now is None else now

        def _do(d, b, prs):
            expired = []
            for reqid, r in prs["requests"].items():
                if r.get("status") in ("authorised", "consumed") and r.get("expires", 0) < now:
                    r["status"] = "expired"
                    r["state"] = "expired"
                    r["expired_at"] = now
                    _history(r, "expired")
                    self.budget._release_unused_in(b, prs, r.get("reservation"), reason="request authorisation expired")
                    expired.append(reqid)
            return expired

        return self._tx(_do)
