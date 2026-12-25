"""Shared enforceable budget service (Round 7 Deliverable C, unified in Round 21).
Limits are enforced BEFORE requests via atomic reservations, reconciled with actual usage, and
unknown/interrupted requests keep their conservative reservation. Persistent across restarts.
All state lives in the single ``JsonExecutionStore`` document; every public operation is one
transaction boundary and internal helpers operate on the already-loaded document (no nested
same-lock acquisition). No store lock is held across provider/transport execution."""
import time
import uuid

from .storage import ExecutionCompatStore, JsonExecutionStore


class BudgetError(Exception):
    pass


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


RESERVATION_STATUSES = {"reserved", "reconciled", "conservative", "overrun", "released",
                        "expired", "cancelled", "failed"}


def default_budget():
    return {"schema": "budgets/v1",
            "limits": {"global": 50000, "project": 30000, "task": 10000, "agent": 10000,
                       "max_concurrent": 2, "max_retries": 3, "cooldown_seconds": 0},
            "usage": {"global": 0, "project": {}, "task": {}, "agent": {}},
            "reservations": {}, "cooldowns": {}, "attempts": {},
            "emergency_stop": False, "stopped_reason": None}


class BudgetService:
    DOC = "budgets"

    def __init__(self, root, limits=None, owner_key=None, require_registry=False,
                 suspend_on_overrun=True, strict_owner=False):
        import os
        self.root = root
        self.exec_store = JsonExecutionStore(root)
        self.store = ExecutionCompatStore(root, exec_store=self.exec_store)
        self.owner_key = owner_key if owner_key is not None else os.environ.get("AETHERIUS_OWNER_KEY")
        self.require_registry = require_registry
        self.suspend_on_overrun = suspend_on_overrun
        self.strict_owner = strict_owner
        # Fail closed if unmigrated legacy budget state exists (no split-brain authority).
        legacy = self.store.raw.read("budgets", None)
        doc = self.exec_store.read()
        if legacy is not None and not (doc.get("migration") or {}).get("completed"):
            raise BudgetError("legacy budgets.json present; run JsonExecutionStore.migrate_legacy before using the unified store")

        def _init(d):
            b = d.get("budgets")
            if b is None:
                d["budgets"] = default_budget()
                return True
            self._validate_budget(b)
            return {"_no_commit": True}

        self.exec_store.transact(_init, internal=True)
        if limits:
            self.set_limits(limits)

    # ---- validation --------------------------------------------------------
    def _validate_budget(self, b):
        if not isinstance(b, dict) or b.get("schema") != "budgets/v1":
            raise BudgetError("invalid budget state: unsupported/malformed schema")
        for key in ("limits", "usage", "reservations", "cooldowns", "attempts"):
            if not isinstance(b.get(key), dict):
                raise BudgetError("invalid budget state: malformed %s" % key)
        if not isinstance(b.get("emergency_stop"), bool):
            raise BudgetError("invalid budget state: emergency_stop must be boolean")
        if b.get("stopped_reason") is not None and not isinstance(b.get("stopped_reason"), str):
            raise BudgetError("invalid budget state: malformed stopped_reason")
        usage = b["usage"]
        if not isinstance(usage.get("global"), int) or isinstance(usage.get("global"), bool) or usage["global"] < 0:
            raise BudgetError("invalid budget state: usage.global must be a non-negative integer")
        for scope in ("project", "task", "agent"):
            if not isinstance(usage.get(scope), dict):
                raise BudgetError("invalid budget state: malformed usage.%s" % scope)
            for k, v in usage[scope].items():
                if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                    raise BudgetError("invalid budget state: usage.%s[%r] must be non-negative integer" % (scope, k))
        for rid, r in b["reservations"].items():
            if not isinstance(r, dict):
                raise BudgetError("invalid budget state: malformed reservation %s" % rid)
            if r.get("status") not in RESERVATION_STATUSES:
                raise BudgetError("invalid budget state: unknown reservation status %r" % (r.get("status"),))
            if not isinstance(r.get("estimate"), int) or isinstance(r.get("estimate"), bool) or r["estimate"] <= 0:
                raise BudgetError("invalid budget state: reservation estimate must be positive integer")
            for f in ("project", "task", "agent"):
                if f not in r:
                    raise BudgetError("invalid budget state: reservation missing %s binding" % f)
        for k, v in b["cooldowns"].items():
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise BudgetError("invalid budget state: malformed cooldown for %s" % k)
        for k, v in b["attempts"].items():
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise BudgetError("invalid budget state: malformed attempts for %s" % k)
        for k, v in b["limits"].items():
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
                raise BudgetError("invalid budget state: limit %s must be non-negative int or None" % k)
        return b

    # ---- transaction helper ------------------------------------------------
    def _tx(self, fn):
        def _wrapped(d):
            b = d.get("budgets")
            if b is None:
                raise BudgetError("budget state missing")
            self._validate_budget(b)
            result = fn(d, b)
            b["updated_at"] = _now()
            self._validate_budget(b)
            return result
        return self.exec_store.transact(_wrapped, internal=True)

    def _read_budget(self):
        d = self.exec_store.read()
        b = d.get("budgets")
        if b is None:
            raise BudgetError("budget state missing")
        return d, self._validate_budget(b)

    # ---- owner authority ---------------------------------------------------
    def _require_owner(self, key, receipt_ok=False):
        import hmac
        if receipt_ok:
            return  # verified one-use Secure Enclave owner receipt (checked by caller)
        if self.owner_key is None and not self.strict_owner:
            return  # trusted in-process caller (no external interface involved)
        if self.owner_key is None or not hmac.compare_digest(str(key or ""), str(self.owner_key)):
            raise BudgetError("owner authorisation required for this budget operation")

    # ---- in-document helpers (caller holds the transaction lock) -----------
    def _active_in(self, b):
        return {rid: r for rid, r in b["reservations"].items() if r.get("status") == "reserved"}

    def _reserved_in(self, b, scope, key):
        if scope == "global":
            return sum(r["estimate"] for r in self._active_in(b).values())
        field = {"project": "project", "task": "task", "agent": "agent"}[scope]
        return sum(r["estimate"] for r in self._active_in(b).values() if r[field] == key)

    def _usage_in(self, b, scope, key):
        return b["usage"]["global"] if scope == "global" else b["usage"][scope].get(key, 0)

    def _check_in(self, b, scope, key, estimate):
        lim = b["limits"].get(scope)
        if lim is None:
            return
        if self._usage_in(b, scope, key) + self._reserved_in(b, scope, key) + estimate > lim:
            raise BudgetError("budget exceeded for %s %s: usage %d + reserved %d + requested %d > limit %d" % (
                scope, key, self._usage_in(b, scope, key), self._reserved_in(b, scope, key), estimate, lim))

    def _registered(self, project, task, agent):
        if not project or not task or not agent:
            raise BudgetError("project, task and agent references are mandatory")
        if not self.require_registry:
            return
        d = self.store.read("projects", {}) or {}
        if project not in (d.get("projects") or {}):
            raise BudgetError("unregistered project: %s" % project)
        t = self.store.read("tasks", {}) or {}
        if task not in (t.get("tasks") or {}):
            raise BudgetError("unregistered task: %s" % task)

    def _reserve_in(self, b, agent, task, project="default", estimate=512, max_output=None,
                    request_id=None, check_registry=True):
        if max_output is not None:
            estimate = int(estimate) + int(max_output)
        if not isinstance(estimate, int) or isinstance(estimate, bool) or estimate <= 0:
            raise BudgetError("estimate must be a positive integer (unknown cost is conservatively reserved)")
        if check_registry:
            self._registered(project, task, agent)
        if b.get("emergency_stop"):
            raise BudgetError("emergency stop active: %s" % b.get("stopped_reason"))
        mc = b["limits"].get("max_concurrent")
        if mc is not None and len(self._active_in(b)) >= mc:
            raise BudgetError("concurrency limit reached (%d active reservations)" % mc)
        for scope, key in (("global", "global"), ("project", project), ("task", task), ("agent", agent)):
            self._check_in(b, scope, key, estimate)
        rid = "res-" + uuid.uuid4().hex[:16]
        b["reservations"][rid] = {"id": rid, "agent": agent, "task": task, "project": project,
                                  "scope": "task", "key": task, "estimate": estimate,
                                  "status": "reserved", "at": _now(), "request_id": request_id}
        return rid

    def _reconcile_in(self, b, rid, actual_tokens=None, request_id=None):
        if actual_tokens is not None and (not isinstance(actual_tokens, int) or isinstance(actual_tokens, bool) or actual_tokens < 0):
            raise BudgetError("actual_tokens must be non-negative int or None")
        r = b["reservations"].get(rid)
        if not r:
            raise BudgetError("unknown reservation: %s" % rid)
        if r["status"] != "reserved":
            if request_id and r.get("request_id") == request_id and r.get("status") in ("reconciled", "conservative", "overrun"):
                return {"reservation": rid, "charged": r.get("charged", 0),
                        "conservative": r.get("status") == "conservative",
                        "overrun": r.get("status") == "overrun", "suspended": False,
                        "already_settled": True,
                        "remaining_global": None if b["limits"]["global"] is None else b["limits"]["global"] - b["usage"]["global"]}
            raise BudgetError("reservation already settled: %s" % rid)
        if request_id and r.get("request_id") != request_id:
            raise BudgetError("settlement request binding mismatch")
        unknown = actual_tokens is None
        charge = r["estimate"] if unknown else actual_tokens
        b["usage"]["global"] += charge
        for scope, key in (("project", r["project"]), ("task", r["task"]), ("agent", r["agent"])):
            b["usage"][scope][key] = b["usage"][scope].get(key, 0) + charge
        overrun = (not unknown) and actual_tokens > r["estimate"]
        r.update({"status": "overrun" if overrun else ("conservative" if unknown else "reconciled"),
                  "charged": charge, "request_id": request_id or r.get("request_id"),
                  "overrun": overrun, "overrun_by": max(0, charge - r["estimate"]),
                  "settled_at": _now()})
        if overrun and self.suspend_on_overrun:
            b["emergency_stop"] = True
            b["stopped_reason"] = "automatic suspension: actual usage exceeded reserved maximum (%d > %d) on %s" % (
                actual_tokens, r["estimate"], rid)
        return {"reservation": rid, "charged": charge, "conservative": unknown, "overrun": overrun,
                "suspended": bool(overrun and self.suspend_on_overrun),
                "remaining_global": None if b["limits"]["global"] is None else b["limits"]["global"] - b["usage"]["global"]}

    def _release_unused_in(self, b, prs, rid, reason=None):
        r = b["reservations"].get(rid)
        if not r:
            return {"released": False, "reason": "unknown reservation"}
        if r["status"] != "reserved":
            return {"released": False, "reason": "reservation not active (%s)" % r["status"]}
        requests = ((prs or {}).get("requests") or {})
        for q in requests.values():
            if q.get("reservation") == rid and (
                    q.get("status") in ("dispatched", "result-received", "settled", "verified", "uncertain")
                    or q.get("dispatched_at")):
                return {"released": False, "reason": "request was dispatched or settled; cannot release unused"}
        r["status"] = "released"
        r["released_at"] = _now()
        if reason:
            r["release_reason"] = reason
        return {"released": True, "reservation": rid}

    def _record_attempt_in(self, b, scope):
        n = b["attempts"].get(scope, 0) + 1
        mr = b["limits"].get("max_retries") or 0
        if n > mr + 1:
            raise BudgetError("retry limit exceeded for %s (%d attempts, max retries %d)" % (scope, n, mr))
        b["attempts"][scope] = n
        return n

    def _reset_attempts_in(self, b, scope):
        b["attempts"].pop(scope, None)
        return True

    def _check_cooldown_in(self, b, provider):
        until = b["cooldowns"].get(provider)
        if until and until > time.time():
            raise BudgetError("provider %s in cooldown for %.0fs" % (provider, until - time.time()))
        return True

    # ---- public API: each is one transaction boundary ----------------------
    def set_limits(self, limits, owner_key=None, receipt_ok=False):
        self._require_owner(owner_key, receipt_ok)

        def _do(d, b):
            for k, v in (limits or {}).items():
                if k not in b["limits"]:
                    raise BudgetError("unknown limit: %s" % k)
                if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
                    raise BudgetError("limit must be non-negative int or None")
                b["limits"][k] = v
            return dict(b["limits"])
        return self._tx(_do)

    def reserve(self, agent, task, project="default", estimate=512, max_output=None, request_id=None):
        def _do(d, b):
            return self._reserve_in(b, agent, task, project, estimate, max_output=max_output, request_id=request_id)
        return self._tx(_do)

    def reconcile(self, rid, actual_tokens=None, authority=None, request_id=None):
        """Charge provider-validated usage; unknown retains the full estimate. In strict mode only the
        provider gate or configured owner may settle — arbitrary interface callers cannot claim zero."""
        settler = None
        if self.strict_owner:
            settler = getattr(self, "trusted_settler", None)
            if settler is not None:
                if authority is not settler or not request_id:
                    raise BudgetError("authoritative request-bound settlement identity required")
            else:
                self._require_owner(authority)

        def _do(d, b):
            if self.strict_owner and settler is not None:
                if hasattr(settler, "_validate_settlement_in"):
                    settler._validate_settlement_in(d, rid, request_id)
                elif hasattr(settler, "validate_settlement"):
                    settler.validate_settlement(rid, request_id)
            return self._reconcile_in(b, rid, actual_tokens, request_id=request_id)
        return self._tx(_do)

    def cancel(self, rid, authority=None):
        return self.reconcile(rid, None, authority=authority)   # conservative

    def release_unused(self, rid, reason=None):
        """Release a reservation that demonstrably never dispatched (no charge)."""
        def _do(d, b):
            return self._release_unused_in(b, d.get("provider_requests"), rid, reason=reason)
        return self._tx(_do)

    def emergency_stop(self, reason="owner requested"):
        def _do(d, b):
            b["emergency_stop"] = True
            b["stopped_reason"] = reason
            return {"emergency_stop": True, "reason": reason,
                    "active_reservations": len(self._active_in(b))}
        return self._tx(_do)

    def clear_emergency_stop(self, owner_key=None, receipt_ok=False):
        self._require_owner(owner_key, receipt_ok)

        def _do(d, b):
            b["emergency_stop"] = False
            b["stopped_reason"] = None
            return {"emergency_stop": False}
        return self._tx(_do)

    def mark_cooldown(self, provider, seconds):
        def _do(d, b):
            b["cooldowns"][provider] = time.time() + seconds
            return {"provider": provider, "seconds": seconds}
        return self._tx(_do)

    def check_cooldown(self, provider):
        d, b = self._read_budget()
        return self._check_cooldown_in(b, provider)

    def record_attempt(self, scope):
        def _do(d, b):
            return self._record_attempt_in(b, scope)
        return self._tx(_do)

    def reset_attempts(self, scope):
        def _do(d, b):
            return self._reset_attempts_in(b, scope)
        return self._tx(_do)

    def status(self):
        d, b = self._read_budget()
        lim = b["limits"]
        act = self._active_in(b)
        return {"limits": dict(lim),
                "usage": {"global": b["usage"]["global"], "project": dict(b["usage"]["project"]),
                          "task": dict(b["usage"]["task"]), "agent": dict(b["usage"]["agent"])},
                "reserved": {"global": sum(r["estimate"] for r in act.values()),
                             "project": {k: self._reserved_in(b, "project", k) for k in set(list(b["usage"]["project"]) + [r["project"] for r in act.values()])},
                             "task": {k: self._reserved_in(b, "task", k) for k in set(list(b["usage"]["task"]) + [r["task"] for r in act.values()])},
                             "agent": {k: self._reserved_in(b, "agent", k) for k in set(list(b["usage"]["agent"]) + [r["agent"] for r in act.values()])}},
                "pending_projects": sorted({r["project"] for r in act.values()}),
                "active_reservations": len(act), "emergency_stop": bool(b.get("emergency_stop")),
                "remaining_global": None if lim["global"] is None else max(0, lim["global"] - b["usage"]["global"] - sum(r["estimate"] for r in act.values()))}

    def wrap_provider_call(self, agent, task, project, estimate, call_fn, provider=None, timeout=None,
                           cancel_event=None, max_output=None):
        """Authoritative provider boundary. Cooldown/retry/budget checks and reservation are one
        atomic commit; the lock is released before transport executes. `timeout` is a cooperative
        transport contract on this iPad runtime (no process isolation): if the mocked/adapter call
        returns after its deadline the full reservation is charged and the result is refused."""
        def _begin(d, b):
            if provider:
                self._check_cooldown_in(b, provider)
            if cancel_event is not None and cancel_event.is_set():
                raise BudgetError("request cancelled before send")
            rid = self._reserve_in(b, agent, task, project, estimate, max_output=max_output)
            self._record_attempt_in(b, "%s:%s" % (agent, task))
            return rid
        rid = self._tx(_begin)
        started = time.monotonic()
        try:
            res = call_fn()
            if timeout is not None and time.monotonic() - started > timeout:
                raise BudgetError("provider call exceeded timeout of %ss; conservative charge retained" % timeout)
            if cancel_event is not None and cancel_event.is_set():
                raise BudgetError("request cancelled during call; conservative charge retained")
        except BaseException:
            try:
                self._tx(lambda d, b: self._reconcile_in(b, rid, None))
            except Exception:
                pass
            raise
        toks = res.get("usage", {}).get("total_tokens") if isinstance(res, dict) else None
        rec = self._tx(lambda d, b: self._reconcile_in(b, rid, toks if isinstance(toks, int) and not isinstance(toks, bool) else None))
        if isinstance(res, dict) and rec.get("overrun"):
            res = dict(res, overrun=rec)
        return res
