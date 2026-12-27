#!/usr/bin/env python3
"""Validate and apply a constrained AI-generated application change plan.

Only relative paths inside the app workspace and exact replace_text operations
are allowed. Applies through app_change_manager with checkpoint/idempotency and
verification; rejects path traversal, missing/ambiguous old text, or unsupported ops.
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness import app_change_manager as cm

def validate_plan(plan):
    if not isinstance(plan, dict) or plan.get("schema") not in (None, "aetherius.ai-change-plan/v1"):
        raise cm.ChangeError("invalid plan envelope")
    if not plan.get("request_id") or not isinstance(plan.get("changes"), list) or not (1 <= len(plan["changes"]) <= 10):
        raise cm.ChangeError("plan requires request_id and 1..10 changes")
    for c in plan["changes"]:
        if not isinstance(c, dict) or c.get("operation") != "replace_text": raise cm.ChangeError("unsupported operation")
        p = Path(str(c.get("file", "")))
        if p.is_absolute() or ".." in p.parts or not str(c.get("old", "")) or not isinstance(c.get("new"), str):
            raise cm.ChangeError("invalid file path or replacement text")
        if len(str(c["old"])) > 20000 or len(c["new"]) > 20000: raise cm.ChangeError("replacement too large")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--app-dir", required=True); ap.add_argument("--plan", required=True); ap.add_argument("--out", required=True); ap.add_argument("--provider-model", default="unknown")
    args = ap.parse_args(); app = Path(args.app_dir); plan = json.loads(Path(args.plan).read_text())
    validate_plan(plan)
    def mutate(root):
        # apply all replacements only after dry validation
        staged = {}
        for c in plan["changes"]:
            p = root / c["file"]
            if not p.is_file() or app.resolve() not in p.resolve().parents: raise cm.ChangeError("target file outside app or missing")
            text = staged.get(str(p), p.read_text(encoding="utf-8"))
            count = text.count(c["old"])
            if count != 1: raise cm.ChangeError(f"expected exactly one match for old text in {c['file']}, found {count}")
            staged[str(p)] = text.replace(c["old"], c["new"], 1)
        for path, text in staged.items(): Path(path).write_text(text, encoding="utf-8")
    def verify():
        for c in plan["changes"]:
            text = (app / c["file"]).read_text(encoding="utf-8")
            if c["old"] in text or c["new"] not in text: raise cm.ChangeError("replacement verification failed")
        for py in (app / "backend").glob("*.py"):
            compile(py.read_text(encoding="utf-8"), str(py), "exec")
    result = cm.apply_change_request(app, plan["request_id"], mutate, verify, "ai_change")
    report = {"schema": "aetherius.ai-change-application/v1", "provider_model": args.provider_model,
              "plan_request_id": plan["request_id"], "plan_summary": plan.get("summary"),
              "changes": plan["changes"], "result": result, "validated": True,
              "constraints": ["workspace-contained relative paths only", "exact single-match replace_text", "checkpoint/rollback", "python syntax verification", "idempotent request id"]}
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"status": result["status"], "request_id": plan["request_id"]}, sort_keys=True))
    return 0 if result["status"] in ("applied", "duplicate_suppressed") else 1
if __name__ == "__main__": raise SystemExit(main())
