"""Separate-process worker for ProgrammeControlStore coordination demonstrations.

Stage 41 — TASK-SYNC-002 evidence tooling.

Every invocation is an independent OS process (its own interpreter, no shared memory with
the caller). The worker waits for an optional wall-clock barrier, performs one store
operation and writes a small JSON result file. ``--crash-after-acquire`` terminates the
process with ``os._exit(3)`` while it still holds a lease, simulating a worker crash so
that lease expiry/recovery can be exercised by another process.

Exit codes: 0 = completed normally (see ``outcome`` in the result file), 3 = simulated crash
after acquiring a lease. Usage is documented in ``--help``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from harness.programme_control import (
    LeaseConflict,
    ProgrammeControlError,
    ProgrammeControlStore,
    RevisionConflict,
    TaskExists,
)


def _wait_until(start_at):
    if start_at is None:
        return
    while True:
        remaining = float(start_at) - time.time()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.05))


def _write(out, payload):
    if out:
        tmp = out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=1, sort_keys=True)
        os.replace(tmp, out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="ProgrammeControlStore separate-process worker")
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--action", required=True,
                    choices=["acquire", "register", "heartbeat", "recover", "status"])
    ap.add_argument("--task-id")
    ap.add_argument("--session", default="")
    ap.add_argument("--start-at", type=float)
    ap.add_argument("--lease-seconds", type=float, default=30.0)
    ap.add_argument("--expected-revision", type=int)
    ap.add_argument("--now", type=float, help="explicit store time for deterministic recovery")
    ap.add_argument("--crash-after-acquire", action="store_true")
    ap.add_argument("--task-json", help="path to a task body JSON file for --action register")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    store = ProgrammeControlStore(args.state_dir)
    result = {"pid": os.getpid(), "session": args.session, "action": args.action, "task_id": args.task_id}

    try:
        _wait_until(args.start_at)
        if args.action == "acquire":
            try:
                res = store.acquire_lease(args.task_id, session=args.session, lease_seconds=args.lease_seconds,
                                          expected_revision=args.expected_revision)
                result.update({"outcome": "acquired", "revision": res["revision"],
                               "lease": res["lease"]})
            except LeaseConflict as e:
                result.update({"outcome": "lease_conflict", "error": str(e)})
            except RevisionConflict as e:
                result.update({"outcome": "revision_conflict", "error": str(e)})
        elif args.action == "heartbeat":
            try:
                res = store.heartbeat(args.task_id, session=args.session, lease_seconds=args.lease_seconds)
                result.update({"outcome": "heartbeat_ok", "revision": res["revision"]})
            except LeaseConflict as e:
                result.update({"outcome": "lease_conflict", "error": str(e)})
        elif args.action == "register":
            with open(args.task_json, encoding="utf-8") as f:
                task = json.load(f)
            try:
                res = store.register_task(task, session=args.session, idempotency_key=task["task_id"])
                result.update({"outcome": "registered", "created": bool(res.get("created")),
                               "revision": res["revision"]})
            except TaskExists as e:
                result.update({"outcome": "task_exists", "created": False, "error": str(e)})
        elif args.action == "recover":
            res = store.recover_expired_leases(now=args.now, session=args.session or "recovery")
            result.update({"outcome": "recovered", "recovered": res["recovered"], "revision": res["revision"]})
        elif args.action == "status":
            st = store.list_tasks()
            result.update({"outcome": "status", "tasks": len(st["tasks"]), "revision": st.get("revision")})
    except ProgrammeControlError as e:
        result.update({"outcome": "error", "error": str(e)})
    except Exception as e:  # pragma: no cover - surfaced in the result file
        result.update({"outcome": "error", "error": repr(e)})

    _write(args.out, result)
    if args.crash_after_acquire and result.get("outcome") == "acquired":
        os._exit(3)  # simulate crash while holding the lease
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
