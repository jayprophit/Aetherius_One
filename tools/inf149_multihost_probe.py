#!/usr/bin/env python3
"""One host's real multi-host lease qualification worker (run on separate runners)."""
from __future__ import annotations
import argparse, json, os, platform, random, socket, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.distributed_leases import (  # noqa: E402
    GitHubContentsStore, LeaseBusy, LeaseError, LeaseManager,
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    branch = os.environ.get("INF149_BRANCH", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not (branch and repo and token):
        print("missing GitHub environment")
        return 2
    role = args.role
    host_id = "%s|%s" % (os.environ.get("RUNNER_NAME", "runner"), socket.gethostname())
    store = GitHubContentsStore(repo=repo, branch=branch, token=token)
    mgr = LeaseManager(store)
    checks = {}
    details = {}
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    t0 = time.time()

    # Scenario 1: contention, heartbeat renewal, duplicate prevention.
    lease = None
    attempts = conflicts = 0
    deadline = time.time() + 120
    while time.time() < deadline:
        attempts += 1
        try:
            lease = mgr.acquire("lease:shared", role, host_id, 12)
            break
        except LeaseBusy:
            conflicts += 1
            time.sleep(random.uniform(0.2, 0.45))
    if lease is None:
        checks["shared_lease_acquired"] = False
    else:
        checks["shared_lease_acquired"] = True
        renewed = mgr.renew("lease:shared", role, lease["fence"], 12)
        checks["heartbeat_renewal"] = renewed["expires_at"] > lease["expires_at"]
        try:
            mgr.start_task("TASK-CONTEND-1", "lease:shared", role, lease["fence"])
            checks["task_completed"] = True
            details["contention_role"] = "first-executor"
            time.sleep(0.8)
            mgr.complete_task("TASK-CONTEND-1", "lease:shared", role, lease["fence"])
        except LeaseError as exc:
            if exc.code == "duplicate_execution":
                details["contention_role"] = "duplicate-prevented"
                checks["duplicate_prevention"] = True
            else:
                details["contention_error"] = exc.code
                checks["duplicate_prevention"] = False
        finally:
            try:
                mgr.release("lease:shared", role, lease["fence"])
            except LeaseError as exc:
                details["release_error"] = exc.code
        details.update({"shared_fence": lease["fence"], "shared_attempts": attempts,
                        "shared_conflicts": conflicts})
    checks.setdefault("duplicate_prevention", False)
    checks.setdefault("task_completed", False)

    # Scenario 2: expiry takeover and stale-worker fencing.
    fence_lease = None
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            fence_lease = mgr.acquire("lease:fence", role, host_id, 4)
            break
        except LeaseBusy:
            time.sleep(random.uniform(0.2, 0.4))
    if fence_lease is None:
        checks["fence_lease_acquired"] = False
    else:
        checks["fence_lease_acquired"] = True
        details["fence_lease"] = fence_lease
        if fence_lease.get("previous_owner") is None:
            # First lease holder simulates a crash by not renewing.
            details["fence_role"] = "stale-worker"
            time.sleep(7.0)
            try:
                mgr.renew("lease:fence", role, fence_lease["fence"], 4)
                checks["stale_renew_rejected"] = False
            except LeaseError:
                checks["stale_renew_rejected"] = True
            try:
                mgr.complete_task("TASK-FENCE-1", "lease:fence", role, fence_lease["fence"])
                checks["stale_complete_rejected"] = False
            except LeaseError:
                checks["stale_complete_rejected"] = True
        else:
            details["fence_role"] = "recovery-worker"
            checks["fence_incremented"] = fence_lease["fence"] > fence_lease["previous_fence"]
            try:
                mgr.start_task("TASK-FENCE-1", "lease:fence", role, fence_lease["fence"])
                mgr.complete_task("TASK-FENCE-1", "lease:fence", role, fence_lease["fence"])
                checks["recovery_after_expiry"] = True
                checks["recovery_task_completed"] = True
            except LeaseError as exc:
                details["recovery_error"] = exc.code
                checks["recovery_after_expiry"] = False
                checks["recovery_task_completed"] = False
            try:
                mgr.release("lease:fence", role, fence_lease["fence"])
            except LeaseError as exc:
                details["fence_release_error"] = exc.code
    for k in ("stale_renew_rejected", "stale_complete_rejected",
              "fence_incremented", "recovery_after_expiry"):
        checks.setdefault(k, False)

    if details.get("fence_role") == "stale-worker":
        fence_ok = checks["stale_renew_rejected"] and checks["stale_complete_rejected"]
    else:
        fence_ok = checks["fence_incremented"] and checks["recovery_after_expiry"]
    ok = bool(checks["shared_lease_acquired"] and checks["heartbeat_renewal"] and
              (checks["task_completed"] or checks["duplicate_prevention"]) and fence_ok)
    try:
        machine_id = Path("/etc/machine-id").read_text().strip()[:64]
    except OSError:
        machine_id = ""
    result = {
        "schema": "aetherius.inf149-host-probe/v1", "role": role, "ok": ok,
        "host": {"host_id": host_id, "runner_name": os.environ.get("RUNNER_NAME"),
                 "runner_tracking_id": os.environ.get("RUNNER_TRACKING_ID"),
                 "machine_id": machine_id,
                 "hostname": socket.gethostname(), "platform": platform.platform(),
                 "image_os": os.environ.get("ImageOS"), "runner_arch": os.environ.get("RUNNER_ARCH")},
        "run": {"repository": repo, "run_id": os.environ.get("GITHUB_RUN_ID"),
                "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"), "sha": os.environ.get("GITHUB_SHA")},
        "started_at": started,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_seconds": round(time.time() - t0, 2),
        "checks": checks, "details": details,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"role": role, "host_id": host_id, "ok": ok, "checks": checks}, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
