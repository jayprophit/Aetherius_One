"""Versioned Aetherius ONE <- Ergynth AI engineering adapter (Stage 89).

Reuses Ergynth `server/fullstack_ai.py` via a verified path boundary without copying it.
Stage 89 fixes: S89-F001 qualified-only promotion with content-digest binding;
S89-F002 durable cumulative SQLite token budget reservation/settlement;
S89-F003 separate expected/actual runtime provenance and stale-module verification.
Live provider inference still requires Ergynth runtime connection, tenant and authorised
provider credentials; contract tests use an explicit fake fixture backend.
"""
from __future__ import annotations
import contextvars, hashlib, inspect, importlib, json, os, sqlite3, sys, tempfile, time
from pathlib import Path

SCHEMA = "aetherius.ai-engineering/v1"
EXPECTED_ERGINTH_REFERENCE = "b5289f6249ccc78fb0d7c9f6ac698669ca5b2ddda81f6b507462ac00598b0784"
RUNTIME_API_VERSION = "ergynth.fullstack_ai/v1"
CANDIDATE_STATES = {"CREATED", "UNVALIDATED", "VALIDATING", "QUALIFIED", "FAILED", "REJECTED", "PROMOTED", "SUPERSEDED", "RESTORED"}


class EngineeringError(Exception):
    def __init__(self, message, code="engineering_error", details=None):
        super().__init__(message); self.code = code; self.details = details or {}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _sha(obj_or_bytes):
    data = obj_or_bytes if isinstance(obj_or_bytes, (bytes, bytearray)) else _canon(obj_or_bytes)
    return hashlib.sha256(data).hexdigest()


def _validate_files(files):
    if not isinstance(files, dict) or not files:
        raise EngineeringError("generation returned no files", "invalid_output")
    clean = {}
    for path, content in files.items():
        if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/") or "\\" in path:
            raise EngineeringError("unsafe generated path", "invalid_output", {"path": path})
        if not isinstance(content, str) or len(content) > 250000:
            raise EngineeringError("invalid generated file content", "invalid_output", {"path": path})
        clean[path] = content
    return clean


class ErgynthBackend:
    """Verified path-based adapter to actual Ergynth runtime modules."""
    def __init__(self, root=None, conn=None, tenant_id=None, source_revision=None):
        env_root = os.environ.get("ERGINTH_ROOT")
        self.root = Path(root or env_root).resolve() if (root or env_root) else None
        self.conn = conn; self.tenant_id = tenant_id
        self.source_revision = source_revision or os.environ.get("ERGINTH_SOURCE_REVISION")
        self.loaded_metadata = None

    def _module_path(self):
        return self.root / "server" / "fullstack_ai.py" if self.root else None

    def discover_capabilities(self):
        fs = self._module_path(); available = bool(fs and fs.is_file())
        digest = hashlib.sha256(fs.read_bytes()).hexdigest() if available else None
        actual_revision = self.source_revision or "unknown_not_git_worktree"
        compatible = None; loaded_path = None; stale_cache = False
        if available:
            cached = sys.modules.get("server.fullstack_ai")
            if cached and getattr(cached, "__file__", None):
                try:
                    cached_path = Path(cached.__file__).resolve()
                    stale_cache = self.root not in cached_path.parents and cached_path != fs.resolve()
                except Exception:
                    stale_cache = True
            try:
                import ast
                tree = ast.parse(fs.read_text(encoding="utf-8"))
                fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "generate_fullstack_ai"), None)
                if fn:
                    args = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
                    compatible = {"conn", "tenant_id", "name", "idea"}.issubset(args)
                else:
                    compatible = False
            except Exception:
                compatible = False
        return {"schema": SCHEMA, "backend": "ergynth.server.fullstack_ai",
                "expected_reference_commit": EXPECTED_ERGINTH_REFERENCE,
                "actual_source_revision": actual_revision,
                "actual_revision_verified": actual_revision == EXPECTED_ERGINTH_REFERENCE,
                "ergynth_root": str(self.root) if self.root else None,
                "module_path": str(fs) if fs else None, "module_digest_sha256": digest,
                "runtime_api_version": RUNTIME_API_VERSION,
                "expected_api_compatible": compatible,
                "stale_module_cache_detected": stale_cache,
                "loaded_module": self.loaded_metadata,
                "available": available,
                "operations": ["generate_project", "discover_capabilities"],
                "live_generation_requires": ["Ergynth-compatible SQLite connection", "tenant_id", "authorised provider credentials configured in Ergynth runtime"],
                "live_inference_qualified_here": False}

    def _load(self):
        info = self.discover_capabilities()
        if not info["available"]:
            raise EngineeringError("Ergynth source not available at configured root", "backend_unavailable", info)
        root = self.root
        # Detect and discard cached modules loaded from a different root.
        cached = sys.modules.get("server.fullstack_ai")
        if cached and getattr(cached, "__file__", None):
            cp = Path(cached.__file__).resolve()
            if root not in cp.parents and cp != self._module_path().resolve():
                for name in list(sys.modules):
                    if name == "server" or name.startswith("server."):
                        sys.modules.pop(name, None)
        root_s = str(root)
        if root_s not in sys.path: sys.path.insert(0, root_s)
        try:
            fullstack_ai = importlib.import_module("server.fullstack_ai")
            loaded_path = Path(fullstack_ai.__file__).resolve()
            if root not in loaded_path.parents and loaded_path != self._module_path().resolve():
                raise EngineeringError("loaded module is outside configured Ergynth root", "runtime_verification_failed", {"loaded": str(loaded_path), "root": str(root)})
            fn = getattr(fullstack_ai, "generate_fullstack_ai", None)
            if not callable(fn): raise EngineeringError("incompatible Ergynth runtime API", "runtime_incompatible")
            params = set(inspect.signature(fn).parameters)
            if not {"conn", "tenant_id", "name", "idea"}.issubset(params):
                raise EngineeringError("incompatible generate_fullstack_ai signature", "runtime_incompatible", {"parameters": sorted(params)})
        except EngineeringError:
            raise
        except Exception as exc:
            raise EngineeringError("Ergynth runtime import failed", "backend_unavailable", {"error": str(exc)[:300]}) from exc
        self.loaded_metadata = {"module_file": str(loaded_path), "module_digest_sha256": hashlib.sha256(loaded_path.read_bytes()).hexdigest(),
                                "api_version": RUNTIME_API_VERSION, "expected_api_compatible": True,
                                "actual_source_revision": self.source_revision or "unknown_not_git_worktree"}
        return fullstack_ai, self.discover_capabilities()

    def generate_project(self, name, idea, *, model=None, max_repair_attempts=3, max_tokens=6000):
        fs, info = self._load()
        if self.conn is None or not self.tenant_id:
            raise EngineeringError("live generation requires Ergynth connection and tenant_id", "live_dependency_unavailable", info)
        try:
            result = fs.generate_fullstack_ai(self.conn, self.tenant_id, name, idea, model=model,
                                              max_repair_attempts=max_repair_attempts, max_tokens=max_tokens)
        except Exception as exc:
            raise EngineeringError("Ergynth generation failed", "generation_failed", {"error": str(exc)[:400]}) from exc
        return result

    def generate_project_metered(self, name, idea, *, meter, model=None, max_repair_attempts=3, max_tokens=6000, stage_plan=None):
        """Context-local operation-scoped provider metering; no temporary global mutation races."""
        fs, info = self._load()
        if self.conn is None or not self.tenant_id:
            raise EngineeringError("live generation requires Ergynth connection and tenant_id", "live_dependency_unavailable", info)
        try:
            ai_runtime = importlib.import_module("server.ai_runtime")
        except Exception as exc:
            raise EngineeringError("Ergynth ai_runtime unavailable", "backend_unavailable", {"error": str(exc)[:300]}) from exc
        _ensure_context_dispatcher(ai_runtime)
        plan = list(stage_plan) if stage_plan else ["architecture", "backend", "tests", "frontend"]
        state = _ProviderContext(meter, ai_runtime, plan, max_tokens)
        token = _ACTIVE_METER_CONTEXT.set(state)
        try:
            result = fs.generate_fullstack_ai(self.conn, self.tenant_id, name, idea, model=model,
                                              max_repair_attempts=max_repair_attempts, max_tokens=max_tokens)
            if isinstance(result, dict):
                result.setdefault("adapter_budget", meter.snapshot())
            return result
        except EngineeringError:
            raise
        except Exception as exc:
            raise EngineeringError("Ergynth generation failed", "generation_failed",
                                   {"error": str(exc)[:400], "adapter_budget": meter.snapshot()}) from exc
        finally:
            _ACTIVE_METER_CONTEXT.reset(token)


_ACTIVE_METER_CONTEXT = contextvars.ContextVar("aetherius_active_ergynth_provider_meter", default=None)


def _heuristic_stage(messages):
    if messages and isinstance(messages, list):
        text = " ".join(str(m.get("content", "")) for m in messages if isinstance(m, dict)).lower()
        if "architecture" in text or "architect" in text: return "architecture"
        if "backend" in text: return "backend"
        if "frontend" in text: return "frontend"
        if "test" in text: return "tests"
        if "repair" in text or "failed validation" in text: return "repair"
    return "provider_call"


class _ProviderContext:
    """Per-operation context-local provider interceptor with explicit stage plan."""
    def __init__(self, meter, ai_runtime, stage_plan, default_max_tokens):
        self.meter = meter; self.ai_runtime = ai_runtime; self.stage_plan = list(stage_plan)
        self._index = 0; self.default_max_tokens = default_max_tokens; self._lock = __import__("threading").Lock()

    def _next_stage(self, messages):
        with self._lock:
            idx = self._index; self._index += 1
        if idx < len(self.stage_plan):
            return self.stage_plan[idx], "explicit_stage_plan"
        return _heuristic_stage(messages), "prompt_heuristic_compatibility_fallback"

    def call(self, original_chat, conn, tenant_id, messages, **kwargs):
        stage, source = self._next_stage(messages)
        requested_limit = kwargs.get("max_tokens", self.default_max_tokens)
        allowed, child_id, req = self.meter.before_provider_call(stage, requested_limit, stage_source=source)
        kwargs["max_tokens"] = allowed
        self.meter.mark_dispatched(child_id)
        try:
            out = original_chat(conn, tenant_id, messages, **kwargs)
        except Exception:
            self.meter.fail_provider_call(child_id)
            raise
        self.meter.mark_response_received(child_id)
        usage = out.get("usage") if isinstance(out, dict) else None
        self.meter.complete_provider_call(child_id, usage)
        return out


def _ensure_context_dispatcher(ai_runtime):
    """Install one persistent context-aware dispatcher per module; operations never mutate/restore it."""
    if getattr(ai_runtime, "_aetherius_context_dispatcher", False):
        return
    original_chat = ai_runtime.chat
    def dispatch(conn, tenant_id, messages, **kwargs):
        state = _ACTIVE_METER_CONTEXT.get()
        if state is None or state.ai_runtime is not ai_runtime:
            return original_chat(conn, tenant_id, messages, **kwargs)
        return state.call(original_chat, conn, tenant_id, messages, **kwargs)
    ai_runtime.chat = dispatch
    ai_runtime._aetherius_context_dispatcher = True


class BudgetLedger:
    """Durable SQLite cumulative token budget with atomic reservations and overrun refusal."""
    def __init__(self, path, limit_tokens):
        self.path = str(path); self.limit = int(limit_tokens)
        if self.limit <= 0: raise EngineeringError("budget limit must be positive", "budget_exceeded")
        p = Path(self.path); p.parent.mkdir(parents=True, exist_ok=True)
        con = self._conn()
        try:
            con.execute("CREATE TABLE IF NOT EXISTS budget_account(id INTEGER PRIMARY KEY CHECK(id=1), limit_tokens INTEGER NOT NULL, used_tokens INTEGER NOT NULL DEFAULT 0, reserved_tokens INTEGER NOT NULL DEFAULT 0, exhausted INTEGER NOT NULL DEFAULT 0)")
            con.execute("CREATE TABLE IF NOT EXISTS budget_operations(op_id TEXT PRIMARY KEY, requested INTEGER NOT NULL, actual INTEGER, status TEXT NOT NULL, created_at REAL NOT NULL, settled_at REAL, worker_id TEXT, lease_expires_at REAL, heartbeat_at REAL)")
            con.execute("CREATE TABLE IF NOT EXISTS budget_child_calls(child_id TEXT PRIMARY KEY, op_id TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT, stage_source TEXT DEFAULT 'legacy_unknown', requested_limit INTEGER NOT NULL, reserved_limit INTEGER NOT NULL, actual_tokens INTEGER, input_tokens INTEGER, output_tokens INTEGER, status TEXT NOT NULL, recovery_disposition TEXT, created_at REAL NOT NULL, settled_at REAL)")
            op_cols = {r["name"] for r in con.execute("PRAGMA table_info(budget_operations)").fetchall()}
            for col, ddl in (("worker_id", "TEXT"), ("lease_expires_at", "REAL"), ("heartbeat_at", "REAL")):
                if col not in op_cols: con.execute(f"ALTER TABLE budget_operations ADD COLUMN {col} {ddl}")
            ch_cols = {r["name"] for r in con.execute("PRAGMA table_info(budget_child_calls)").fetchall()}
            if "stage_source" not in ch_cols: con.execute("ALTER TABLE budget_child_calls ADD COLUMN stage_source TEXT DEFAULT 'legacy_unknown'")
            if "recovery_disposition" not in ch_cols: con.execute("ALTER TABLE budget_child_calls ADD COLUMN recovery_disposition TEXT")
            row = con.execute("SELECT * FROM budget_account WHERE id=1").fetchone()
            if row is None:
                con.execute("INSERT INTO budget_account(id,limit_tokens,used_tokens,reserved_tokens,exhausted) VALUES (1,?,0,0,0)", (self.limit,))
            con.commit()
        finally: con.close()
        try: os.chmod(self.path, 0o600)
        except OSError: pass

    def _conn(self):
        con = sqlite3.connect(self.path, timeout=15, isolation_level=None); con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=15000"); return con

    def reserve(self, requested, worker_id=None, lease_seconds=300):
        requested = int(requested)
        if requested <= 0: raise EngineeringError("requested token budget must be positive", "budget_exceeded")
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM budget_account WHERE id=1").fetchone()
            remaining = row["limit_tokens"] - row["used_tokens"] - row["reserved_tokens"]
            if row["exhausted"] or requested > remaining:
                con.execute("ROLLBACK")
                raise EngineeringError("cumulative token budget exceeded", "budget_exceeded",
                                       {"requested": requested, "used": row["used_tokens"], "reserved": row["reserved_tokens"], "limit": row["limit_tokens"], "remaining": max(remaining, 0), "exhausted": bool(row["exhausted"])})
            op_id = "op-" + os.urandom(12).hex(); now = time.time()
            con.execute("UPDATE budget_account SET reserved_tokens=reserved_tokens+? WHERE id=1", (requested,))
            con.execute("INSERT INTO budget_operations(op_id,requested,status,created_at,worker_id,lease_expires_at,heartbeat_at) VALUES (?,?,?,?,?,?,?)",
                        (op_id, requested, "reserved", now, worker_id or "unassigned", now + max(0, lease_seconds), now))
            con.execute("COMMIT"); return op_id
        except EngineeringError:
            raise
        except Exception:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def settle(self, op_id, requested, actual):
        actual = int(actual) if isinstance(actual, (int, float)) else 0
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM budget_account WHERE id=1").fetchone()
            overrun = actual > int(requested) or row["used_tokens"] + actual > row["limit_tokens"]
            used = row["used_tokens"] + actual
            reserved = max(0, row["reserved_tokens"] - int(requested))
            exhausted = 1 if overrun or used >= row["limit_tokens"] else row["exhausted"]
            con.execute("UPDATE budget_account SET used_tokens=?, reserved_tokens=?, exhausted=? WHERE id=1", (used, reserved, exhausted))
            con.execute("UPDATE budget_operations SET actual=?, status=?, settled_at=? WHERE op_id=?", (actual, "overrun" if overrun else "settled", time.time(), op_id))
            con.execute("COMMIT")
            return {"overrun": overrun, "actual": actual, "reserved": int(requested), "used": used, "remaining": max(0, row["limit_tokens"] - used), "exhausted": bool(exhausted), "limit": row["limit_tokens"]}
        except Exception:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def release(self, op_id, requested):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            con.execute("UPDATE budget_account SET reserved_tokens=MAX(0,reserved_tokens-?) WHERE id=1", (int(requested),))
            con.execute("UPDATE budget_operations SET status='released', settled_at=? WHERE op_id=?", (time.time(), op_id))
            con.execute("COMMIT")
        finally: con.close()

    def heartbeat(self, op_id, worker_id, extend_seconds=300):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            cur = con.execute("UPDATE budget_operations SET heartbeat_at=?, lease_expires_at=? WHERE op_id=? AND worker_id=? AND status='reserved'",
                              (now, now + extend_seconds, op_id, worker_id))
            con.execute("COMMIT")
            if cur.rowcount != 1: raise EngineeringError("operation lease not held by worker", "forbidden")
            return {"op_id": op_id, "lease_expires_at": now + extend_seconds}
        except EngineeringError:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        except Exception:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def child_reserve(self, op_id, seq, stage, requested_limit, allowed_limit, stage_source="explicit_stage_plan"):
        child_id = f"{op_id}:call{seq}"
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT INTO budget_child_calls(child_id,op_id,seq,stage,stage_source,requested_limit,reserved_limit,status,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (child_id, op_id, seq, stage, stage_source, int(requested_limit), int(allowed_limit), "RESERVED", time.time()))
            con.execute("COMMIT"); return child_id
        except Exception:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def child_mark(self, child_id, status):
        allowed = {"DISPATCHING", "DISPATCHED", "RESPONSE_RECEIVED"}
        if status not in allowed: raise EngineeringError("invalid child dispatch state", "validation")
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            cur = con.execute("UPDATE budget_child_calls SET status=? WHERE child_id=? AND status IN ('RESERVED','DISPATCHING','DISPATCHED')", (status, child_id))
            con.execute("COMMIT")
            if cur.rowcount != 1: raise EngineeringError("invalid child state transition", "validation", {"child_id": child_id, "status": status})
        except EngineeringError:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def child_settle(self, child_id, actual_tokens=None, input_tokens=None, output_tokens=None, unknown_usage=False):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM budget_child_calls WHERE child_id=?", (child_id,)).fetchone()
            if not row:
                con.execute("ROLLBACK"); raise EngineeringError("child call reservation not found", "validation")
            if row["status"] in ("SETTLED", "UNKNOWN_USAGE", "OVERRUN", "FAILED_BEFORE_DISPATCH", "FAILED_AFTER_DISPATCH", "RECOVERED", "CANCELLED") and row["actual_tokens"] is not None:
                con.execute("COMMIT"); return dict(row)
            reserved = int(row["reserved_limit"])
            if unknown_usage or not isinstance(actual_tokens, (int, float)):
                actual = reserved; status = "UNKNOWN_USAGE"
            else:
                actual = int(actual_tokens); status = "OVERRUN" if actual > int(row["requested_limit"]) or actual > reserved else "SETTLED"
            con.execute("UPDATE budget_child_calls SET actual_tokens=?, input_tokens=?, output_tokens=?, status=?, settled_at=? WHERE child_id=?",
                        (actual, int(input_tokens or 0), int(output_tokens or 0), status, time.time(), child_id))
            row = con.execute("SELECT * FROM budget_child_calls WHERE child_id=?", (child_id,)).fetchone()
            con.execute("COMMIT"); return dict(row)
        except EngineeringError:
            raise
        except Exception:
            try: con.execute("ROLLBACK")
            except Exception: pass
            raise
        finally: con.close()

    def child_fail(self, child_id):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM budget_child_calls WHERE child_id=?", (child_id,)).fetchone()
            if not row:
                con.execute("COMMIT"); return
            if row["status"] == "RESERVED":
                new_status = "FAILED_BEFORE_DISPATCH"
            else:
                new_status = "FAILED_AFTER_DISPATCH"
            con.execute("UPDATE budget_child_calls SET actual_tokens=0, status=?, settled_at=? WHERE child_id=?", (new_status, time.time(), child_id))
            con.execute("COMMIT")
        finally: con.close()

    def child_calls(self, op_id):
        con = self._conn()
        try:
            return [dict(r) for r in con.execute("SELECT * FROM budget_child_calls WHERE op_id=? ORDER BY seq", (op_id,)).fetchall()]
        finally: con.close()

    def recover_outstanding(self, older_than_seconds=0):
        """Idempotently recover abandoned operations; uncertain dispatched calls are conservatively charged."""
        con = self._conn(); now = time.time()
        try:
            if older_than_seconds and older_than_seconds > 0:
                rows = [dict(r) for r in con.execute("SELECT * FROM budget_operations WHERE status='reserved' AND (lease_expires_at <= ? OR heartbeat_at <= ?)", (now, now - older_than_seconds)).fetchall()]
            else:
                rows = [dict(r) for r in con.execute("SELECT * FROM budget_operations WHERE status='reserved' AND lease_expires_at <= ?", (now,)).fetchall()]
        finally: con.close()
        recovered = []
        for op in rows:
            children = self.child_calls(op["op_id"])
            consumed = 0; actions = []
            for c in children:
                status = c.get("status"); reserved = int(c.get("reserved_limit") or 0)
                if status in ("SETTLED", "OVERRUN", "UNKNOWN_USAGE", "FAILED_BEFORE_DISPATCH", "FAILED_AFTER_DISPATCH", "RECOVERED", "CANCELLED") and c.get("actual_tokens") is not None:
                    consumed += int(c.get("actual_tokens") or 0); actions.append({"child_id": c["child_id"], "status": status, "actual": int(c.get("actual_tokens") or 0), "disposition": "already_terminal"})
                elif status == "RESERVED":
                    con2 = self._conn()
                    try:
                        con2.execute("UPDATE budget_child_calls SET status='RECOVERED', actual_tokens=0, recovery_disposition='never_dispatched_released', settled_at=? WHERE child_id=?", (now, c["child_id"])); con2.commit()
                    finally: con2.close()
                    actions.append({"child_id": c["child_id"], "status": "RECOVERED", "actual": 0, "disposition": "never_dispatched_released"})
                else:
                    # DISPATCHING / DISPATCHED / RESPONSE_RECEIVED / RECONCILIATION_REQUIRED: may have reached provider -> conservative charge
                    con2 = self._conn()
                    try:
                        con2.execute("UPDATE budget_child_calls SET status='RECOVERED', actual_tokens=?, recovery_disposition='conservative_charge_uncertain_dispatch', settled_at=? WHERE child_id=?", (reserved, now, c["child_id"])); con2.commit()
                    finally: con2.close()
                    consumed += reserved
                    actions.append({"child_id": c["child_id"], "status": "RECOVERED", "actual": reserved, "disposition": "conservative_charge_uncertain_dispatch"})
            snapshot = self.settle(op["op_id"], op["requested"], consumed)
            recovered.append({"op_id": op["op_id"], "worker_id": op.get("worker_id"), "consumed": consumed,
                              "children": len(children), "child_actions": actions, "snapshot": snapshot})
        return recovered

    def snapshot(self):
        con = self._conn()
        try:
            row = con.execute("SELECT * FROM budget_account WHERE id=1").fetchone()
            ops = [dict(x) for x in con.execute("SELECT * FROM budget_operations ORDER BY created_at").fetchall()]
            return {"limit_tokens": row["limit_tokens"], "used_tokens": row["used_tokens"], "reserved_tokens": row["reserved_tokens"],
                    "remaining_tokens": max(0, row["limit_tokens"] - row["used_tokens"] - row["reserved_tokens"]), "exhausted": bool(row["exhausted"]),
                    "operations": ops, "allow_additional_spend_gbp": 0}
        finally: con.close()


class OperationMeter:
    """Provider-call-level meter bound to a parent operation reservation."""
    def __init__(self, ledger, op_id, requested_budget, stage_plan=None):
        self.ledger = ledger; self.op_id = op_id; self.requested_budget = int(requested_budget)
        self.stage_plan = list(stage_plan) if stage_plan else None
        self._seq = 0; self._active = {}; self.total_consumed = 0
        self.call_records = []

    def _remaining(self):
        active_reserved = sum(v["reserved"] for v in self._active.values())
        return self.requested_budget - self.total_consumed - active_reserved

    def before_provider_call(self, stage, requested_limit, stage_source="explicit_stage_plan"):
        remaining = self._remaining()
        if remaining <= 0:
            raise EngineeringError("operation token allowance exhausted before provider call", "budget_exceeded",
                                   {"operation_id": self.op_id, "stage": stage, "remaining": max(0, remaining)})
        req = int(requested_limit) if isinstance(requested_limit, (int, float)) and requested_limit > 0 else remaining
        allowed = min(req, remaining)
        self._seq += 1
        child_id = self.ledger.child_reserve(self.op_id, self._seq, stage, req, allowed, stage_source=stage_source)
        self._active[child_id] = {"reserved": allowed, "stage": stage, "stage_source": stage_source, "requested": req, "seq": self._seq}
        return allowed, child_id, req

    def mark_dispatched(self, child_id):
        if child_id in self._active: self.ledger.child_mark(child_id, "DISPATCHED")

    def mark_response_received(self, child_id):
        if child_id in self._active: self.ledger.child_mark(child_id, "RESPONSE_RECEIVED")

    def complete_provider_call(self, child_id, usage):
        meta = self._active.pop(child_id, None)
        if meta is None: return None
        if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), (int, float)):
            actual = int(usage["total_tokens"]); unknown = False
        else:
            actual = meta["reserved"]; unknown = True
        row = self.ledger.child_settle(child_id, actual, (usage or {}).get("prompt_tokens") if isinstance(usage, dict) else None,
                                      (usage or {}).get("completion_tokens") if isinstance(usage, dict) else None, unknown_usage=unknown)
        charged = int(row.get("actual_tokens") or 0)
        self.total_consumed += charged
        self.call_records.append({"stage": meta["stage"], "stage_source": meta["stage_source"], "requested_limit": meta["requested"], "granted_limit": meta["reserved"],
                                  "actual_tokens": charged, "status": row.get("status"), "child_id": child_id})
        return row

    def fail_provider_call(self, child_id):
        meta = self._active.pop(child_id, None)
        if meta is None: return
        self.ledger.child_fail(child_id)
        calls = self.ledger.child_calls(self.op_id)
        row = next((c for c in calls if c["child_id"] == child_id), {})
        self.call_records.append({"stage": meta["stage"], "stage_source": meta["stage_source"], "requested_limit": meta["requested"], "granted_limit": meta["reserved"],
                                  "actual_tokens": 0, "status": row.get("status", "FAILED_AFTER_DISPATCH"), "child_id": child_id})

    def finish_abandoned(self):
        # Any active call without reported usage is charged conservatively (unknown usage).
        for child_id, meta in list(self._active.items()):
            self.complete_provider_call(child_id, None)

    def snapshot(self):
        return {"operation_id": self.op_id, "requested_budget": self.requested_budget, "consumed_tokens": self.total_consumed,
                "remaining_tokens": max(0, self.requested_budget - self.total_consumed), "calls": self.call_records}


class CandidateStore:
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists(): self._save({"schema": "aetherius.ai-candidates/v2", "versions": [], "active": None, "provenance": []})

    def _save(self, data):
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(data, f, indent=1, sort_keys=True); f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.path); os.chmod(self.path, 0o600)

    def _load(self): return json.loads(self.path.read_text())

    def add(self, files, provenance, execution, state):
        d = self._load(); vid = "cand-" + os.urandom(6).hex()
        digest = _sha(files)
        d["versions"].append({"id": vid, "files": files, "content_digest": digest,
                              "state": state, "qualification": None,
                              "execution": execution, "execution_digest": _sha(execution) if execution is not None else None,
                              "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        d["provenance"].append({"version": vid, "provenance": provenance})
        self._save(d); return vid

    def _find(self, d, vid):
        v = next((x for x in d["versions"] if x["id"] == vid), None)
        if not v: raise EngineeringError("candidate not found", "not_found")
        return v

    def set_state(self, vid, state, qualification=None):
        if state not in CANDIDATE_STATES: raise EngineeringError("invalid candidate state", "validation")
        d = self._load(); v = self._find(d, vid)
        v["state"] = state
        if qualification is not None: v["qualification"] = qualification
        self._save(d); return v

    def qualify(self, vid):
        d = self._load(); v = self._find(d, vid)
        if _sha(v["files"]) != v.get("content_digest"):
            v["state"] = "REJECTED"; self._save(d)
            raise EngineeringError("candidate content digest mismatch; qualification refused", "candidate_mutated")
        ex = v.get("execution")
        passed = bool(isinstance(ex, dict) and ex.get("passed") is True)
        if isinstance(ex, dict) and ex.get("tests_failed", 0) not in (0, None): passed = False
        if isinstance(ex, dict) and ex.get("errors", 0) not in (0, None): passed = False
        if not passed:
            v["state"] = "FAILED"; v["qualification"] = {"qualified": False, "reason": "execution_did_not_pass", "content_digest": v["content_digest"]}
            self._save(d)
            raise EngineeringError("candidate execution failed; cannot qualify", "candidate_failed", {"candidate_id": vid})
        if not v.get("execution_digest"):
            v["state"] = "FAILED"; self._save(d)
            raise EngineeringError("missing execution evidence", "qualification_required")
        v["state"] = "QUALIFIED"
        v["qualification"] = {"qualified": True, "content_digest": v["content_digest"], "execution_digest": v["execution_digest"], "qualified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self._save(d); return v

    def promote(self, vid, *, require_state="QUALIFIED"):
        d = self._load(); v = self._find(d, vid)
        if _sha(v["files"]) != v.get("content_digest"):
            v["state"] = "REJECTED"; self._save(d); raise EngineeringError("candidate digest mismatch; promotion refused", "candidate_mutated")
        q = v.get("qualification") or {}
        if not q.get("qualified") or q.get("content_digest") != v["content_digest"] or q.get("execution_digest") != v.get("execution_digest"):
            raise EngineeringError("candidate is not qualified for promotion", "qualification_required", {"state": v.get("state")})
        if v.get("state") not in {"QUALIFIED", "RESTORED", "SUPERSEDED", "PROMOTED"}:
            raise EngineeringError("candidate state not promotable", "qualification_required", {"state": v.get("state")})
        old = d.get("active")
        if old and old != vid:
            ov = next((x for x in d["versions"] if x["id"] == old), None)
            if ov and ov.get("state") not in {"REJECTED", "FAILED"}: ov["state"] = "SUPERSEDED"
        d["active"] = vid; v["state"] = "PROMOTED"; self._save(d); return vid

    def restore(self, vid):
        d = self._load(); v = self._find(d, vid)
        # Restore must return an appropriately qualified version; only promote qualified candidates.
        self.promote(vid)
        d = self._load(); v = self._find(d, vid); v["state"] = "RESTORED"; self._save(d); return vid

    def get(self, vid=None):
        d = self._load(); vid = vid or d.get("active")
        if not vid: raise EngineeringError("no active candidate", "not_found")
        return self._find(d, vid)

    def provenance(self, vid=None):
        d = self._load(); vid = vid or d.get("active")
        p = next((x for x in reversed(d["provenance"]) if x["version"] == vid), None)
        if p is None: raise EngineeringError("provenance not found", "not_found")
        return p["provenance"]


class EngineeringService:
    """Typed, authz-gated, durable-budget engineering operations independent of provider."""
    MUTATING = {"generate_project", "modify_project", "generate_patch", "repair_candidate", "promote_candidate", "restore_version", "validate_candidate"}
    def __init__(self, backend, store_path, *, max_tokens_budget=6000, allow_additional_spend_gbp=0, budget_db_path=None):
        self.backend = backend; self.store_path = Path(store_path); self.store = CandidateStore(store_path)
        self.max_tokens_budget = int(max_tokens_budget)
        if allow_additional_spend_gbp != 0: raise EngineeringError("additional spend prohibited", "budget_exceeded")
        self.allow_additional_spend_gbp = 0
        self.ledger = BudgetLedger(budget_db_path or str(store_path) + ".budget.db", self.max_tokens_budget)
        self._tokens = {}

    def grant(self, token, capabilities):
        if not token or not capabilities: raise ValueError("token and capabilities required")
        self._tokens[token] = set(capabilities)

    def _auth(self, token, op):
        caps = self._tokens.get(token)
        if not caps: raise EngineeringError("unauthenticated", "unauthenticated")
        needed = op if op in self.MUTATING else "read"
        if needed not in caps and "admin" not in caps:
            raise EngineeringError("operation not permitted", "forbidden", {"operation": op})
        return caps

    def dispatch(self, operation, token, params=None):
        params = params or {}
        if not isinstance(params, dict): raise EngineeringError("params must be object", "validation")
        self._auth(token, operation)
        if operation == "discover_capabilities":
            return {"schema": SCHEMA, "backend": self.backend.discover_capabilities() if hasattr(self.backend, "discover_capabilities") else {"backend": type(self.backend).__name__}}
        if operation == "retrieve_budget":
            return {"schema": SCHEMA, **self.ledger.snapshot()}
        if operation == "heartbeat":
            return {"schema": SCHEMA, "lease": self.ledger.heartbeat(params.get("operation_id"), params.get("worker_id"), int(params.get("extend_seconds", 300)))}
        if operation == "recover_operations":
            recovered = self.ledger.recover_outstanding(float(params.get("older_than_seconds", 0)))
            return {"schema": SCHEMA, "recovered": recovered, "budget": self.ledger.snapshot()}
        if operation == "list_providers":
            if hasattr(self.backend, "list_providers"): return {"schema": SCHEMA, "providers": self.backend.list_providers()}
            raise EngineeringError("backend does not expose provider listing", "unsupported")
        if operation in ("list_models", "select_model"):
            raise EngineeringError("model/provider binding requires live Ergynth runtime", "live_dependency_unavailable")
        if operation == "generate_project":
            requested = int(params.get("max_tokens", 0) or 0)
            if not params.get("name") or not params.get("idea"): raise EngineeringError("name and idea required", "validation")
            if not hasattr(self.backend, "generate_project"): raise EngineeringError("backend cannot generate", "unsupported")
            op_id = self.ledger.reserve(requested, worker_id=params.get("worker_id"), lease_seconds=int(params.get("lease_seconds", 300)))
            meter = OperationMeter(self.ledger, op_id, requested, stage_plan=params.get("stage_plan"))
            metered_backend = hasattr(self.backend, "generate_project_metered")
            settled = False
            try:
                if metered_backend:
                    out = self.backend.generate_project_metered(params["name"], params["idea"], meter=meter, model=params.get("model"),
                                                                max_repair_attempts=min(int(params.get("max_repair_attempts", 3)), 3),
                                                                max_tokens=requested, stage_plan=params.get("stage_plan"))
                else:
                    out = self.backend.generate_project(params["name"], params["idea"], model=params.get("model"),
                                                        max_repair_attempts=min(int(params.get("max_repair_attempts", 3)), 3),
                                                        max_tokens=requested)
                files = _validate_files(out.get("files")); prov = out.get("provenance") or {}
                execution = out.get("execution")
                reported_total = (prov.get("usage_total") or {}).get("total_tokens", 0)
                reported_total = int(reported_total) if isinstance(reported_total, (int, float)) else 0
                if metered_backend and meter.call_records:
                    actual = meter.total_consumed
                    prov = dict(prov); prov["reported_provenance_total_tokens"] = reported_total
                    prov["adapter_provider_call_accounting"] = {"child_calls": meter.call_records, "consumed_tokens": actual,
                                                                 "double_charged": False, "basis": "sum of settled provider-call child reservations"}
                else:
                    actual = reported_total
                settlement = self.ledger.settle(op_id, requested, actual); settled = True
                if settlement["overrun"]:
                    raise EngineeringError("reported consumption exceeded token reservation or remaining budget", "budget_overrun",
                                           {"requested": requested, "actual": actual, **settlement})
                passed = bool(isinstance(execution, dict) and execution.get("passed") is True)
                state = "UNVALIDATED" if passed else "FAILED"
                vid = self.store.add(files, prov, execution, state)
                return {"schema": SCHEMA, "candidate_id": vid, "state": state, "files": sorted(files),
                        "execution": execution, "provenance": prov, "budget": self.ledger.snapshot(),
                        "provider_calls": meter.call_records if metered_backend else []}
            except Exception:
                if not settled:
                    if metered_backend:
                        meter.finish_abandoned()
                        consumed = meter.total_consumed
                        if consumed > 0:
                            settlement = self.ledger.settle(op_id, requested, consumed); settled = True
                            details = {"requested": requested, "actual": consumed, "partial_usage_preserved": True, **settlement,
                                       "provider_calls": meter.call_records}
                            if isinstance(sys.exc_info()[1], EngineeringError):
                                err = sys.exc_info()[1]; err.details = {**err.details, **details}; raise
                            raise EngineeringError("generation failed after partial token consumption", "generation_failed", details)
                        else:
                            self.ledger.release(op_id, requested); settled = True
                    else:
                        self.ledger.release(op_id, requested); settled = True
                raise
        if operation == "inspect_project":
            v = self.store.get(params.get("version")); return {"schema": SCHEMA, "version": v["id"], "state": v["state"], "files": v["files"], "qualification": v.get("qualification")}
        if operation == "validate_candidate":
            v = self.store.qualify(params.get("candidate_id"))
            return {"schema": SCHEMA, "candidate_id": v["id"], "state": v["state"], "qualification": v["qualification"]}
        if operation == "promote_candidate":
            return {"schema": SCHEMA, "active": self.store.promote(params.get("candidate_id")), "state": "PROMOTED"}
        if operation == "restore_version":
            return {"schema": SCHEMA, "active": self.store.restore(params.get("candidate_id")), "state": "RESTORED"}
        if operation == "retrieve_provenance":
            return {"schema": SCHEMA, "provenance": self.store.provenance(params.get("candidate_id"))}
        if operation in ("modify_project", "generate_patch", "repair_candidate", "execute_tests", "compare_versions", "inspect_dependencies", "retrieve_execution_evidence", "cancel_operation", "resume_operation", "retrieve_worker_status"):
            raise EngineeringError("operation requires live Ergynth runtime binding", "live_dependency_unavailable", {"operation": operation})
        raise EngineeringError("unsupported operation", "unsupported", {"operation": operation})
