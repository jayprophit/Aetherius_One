#!/usr/bin/env python3
"""Verify artifacts + authoritative lease state from two separate hosts."""
from __future__ import annotations
import argparse, glob, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.distributed_leases import GitHubContentsStore  # noqa: E402

REQUIRED_GLOBAL = ["heartbeat_renewal", "task_completed", "duplicate_prevention",
                   "stale_renew_rejected", "stale_complete_rejected",
                   "fence_incremented", "recovery_after_expiry"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    files = sorted(glob.glob(os.path.join(args.results, "*.json")))
    hosts = []
    all_checks = {k: False for k in REQUIRED_GLOBAL}
    problems = []
    for f in files:
        try:
            d = json.loads(Path(f).read_text())
        except Exception as exc:
            problems.append("unreadable result %s: %s" % (os.path.basename(f), exc))
            continue
        if d.get("schema") != "aetherius.inf149-host-probe/v1":
            problems.append("bad schema in %s" % os.path.basename(f))
            continue
        hosts.append(d)
        if not d.get("ok"):
            problems.append("host probe not ok: %s" % d.get("role"))
        for k, v in (d.get("checks") or {}).items():
            if v is True and k in all_checks:
                all_checks[k] = True
    host_ids = sorted({h["host"]["host_id"] for h in hosts})
    machine_ids = sorted({h["host"].get("machine_id") for h in hosts if h["host"].get("machine_id")})
    if len(hosts) < 2 or len(host_ids) < 2:
        problems.append("fewer than two genuine separate hosts evidenced")
    if machine_ids and len(machine_ids) < 2:
        problems.append("host machine-id evidence is not distinct")
    if any(h["host"].get("machine_id") for h in hosts) and len(machine_ids) < len(hosts):
        problems.append("some host machine-id values are missing or duplicated")
    for k, v in all_checks.items():
        if not v:
            problems.append("combined check not evidenced: " + k)

    state = None
    state_summary = {}
    try:
        store = GitHubContentsStore(repo=os.environ["GITHUB_REPOSITORY"],
                                    branch=os.environ["INF149_BRANCH"],
                                    token=os.environ.get("GITHUB_TOKEN", ""))
        state, sha = store.read()
        if not state:
            problems.append("authoritative lease state missing")
        else:
            events = state.get("events", [])
            kinds = sorted({e.get("type") for e in events})
            event_hosts = sorted({e.get("host") for e in events if e.get("host")})
            executions = state.get("executions", {})
            for task in ("TASK-CONTEND-1", "TASK-FENCE-1"):
                rec = executions.get(task)
                if not rec or rec.get("state") != "COMPLETED":
                    problems.append("task not completed exactly once: " + task)
            if len(event_hosts) < 2:
                problems.append("lease state events do not show two hosts")
            for kind in ("LEASE_ACQUIRED", "LEASE_RENEWED", "LEASE_RELEASED",
                         "LEASE_EXPIRED_TAKEOVER", "TASK_STARTED", "TASK_COMPLETED"):
                if kind not in kinds:
                    problems.append("lease state missing event type: " + kind)
            state_summary = {
                "sha": sha, "final_fence": state.get("fence"),
                "executions": executions,
                "event_hosts": event_hosts, "event_types": kinds,
                "event_count": len(events),
                "leases": state.get("leases", {}),
                "recent_events": events[-20:],
            }
    except Exception as exc:
        problems.append("state verification failed: " + type(exc).__name__)

    report = {
        "schema": "aetherius.inf149-multihost-qualification/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repository": os.environ.get("GITHUB_REPOSITORY"),
        "commit": os.environ.get("GITHUB_SHA"),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "workflow_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "branch": os.environ.get("INF149_BRANCH"),
        "hosts": [h.get("host") for h in hosts],
        "host_count": len(hosts), "distinct_host_count": len(host_ids),
        "distinct_machine_ids": machine_ids,
        "combined_checks": all_checks,
        "host_results": hosts,
        "authoritative_state": state_summary,
        "problems": problems,
        "qualification_status": "pass" if not problems else "fail",
    }
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"qualification_status": report["qualification_status"],
                      "host_count": len(hosts), "distinct_host_count": len(host_ids),
        "distinct_machine_ids": machine_ids,
                      "problems": problems}, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
