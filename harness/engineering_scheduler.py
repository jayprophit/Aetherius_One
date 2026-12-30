"""Stage 109D: hardened deterministic continuous engineering scheduler.

Authority stays with ProgrammeControlStore (registration, eligibility, leases, journal,
completion). This module adds bounded dispatching with the P0 hardening required by
Kai's Loop Report #8 review (S109D-F001..F007):

- F001 evidence: the executor returns a result payload; the scheduler builds the
  evidence record itself from authoritative fields (task, session, lease, attempt,
  result), writes it under scheduler-evidence/, and completes with
  sha256(canonical(record)). Strict ``^sha256:[0-9a-f]{64}$`` digests only and
  verify_evidence() recomputes content binding.
- F002 shared state: every state read-modify-write runs inside an advisory file lock
  (fcntl flock, POSIX) with a reload-per-mutation, a revision counter and atomic
  replace, so concurrent scheduler instances share budget/attempts/emergency stop.
- F003 corrupt state: missing file = first init; unreadable/invalid/schema-mismatched
  state fails closed (state_corrupt) with the corrupt file quarantined, never reset.
- F004 lease expiry: authoritative time is re-read after the executor returns; the
  lease identity is re-checked before completion/release; expired or superseded
  leases reject the late result (lease_expired / lease_superseded).
- F005 context: authoritative fields are never caller-overridable; optional caller
  context lives under ctx["caller"] and reserved keys are rejected.
- F006 fencing: completion and release are bound to the exact acquired lease_id.
- F007 result types: ``ok`` must be a real bool, classification a str, result a dict;
  anything else is classified invalid_executor_result.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import math
import os
import re
import stat
import tempfile
import time

try:
    import fcntl  # type: ignore
except Exception:  # pragma: no cover
    fcntl = None  # type: ignore

from harness.programme_control import (
    LeaseConflict,
    ProgrammeControlError,
    ProgrammeControlStore,
    RevisionConflict,
)

SCHEMA = "aetherius.engineering-scheduler/v1"
STATE_SCHEMA = "aetherius.engineering-scheduler-state/v2"
EVIDENCE_SCHEMA = "aetherius.scheduler-evidence/v1"
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
HISTORY_LIMIT = 100
MAX_STATE_BYTES = 16 * 1024 * 1024
RESERVED_CTX_KEYS = {"task_id", "session", "attempt", "lease_id", "lease", "now", "at",
                     "permissions", "budget", "evidence", "evidence_requirements",
                     "repository", "repo", "revision", "deadline", "expires_at"}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sha(obj):
    return "sha256:" + hashlib.sha256(_canon(obj)).hexdigest()


def _atomic_write(path, payload):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".sched-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class SchedulerError(ProgrammeControlError):
    def __init__(self, message, code="scheduler_error"):
        super().__init__(message)
        self.code = code


class EngineeringScheduler:
    def __init__(self, store, session, executor=None, *, max_retries=2, backoff_base=2.0,
                 max_actions=None, lease_seconds=60.0, now_fn=None):
        if not isinstance(store, ProgrammeControlStore):
            raise SchedulerError("ProgrammeControlStore required")
        if not isinstance(session, str) or not session:
            raise SchedulerError("session identity required")
        self.store = store
        self.session = session
        self.executor = executor
        self.max_retries = int(max_retries)
        self.backoff_base = float(backoff_base)
        self.max_actions = None if max_actions is None else int(max_actions)
        self.lease_seconds = float(lease_seconds)
        self._clock = now_fn or time.time
        if fcntl is None and os.environ.get("SCHEDULER_ALLOW_UNLOCKED") != "1":
            raise SchedulerError("interprocess locking unavailable on this platform (fcntl missing); "
                                 "multi-writer scheduler operation requires an advisory lock", "locking_unavailable")
        self.state_path = os.path.join(store.state_dir, "scheduler-state.json")
        self.marker_path = os.path.join(store.state_dir, "scheduler-state.initialized")
        self.lock_path = os.path.join(store.state_dir, "scheduler-state.lock")
        self.evidence_dir = os.path.join(store.state_dir, "scheduler-evidence")
        had_state = os.path.exists(self.state_path)
        self.state = self._read_state()
        if not had_state:
            with self._tx():
                pass  # materialise the initial state file atomically
            _atomic_write(self.marker_path, {"marker": "scheduler-state-initialized/v1",
                                             "schema": STATE_SCHEMA, "created_revision": 0})

    # ------------------------------------------------------------------ state (F002/F003/F009)
    def _default_state(self):
        return {"schema": STATE_SCHEMA, "revision": 0, "attempts": {}, "actions_used": 0,
                "emergency_stop": False, "emergency_reason": "", "cycles": 0, "history": [],
                "failure_memory": {}}

    @staticmethod
    def _state_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate scheduler state key")
            value[key] = item
        return value

    def _read_state_bytes(self):
        # Fail closed for linked/special files, and bound corrupted input
        # before parsing. The state directory is a cooperating local store.
        path = self.state_path
        if os.path.realpath(path) != os.path.abspath(path):
            raise ValueError("symlinked scheduler state")
        before = os.lstat(path)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > MAX_STATE_BYTES:
            raise ValueError("invalid scheduler state file")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                      getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as source:
            opened = os.fstat(source.fileno())
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                    (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
                raise ValueError("scheduler state identity changed")
            raw = source.read(MAX_STATE_BYTES + 1)
            after = os.fstat(source.fileno())
            if (len(raw) > MAX_STATE_BYTES or len(raw) != opened.st_size or
                    (after.st_size, after.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns)):
                raise ValueError("scheduler state changed during read")
        return raw

    def _quarantine(self, raw):
        # Copy only the exact safely read bytes, never reopen a corrupt path,
        # and never overwrite an earlier quarantine (even within one second).
        if raw is None:
            return None
        path = None
        try:
            fd, path = tempfile.mkstemp(prefix="scheduler-state.json.corrupt-", dir=self.store.state_dir)
            with os.fdopen(fd, "wb") as dst:
                dst.write(raw)
                dst.flush()
                os.fsync(dst.fileno())
            return path
        except OSError:
            if path is not None:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            return None

    def _read_state(self):
        if not os.path.lexists(self.state_path):
            if os.path.lexists(getattr(self, "marker_path", os.path.join(self.store.state_dir,
                                                                          "scheduler-state.initialized"))):
                raise SchedulerError("initialised scheduler state is missing; refusing to reset budgets/"
                                     "emergency stop (restore scheduler-state.json from durable backup)",
                                     "state_missing")
            return self._default_state()
        raw = None
        try:
            raw = self._read_state_bytes()
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=self._state_pairs,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite scheduler state")))
            # Also reject exponent overflow and invalid values anywhere in
            # nested history, rather than accepting them outside typed fields.
            _canon(data)
            if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
                raise ValueError("schema mismatch")
            for key in ("attempts", "history"):
                if not isinstance(data.get(key), (dict if key == "attempts" else list)):
                    raise ValueError("invalid " + key)
            for key in ("revision", "actions_used", "cycles"):
                if type(data.get(key)) is not int or data[key] < 0:
                    raise ValueError("invalid " + key)
            if type(data.get("emergency_stop")) is not bool or not isinstance(data.get("emergency_reason"), str):
                raise ValueError("invalid emergency stop")
            for task_id, attempt in data["attempts"].items():
                if (not task_id or not isinstance(attempt, dict)
                        or type(attempt.get("count")) is not int or attempt["count"] < 0
                        or not self._finite_nonnegative(attempt.get("next_eligible_at"))):
                    raise ValueError("invalid attempt state")
            # v2 snapshots predating failure memory are read without rewriting
            # or inventing historical events. The next real mutation persists it.
            memory = data.setdefault("failure_memory", {})
            if not isinstance(memory, dict):
                raise ValueError("invalid failure memory")
            for task_id, record in memory.items():
                if (not task_id or not isinstance(record, dict)
                        or type(record.get("failure_count")) is not int or record["failure_count"] < 1
                        or type(record.get("last_attempt")) is not int or record["last_attempt"] < 1
                        or not self._finite_nonnegative(record.get("last_failed_at"))
                        or not isinstance(record.get("last_classification"), str)
                        or not re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", record["last_classification"])):
                    raise ValueError("invalid failure memory record")
            return data
        except (OSError, ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
            quarantine = self._quarantine(raw)
            detail = "quarantined at %s" % quarantine if quarantine else "original retained; safe quarantine unavailable"
            raise SchedulerError("scheduler state cannot be trusted (%s); %s"
                                 % (type(exc).__name__, detail), "state_corrupt")

    @staticmethod
    def _finite_nonnegative(value):
        return (type(value) in (int, float) and value >= 0
                and (type(value) is int or math.isfinite(value)))

    def failure_memory(self, task_id=None):
        """Detached local failure summaries; no raw executor detail is retained."""
        memory = self._read_state()["failure_memory"]
        return copy.deepcopy(memory if task_id is None else memory.get(task_id))

    @staticmethod
    def _remember_failure(state, task_id, attempt, classification, at):
        memory = state.setdefault("failure_memory", {})
        old = memory.get(task_id, {})
        classification = (classification if isinstance(classification, str)
                          and re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", classification)
                          else "unclassified_failure")
        memory[task_id] = {"failure_count": old.get("failure_count", 0) + 1,
                           "last_classification": classification,
                           "last_attempt": attempt, "last_failed_at": at}

    @contextlib.contextmanager
    def _tx(self):
        """Serialised read-modify-write across independent instances/processes (F002)."""
        os.makedirs(self.store.state_dir, exist_ok=True)
        lock_fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(lock_fd, fcntl.LOCK_EX)
            state = self._read_state()
            yield state
            state["revision"] = int(state.get("revision", 0)) + 1
            state["history"] = (state.get("history") or [])[-HISTORY_LIMIT:]
            _atomic_write(self.state_path, state)
            self.state = state
        finally:
            try:
                if fcntl is not None:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(lock_fd)

    def capabilities(self):
        return {"schema": SCHEMA, "state_schema": STATE_SCHEMA, "task_authority": "ProgrammeControlStore",
                "transactional_state": fcntl is not None, "evidence_content_binding": True,
                "lease_fencing": True, "fail_closed_state": True, "strict_result_types": True}

    # ------------------------------------------------------------------ controls
    def emergency_stop(self, reason="operator"):
        with self._tx() as st:
            st["emergency_stop"] = True
            st["emergency_reason"] = str(reason)[:200]
        return {"ok": True, "emergency_stop": True}

    def resume(self):
        with self._tx() as st:
            st["emergency_stop"] = False
            st["emergency_reason"] = ""
        return {"ok": True, "emergency_stop": False}

    def is_stopped(self):
        return bool(self._read_state().get("emergency_stop"))

    # ------------------------------------------------------------------ selection
    def _attempt_from(self, state, task_id):
        return (state.get("attempts") or {}).get(task_id, {"count": 0, "next_eligible_at": 0.0})

    def eligible(self, now=None):
        at = self._clock() if now is None else float(now)
        state = self._read_state()
        ready = self.store.eligible_tasks(session=self.session, now=at)
        out = []
        for task in ready:
            attempt = self._attempt_from(state, task["task_id"])
            if attempt.get("count", 0) >= self.max_retries + 1:
                continue
            if float(attempt.get("next_eligible_at", 0.0)) > at:
                continue
            out.append(task)
        return out

    # ---------------------------------------------------------------- evidence (F001)
    def _evidence_path(self, digest):
        return os.path.join(self.evidence_dir, digest.split(":", 1)[1] + ".json")

    def _build_evidence(self, task_id, lease_id, attempt, result_payload, at):
        body = {"schema": EVIDENCE_SCHEMA, "task_id": task_id, "session": self.session,
                "lease_id": lease_id, "attempt": attempt, "result": result_payload,
                "recorded_at": at}
        digest = _sha(body)
        if not DIGEST_RE.match(digest):
            raise SchedulerError("internal digest format error", "invalid_evidence")
        os.makedirs(self.evidence_dir, exist_ok=True)
        _atomic_write(self._evidence_path(digest), dict(body, digest=digest))
        return digest

    def verify_evidence(self, task_id, digest):
        if not isinstance(digest, str) or not DIGEST_RE.match(digest):
            return {"valid": False, "reason": "invalid_digest_format"}
        path = self._evidence_path(digest)
        if not os.path.isfile(path):
            return {"valid": False, "reason": "missing_evidence"}
        try:
            with open(path, encoding="utf-8") as fh:
                record = json.load(fh)
        except (OSError, ValueError):
            return {"valid": False, "reason": "unreadable_evidence"}
        body = {k: v for k, v in record.items() if k != "digest"}
        if record.get("task_id") != task_id:
            return {"valid": False, "reason": "task_mismatch"}
        return {"valid": _sha(body) == digest, "reason": "ok" if _sha(body) == digest else "digest_mismatch",
                "record": record}

    # ------------------------------------------------------------------ lease helpers
    def _current_lease(self, task_id, at):
        try:
            task = self.store.get_task(task_id, now=at)
        except ProgrammeControlError:
            return None
        return task.get("lease")

    def _owns_lease(self, task_id, lease_id, at):
        lease = self._current_lease(task_id, at)
        return bool(lease and lease.get("lease_id") == lease_id and lease.get("session") == self.session
                    and lease.get("expires_at", 0) > at)

    # ------------------------------------------------------------------ dispatch
    def _sleep_until(self, seconds, task_id, at):
        with self._tx() as st:
            st["history"].append({"task_id": task_id, "ok": False, "classification": "retry_scheduled",
                                  "at": at, "retry_in": seconds})

    def run_one(self, now=None, context=None):
        at = self._clock() if now is None else float(now)
        context = context or {}
        if not isinstance(context, dict):
            raise SchedulerError("caller context must be a mapping", "invalid_context")
        bad = RESERVED_CTX_KEYS & set(context)
        if bad:
            raise SchedulerError("caller context may not override authoritative fields: " + ",".join(sorted(bad)),
                                 "context_override_rejected")
        if self.executor is None:
            return {"ok": False, "classification": "no_executor", "processed": False}

        # phase 1: select, lease, reserve budget atomically
        with self._tx() as st:
            if st.get("emergency_stop"):
                return {"ok": False, "classification": "emergency_stop", "processed": False}
            if self.max_actions is not None and int(st.get("actions_used", 0)) >= self.max_actions:
                return {"ok": False, "classification": "budget_exhausted", "processed": False}
            ready = self.store.eligible_tasks(session=self.session, now=at)
            task = None
            for candidate in ready:
                attempt = self._attempt_from(st, candidate["task_id"])
                if attempt.get("count", 0) >= self.max_retries + 1:
                    continue
                if float(attempt.get("next_eligible_at", 0.0)) > at:
                    continue
                task = candidate
                break
            if task is None:
                return {"ok": False, "classification": "no_eligible_tasks", "processed": False}
            task_id = task["task_id"]
            try:
                lease = self.store.acquire_lease(task_id, session=self.session,
                                                 lease_seconds=self.lease_seconds, now=at)
            except LeaseConflict:
                return {"ok": False, "classification": "lease_conflict", "processed": False, "task_id": task_id}
            except (RevisionConflict, ProgrammeControlError) as exc:
                return {"ok": False, "classification": "store_error", "processed": False, "detail": str(exc)[:200]}
            lease_id = lease["lease"]["lease_id"]
            st["actions_used"] = int(st.get("actions_used", 0)) + 1
            attempt = self._attempt_from(st, task_id)
            attempt["count"] = int(attempt.get("count", 0)) + 1
            st.setdefault("attempts", {})[task_id] = attempt
            attempt_count = attempt["count"]
            body = self.store.get_task(task_id, now=at)["body"]

        ctx = {"task_id": task_id, "session": self.session, "attempt": attempt_count,
               "lease_id": lease_id, "now": at, "caller": copy.deepcopy(context)}
        try:
            raw = self.executor(dict(body, task_id=task_id), ctx)
        except Exception as exc:  # classified, never crashes the scheduler
            raw = {"ok": False, "classification": "executor_error", "detail": type(exc).__name__}
        after = self._clock()
        if now is not None and after < at:
            after = at

        # F007 strict result validation
        if not isinstance(raw, dict) or type(raw.get("ok")) is not bool:
            return self._fail(task_id, lease_id, attempt_count, "invalid_executor_result",
                              "executor must return a dict with a real boolean ok", after)
        ok = raw["ok"]
        classification = raw.get("classification", "completed")
        if not isinstance(classification, str) or not classification:
            return self._fail(task_id, lease_id, attempt_count, "invalid_executor_result",
                              "classification must be a non-empty string", after)
        result_payload = raw.get("result") if isinstance(raw.get("result"), dict) else {}
        if ok:
            if not result_payload:
                return self._fail(task_id, lease_id, attempt_count, "invalid_executor_result",
                                  "successful execution requires a result object", after)
            # F004/F006: re-check authoritative lease identity and expiry after execution
            if not self._owns_lease(task_id, lease_id, after):
                return self._late(task_id, lease_id, attempt_count, after)
            try:
                # Reject non-JSON or non-finite result content before persistence.
                _canon(result_payload)
            except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
                return self._fail(task_id, lease_id, attempt_count, "invalid_executor_result",
                                  "result cannot be encoded as finite JSON", after)
            digest = self._build_evidence(task_id, lease_id, attempt_count, result_payload, after)
            try:
                completed = self.store.complete_task(task_id, session=self.session, evidence_digest=digest,
                                                     result_summary=str(raw.get("summary", ""))[:500] or "completed",
                                                     now=after, lease_id=lease_id)
            except LeaseConflict:
                return self._late(task_id, lease_id, attempt_count, after)
            except ProgrammeControlError as exc:
                return self._fail(task_id, lease_id, attempt_count, "completion_rejected", str(exc)[:200], after)
            with self._tx() as st:
                # only clear attempts if no newer attempt for this task exists
                cur = self._attempt_from(st, task_id)
                if int(cur.get("count", 0)) == attempt_count:
                    st["attempts"].pop(task_id, None)
                st["history"].append({"task_id": task_id, "ok": True, "classification": "completed",
                                      "attempt": attempt_count, "lease_id": lease_id, "at": after,
                                      "evidence_digest": digest})
            return {"ok": True, "processed": True, "task_id": task_id, "classification": "completed",
                    "evidence_digest": digest, "attempt": attempt_count,
                    "revision": completed.get("revision")}
        # failure path
        if not self._owns_lease(task_id, lease_id, after):
            return self._late(task_id, lease_id, attempt_count, after)
        with self._tx() as st:
            attempt = self._attempt_from(st, task_id)
            if int(attempt.get("count", 0)) != attempt_count:
                self._remember_failure(st, task_id, attempt_count, "lease_expired", after)
                st["history"].append({"task_id": task_id, "ok": False, "classification": "lease_expired",
                                      "attempt": attempt_count, "lease_id": lease_id, "at": after})
                return {"ok": False, "processed": True, "task_id": task_id,
                        "classification": "lease_expired", "attempt": attempt_count}
            self._remember_failure(st, task_id, attempt_count, classification, after)
            if attempt_count >= self.max_retries + 1:
                try:
                    self.store.release_lease(task_id, session=self.session, status="blocked", now=after, lease_id=lease_id)
                except ProgrammeControlError:
                    pass
                final = "retry_exhausted"
                st["history"].append({"task_id": task_id, "ok": False, "classification": final,
                                      "detail": classification, "attempt": attempt_count,
                                      "lease_id": lease_id, "at": after})
                return {"ok": False, "processed": True, "task_id": task_id, "classification": final,
                        "detail": classification, "attempt": attempt_count}
            delay = self.backoff_base ** attempt_count
            attempt["next_eligible_at"] = after + delay
            st["attempts"][task_id] = attempt
            try:
                self.store.release_lease(task_id, session=self.session, status="queued", now=after,
                                         lease_id=lease_id)
            except ProgrammeControlError:
                pass
            st["history"].append({"task_id": task_id, "ok": False, "classification": classification,
                                  "attempt": attempt_count, "lease_id": lease_id, "at": after,
                                  "retry_in": delay})
        return {"ok": False, "processed": True, "task_id": task_id, "classification": classification,
                "detail": str(raw.get("detail", ""))[:200], "attempt": attempt_count}

    def _fail(self, task_id, lease_id, attempt_count, classification, detail, after):
        with self._tx() as st:
            attempt = self._attempt_from(st, task_id)
            final = classification
            if int(attempt.get("count", 0)) == attempt_count and self._owns_lease(task_id, lease_id, after):
                exhausted = attempt_count >= self.max_retries + 1
                if exhausted:
                    attempt["next_eligible_at"] = 0.0
                    final = "retry_exhausted"
                else:
                    attempt["next_eligible_at"] = after + self.backoff_base ** attempt_count
                try:
                    self.store.release_lease(task_id, session=self.session,
                                             status="blocked" if exhausted else "queued",
                                             now=after, lease_id=lease_id)
                except ProgrammeControlError:
                    final = "lease_expired"
                else:
                    st["attempts"][task_id] = attempt
            else:
                final = "lease_expired"
            self._remember_failure(st, task_id, attempt_count, classification, after)
            st["history"].append({"task_id": task_id, "ok": False, "classification": final,
                                  "attempt": attempt_count, "lease_id": lease_id, "at": after,
                                  "detail": detail[:200]})
        return {"ok": False, "processed": True, "task_id": task_id, "classification": final,
                "detail": detail[:200], "attempt": attempt_count}

    def _late(self, task_id, lease_id, attempt_count, after):
        with self._tx() as st:
            self._remember_failure(st, task_id, attempt_count, "lease_expired", after)
            st["history"].append({"task_id": task_id, "ok": False, "classification": "lease_expired",
                                  "attempt": attempt_count, "lease_id": lease_id, "at": after})
        return {"ok": False, "processed": True, "task_id": task_id, "classification": "lease_expired",
                "attempt": attempt_count}

    def run_cycle(self, max_tasks=10, now=None, context=None):
        at = self._clock() if now is None else float(now)
        with self._tx() as st:
            st["cycles"] = int(st.get("cycles", 0)) + 1
        processed, stopped_reason = [], "no_eligible_tasks"
        for _ in range(max(0, int(max_tasks))):
            outcome = self.run_one(now=now, context=context)
            if outcome.get("processed"):
                processed.append({"task_id": outcome["task_id"], "ok": outcome["ok"],
                                  "classification": outcome["classification"]})
                continue
            stopped_reason = outcome.get("classification", "no_eligible_tasks")
            break
        state = self._read_state()
        revision = self.store.list_tasks(now=at)["revision"]
        return {"ok": all(p["ok"] for p in processed) if processed else True,
                "processed": processed, "stopped_reason": stopped_reason,
                "revision": revision, "cycles": state.get("cycles", 0),
                "actions_used": state.get("actions_used", 0)}

    def recover(self, now=None):
        at = self._clock() if now is None else float(now)
        recovered = self.store.recover_expired_leases(now=at, session=self.session)
        with self._tx() as st:
            for item in recovered.get("recovered", []):
                attempt = self._attempt_from(st, item["task_id"])
                if attempt.get("count", 0) > 0:
                    attempt["next_eligible_at"] = 0.0
                    st["attempts"][item["task_id"]] = attempt
        return {"schema": SCHEMA, "expired_leases_recovered": recovered.get("recovered", []),
                "revision": recovered.get("revision"), "attempts": self._read_state().get("attempts", {})}
