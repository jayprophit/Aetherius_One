"""Distributed task leasing over an atomic compare-and-swap backend (stdlib only).

Supports bounded leases, renewal/heartbeats, expiry takeover, monotonically
increasing fencing tokens, stale-worker rejection, duplicate execution
prevention and persistent lease/execution history.

Backends:
  * MemoryCASStore  - deterministic in-process backend for unit tests.
  * GitHubContentsStore - authoritative shared store using GitHub Contents API
    conditional writes (contents PUT with the current blob sha). A conflicting
    writer receives HTTP 409/422 and retries against fresh state.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import time
import urllib.error
import urllib.request

SCHEMA = "aetherius.distributed-leases/v1"


class LeaseError(Exception):
    def __init__(self, message, code="lease_error"):
        super().__init__(message)
        self.code = code


class LeaseBusy(LeaseError):
    def __init__(self, lease):
        super().__init__("lease is held by another owner or not yet expired", "lease_busy")
        self.lease = lease


class LeaseConflict(LeaseError):
    def __init__(self, message="compare-and-swap conflict"):
        super().__init__(message, "cas_conflict")


def _empty_state():
    return {"schema": SCHEMA, "fence": 0, "leases": {}, "executions": {}, "events": []}


def _event(state, kind, now, **fields):
    ev = {"at": round(float(now), 6), "type": kind}
    ev.update(fields)
    state["events"].append(ev)
    if len(state["events"]) > 1000:
        state["events"] = state["events"][-1000:]


class MemoryCASStore:
    """Thread-safe in-memory CAS store; version increments on each write."""

    def __init__(self):
        import threading
        self._lock = threading.Lock()
        self._state = None
        self._version = 0

    def read(self):
        with self._lock:
            if self._state is None:
                return None, 0
            return copy.deepcopy(self._state), self._version

    def write(self, state, expected_version, message=""):
        with self._lock:
            if expected_version != self._version:
                raise LeaseConflict()
            self._version += 1
            self._state = copy.deepcopy(state)
            return self._version


class GitHubContentsStore:
    """Authoritative shared lease state in one file on a dedicated Git branch."""

    def __init__(self, repo, branch, path="distributed-leases/state.json",
                 token=None, api_url="https://api.github.com", timeout=25):
        self.repo = repo
        self.branch = branch
        self.path = path
        self.token = token or os.environ.get("GITHUB_TOKEN", "")
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        if not self.token:
            raise LeaseError("GitHub token is required for the shared lease store", "configuration")

    def _headers(self):
        return {
            "Authorization": "Bearer " + self.token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "aetherius-inf149-lease-worker",
        }

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.api_url + path, data=data, method=method,
                                     headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                payload = json.loads(raw) if raw else {}
            except ValueError:
                payload = {"message": raw[:200]}
            return exc.code, payload

    def read(self):
        import urllib.parse
        p = "/repos/%s/contents/%s" % (self.repo, urllib.parse.quote(self.path))
        status, payload = self._request("GET", p + "?ref=" + urllib.parse.quote(self.branch))
        if status == 404:
            return None, None
        if status != 200:
            raise LeaseError("lease store read failed (HTTP %s)" % status, "storage_io")
        content = base64.b64decode(payload.get("content", "")).decode("utf-8") or "{}"
        return json.loads(content), payload.get("sha")

    def write(self, state, expected_sha, message=""):
        import urllib.parse
        body = {
            "message": message or "inf149 distributed lease state update",
            "content": base64.b64encode(json.dumps(state, sort_keys=True).encode("utf-8")).decode("ascii"),
            "branch": self.branch,
            "committer": {"name": "Aetherius Lease Worker", "email": "lease-worker@users.noreply.github.com"},
        }
        if expected_sha:
            body["sha"] = expected_sha
        p = "/repos/%s/contents/%s" % (self.repo, urllib.parse.quote(self.path))
        status, payload = self._request("PUT", p, body)
        if status in (409, 422):
            raise LeaseConflict("GitHub contents conditional write conflict (HTTP %s)" % status)
        if status not in (200, 201):
            raise LeaseError("lease store write failed (HTTP %s)" % status, "storage_io")
        return payload.get("content", {}).get("sha")


class LeaseManager:
    def __init__(self, store, clock=None, max_attempts=20):
        self.store = store
        self.clock = clock or time.time
        self.max_attempts = max_attempts

    def _mutate(self, fn):
        last = None
        for attempt in range(self.max_attempts):
            state, version = self.store.read()
            if state is None:
                state = _empty_state()
            if state.get("schema") != SCHEMA:
                raise LeaseError("unexpected lease state schema", "protocol")
            work = copy.deepcopy(state)
            result, changed = fn(work, version)
            if not changed:
                return result
            try:
                self.store.write(work, version, "lease update attempt %d" % (attempt + 1))
                return result
            except LeaseConflict as exc:
                last = exc
                time.sleep(min(0.05 * (attempt + 1), 0.5))
        raise LeaseConflict("unable to commit lease state after retries") from last

    def _lease_active(self, lease, now):
        return bool(lease and lease.get("status") == "ACTIVE" and float(lease.get("expires_at", 0)) > now)

    def acquire(self, lease_key, owner, host, ttl_seconds, now=None):
        now = float(self.clock() if now is None else now)
        if not lease_key or not owner or not host:
            raise LeaseError("lease_key, owner and host are required", "validation")
        if not isinstance(ttl_seconds, (int, float)) or not (1 <= ttl_seconds <= 3600):
            raise LeaseError("ttl_seconds must be 1..3600", "validation")

        def fn(state, _version):
            current = state["leases"].get(lease_key)
            if self._lease_active(current, now) and current.get("owner") != owner:
                raise LeaseBusy(current)
            if self._lease_active(current, now) and current.get("owner") == owner:
                raise LeaseBusy(current)
            previous = current or {}
            state["fence"] = int(state.get("fence", 0)) + 1
            lease = {
                "key": lease_key, "owner": owner, "host": host,
                "fence": state["fence"], "status": "ACTIVE",
                "acquired_at": now, "heartbeat_at": now, "expires_at": now + float(ttl_seconds),
                "previous_fence": previous.get("fence", 0),
                "previous_owner": previous.get("owner"),
                "previous_host": previous.get("host"),
            }
            state["leases"][lease_key] = lease
            if previous and previous.get("status") == "ACTIVE":
                _event(state, "LEASE_EXPIRED_TAKEOVER", now, lease_key=lease_key,
                       owner=owner, host=host, fence=lease["fence"],
                       previous_owner=previous.get("owner"), previous_fence=previous.get("fence"))
            elif previous.get("status") == "RELEASED":
                _event(state, "LEASE_REACQUIRED", now, lease_key=lease_key,
                       owner=owner, host=host, fence=lease["fence"])
            else:
                _event(state, "LEASE_ACQUIRED", now, lease_key=lease_key,
                       owner=owner, host=host, fence=lease["fence"])
            return dict(lease), True

        return self._mutate(fn)

    def renew(self, lease_key, owner, fence, ttl_seconds, now=None):
        now = float(self.clock() if now is None else now)
        if not isinstance(ttl_seconds, (int, float)) or not (1 <= ttl_seconds <= 3600):
            raise LeaseError("ttl_seconds must be 1..3600", "validation")

        def fn(state, _version):
            lease = state["leases"].get(lease_key)
            if not lease or lease.get("status") != "ACTIVE":
                raise LeaseError("lease is not active", "lease_not_active")
            if lease.get("owner") != owner or int(lease.get("fence", 0)) != int(fence):
                raise LeaseError("lease owner/fence mismatch", "stale_fence")
            if float(lease.get("expires_at", 0)) <= now:
                raise LeaseError("lease has expired", "lease_expired")
            old_expiry = float(lease["expires_at"])
            lease["expires_at"] = max(old_expiry, now + float(ttl_seconds))
            lease["heartbeat_at"] = now
            _event(state, "LEASE_RENEWED", now, lease_key=lease_key, owner=owner,
                   host=lease.get("host"), fence=fence, expires_at=lease["expires_at"])
            return dict(lease), True

        return self._mutate(fn)

    def release(self, lease_key, owner, fence, now=None):
        now = float(self.clock() if now is None else now)

        def fn(state, _version):
            lease = state["leases"].get(lease_key)
            if not lease or lease.get("status") != "ACTIVE":
                raise LeaseError("lease is not active", "lease_not_active")
            if lease.get("owner") != owner or int(lease.get("fence", 0)) != int(fence):
                raise LeaseError("lease owner/fence mismatch", "stale_fence")
            lease["status"] = "RELEASED"
            lease["released_at"] = now
            _event(state, "LEASE_RELEASED", now, lease_key=lease_key, owner=owner,
                   host=lease.get("host"), fence=fence)
            return dict(lease), True

        return self._mutate(fn)

    def start_task(self, task_id, lease_key, owner, fence, now=None):
        now = float(self.clock() if now is None else now)
        if not task_id:
            raise LeaseError("task_id required", "validation")

        def fn(state, _version):
            lease = state["leases"].get(lease_key)
            if not self._lease_active(lease, now):
                raise LeaseError("lease not held or expired", "lease_not_active")
            if lease.get("owner") != owner or int(lease.get("fence", 0)) != int(fence):
                raise LeaseError("lease owner/fence mismatch", "stale_fence")
            existing = state["executions"].get(task_id)
            if existing:
                raise LeaseError("duplicate execution rejected (task already started)",
                                 "duplicate_execution")
            rec = {"task_id": task_id, "lease_key": lease_key, "owner": owner,
                   "host": lease.get("host"), "fence": int(fence), "state": "STARTED", "started_at": now}
            state["executions"][task_id] = rec
            _event(state, "TASK_STARTED", now, task_id=task_id, lease_key=lease_key,
                   owner=owner, host=lease.get("host"), fence=int(fence))
            return dict(rec), True

        return self._mutate(fn)

    def complete_task(self, task_id, lease_key, owner, fence, now=None):
        now = float(self.clock() if now is None else now)

        def fn(state, _version):
            lease = state["leases"].get(lease_key)
            if not self._lease_active(lease, now):
                raise LeaseError("lease not held or expired", "lease_not_active")
            if lease.get("owner") != owner or int(lease.get("fence", 0)) != int(fence):
                raise LeaseError("lease owner/fence mismatch", "stale_fence")
            existing = state["executions"].get(task_id)
            if not existing:
                raise LeaseError("task was not started under this lease", "task_not_started")
            if existing.get("state") == "COMPLETED":
                raise LeaseError("duplicate completion rejected", "duplicate_execution")
            if existing.get("owner") != owner or int(existing.get("fence", 0)) != int(fence):
                raise LeaseError("task ownership/fence mismatch", "stale_fence")
            existing["state"] = "COMPLETED"
            existing["completed_at"] = now
            _event(state, "TASK_COMPLETED", now, task_id=task_id, lease_key=lease_key,
                   owner=owner, host=lease.get("host"), fence=int(fence))
            return dict(existing), True

        return self._mutate(fn)

    def snapshot(self):
        state, _version = self.store.read()
        return state or _empty_state()
