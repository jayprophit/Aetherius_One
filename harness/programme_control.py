"""Programme control store for Aetherius ONE (Stage 24 Track A).

File-backed, dependency-free task registry with leases, heartbeats, optimistic
revision checks, idempotent registration and an append-only event journal.
It extends the existing harness state conventions rather than creating another
coordination system; callers may point it at a directory under the harness
state root.

Concurrency: within a process a re-entrant lock serialises access; across
processes a POSIX advisory lock (fcntl) or Windows byte-range lock (msvcrt)
serialises mutations on the state file. When neither backend exists, the lock
is explicitly thread-only; failure of an available backend denies the mutation.
Backend availability is recorded in ``capabilities()``. All writes are temp-file + os.replace with
fsync. No external services or paid infrastructure are required.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
import os
import re
import stat
import tempfile
import threading
import time

try:  # POSIX
    import fcntl  # type: ignore
except Exception:  # pragma: no cover
    fcntl = None  # type: ignore

try:  # Windows
    import msvcrt  # type: ignore
except Exception:  # pragma: no cover
    msvcrt = None  # type: ignore

_PATH_LOCKS = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _path_thread_lock(path):
    key = os.path.abspath(path)
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock

STATE_SCHEMA = "aetherius.programme-control/v1"
JOURNAL_SCHEMA = "aetherius.programme-event/v1"
STATUSES = ("queued", "leased", "in_progress", "blocked", "completed", "cancelled")
PRIORITIES = ("P0", "P1", "P2", "P3", "P4")
EVIDENCE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MAX_CONTROL_STATE_BYTES = 64 * 1024 * 1024
MAX_PROGRAMME_JOURNAL_BYTES = 128 * 1024 * 1024
JOURNAL_EVENTS = {"task_registered", "lease_acquired", "heartbeat", "lease_released",
                  "task_completed", "lease_expired_recovered", "blocker_registered", "blocker_updated"}


class ProgrammeControlError(ValueError):
    pass


class LeaseConflict(ProgrammeControlError):
    pass


class RevisionConflict(ProgrammeControlError):
    pass


class TaskExists(ProgrammeControlError):
    pass


def _now(value=None):
    if value is None:
        value = time.time()
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ProgrammeControlError("time must be a finite number")
    return float(value)


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


class _FileLock:
    def __init__(self, path):
        self.state_path = path
        self.path = path + ".lock" if path else None
        self.fd = None
        self._thread_lock = _path_thread_lock(path) if path else None
        self._thread_held = False

    def _release_thread(self):
        if self._thread_held and self._thread_lock is not None:
            self._thread_lock.release()
            self._thread_held = False

    def __enter__(self):
        if self._thread_lock is not None:
            self._thread_lock.acquire()
            self._thread_held = True
        try:
            if self.path and (fcntl is not None or msvcrt is not None):
                os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
                self.fd = os.open(self.path, os.O_CREAT | os.O_RDWR |
                                  getattr(os, "O_NOFOLLOW", 0) |
                                  getattr(os, "O_NONBLOCK", 0) |
                                  getattr(os, "O_BINARY", 0), 0o600)
                info = os.fstat(self.fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise OSError("invalid programme lock file")
                if fcntl is not None:
                    fcntl.flock(self.fd, fcntl.LOCK_EX)
                elif msvcrt is not None:
                    if info.st_size == 0:
                        os.write(self.fd, b"\0")
                    os.lseek(self.fd, 0, 0)
                    msvcrt.locking(self.fd, msvcrt.LK_LOCK, 1)
            return self
        except BaseException as exc:
            # __exit__ will not be called after a failed __enter__.
            # A platform with a native lock backend must never silently
            # acquire an effect-capable lease without the actual lock.
            try:
                if self.fd is not None:
                    os.close(self.fd)
                    self.fd = None
            finally:
                self._release_thread()
            if isinstance(exc, OSError):
                raise ProgrammeControlError("programme process lock unavailable") from exc
            raise

    def __exit__(self, *exc):
        try:
            if self.fd is not None:
                try:
                    if fcntl is not None:
                        fcntl.flock(self.fd, fcntl.LOCK_UN)
                    elif msvcrt is not None:
                        os.lseek(self.fd, 0, 0)
                        msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
                finally:
                    os.close(self.fd)
                    self.fd = None
        finally:
            self._release_thread()


def _atomic_write(path, payload):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pc-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(50):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 49:
                    raise
                time.sleep(0.02)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class ProgrammeControlStore:
    def __init__(self, state_dir):
        if not isinstance(state_dir, str) or not state_dir:
            raise ProgrammeControlError("state_dir required")
        self.state_dir = state_dir
        self.state_path = os.path.join(state_dir, "programme-control.json")
        self.journal_path = os.path.join(state_dir, "programme-events.jsonl")
        self._lock = threading.RLock()

    # ----- capabilities and state -----

    def capabilities(self):
        return {"schema": STATE_SCHEMA, "cross_process_lock": fcntl is not None or msvcrt is not None,
                "atomic_replace": True, "journal": True, "optimistic_revisions": True,
                "leases": True, "heartbeats": True, "dependency_scheduling": True,
                "critical_path_analysis": True, "classification": True}

    def _initial(self):
        return {"schema": STATE_SCHEMA, "revision": 0, "tasks": {}, "leases": {}, "blockers": {}, "updated_at": _now()}

    def _validate_state(self, data):
        if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
            raise ProgrammeControlError("malformed programme control schema")
        if type(data.get("revision")) is not int or data["revision"] < 0:
            raise ProgrammeControlError("invalid state revision")
        if not isinstance(data.get("tasks"), dict) or not isinstance(data.get("leases"), dict):
            raise ProgrammeControlError("invalid task/lease store")
        if not isinstance(data.get("blockers", {}), dict):
            raise ProgrammeControlError("invalid blocker store")
        data.setdefault("blockers", {})
        return data

    @staticmethod
    def _state_pairs(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ProgrammeControlError("duplicate programme state key")
            obj[key] = value
        return obj

    @staticmethod
    def _state_number(value):
        number = float(value)
        if not math.isfinite(number):
            raise ProgrammeControlError("non-finite programme state number")
        return number

    def _read(self):
        if not os.path.lexists(self.state_path):
            # A prior journal is evidence of an initialized store. Never
            # silently erase its authority/history by bootstrapping anew.
            if os.path.lexists(self.journal_path):
                raise ProgrammeControlError("programme state missing with existing journal; verified restore required")
            return self._initial()
        try:
            info = os.lstat(self.state_path)
            if stat.S_ISLNK(info.st_mode):
                raise ProgrammeControlError("linked programme state")
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_CONTROL_STATE_BYTES:
                raise ProgrammeControlError("invalid programme state file")
            fd = os.open(self.state_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                         getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                # A concurrent atomic replacement may unlink the opened
                # old snapshot (nlink=0); its complete bytes remain valid.
                if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1 or info.st_size > MAX_CONTROL_STATE_BYTES:
                    raise ProgrammeControlError("invalid programme state file")
                raw = source.read(MAX_CONTROL_STATE_BYTES + 1)
                if len(raw) != info.st_size or len(raw) > MAX_CONTROL_STATE_BYTES:
                    raise ProgrammeControlError("invalid programme state length")
            # Decode once from the opened snapshot, rejecting ambiguous keys
            # at every depth and non-finite numeric values, including overflow.
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=self._state_pairs,
                              parse_float=self._state_number, parse_constant=self._state_number)
            return self._validate_state(data)
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ProgrammeControlError("unreadable programme state; verified restore required") from exc

    def _write(self, state):
        if len(_canonical(state)) > MAX_CONTROL_STATE_BYTES:
            raise ProgrammeControlError("programme state exceeds size limit")
        _atomic_write(self.state_path, state)

    def _append_journal(self, event, task_id, session, at, extra=None):
        entry = {"schema": JOURNAL_SCHEMA, "event": event, "task_id": task_id,
                 "session": session, "at": at, "extra": extra or {}}
        entry["digest"] = _digest({k: v for k, v in entry.items() if k != "digest"})
        os.makedirs(self.state_dir, exist_ok=True)
        with open(self.journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return entry

    # ----- task registry -----

    @staticmethod
    def _validate_task(task):
        if not isinstance(task, dict):
            raise ProgrammeControlError("task must be object")
        required = ("task_id", "title", "project", "priority", "acceptance_criteria",
                    "evidence_required", "execution_environment", "source_refs")
        for key in required:
            if key not in task:
                raise ProgrammeControlError("task missing %s" % key)
        if not isinstance(task["task_id"], str) or not task["task_id"].startswith("TASK-"):
            raise ProgrammeControlError("task_id must start with TASK-")
        if not isinstance(task["title"], str) or not task["title"].strip():
            raise ProgrammeControlError("task title required")
        if task["priority"] not in PRIORITIES:
            raise ProgrammeControlError("invalid priority")
        for key in ("acceptance_criteria", "evidence_required", "source_refs", "dependencies"):
            value = task.get(key, [])
            if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
                raise ProgrammeControlError("%s must be list of strings" % key)
        if not isinstance(task["execution_environment"], str) or not task["execution_environment"]:
            raise ProgrammeControlError("execution_environment required")

    def register_task(self, task, *, session, now=None, idempotency_key=None):
        """Register a task. Re-registering the same id/content is idempotent;
        a different body under the same id raises TaskExists (duplicate prevention)."""
        self._validate_task(task)
        if not isinstance(session, str) or not session:
            raise ProgrammeControlError("session identity required")
        at = _now(now)
        body = copy.deepcopy(task)
        body.setdefault("status", "queued")
        body.setdefault("dependencies", [])
        # Registration is a request for work, never a completion authority.
        # Historical completed records must remain in verified stored state;
        # a caller cannot manufacture one via normal registration.
        if body["status"] != "queued" or any(key in body for key in ("completion", "completion_evidence")):
            raise ProgrammeControlError("new task registration requires queued status without completion evidence")
        deps = body["dependencies"]
        if body["task_id"] in deps or len(set(deps)) != len(deps):
            raise ProgrammeControlError("self or duplicate task dependency")
        key = idempotency_key if idempotency_key is not None else body["task_id"]
        if not isinstance(key, str) or not key:
            raise ProgrammeControlError("idempotency key required")
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            existing = state["tasks"].get(body["task_id"])
            if existing is not None:
                if _digest(existing["body"]) == _digest(body) and existing.get("idempotency_key") == key:
                    return {"task": copy.deepcopy(existing), "created": False, "revision": state["revision"]}
                raise TaskExists("task already registered with different content: " + body["task_id"])
            revision = state["revision"] + 1
            record = {"body": body, "idempotency_key": key, "revision": revision,
                      "registered_by": session, "registered_at": at, "updated_at": at}
            candidate = copy.deepcopy(state)
            candidate["revision"] = revision
            candidate["updated_at"] = at
            candidate["tasks"][body["task_id"]] = record
            self._write(candidate)
            self._append_journal("task_registered", body["task_id"], session, at,
                                 {"idempotency_key": key, "body_digest": _digest(body), "revision": revision})
            return {"task": copy.deepcopy(record), "created": True, "revision": revision}

    def get_task(self, task_id, *, now=None):
        with self._lock:
            state = self._read()
            record = state["tasks"].get(task_id)
            if record is None:
                raise ProgrammeControlError("unknown task: " + str(task_id))
            out = copy.deepcopy(record)
            lease = state["leases"].get(task_id)
            if lease is not None:
                lease = copy.deepcopy(lease)
                lease["expired"] = _now(now) >= lease["expires_at"]
            out["lease"] = lease
            out["revision"] = state["revision"]
            out["status"] = self._effective_status(record, lease, _now(now))
            return out

    def list_tasks(self, *, status=None, project=None, now=None):
        with self._lock:
            state = self._read()
            at = _now(now)
            out = []
            for task_id in sorted(state["tasks"]):
                rec = state["tasks"][task_id]
                lease = state["leases"].get(task_id)
                eff = self._effective_status(rec, lease, at)
                if status is not None and eff != status:
                    continue
                if project is not None and rec["body"]["project"] != project:
                    continue
                out.append({"task_id": task_id, "title": rec["body"]["title"], "project": rec["body"]["project"],
                            "priority": rec["body"]["priority"], "status": eff,
                            "dependencies": list(rec["body"]["dependencies"]),
                            "leased_by": lease["session"] if lease and lease["expires_at"] > at else None,
                            "lease_expires_at": lease["expires_at"] if lease else None,
                            "revision": rec["revision"]})
            return {"tasks": out, "revision": state["revision"]}

    @staticmethod
    def _effective_status(record, lease, at):
        if lease is not None and lease["expires_at"] > at and record["body"]["status"] in ("queued", "leased", "in_progress"):
            return "leased" if record["body"]["status"] != "in_progress" else "in_progress"
        return record["body"]["status"]

    @staticmethod
    def _completed_dependency(state, dependency):
        rec = state["tasks"].get(dependency)
        if not isinstance(rec, dict):
            return False
        body = rec.get("body")
        if not isinstance(body, dict) or body.get("status") != "completed":
            return False
        completion = body.get("completion")
        return (isinstance(completion, dict)
                and isinstance(completion.get("evidence_digest"), str)
                and EVIDENCE_DIGEST.fullmatch(completion["evidence_digest"]) is not None)

    @classmethod
    def _require_dependencies(cls, state, body):
        for dep in body.get("dependencies", []):
            if not cls._completed_dependency(state, dep):
                raise ProgrammeControlError("dependency not completed with evidence: " + dep)

    # ----- leases, heartbeats, progress -----

    def acquire_lease(self, task_id, *, session, lease_seconds=300.0, now=None, expected_revision=None):
        if not isinstance(session, str) or not session:
            raise ProgrammeControlError("session identity required")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, (int, float)) or not math.isfinite(float(lease_seconds)) or float(lease_seconds) <= 0:
            raise ProgrammeControlError("lease_seconds must be positive and finite")
        at = _now(now)
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            if expected_revision is not None and expected_revision != state["revision"]:
                raise RevisionConflict("expected revision %s, current %s" % (expected_revision, state["revision"]))
            rec = state["tasks"].get(task_id)
            if rec is None:
                raise ProgrammeControlError("unknown task: " + str(task_id))
            if rec["body"]["status"] in ("completed", "cancelled"):
                raise ProgrammeControlError("task is not leaseable: " + rec["body"]["status"])
            # The authoritative lease boundary, not just ready-queue hints,
            # must enforce dependencies before a caller can perform effects.
            self._require_dependencies(state, rec["body"])
            existing = state["leases"].get(task_id)
            # The session is a label, not a unique caller or proof of
            # ownership. Re-acquiring any active lease (even under the
            # same label) would replace the existing fence and authorize
            # a second effect-capable caller.
            if existing is not None and existing["expires_at"] > at:
                raise LeaseConflict("task %s is leased by %s until %s" % (task_id, existing["session"], existing["expires_at"]))
            lease_id = "lease-" + hashlib.sha256(_canonical({"task": task_id, "session": session,
                                                              "at": at, "rev": state["revision"] + 1})).hexdigest()[:24]
            candidate = copy.deepcopy(state)
            candidate["revision"] += 1
            candidate["updated_at"] = at
            candidate["leases"][task_id] = {"lease_id": lease_id, "session": session, "acquired_at": at,
                                            "expires_at": at + float(lease_seconds),
                                            "heartbeat_at": at, "lease_seconds": float(lease_seconds)}
            candidate["tasks"][task_id]["revision"] = candidate["revision"]
            candidate["tasks"][task_id]["updated_at"] = at
            candidate["tasks"][task_id]["body"]["status"] = "leased"
            self._write(candidate)
            self._append_journal("lease_acquired", task_id, session, at,
                                 {"lease_id": lease_id, "expires_at": at + float(lease_seconds), "revision": candidate["revision"]})
            return {"lease": copy.deepcopy(candidate["leases"][task_id]), "revision": candidate["revision"]}

    def heartbeat(self, task_id, *, session, lease_seconds=None, now=None):
        at = _now(now)
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            lease = state["leases"].get(task_id)
            if lease is None or lease["session"] != session or lease["expires_at"] <= at:
                raise LeaseConflict("no active lease for session on task " + str(task_id))
            seconds = float(lease_seconds if lease_seconds is not None else lease["lease_seconds"])
            if seconds <= 0 or not math.isfinite(seconds):
                raise ProgrammeControlError("invalid lease_seconds")
            candidate = copy.deepcopy(state)
            candidate["revision"] += 1
            candidate["updated_at"] = at
            candidate["leases"][task_id].update({"heartbeat_at": at, "expires_at": at + seconds, "lease_seconds": seconds})
            self._write(candidate)
            self._append_journal("heartbeat", task_id, session, at, {"expires_at": at + seconds, "revision": candidate["revision"]})
            return {"lease": copy.deepcopy(candidate["leases"][task_id]), "revision": candidate["revision"]}

    def release_lease(self, task_id, *, session, now=None, status="queued", lease_id=None):
        at = _now(now)
        if status not in ("queued", "blocked", "cancelled"):
            raise ProgrammeControlError("release status must be queued, blocked or cancelled")
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            lease = state["leases"].get(task_id)
            if lease is None or lease["session"] != session:
                raise LeaseConflict("session does not own lease for " + str(task_id))
            if lease_id is not None and lease.get("lease_id") != lease_id:
                raise LeaseConflict("lease fencing failed: lease superseded for task " + str(task_id))
            candidate = copy.deepcopy(state)
            candidate["revision"] += 1
            candidate["updated_at"] = at
            candidate["leases"].pop(task_id, None)
            candidate["tasks"][task_id]["body"]["status"] = status
            candidate["tasks"][task_id]["revision"] = candidate["revision"]
            candidate["tasks"][task_id]["updated_at"] = at
            self._write(candidate)
            self._append_journal("lease_released", task_id, session, at, {"status": status, "revision": candidate["revision"]})
            return {"revision": candidate["revision"]}

    def complete_task(self, task_id, *, session, evidence_digest, result_summary="", now=None,
                      lease_id=None, expected_revision=None):
        at = _now(now)
        if not isinstance(evidence_digest, str) or not EVIDENCE_DIGEST.fullmatch(evidence_digest):
            raise ProgrammeControlError("evidence_digest must be sha256:<64 lowercase hex>")
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            lease = state["leases"].get(task_id)
            if lease is None or lease["session"] != session or lease["expires_at"] <= at:
                raise LeaseConflict("no active lease for session on task " + str(task_id))
            if lease_id is not None and lease.get("lease_id") != lease_id:
                raise LeaseConflict("lease fencing failed: lease superseded for task " + str(task_id))
            if expected_revision is not None and expected_revision != state["revision"]:
                raise RevisionConflict("expected revision %s, current %s" % (expected_revision, state["revision"]))
            rec = state["tasks"].get(task_id)
            if rec is None:
                raise ProgrammeControlError("unknown task")
            body = rec["body"]
            # Recheck after execution too; an altered/missing dependency
            # must not authorise the completion even if a lease was issued.
            self._require_dependencies(state, body)
            candidate = copy.deepcopy(state)
            candidate["revision"] += 1
            candidate["updated_at"] = at
            candidate["leases"].pop(task_id, None)
            candidate["tasks"][task_id]["body"]["status"] = "completed"
            candidate["tasks"][task_id]["body"]["completion"] = {"by": session, "at": at,
                                                                  "evidence_digest": evidence_digest,
                                                                  "result_summary": str(result_summary)[:2000]}
            candidate["tasks"][task_id]["revision"] = candidate["revision"]
            candidate["tasks"][task_id]["updated_at"] = at
            self._write(candidate)
            self._append_journal("task_completed", task_id, session, at,
                                 {"evidence_digest": evidence_digest, "revision": candidate["revision"]})
            return {"revision": candidate["revision"], "status": "completed"}

    def recover_expired_leases(self, *, now=None, session="recovery"):
        """Release expired leases so tasks return to the queue after interruption."""
        at = _now(now)
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            expired = []
            candidate = copy.deepcopy(state)
            for task_id, lease in state["leases"].items():
                if lease["expires_at"] <= at:
                    expired.append({"task_id": task_id, "session": lease["session"], "expired_at": lease["expires_at"]})
                    candidate["leases"].pop(task_id, None)
                    if candidate["tasks"].get(task_id):
                        candidate["tasks"][task_id]["body"]["status"] = "queued"
            if expired:
                candidate["revision"] += 1
                candidate["updated_at"] = at
                self._write(candidate)
                for item in expired:
                    self._append_journal("lease_expired_recovered", item["task_id"], session, at,
                                         {**item, "revision": candidate["revision"]})
            return {"recovered": expired, "revision": candidate["revision"]}

    def _read_journal(self):
        if not os.path.lexists(self.journal_path):
            return []
        try:
            info = os.lstat(self.journal_path)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_PROGRAMME_JOURNAL_BYTES:
                raise ProgrammeControlError("invalid programme journal file")
            fd = os.open(self.journal_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                         getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
            with os.fdopen(fd, "rb") as source:
                opened = os.fstat(source.fileno())
                if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                        (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or
                        opened.st_size != info.st_size):
                    raise ProgrammeControlError("programme journal changed during read")
                raw = source.read(MAX_PROGRAMME_JOURNAL_BYTES + 1)
                if len(raw) != info.st_size or len(raw) > MAX_PROGRAMME_JOURNAL_BYTES:
                    raise ProgrammeControlError("invalid programme journal length")
            if raw and not raw.endswith(b"\n"):
                raise ProgrammeControlError("unterminated programme journal event")
            events = []
            for line in raw.splitlines():
                entry = json.loads(line.decode("utf-8"), object_pairs_hook=self._state_pairs,
                                   parse_float=self._state_number, parse_constant=self._state_number)
                if (not isinstance(entry, dict) or set(entry) !=
                        {"schema", "event", "task_id", "session", "at", "extra", "digest"} or
                        entry["schema"] != JOURNAL_SCHEMA or entry["event"] not in JOURNAL_EVENTS or
                        not isinstance(entry["task_id"], str) or not entry["task_id"] or
                        not isinstance(entry["session"], str) or not entry["session"] or
                        type(entry["at"]) not in (int, float) or not math.isfinite(entry["at"]) or
                        not isinstance(entry["extra"], dict)):
                    raise ProgrammeControlError("invalid programme journal event")
                claimed = entry["digest"]
                actual = _digest({k: v for k, v in entry.items() if k != "digest"})
                entry["verified"] = isinstance(claimed, str) and bool(EVIDENCE_DIGEST.fullmatch(claimed)) and claimed == actual
                events.append(entry)
            return events
        except ProgrammeControlError:
            raise
        except (OSError, UnicodeError, ValueError, RecursionError, OverflowError, TypeError) as exc:
            raise ProgrammeControlError("unreadable programme journal; verified restore required") from exc

    def journal(self):
        """Read one coherent, unambiguous local event snapshot for diagnostics."""
        with self._lock, _FileLock(self.state_path):
            return self._read_journal()

    def journal_health(self):
        """Local structural/digest/revision check, not authenticated provenance.

        A recovery call can emit several events for a single revision.
        Legacy recovery rows lacked explicit revision; infer only contiguous
        same-session/time distinct-task recovery groups. New rows carry it.
        Journal and state are read under the same cooperating native lock.
        """
        with self._lock, _FileLock(self.state_path):
            revision = self._read()["revision"]
            events = None
            try:
                events = self._read_journal()
                current = 0
                recovery_group = None
                recovered_ids = set()
                for entry in events:
                    if not entry["verified"]:
                        raise ProgrammeControlError("programme journal digest mismatch")
                    extra = entry["extra"]
                    claimed = extra.get("revision")
                    recovery = entry["event"] == "lease_expired_recovered"
                    group = (entry["session"], entry["at"]) if recovery else None
                    same_group = recovery and recovery_group == group
                    if same_group:
                        if entry["task_id"] in recovered_ids:
                            raise ProgrammeControlError("duplicate programme recovery journal event")
                        expected = current
                    else:
                        current += 1
                        expected = current
                        recovered_ids = set()
                    if not (recovery and "revision" not in extra):
                        if type(claimed) is not int or claimed != expected:
                            raise ProgrammeControlError("programme journal revision discontinuity")
                    recovery_group = group
                    if recovery:
                        recovered_ids.add(entry["task_id"])
                if current != revision:
                    raise ProgrammeControlError("programme journal/state revision mismatch; verified restore required")
                return {"ok": True, "revision": revision, "events": len(events), "error": None}
            except ProgrammeControlError as exc:
                return {"ok": False, "revision": revision, "events": len(events) if events is not None else None,
                        "error": str(exc)}

    def eligible_tasks(self, *, session=None, now=None, environment=None):
        """Dependency-aware ready queue: queued tasks whose dependencies are all completed."""
        # Calculate from one coherent snapshot. Acquisition still rechecks
        # under its write lock, so a read-only ready list is not authority.
        with self._lock:
            state = self._read()
            at = _now(now)
            ready = []
            for task_id, rec in state["tasks"].items():
                body = rec["body"]
                lease = state["leases"].get(task_id)
                if self._effective_status(rec, lease, at) != "queued":
                    continue
                if any(not self._completed_dependency(state, dep) for dep in body.get("dependencies", [])):
                    continue
                if environment is not None and body["execution_environment"] != environment:
                    continue
                ready.append({"task_id": task_id, "title": body["title"], "project": body["project"],
                              "priority": body["priority"], "status": "queued",
                              "dependencies": list(body["dependencies"]),
                              "leased_by": lease["session"] if lease and lease["expires_at"] > at else None,
                              "lease_expires_at": lease["expires_at"] if lease else None,
                              "revision": rec["revision"]})
            priority_order = {p: i for i, p in enumerate(PRIORITIES)}
            ready.sort(key=lambda t: (priority_order[t["priority"]], t["task_id"]))
            return ready

    # ----- dependency-aware scheduling (Stage 36) -----

    _SECURITY_HINTS = ("security", "tcb", "audf", "vulnerab", "exploit", "hardening", "fence")
    _VERIFY_HINTS = ("verification", "verify", "review", "qualification", "acceptance", "audit")
    _FUNCTIONAL_HINTS = ("integration", "runtime", "kernel", "accelerator", "low-bit", "lowbit",
                         "virtual hal", "virtual cloud", "cloud", "agent bridge", "agent-bridge",
                         "ide", "materials", "embodied", "compute", "genesis", "hal", "device")
    _ADMIN_HINTS = ("administrative", "documentation", "inventory", "registry maintenance",
                    "checkpoint report", "housekeeping")

    @classmethod
    def _task_classification(cls, body):
        tags = []
        for key in ("tags", "labels", "workstream", "category", "task_type", "kind"):
            value = body.get(key)
            if isinstance(value, str):
                tags.append(value)
            elif isinstance(value, list):
                tags.extend(str(x) for x in value if isinstance(x, str))
        refs = [str(x) for x in body.get("source_refs", []) if isinstance(x, str)]
        title = str(body.get("title", ""))
        text = " ".join([title, str(body.get("project", ""))] + tags + refs).lower()
        security = any(r.upper().startswith(("TCB-", "AUDF-", "SEC-", "THREAT-")) for r in refs) or any(h in text for h in cls._SECURITY_HINTS)
        verification = any(h in text for h in cls._VERIFY_HINTS)
        administrative = any(h in text for h in cls._ADMIN_HINTS)
        functional = any(h in text for h in cls._FUNCTIONAL_HINTS) and not administrative
        return {"security_critical": security, "verification": verification,
                "administrative": administrative, "functional_integration": functional}

    def scheduling_report(self, *, now=None, environment=None, limit=None, registry_tasks=None):
        """Analyse the existing dependency graph without creating another task authority.

        Returns ready, blocked, independent, unblocking, critical-path,
        resource-compatible, security, verification, functional and
        administrative classifications plus a deterministic suggested order.
        Classification is keyword/field based and is advisory, not a verdict.
        If ``registry_tasks`` is supplied it is analysed read-only (for example
        programme/TASKS.json); otherwise the authoritative control state is used.
        """
        at = _now(now)
        if registry_tasks is not None:
            if not isinstance(registry_tasks, list):
                raise ProgrammeControlError("registry_tasks must be list")
            tasks = {}
            effective = {}
            for item in registry_tasks:
                self._validate_task(item)
                tid = item["task_id"]
                if tid in tasks:
                    raise ProgrammeControlError("duplicate task_id in registry_tasks: " + tid)
                body = copy.deepcopy(item)
                status = body.get("status", "queued")
                if status not in STATUSES:
                    raise ProgrammeControlError("invalid task status: " + str(status))
                tasks[tid] = {"body": body, "revision": 0}
                # Registry mode is read-only and advisory, with declared
                # historical completion evidence, never an execution lease.
                if status == "completed":
                    evidence = body.get("completion_evidence")
                    if (not isinstance(evidence, dict) or not isinstance(evidence.get("evidence_digest"), str)
                            or not EVIDENCE_DIGEST.fullmatch(evidence["evidence_digest"])):
                        status = "blocked"
                effective[tid] = status
        else:
            with self._lock:
                state = self._read()
            tasks = state["tasks"]
            effective = {}
            for tid in sorted(tasks):
                rec = tasks[tid]
                lease = state["leases"].get(tid)
                status = self._effective_status(rec, lease, at)
                if status == "completed" and not self._completed_dependency(state, tid):
                    status = "blocked"
                effective[tid] = status
        completed = {tid for tid in tasks if effective[tid] == "completed"}
        cancelled = {tid for tid in tasks if effective[tid] == "cancelled"}
        dependents = {tid: [] for tid in tasks}
        for tid, rec in tasks.items():
            for dep in rec["body"].get("dependencies", []):
                if dep in dependents:
                    dependents[dep].append(tid)
        for dep in dependents:
            dependents[dep].sort()

        def incomplete_descendants(tid):
            seen, frontier = set(), list(dependents.get(tid, []))
            while frontier:
                cur = frontier.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                frontier.extend(dependents.get(cur, []))
            return sorted(x for x in seen if x not in completed and x not in cancelled)

        ready, blocked = [], []
        for tid in sorted(tasks):
            rec = tasks[tid]
            status = effective[tid]
            if status == "queued":
                missing = [d for d in rec["body"].get("dependencies", []) if d not in completed]
                if missing:
                    blocked.append({"task_id": tid, "reason": "dependencies_incomplete", "missing_dependencies": missing})
                else:
                    ready.append(tid)
            elif status == "blocked":
                missing = [d for d in rec["body"].get("dependencies", []) if d not in completed]
                blocked.append({"task_id": tid, "reason": "task_status_blocked", "missing_dependencies": missing})

        # Longest chain over incomplete tasks in dependency order (cycle-safe).
        memo = {}
        def depth_from(tid, stack):
            if tid in memo:
                return memo[tid]
            if tid in stack:
                return [tid]
            stack = stack | {tid}
            best = [tid]
            for child in dependents.get(tid, []):
                if child in completed or child in cancelled:
                    continue
                candidate = [tid] + [x for x in depth_from(child, stack) if x != tid]
                if len(candidate) > len(best):
                    best = candidate
            memo[tid] = best
            return best
        all_chains = [depth_from(tid, set()) for tid in sorted(tasks)
                      if tid not in completed and tid not in cancelled]
        critical_chain = max(all_chains, key=lambda c: (len(c), [-ord(ch) for ch in c[0]])) if all_chains else []
        critical_set = set(critical_chain)

        ordered = []
        priority_order = {p: i for i, p in enumerate(PRIORITIES)}
        for tid in ready:
            body = tasks[tid]["body"]
            cls = self._task_classification(body)
            unlocks = incomplete_descendants(tid)
            chain = depth_from(tid, set())
            env_ok = environment is None or body.get("execution_environment") == environment
            reasons = []
            if cls["security_critical"]:
                reasons.append("security_critical")
            if unlocks:
                reasons.append("dependency_unblocking")
            if tid in critical_set:
                reasons.append("critical_path")
            if cls["verification"]:
                reasons.append("verification")
            if cls["functional_integration"]:
                reasons.append("functional_integration")
            if cls["administrative"]:
                reasons.append("administrative")
            ordered.append({
                "task_id": tid, "title": body.get("title"), "project": body.get("project"),
                "priority": body.get("priority"), "execution_environment": body.get("execution_environment"),
                "dependencies": list(body.get("dependencies", [])),
                "classification": cls, "unlocks_count": len(unlocks),
                "unlocks": unlocks[:20], "critical_depth": len(chain),
                "critical_chain_from_task": chain[:20], "on_critical_path": tid in critical_set,
                "resource_compatible": env_ok, "reasons": reasons,
            })
        ordered.sort(key=lambda x: (
            x["priority"] not in ("P0", "P1"),
            not x["classification"]["security_critical"],
            x["priority"],
            -x["unlocks_count"],
            -x["critical_depth"],
            not x["on_critical_path"],
            x["task_id"],
        ))
        # deterministic sort: priority string order first, then P0/P1 flag is redundant but harmless
        ordered.sort(key=lambda x: (
            not x["resource_compatible"],
            priority_order[x["priority"]],
            not x["classification"]["security_critical"],
            -x["unlocks_count"],
            -x["critical_depth"],
            not x["on_critical_path"],
            x["task_id"],
        ))
        if limit is not None:
            ordered = ordered[:max(0, int(limit))]
        ready_ids = {x["task_id"] for x in ordered}
        report = {
            "schema": "aetherius.scheduling-report/v1", "at": at,
            "counts": {"total": len(tasks), "ready": len(ready), "blocked": len(blocked),
                       "completed": len(completed), "cancelled": len(cancelled)},
            "ready": ordered,
            "blocked": blocked,
            "independent_ready": [x["task_id"] for x in ordered if x["unlocks_count"] == 0],
            "unblocking_ready": [x["task_id"] for x in ordered if x["unlocks_count"] > 0],
            "critical_path": critical_chain,
            "critical_ready": [x["task_id"] for x in ordered if x["on_critical_path"]],
            "resource_compatible_ready": [x["task_id"] for x in ordered if x["resource_compatible"]],
            "security_critical_ready": [x["task_id"] for x in ordered if x["classification"]["security_critical"]],
            "verification_ready": [x["task_id"] for x in ordered if x["classification"]["verification"]],
            "functional_integration_ready": [x["task_id"] for x in ordered if x["classification"]["functional_integration"]],
            "administrative_ready": [x["task_id"] for x in ordered if x["classification"]["administrative"]],
            "suggested_order": [x["task_id"] for x in ordered],
            "environment_filter": environment,
            "note": "Advisory deterministic ranking over ProgrammeControlStore tasks; does not grant leases or authority.",
        }
        return report

# ----- blocker-resolution registry (Stage 32) -----

    BLOCKER_CATEGORIES = {
        "administrative": "apply existing owner authority",
        "missing_information": "recover from historical sources",
        "missing_dependency": "install, integrate or implement alternative",
        "broken_implementation": "diagnose, repair and regression-test",
        "architectural_conflict": "reconcile against canonical architecture",
        "platform_restriction": "select another qualified execution environment",
        "provider_limitation": "route to alternative provider",
        "free_tier_exhaustion": "schedule, optimise or use another free resource",
        "missing_hardware": "simulate where appropriate; retain physical qualification obligations",
        "security_defect": "remediate and retest",
        "missing_verification": "collect evidence and execute independent review",
        "licensing_conflict": "resolve within delegated authority and third-party rights",
        "obsolete_component": "replace or retire after preservation checks",
        "unavailable_capability": "research and develop alternative",
        "failed_ci": "diagnose, fix and rerun",
        "missing_acceptance_criteria": "elaborate measurable criteria",
    }
    BLOCKER_STATUSES = ("open", "in_progress", "resolved", "blocked_external", "closed")
    BLOCKER_STRATEGIES = ("apply_owner_authority", "recover_historical_source", "implement_alternative", "repair_and_retest",
                          "reconcile_architecture", "route_execution_environment", "route_provider", "schedule_free_resource",
                          "simulate_and_retain_physical_gate", "remediate_security", "collect_verification_evidence",
                          "resolve_licensing", "preserve_then_retire", "research_alternative", "fix_ci", "elaborate_criteria")

    def register_blocker(self, blocker, *, session, now=None):
        """Register/preserve a blocker record with mandatory classification and resolution fields."""
        if not isinstance(blocker, dict):
            raise ProgrammeControlError("blocker must be object")
        required = ("blocker_id", "title", "category", "affected_projects", "severity", "root_cause",
                    "resolution_strategies", "selected_strategy", "resource_requirements",
                    "authorisation_status", "closure_criteria")
        for key in required:
            if key not in blocker:
                raise ProgrammeControlError("blocker missing %s" % key)
        bid = blocker["blocker_id"]
        if not isinstance(bid, str) or not bid.startswith(("BLK-", "SCOPE-", "RET-", "GAP-")):
            raise ProgrammeControlError("blocker_id must start with BLK-/SCOPE-/RET-/GAP-")
        if blocker["category"] not in self.BLOCKER_CATEGORIES:
            raise ProgrammeControlError("unknown blocker category")
        if blocker["selected_strategy"] not in self.BLOCKER_STRATEGIES:
            raise ProgrammeControlError("unknown resolution strategy")
        body = copy.deepcopy(blocker)
        body.setdefault("status", "open")
        body.setdefault("dependencies", [])
        body.setdefault("affected_requirements", [])
        body.setdefault("affected_tasks", [])
        if body["status"] not in self.BLOCKER_STATUSES:
            raise ProgrammeControlError("invalid blocker status")
        at = _now(now)
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            existing = state["blockers"].get(bid)
            if existing is not None:
                if _digest(existing["body"]) == _digest(body):
                    return {"created": False, "blocker": copy.deepcopy(existing), "revision": state["revision"]}
                raise TaskExists("blocker already registered with different content: " + bid)
            revision = state["revision"] + 1
            rec = {"body": body, "revision": revision, "registered_by": session, "registered_at": at, "updated_at": at,
                   "history": [{"event": "registered", "at": at, "session": session}]}
            candidate = copy.deepcopy(state); candidate["revision"] = revision; candidate["updated_at"] = at
            candidate["blockers"][bid] = rec
            self._write(candidate)
            self._append_journal("blocker_registered", "blocker:" + bid, session, at, {"category": body["category"], "revision": revision})
            return {"created": True, "blocker": copy.deepcopy(rec), "revision": revision}

    def list_blockers(self, *, status=None):
        with self._lock:
            state = self._read()
            out = []
            for bid in sorted(state["blockers"]):
                rec = state["blockers"][bid]
                if status is not None and rec["body"].get("status") != status:
                    continue
                out.append({"blocker_id": bid, "title": rec["body"]["title"], "category": rec["body"]["category"],
                            "status": rec["body"].get("status"), "severity": rec["body"].get("severity"),
                            "selected_strategy": rec["body"]["selected_strategy"], "revision": rec["revision"]})
            return {"blockers": out, "revision": state["revision"]}

    def update_blocker(self, blocker_id, *, session, changes, expected_revision=None, now=None):
        if not isinstance(changes, dict) or not changes:
            raise ProgrammeControlError("changes required")
        at = _now(now)
        with self._lock, _FileLock(self.state_path):
            state = self._read()
            if expected_revision is not None and expected_revision != state["revision"]:
                raise RevisionConflict("expected revision %s, current %s" % (expected_revision, state["revision"]))
            rec = state["blockers"].get(blocker_id)
            if rec is None:
                raise ProgrammeControlError("unknown blocker: " + str(blocker_id))
            if "status" in changes and changes["status"] not in self.BLOCKER_STATUSES:
                raise ProgrammeControlError("invalid blocker status")
            if "selected_strategy" in changes and changes["selected_strategy"] not in self.BLOCKER_STRATEGIES:
                raise ProgrammeControlError("unknown resolution strategy")
            if changes.get("status") == "closed":
                body = rec["body"]
                if not body.get("implementation_evidence") and not changes.get("implementation_evidence"):
                    raise ProgrammeControlError("cannot close blocker without implementation evidence")
                if not body.get("verification_evidence") and not changes.get("verification_evidence"):
                    raise ProgrammeControlError("cannot close blocker without verification evidence")
            candidate = copy.deepcopy(state); candidate["revision"] += 1; candidate["updated_at"] = at
            cre = candidate["blockers"][blocker_id]
            cre["body"].update(copy.deepcopy(changes))
            cre["revision"] = candidate["revision"]; cre["updated_at"] = at
            cre["history"].append({"event": "updated", "at": at, "session": session, "changes": sorted(changes)})
            self._write(candidate)
            self._append_journal("blocker_updated", "blocker:" + blocker_id, session, at,
                                 {"status": cre["body"].get("status"), "revision": candidate["revision"]})
            return {"blocker": copy.deepcopy(cre), "revision": candidate["revision"]}
