"""Native local process-lock contention and crashed-holder recovery rehearsal.

Run on a real Linux or Windows environment; it refuses a thread-only backend.
Synthetic task/store only. Each platform uses its own temporary filesystem;
this is not a cross-host/shared-network-filesystem locking or acceptance claim.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import programme_control as PC  # noqa: E402
from tools.coordination_demo import task_body  # noqa: E402


def write(path, body):
    path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def wait_for(path, process, seconds=20):
    deadline = time.monotonic() + seconds
    while not path.exists():
        if process.poll() is not None:
            raise RuntimeError("fixture process exited before its readiness marker")
        if time.monotonic() >= deadline:
            raise TimeoutError("fixture process readiness timeout")
        time.sleep(0.02)


def backend():
    if PC.fcntl is not None:
        return "fcntl.flock"
    if PC.msvcrt is not None:
        return "msvcrt.locking"
    raise RuntimeError("native process locking unavailable")


def child(role, root):
    store = PC.ProgrammeControlStore(str(root))
    if role == "holder":
        with PC._FileLock(store.state_path):
            (root / "holder-ready").touch()
            # The parent terminates this synthetic process while native lock
            # is actually held; no real task effect occurs in this child.
            sys.stdin.read(1)
        raise RuntimeError("holder unexpectedly released normally")
    lock_path = store.state_path + ".lock"
    fd = os.open(lock_path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        try:
            if PC.fcntl is not None:
                PC.fcntl.flock(fd, PC.fcntl.LOCK_EX | PC.fcntl.LOCK_NB)
            elif PC.msvcrt is not None:
                os.lseek(fd, 0, 0)
                PC.msvcrt.locking(fd, PC.msvcrt.LK_NBLCK, 1)
            else:
                raise RuntimeError("native process locking unavailable")
        except OSError as exc:
            if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise
        else:
            raise RuntimeError("native nonblocking probe acquired the held process lock")
    finally:
        os.close(fd)
    (root / "contender-observed-native-conflict").touch()
    result = store.acquire_lease("TASK-NATIVE-LOCK", session="after-native-crash", now=2)
    write(root / "contender-result.json", {"pid": os.getpid(), "lease": result["lease"]})


def launch(role, root):
    return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--child", role, str(root)],
                            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def cleanup(proc):
    if proc is not None:
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=10)


def qualify(out, expected):
    actual = backend()
    if actual != expected:
        raise RuntimeError("unexpected native lock backend: " + actual)
    with tempfile.TemporaryDirectory(prefix="aetherius-native-lock-") as temp:
        root = Path(temp)
        store = PC.ProgrammeControlStore(str(root))
        store.register_task(task_body("TASK-NATIVE-LOCK", "Synthetic native lock recovery"), session="fixture", now=1)
        original = Path(store.state_path).read_bytes(), Path(store.journal_path).read_bytes()
        holder = contender = None
        try:
            holder = launch("holder", root)
            wait_for(root / "holder-ready", holder)
            contender = launch("contender", root)
            wait_for(root / "contender-observed-native-conflict", contender)
            unchanged = original == (Path(store.state_path).read_bytes(), Path(store.journal_path).read_bytes())
            blocked = contender.poll() is None and not (root / "contender-result.json").exists()
            if not unchanged or not blocked:
                raise RuntimeError("contender mutated state while native lock holder was alive")
            holder.terminate()
            holder_rc = holder.wait(timeout=10)
            _, errors = contender.communicate(timeout=25)
            if contender.returncode != 0:
                raise RuntimeError("contender failed after holder crash: " + errors.decode(errors="replace")[:300])
            result = json.loads((root / "contender-result.json").read_text(encoding="utf-8"))
            lease = store.get_task("TASK-NATIVE-LOCK", now=3)["lease"]
            journal = store.journal()
            checks = {
                "native_backend_available": store.capabilities()["cross_process_lock"] is True,
                "separate_processes": len({os.getpid(), holder.pid, contender.pid, result["pid"]}) == 3 and result["pid"] == contender.pid,
                "native_nonblocking_conflict_observed": True,
                "blocked_before_holder_crash": blocked and unchanged,
                "holder_terminated_abnormally": holder_rc != 0,
                "authoritative_lease_after_crash": lease["lease_id"] == result["lease"]["lease_id"]
                    and lease["session"] == "after-native-crash",
                "exact_one_lease_transition": [e["event"] for e in journal] == ["task_registered", "lease_acquired"]
                    and all(e["verified"] for e in journal),
            }
        finally:
            cleanup(contender)
            cleanup(holder)
        demo_path = root / "coordination-demo.json"
        subprocess.run([sys.executable, str(ROOT / "tools" / "coordination_demo.py"), "--out", str(demo_path)],
                       cwd=ROOT, check=True, timeout=90)
        demo = json.loads(demo_path.read_text(encoding="utf-8"))
        checks["native_process_coordination_and_lease_expiry"] = (
            demo.get("all_passed") is True and len(demo.get("assertions", {})) == 6
            and all(v is True for v in demo["assertions"].values()))
        report = {
            "schema": "aetherius.native-programme-lock-qualification/v1",
            "platform": platform.platform(), "python": platform.python_version(), "native_backend": actual,
            "authoritative_remote_revision": os.environ.get("GITHUB_SHA"),
            "source_archive_sha256": os.environ.get("SOURCE_ARCHIVE_SHA"),
            "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
            "checks": checks, "coordination": demo, "ok": all(checks.values()),
            "scope": "native-local-filesystem-separate-processes-synthetic-not-independent-acceptance",
        }
        write(out, report)
        if not report["ok"]:
            raise RuntimeError("native process qualification failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", choices=["holder", "contender"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--expected-backend", choices=["fcntl.flock", "msvcrt.locking"])
    args = parser.parse_args()
    if args.child:
        child(args.child, args.path)
    else:
        if not args.expected_backend:
            parser.error("--expected-backend is required for qualification")
        qualify(args.path, args.expected_backend)


if __name__ == "__main__":
    main()
