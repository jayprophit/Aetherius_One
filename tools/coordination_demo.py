"""Cross-process coordination demonstration for ProgrammeControlStore (TASK-SYNC-002).

Spawns genuinely separate OS processes (independent interpreters, no shared memory) that
contend for the same file-backed store and records machine-readable evidence:

  1. lease_exclusivity_race      N processes race to acquire one task; exactly one wins
  2. optimistic_revision_race    same expected_revision from several processes; one wins
  3. crash_and_lease_recovery    a holder dies without releasing; another process recovers
  4. heartbeat_exclusivity       only the lease holder can heartbeat the task
  5. idempotent_registration     concurrent identical registration creates exactly one task
  6. journal_integrity           all journal digests verify after the contention

Usage:
    python3 tools/coordination_demo.py --out <report.json>

Exit code 0 only when every assertion holds. Requires the ability to spawn processes
(GitHub Actions / desktop Python); on a runtime without process spawning the demo reports
that and exits 2 rather than faking a result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.programme_control import ProgrammeControlStore  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_body(tid: str, title: str, deps=None):
    return {
        "task_id": tid, "title": title, "project": "Aetherius_One", "priority": "P1",
        "dependencies": deps or [], "status": "queued",
        "acceptance_criteria": ["coordination demonstration task"],
        "evidence_required": ["report"], "execution_environment": "github-actions-linux-x64",
        "source_refs": ["TASK-SYNC-002"], "tags": ["coordination-demo"],
    }


def spawn(state_dir, args, workdir):
    cmd = [sys.executable, "-m", "harness.coordination_worker", "--state-dir", str(state_dir)] + [str(a) for a in args]
    return subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def collect(procs, timeout=60.0):
    outs = []
    deadline = time.time() + timeout
    for p in procs:
        remaining = max(0.1, deadline - time.time())
        try:
            stdout, stderr = p.communicate(timeout=remaining)
        except subprocess.TimeoutExpired:
            p.kill()
            stdout, stderr = p.communicate()
            outs.append({"exit": None, "stderr": "timeout"})
            continue
        outs.append({"exit": p.returncode, "stderr": (stderr or "").strip()[:300], "stdout": (stdout or "").strip()[:200]})
    return outs


def read_json(path: Path):
    return json.loads(path.read_text())


def run(state_dir: Path, result_dir: Path, report: dict):
    store = ProgrammeControlStore(str(state_dir))
    results = {}
    assertions = {}

    # ---------------- 1. lease exclusivity race ----------------
    tid = "TASK-DEMO-RACE-001"
    store.register_task(task_body(tid, "Lease race demo task"), session="demo-setup")
    start = time.time() + 1.5
    procs, files = [], []
    for i in range(6):
        f = result_dir / f"race-{i}.json"
        files.append(f)
        procs.append(spawn(state_dir, ["--action", "acquire", "--task-id", tid, "--session", f"race-{i}",
                                       "--start-at", start, "--lease-seconds", 30, "--out", f], result_dir))
    exits = collect(procs)
    outs = [read_json(f) for f in files]
    acquired = [o for o in outs if o["outcome"] == "acquired"]
    conflicts = [o for o in outs if o["outcome"] == "lease_conflict"]
    results["lease_exclusivity_race"] = {"processes": len(procs), "acquired": len(acquired),
                                         "lease_conflicts": len(conflicts), "outcomes": [o["outcome"] for o in outs],
                                         "pids": [o["pid"] for o in outs]}
    assertions["lease_exclusivity_race"] = (len(acquired) == 1 and len(conflicts) == 5
                                            and len({o["pid"] for o in outs}) == 6 and all(e["exit"] == 0 for e in exits))

    # ---------------- 2. optimistic revision race ----------------
    tid2 = "TASK-DEMO-REV-001"
    store.register_task(task_body(tid2, "Revision conflict demo task"), session="demo-setup")
    rev = json.loads((state_dir / "programme-control.json").read_text())["revision"]
    start = time.time() + 1.5
    procs, files = [], []
    for i in range(4):
        f = result_dir / f"rev-{i}.json"
        files.append(f)
        procs.append(spawn(state_dir, ["--action", "acquire", "--task-id", tid2, "--session", f"rev-{i}",
                                       "--start-at", start, "--lease-seconds", 30, "--expected-revision", rev,
                                       "--out", f], result_dir))
    exits = collect(procs)
    outs = [read_json(f) for f in files]
    acquired = [o for o in outs if o["outcome"] == "acquired"]
    rejected = [o for o in outs if o["outcome"] in ("revision_conflict", "lease_conflict")]
    results["optimistic_revision_race"] = {"expected_revision": rev, "acquired": len(acquired),
                                           "rejected": len(rejected), "outcomes": [o["outcome"] for o in outs]}
    assertions["optimistic_revision_race"] = len(acquired) == 1 and len(rejected) == 3 and all(e["exit"] == 0 for e in exits)

    # ---------------- 3. crash and lease recovery ----------------
    tid3 = "TASK-DEMO-CRASH-001"
    store.register_task(task_body(tid3, "Crash recovery demo task"), session="demo-setup")
    f = result_dir / "crash.json"
    p = spawn(state_dir, ["--action", "acquire", "--task-id", tid3, "--session", "crash-worker",
                          "--lease-seconds", 0.8, "--crash-after-acquire", "--out", f], result_dir)
    collect([p])
    crash_out = read_json(f)
    expires_at = crash_out["lease"]["expires_at"]
    mid = json.loads((state_dir / "programme-control.json").read_text())
    lease_held_after_crash = tid3 in mid["leases"] and mid["tasks"][tid3]["body"]["status"] == "leased"
    fr = result_dir / "recover.json"
    rec = spawn(state_dir, ["--action", "recover", "--session", "recovery-bot", "--now", expires_at + 1.0, "--out", fr], result_dir)
    collect([rec])
    rec_out = read_json(fr)
    recovered_ids = [x["task_id"] for x in rec_out.get("recovered", [])]
    f2 = result_dir / "after-recovery.json"
    p2 = spawn(state_dir, ["--action", "acquire", "--task-id", tid3, "--session", "after-recovery",
                           "--lease-seconds", 30, "--out", f2], result_dir)
    collect([p2])
    after = read_json(f2)
    results["crash_and_lease_recovery"] = {
        "crash_exit_code": p.returncode, "lease_held_after_crash": lease_held_after_crash,
        "recovered": recovered_ids, "reacquired_by": after.get("session"), "reacquired_outcome": after.get("outcome"),
    }
    assertions["crash_and_lease_recovery"] = (p.returncode == 3 and lease_held_after_crash
                                              and tid3 in recovered_ids
                                              and after.get("outcome") == "acquired"
                                              and after.get("session") == "after-recovery")

    # ---------------- 4. heartbeat exclusivity ----------------
    tid4 = "TASK-DEMO-HB-001"
    store.register_task(task_body(tid4, "Heartbeat exclusivity demo task"), session="demo-setup")
    f = result_dir / "hb-holder.json"
    collect([spawn(state_dir, ["--action", "acquire", "--task-id", tid4, "--session", "holder",
                               "--lease-seconds", 30, "--out", f], result_dir)])
    fb = result_dir / "hb-intruder.json"
    fa = result_dir / "hb-holder-hb.json"
    procs = [spawn(state_dir, ["--action", "heartbeat", "--task-id", tid4, "--session", "intruder",
                               "--lease-seconds", 30, "--out", fb], result_dir),
             spawn(state_dir, ["--action", "heartbeat", "--task-id", tid4, "--session", "holder",
                               "--lease-seconds", 60, "--out", fa], result_dir)]
    collect(procs)
    intruder, holder = read_json(fb), read_json(fa)
    results["heartbeat_exclusivity"] = {"intruder_outcome": intruder["outcome"], "holder_outcome": holder["outcome"]}
    assertions["heartbeat_exclusivity"] = (intruder["outcome"] == "lease_conflict"
                                           and holder["outcome"] == "heartbeat_ok")

    # ---------------- 5. idempotent registration race ----------------
    tid5 = "TASK-DEMO-REG-001"
    task_file = result_dir / "reg-task.json"
    task_file.write_text(json.dumps(task_body(tid5, "Idempotent registration demo task")))
    start = time.time() + 1.2
    procs, files = [], []
    for i in range(4):
        f = result_dir / f"reg-{i}.json"
        files.append(f)
        procs.append(spawn(state_dir, ["--action", "register", "--session", f"registrar-{i}",
                                       "--task-json", task_file, "--start-at", start, "--out", f], result_dir))
    exits = collect(procs)
    outs = [read_json(f) for f in files]
    created = [o for o in outs if o.get("created") is True]
    idem = [o for o in outs if o.get("outcome") == "registered" and o.get("created") is False]
    st = json.loads((state_dir / "programme-control.json").read_text())
    results["idempotent_registration_race"] = {"processes": 4, "created": len(created), "idempotent_noops": len(idem),
                                               "outcomes": [o["outcome"] for o in outs],
                                               "task_present_once": tid5 in st["tasks"]}
    assertions["idempotent_registration_race"] = (len(created) == 1 and len(idem) == 3
                                                  and tid5 in st["tasks"] and all(e["exit"] == 0 for e in exits))

    # ---------------- 6. journal integrity ----------------
    journal = store.journal()
    st = json.loads((state_dir / "programme-control.json").read_text())
    lease_events = sum(1 for e in journal if e["event"] == "lease_acquired" and e["task_id"] == tid)
    results["journal_integrity"] = {"events": len(journal), "all_verified": all(e["verified"] for e in journal),
                                    "lease_acquired_for_race_task": lease_events,
                                    "revision": st["revision"],
                                    "journal_sha256": sha256(state_dir / "programme-events.jsonl"),
                                    "state_sha256": sha256(state_dir / "programme-control.json")}
    assertions["journal_integrity"] = (all(e["verified"] for e in journal) and lease_events == 1)

    report["results"] = results
    report["assertions"] = assertions
    report["all_passed"] = all(assertions.values())
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--keep-state", action="store_true")
    args = ap.parse_args(argv)

    report = {
        "schema": "aetherius.coordination-demo/v1",
        "task_id": "TASK-SYNC-002",
        "ran_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "process_spawning": True, "independence": "separate OS processes; not a separate reviewer",
        "limits": [
            "Demonstrates store-level coordination between separate OS processes on one host and one shared filesystem.",
            "Does not demonstrate multi-host/distributed locking, GitHub branch integration or a second independent agent session.",
            "No lease/heartbeat/registration claim beyond the ProgramControlStore contract is made.",
        ],
    }
    tmp = Path(tempfile.mkdtemp(prefix="aetherius-coordination-"))
    state_dir = tmp / "state"
    result_dir = tmp / "out"
    state_dir.mkdir(parents=True)
    result_dir.mkdir(parents=True)
    try:
        try:
            run(state_dir, result_dir, report)
        except (OSError, PermissionError) as e:
            report["process_spawning"] = False
            report["error"] = f"cannot spawn separate processes in this runtime: {e}"
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(report, indent=1) + "\n")
            print(json.dumps({"all_passed": False, "process_spawning": False, "error": report["error"]}))
            return 2
    finally:
        if not args.keep_state:
            shutil.rmtree(tmp, ignore_errors=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({"all_passed": report["all_passed"], "assertions": report["assertions"]}))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
