"""Operator CLI for the Requirements Completion Engine (stdlib only, in-process friendly)."""
import argparse, json, os, sys
from .requirements_engine import RequirementsEngine

def main(argv=None, repo_root=".", state_root="requirements-state", executor=None, verifier=None, worker="local-worker"):
    ap = argparse.ArgumentParser(prog="requirements")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("init", "status", "reconcile", "plan", "pause", "resume", "stop", "retry", "blockers"):
        p = sub.add_parser(c)
        if c in ("init", "reconcile"):
            p.add_argument("--batch-size", type=int, default=50)
        if c == "plan":
            p.add_argument("--limit", type=int, default=10)
    p = sub.add_parser("run"); p.add_argument("--once", action="store_true"); p.add_argument("--batch-size", type=int, default=1); p.add_argument("--continuous", action="store_true")
    p = sub.add_parser("evidence"); p.add_argument("requirement_id")
    a = ap.parse_args(argv)
    eng = RequirementsEngine(repo_root, state_root)
    if a.cmd == "init":
        return {"ok": True, "result": eng.ingest()}
    if a.cmd == "status":
        return {"ok": True, "result": eng.dashboard_summary()}
    if a.cmd == "reconcile":
        if not eng._d.get("index"): eng.index_repositories()
        return {"ok": True, "result": eng.reconcile_batch(a.batch_size)}
    if a.cmd == "plan":
        return {"ok": True, "result": eng.generate_work_packages(limit=a.limit)}
    if a.cmd == "run":
        if not callable(executor) or not callable(verifier):
            return {"ok": False, "error": "authorised executor and independent verifier callbacks are required"}
        eng.set_mode("continuous" if a.continuous else "build")
        return {"ok": True, "result": eng.run_cycle(executor, verifier, worker=worker, batch_size=a.batch_size, continuous=a.continuous)}
    if a.cmd == "pause": eng.pause(); return {"ok": True, "paused": True}
    if a.cmd == "resume": eng.resume(); return {"ok": True, "paused": False}
    if a.cmd == "stop": eng.stop(); return {"ok": True, "stopped": True}
    if a.cmd == "retry":
        n = 0
        for rid, rec in eng._d["requirements"].items():
            if rec["status"] in ("RETRY_PENDING", "FAILED", "BLOCKED"):
                eng._transition(rid, "READY", "operator", "manual retry requested"); n += 1
        eng._save(); return {"ok": True, "retried": n}
    if a.cmd == "blockers":
        return {"ok": True, "blockers": [{"requirement_id": r["requirement_id"], "name": r["name"], "reason": r.get("blocker_reason")} for r in eng._d["requirements"].values() if r["status"] == "BLOCKED"]}
    if a.cmd == "evidence":
        rec = eng._d["requirements"].get(a.requirement_id)
        if not rec: return {"ok": False, "error": "unknown requirement"}
        return {"ok": True, "requirement": {k: rec.get(k) for k in ("requirement_id", "name", "status", "existing_evidence", "test_results", "verification", "artifacts", "execution_kind", "history")}}
    return {"ok": False, "error": "unknown command"}
