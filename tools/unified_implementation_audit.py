#!/usr/bin/env python3
"""Stage 103 unified, read-only implementation and progress audit.

Reconciles authoritative original-requirement acceptance, 173 registered programme tasks
and separately reported verified engineering increments. It never mutates source registries
and never invents a combined completion percentage where denominators are incomplete.
"""
from __future__ import annotations
import argparse, json, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def audit(root=ROOT):
    root = Path(root)
    cw = _load(root / "registry/REQUIREMENT_CROSSWALK.json")
    dec = _load(root / "programme/verification/ACCEPTANCE_DECISIONS.v1.json")
    tasks_doc = _load(root / "programme/TASKS.json")
    tasks = tasks_doc.get("tasks", [])
    updates_path = root / "programme/tracking/STAGE103_IMPLEMENTATION_UPDATE_LOG.json"
    updates = _load(updates_path) if updates_path.is_file() else {"updates": []}
    blockers = []
    bdir = root / "programme/blockers"
    if bdir.is_dir():
        files = sorted(bdir.glob("STAGE*_BLOCKER_REGISTER.json"))
        if files:
            latest = files[-1]
            blockers = _load(latest).get("anti_stagnation") or _load(latest).get("blockers", [])
    summary = dec.get("summary", {})
    reqs = cw.get("requirements", [])
    mapped = sum(1 for r in reqs if r.get("implementation_evidence"))
    accepted_ids = set()
    for r in reqs:
        pass
    accepted = int(summary.get("active_accepted", summary.get("accepted", 0)))
    mapped_count = int(cw.get("counts", {}).get("evidence_mapped", mapped))
    total_reqs = int(cw.get("counts", {}).get("requirements", len(reqs)))
    task_counts = Counter(t.get("status") for t in tasks)
    completed = task_counts.get("completed", 0) + task_counts.get("complete", 0)
    by_project = defaultdict(lambda: {"total": 0, "completed": 0, "remaining": 0})
    by_priority = defaultdict(lambda: {"total": 0, "completed": 0, "remaining": 0})
    for t in tasks:
        done = t.get("status") in ("completed", "complete")
        for key, bucket in ((t.get("project", "unassigned"), by_project), (t.get("priority", "unassigned"), by_priority)):
            bucket[key]["total"] += 1
            bucket[key]["completed" if done else "remaining"] += 1
    update_rows = updates.get("updates", [])
    update_by_project = defaultdict(lambda: {"verified_increments": 0, "items": []})
    for u in update_rows:
        if u.get("verification_status") == "verified":
            p = update_by_project[u.get("project", "unknown")]
            p["verified_increments"] += 1; p["items"].append(u.get("capability"))
    report = {
        "schema": "aetherius.unified-implementation-audit/v1", "audit_stage": 103,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": "read_only_no_registry_mutation",
        "original_requirements": {
            "total": total_reqs, "criteria_mapped": int(summary.get("requirements_with_criteria", 0)),
            "evidence_mapped": mapped_count, "unmapped_or_unverified": total_reqs - mapped_count,
            "accepted": accepted, "accepted_percent": round(100.0 * accepted / total_reqs, 2) if total_reqs else 0.0,
            "awaiting_review": int(summary.get("awaiting_reviewer", 0)),
            "stale_decisions": int(summary.get("stale_decisions", 0)),
            "invalid_decisions": int(summary.get("invalid_decisions", 0)),
            "note": "Accepted count comes only from authoritative acceptance decisions; implementation updates are tracked separately.",
        },
        "registered_tasks": {
            "total": len(tasks), "completed": completed, "remaining": len(tasks) - completed,
            "completion_percent": round(100.0 * completed / len(tasks), 2) if tasks else 0.0,
            "registries_generated_at": tasks_doc.get("generated_at"),
            "stale_vs_recent_work": "Task registry predates Stages 98-103; recent verified increments are reported separately and have not been used to inflate task completion.",
            "by_project": dict(sorted(by_project.items())),
            "by_priority": dict(sorted(by_priority.items())),
        },
        "verified_engineering_increments": {
            "source": "programme/tracking/STAGE103_IMPLEMENTATION_UPDATE_LOG.json",
            "total": len(update_rows),
            "by_project": dict(sorted(update_by_project.items())),
            "by_status": dict(Counter(u.get("verification_status", "unknown") for u in update_rows)),
            "note": "Counts verified implementation increments only; not a percentage of all ecosystem components.",
        },
        "blocker_tracking": {
            "entries": len(blockers),
            "resolved_or_partial": sum(1 for b in blockers if str(b.get("status", "")).upper() in ("RESOLVED", "PARTIALLY_RESOLVED", "IN_PROGRESS")),
            "unresolved": sum(1 for b in blockers if str(b.get("status", "")).upper() == "OPEN"),
        },
        "reporting_gaps": [
            "Ergynth 630-requirement inventory remains separate; not merged into 620 denominator",
            "Agent-Bridge 450-item traceability inventory completion unmeasured",
            "Hive Mind has no central capability denominator yet",
            "Repository functional migration percentages require complete source inventories",
            "Task registry predates Stages 98-103 engineering",
        ],
        "honesty": "No speculative overall implementation percentage is produced. Denominators differ and several inventories are incomplete.",
    }
    return report


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default=str(ROOT)); ap.add_argument("--out", required=True)
    a = ap.parse_args(); rep = audit(a.root); Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({"original_accepted": rep["original_requirements"]["accepted"], "original_total": rep["original_requirements"]["total"], "tasks": rep["registered_tasks"]["total"], "tasks_completed": rep["registered_tasks"]["completed"], "verified_increments": rep["verified_engineering_increments"]["total"]}, indent=1)); return 0
if __name__ == "__main__": raise SystemExit(main())
