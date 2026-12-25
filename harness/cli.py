"""Minimal command-line harness (python3 -m harness.cli ...). Pure stdlib."""
import argparse, json, os, sys
from .policy import Policy
from .tasks import TaskBoard, TaskError, EvidenceError, TransitionError, VerificationError

def main(argv=None):
    ap = argparse.ArgumentParser(prog="aetherius-harness", description="Phase 1 minimum harness CLI")
    ap.add_argument("--root", default=".", help="state root (default .)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p = sub.add_parser("task-new"); p.add_argument("title"); p.add_argument("--agent", default="genesis"); p.add_argument("--key"); p.add_argument("--accept", action="append", default=[])
    sub.add_parser("task-list")
    p = sub.add_parser("task-start"); p.add_argument("id")
    p = sub.add_parser("task-show"); p.add_argument("id")
    p = sub.add_parser("ckpt-save"); p.add_argument("id"); p.add_argument("state_json")
    p = sub.add_parser("ckpt-show"); p.add_argument("id")
    p = sub.add_parser("complete"); p.add_argument("id"); p.add_argument("evidence", nargs="+")
    p = sub.add_parser("fail"); p.add_argument("id"); p.add_argument("reason")
    p = sub.add_parser("verify"); p.add_argument("id"); p.add_argument("verifier"); p.add_argument("evidence", nargs="+")
    p = sub.add_parser("policy-check"); p.add_argument("agent"); p.add_argument("action")
    p = sub.add_parser("export"); p.add_argument("path")
    p = sub.add_parser("import"); p.add_argument("path")
    p = sub.add_parser("route"); p.add_argument("tier", nargs="?", default="primary")
    p = sub.add_parser("backup"); p.add_argument("archive"); p.add_argument("--passphrase", default=None)
    p = sub.add_parser("restore"); p.add_argument("archive"); p.add_argument("dest"); p.add_argument("--passphrase", default=None)
    p = sub.add_parser("verify-backup"); p.add_argument("archive"); p.add_argument("--passphrase", default=None)
    p = sub.add_parser("kb-build"); p.add_argument("--db", default=None)
    p = sub.add_parser("kb-search"); p.add_argument("query"); p.add_argument("--db", default=None); p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("req-status"); p.add_argument("--req-state", default="requirements-state")
    p = sub.add_parser("req-evidence"); p.add_argument("requirement_id"); p.add_argument("--req-state", default="requirements-state")
    a = ap.parse_args(argv)
    root = a.root
    b = TaskBoard(root)
    try:
        if a.cmd == "init":
            Policy(root); print(json.dumps({"ok": True, "root": os.path.abspath(root), "state": "policy/tasks ready"}))
        elif a.cmd == "task-new":
            t = b.create(a.title, agent=a.agent, acceptance=a.accept, client_key=a.key); print(json.dumps(t, indent=2))
        elif a.cmd == "task-list":
            print(json.dumps([{"id": t["id"], "status": t["status"], "title": t["title"]} for t in b.list()], indent=2))
        elif a.cmd == "task-start":
            print(json.dumps(b.start(a.id), indent=2))
        elif a.cmd == "task-show":
            print(json.dumps(b.get(a.id), indent=2))
        elif a.cmd == "ckpt-save":
            print(json.dumps(b.save_checkpoint(a.id, json.loads(a.state_json)), indent=2))
        elif a.cmd == "ckpt-show":
            print(json.dumps(b.load_checkpoint(a.id), indent=2))
        elif a.cmd == "complete":
            print(json.dumps(b.complete(a.id, a.evidence), indent=2))
        elif a.cmd == "fail":
            print(json.dumps(b.fail(a.id, a.reason), indent=2))
        elif a.cmd == "verify":
            print(json.dumps(b.verify(a.id, a.verifier, a.evidence), indent=2))
        elif a.cmd == "policy-check":
            print(json.dumps({"agent": a.agent, "action": a.action, "decision": b.policy.check(a.agent, a.action)}))
        elif a.cmd == "export":
            print(b.export_state(a.path))
        elif a.cmd == "import":
            print("imported tasks:", b.import_state(a.path))
        elif a.cmd == "route":
            from .providers import ProviderRegistry
            print(json.dumps(ProviderRegistry().candidates(tier=a.tier), indent=2))
        elif a.cmd in ("kb-build", "kb-search"):
            from . import kbindex
            db = a.db or os.path.join(root, ".harness-state", "knowledge", "knowledge.db")
            if a.cmd == "kb-build":
                print(json.dumps(kbindex.build(os.path.dirname(os.path.abspath(__file__)) + "/..", db), indent=2))
            else:
                print(json.dumps(kbindex.search(db, a.query, a.limit), indent=2))
        elif a.cmd in ("req-status", "req-evidence"):
            from .requirements_engine import RequirementsEngine
            eng = RequirementsEngine(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), a.req_state)
            if a.cmd == "req-status":
                print(json.dumps(eng.dashboard_summary(), indent=2, sort_keys=True))
            else:
                rec = eng._d["requirements"].get(a.requirement_id)
                if not rec:
                    print("ERROR: unknown requirement", file=sys.stderr); return 2
                print(json.dumps({k: rec.get(k) for k in ("requirement_id", "name", "status", "existing_evidence", "test_results", "verification", "artifacts", "execution_kind")}, indent=2, sort_keys=True))
        elif a.cmd in ("backup", "restore", "verify-backup"):
            from . import vault
            phrase = a.passphrase or os.environ.get("HARNESS_BACKUP_KEY", "")
            if not phrase:
                print("ERROR: passphrase required (--passphrase or HARNESS_BACKUP_KEY secret)", file=sys.stderr); return 2
            if a.cmd == "backup":
                print(json.dumps(vault.create_backup(root, a.archive, phrase), indent=2))
            elif a.cmd == "verify-backup":
                print(json.dumps(vault.verify_archive(a.archive, phrase), indent=2))
            else:
                print(json.dumps(vault.restore_backup(a.archive, a.dest, phrase), indent=2))
    except (TaskError, EvidenceError, TransitionError, VerificationError) as e:
        print("ERROR: %s" % e, file=sys.stderr); return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
