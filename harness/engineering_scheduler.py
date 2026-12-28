"""Stage 109D: deterministic continuous engineering scheduler over ProgrammeControlStore.

The scheduler is NOT a competing task authority: registration, eligibility, leases,
revisions, journals and completion all stay in ProgrammeControlStore. It adds bounded
dispatching around it:

- dependency-aware selection via store.eligible_tasks();
- lease acquisition with stale-worker protection (store.acquire_lease);
- bounded concurrency and action budget (persisted);
- retry with exponential backoff, then blocked (retry_exhausted);
- failure classification, cancellation via store statuses, emergency stop;
- durable scheduler state (attempts, actions_used, emergency flag, history tail);
- interrupted-execution recovery via store.recover_expired_leases and a new instance.

Execution is abstracted through an ``executor(task, context) -> dict`` contract so the
mechanics are qualified deterministically without an AI credential. An executor must
return {"ok": bool, "classification": str, "evidence_digest": "sha256:..."} on success.
"""
from __future__ import annotations

import json
import os
import tempfile
import time

from harness.programme_control import (
    LeaseConflict,
    ProgrammeControlError,
    ProgrammeControlStore,
    RevisionConflict,
)

SCHEMA = "aetherius.engineering-scheduler/v1"
STATE_SCHEMA = "aetherius.engineering-scheduler-state/v1"
HISTORY_LIMIT = 100


def _now(now=None):
    return time.time() if now is None else float(now)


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
    pass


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
        self._now = now_fn or time.time
        self.state_path = os.path.join(store.state_dir, "scheduler-state.json")
        self._load()

    # ---- durable scheduler state ----
    def _load(self):
        self.state = {"schema": STATE_SCHEMA, "attempts": {}, "actions_used": 0,
                      "emergency_stop": False, "emergency_reason": "", "cycles": 0, "history": []}
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and data.get("schema") == STATE_SCHEMA:
                    self.state.update(data)
            except (OSError, ValueError):
                pass

    def _save(self):
        self.state["history"] = (self.state.get("history") or [])[-HISTORY_LIMIT:]
        _atomic_write(self.state_path, self.state)

    # ---- controls ----
    def capabilities(self):
        return {"schema": SCHEMA, "task_authority": "ProgrammeControlStore",
                "dependency_aware": True, "bounded_concurrency": 1, "retry_backoff": True,
                "durable_state": True, "emergency_stop": True, "budget": self.max_actions}

    def emergency_stop(self, reason="operator"):
        self.state["emergency_stop"] = True
        self.state["emergency_reason"] = str(reason)[:200]
        self._save()
        return {"ok": True, "emergency_stop": True}

    def resume(self):
        self.state["emergency_stop"] = False
        self.state["emergency_reason"] = ""
        self._save()
        return {"ok": True, "emergency_stop": False}

    def is_stopped(self):
        return bool(self.state.get("emergency_stop"))

    # ---- selection ----
    def _attempt(self, task_id):
        return (self.state.get("attempts") or {}).get(task_id, {"count": 0, "next_eligible_at": 0.0})

    def eligible(self, now=None):
        at = _now(now)
        ready = self.store.eligible_tasks(session=self.session, now=at)
        out = []
        for task in ready:
            task_id = task["task_id"]
            attempt = self._attempt(task_id)
            if attempt.get("count", 0) >= self.max_retries + 1:
                continue
            if float(attempt.get("next_eligible_at", 0.0)) > at:
                continue
            out.append(task)
        return out

    # ---- dispatch ----
    def run_one(self, now=None, context=None):
        at = _now(now)
        if self.is_stopped():
            return {"ok": False, "classification": "emergency_stop", "processed": False}
        if self.max_actions is not None and int(self.state.get("actions_used", 0)) >= self.max_actions:
            return {"ok": False, "classification": "budget_exhausted", "processed": False}
        if self.executor is None:
            return {"ok": False, "classification": "no_executor", "processed": False}
        candidates = self.eligible(now=at)
        if not candidates:
            return {"ok": False, "classification": "no_eligible_tasks", "processed": False}
        task = candidates[0]
        task_id = task["task_id"]
        try:
            lease = self.store.acquire_lease(task_id, session=self.session, lease_seconds=self.lease_seconds, now=at)
        except LeaseConflict:
            return {"ok": False, "classification": "lease_conflict", "processed": False, "task_id": task_id}
        except RevisionConflict:
            return {"ok": False, "classification": "revision_conflict", "processed": False, "task_id": task_id}
        except ProgrammeControlError as exc:
            return {"ok": False, "classification": "store_error", "processed": False, "detail": str(exc)[:200]}
        self.state["actions_used"] = int(self.state.get("actions_used", 0)) + 1
        attempt = self._attempt(task_id)
        attempt["count"] = int(attempt.get("count", 0)) + 1
        self.state.setdefault("attempts", {})[task_id] = attempt
        self._save()
        record = self.store.get_task(task_id, now=at)
        ctx = {"task_id": task_id, "session": self.session, "attempt": attempt["count"],
               "lease_id": lease["lease"]["lease_id"], "now": at}
        if context:
            ctx.update(context)
        try:
            result = self.executor(dict(record["body"], task_id=task_id), ctx) or {}
        except Exception as exc:  # executor failure is a classified task failure
            result = {"ok": False, "classification": "executor_error", "detail": type(exc).__name__}
        classification = str(result.get("classification") or "unknown")
        ok = bool(result.get("ok"))
        evidence_digest = result.get("evidence_digest")
        if ok and not (isinstance(evidence_digest, str) and evidence_digest.startswith("sha256:")):
            ok = False
            classification = "invalid_evidence"
        if ok:
            try:
                completed = self.store.complete_task(task_id, session=self.session, evidence_digest=evidence_digest,
                                                     result_summary=result.get("summary", "") or classification,
                                                     now=at)
            except ProgrammeControlError as exc:
                self._release(task_id, "blocked", at)
                return self._record(task_id, False, "completion_rejected", str(exc)[:200], attempt, at)
            self.state["attempts"].pop(task_id, None)
            return self._record(task_id, True, "completed", "", attempt, at,
                                revision=completed.get("revision"))
        # failure path: retry with backoff, then block
        if attempt["count"] >= self.max_retries + 1:
            self._release(task_id, "blocked", at)
            return self._record(task_id, False, "retry_exhausted", classification, attempt, at)
        attempt["next_eligible_at"] = at + self.backoff_base ** attempt["count"]
        self.state["attempts"][task_id] = attempt
        self._release(task_id, "queued", at)
        return self._record(task_id, False, classification, str(result.get("detail", ""))[:200], attempt, at)

    def _release(self, task_id, status, at):
        try:
            self.store.release_lease(task_id, session=self.session, status=status, now=at)
        except ProgrammeControlError:
            pass

    def _record(self, task_id, ok, classification, detail, attempt, at, **extra):
        entry = {"task_id": task_id, "ok": ok, "classification": classification, "detail": detail,
                 "attempt": attempt.get("count", 0), "at": at}
        entry.update(extra)
        self.state.setdefault("history", []).append(entry)
        self._save()
        out = {"ok": ok, "processed": True, "task_id": task_id, "classification": classification}
        if detail:
            out["detail"] = detail
        out.update(extra)
        return out

    def run_cycle(self, max_tasks=10, now=None, context=None):
        """Run bounded consecutive dispatches until no work, budget, or emergency stop."""
        at = _now(now)
        self.state["cycles"] = int(self.state.get("cycles", 0)) + 1
        self._save()
        processed, stopped_reason = [], "max_tasks_reached"
        for _ in range(max(0, int(max_tasks))):
            outcome = self.run_one(now=at, context=context)
            if outcome.get("processed"):
                processed.append({"task_id": outcome["task_id"], "ok": outcome["ok"],
                                  "classification": outcome["classification"]})
                continue
            stopped_reason = outcome.get("classification", "no_eligible_tasks")
            break
        else:
            if not processed:
                stopped_reason = "no_eligible_tasks"
        if not processed and stopped_reason == "max_tasks_reached":
            stopped_reason = "no_eligible_tasks"
        revision = self.store.list_tasks(now=at)["revision"]
        return {"ok": not any(p["ok"] is False and p["classification"] in ("retry_exhausted",) for p in processed),
                "processed": processed, "stopped_reason": stopped_reason,
                "revision": revision, "cycles": self.state["cycles"],
                "actions_used": self.state.get("actions_used", 0)}

    def recover(self, now=None):
        at = _now(now)
        recovered = self.store.recover_expired_leases(now=at, session=self.session)
        for item in recovered.get("recovered", []):
            attempt = self._attempt(item["task_id"])
            if attempt.get("count", 0) > 0:
                attempt["next_eligible_at"] = at
                self.state["attempts"][item["task_id"]] = attempt
        self._save()
        return {"schema": SCHEMA, "expired_leases_recovered": recovered.get("recovered", []),
                "revision": recovered.get("revision"), "attempts": self.state.get("attempts", {})}
