"""Stage 38 — authoritative programme registry synchronisation.

Uses the existing ProgrammeControlStore APIs only. It never creates a second
task or blocker authority: the control state under programme/control-state is
the single execution authority, TASKS.json is the programme task registry and
tracking/blockers-register.json is the blocker source register.

Guarantees:
* dry-run plan and auditable receipt;
* registers only missing tasks, preserving completed records, evidence and journal;
* duplicate, unknown-dependency and dependency-cycle detection;
* conflict detection against already-registered control-state records;
* completed tasks cannot be reopened and queued tasks cannot be marked completed by sync;
* blocker records mapped into the existing blocker-resolution registry;
* idempotent re-run and crash/restart safety (re-run resumes remaining work).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import tempfile
import time

if __name__ == "__main__":  # allow direct execution from repo root
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import programme_control as PC  # noqa: E402

RECEIPT_SCHEMA = "aetherius.programme-sync-receipt/v1"
SYNC_SESSION_DEFAULT = "stage38-programme-sync"
ALL_CANONICAL = ["Aetherius_One", "Aetherius-OS", "Genesis", "Agent-Bridge", "MAT"]

# Explicit, reviewed mapping from the existing blockers register to the
# blocker-resolution registry taxonomy. Unknown future blockers use a documented
# default (administrative/open) and the source record is preserved verbatim.
BLOCKER_SYNC_MAP = {
    "BLK-001": {
        "category": "missing_verification",
        "selected_strategy": "collect_verification_evidence",
        "affected_projects": ALL_CANONICAL,
        "resource_requirements": ["independent reviewer/agent", "evidence manifest handoff"],
        "closure_criteria": [
            "independent verification evidence recorded per requirement with revision binding",
            "no implementer-only verification counted as independent acceptance",
        ],
    },
    "BLK-002": {
        "category": "missing_acceptance_criteria",
        "selected_strategy": "elaborate_criteria",
        "affected_projects": ALL_CANONICAL,
        "resource_requirements": ["reviewed elaboration batches", "delegated approval criteria"],
        "closure_criteria": [
            "all title-only requirements elaborated with measurable acceptance criteria",
            "only delegated-approval criteria permitted",
        ],
    },
    "BLK-003": {
        "category": "architectural_conflict",
        "selected_strategy": "reconcile_architecture",
        "affected_projects": ALL_CANONICAL,
        "resource_requirements": ["canonical identifier space decision", "semantic dedupe tooling"],
        "closure_criteria": [
            "canonical requirement universe decided and recorded",
            "semantic deduplication completed without renumbering existing IDs",
        ],
    },
    "BLK-004": {
        "category": "platform_restriction",
        "selected_strategy": "route_execution_environment",
        "affected_projects": ["Aetherius_One", "Aetherius-OS"],
        "resource_requirements": ["free GitHub Actions Linux runners", "authorised cloud/CI environment"],
        "closure_criteria": [
            "verification jobs execute on an authorised environment with recorded run IDs and logs",
        ],
    },
    "BLK-005": {
        "category": "platform_restriction",
        "selected_strategy": "route_execution_environment",
        "affected_projects": ["Aetherius-OS", "Aetherius_One"],
        "resource_requirements": ["free GitHub Actions Linux runners with Node/npm and compilers"],
        "closure_criteria": [
            "Node/TS/Rust/C verification evidence produced by CI on pinned revisions",
        ],
    },
    "BLK-006": {
        "category": "administrative",
        "selected_strategy": "apply_owner_authority",
        "affected_projects": ALL_CANONICAL,
        "resource_requirements": ["pinned snapshot commit per verification entry"],
        "closure_criteria": [
            "every verification entry pins an exact commit SHA and CI run ID",
        ],
    },
}
BLOCKER_STATUS_MAP = {"OPEN": "open", "PARTIAL": "in_progress", "IN_PROGRESS": "in_progress",
                      "RESOLVED": "resolved", "BLOCKED_EXTERNAL": "blocked_external", "CLOSED": "closed"}


class SyncError(ValueError):
    pass


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f, object_pairs_hook=PC.ProgrammeControlStore._state_pairs,
                             parse_float=PC.ProgrammeControlStore._state_number,
                             parse_constant=PC.ProgrammeControlStore._state_number)
    except (PC.ProgrammeControlError, OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise SyncError("invalid programme registry JSON: " + str(exc)) from exc


def analyse_tasks(tasks_doc):
    """Static validation of the task registry: duplicates, schema, deps, cycles, evidence rules."""
    errors = []
    tasks = tasks_doc.get("tasks") if isinstance(tasks_doc, dict) else None
    if not isinstance(tasks, list):
        return {"ok": False, "errors": ["tasks registry must contain a tasks list"], "task_count": 0}
    ids = []
    for i, task in enumerate(tasks):
        if not isinstance(task, dict):
            errors.append("task[%d] is not an object" % i)
            continue
        ids.append(task.get("task_id"))
        try:
            PC.ProgrammeControlStore._validate_task(task)
        except Exception as exc:
            errors.append("task[%d] invalid: %s" % (i, exc))
        status = task.get("status", "queued")
        if status not in PC.STATUSES:
            errors.append("task %s has invalid status %r" % (task.get("task_id"), status))
        if status == "completed":
            ce = task.get("completion_evidence")
            if not isinstance(ce, dict) or not isinstance(ce.get("evidence_digest"), str) or \
                    not PC.EVIDENCE_DIGEST.fullmatch(ce["evidence_digest"]) or not ce.get("completed_at"):
                errors.append("completed task %s lacks completion evidence" % task.get("task_id"))
        elif status == "queued":
            if task.get("completion_evidence") is not None:
                errors.append("queued task %s carries completion evidence" % task.get("task_id"))
            if "completion" in task:
                errors.append("queued task %s carries completion record" % task.get("task_id"))
    counts = {}
    for tid in ids:
        if tid is not None:
            counts[tid] = counts.get(tid, 0) + 1
    duplicates = sorted(t for t, n in counts.items() if n > 1)
    if duplicates:
        errors.append("duplicate task ids: %s" % ", ".join(duplicates))
    by_id = {t.get("task_id"): t for t in tasks if isinstance(t, dict) and t.get("task_id")}
    unknown = []
    for tid, task in sorted(by_id.items()):
        for dep in task.get("dependencies", []) or []:
            if dep not in by_id:
                unknown.append({"task_id": tid, "dependency": dep})
    if unknown:
        errors.append("unknown dependencies: %d" % len(unknown))

    # deterministic cycle detection (DFS colouring)
    colour = {}
    cycles = []

    def visit(node, stack):
        colour[node] = 1
        stack.append(node)
        for dep in by_id[node].get("dependencies", []) or []:
            if dep not in by_id:
                continue
            if colour.get(dep) == 1:
                cycles.append(stack[stack.index(dep):] + [dep])
            elif not colour.get(dep):
                visit(dep, stack)
        stack.pop()
        colour[node] = 2

    for tid in sorted(by_id):
        if not colour.get(tid):
            visit(tid, [])
    if cycles:
        errors.append("dependency cycles: %d" % len(cycles))
    return {
        "ok": not errors,
        "errors": errors,
        "task_count": len(tasks),
        "unique_ids": len(by_id),
        "duplicates": duplicates,
        "unknown_dependencies": unknown,
        "cycles": cycles[:20],
        "completed": sum(1 for t in tasks if isinstance(t, dict) and t.get("status") == "completed"),
        "queued": sum(1 for t in tasks if isinstance(t, dict) and t.get("status") == "queued"),
    }


def _comparable_task_body(task):
    """Registry side of a task record; completion is represented differently inside control state."""
    body = copy.deepcopy(task)
    body.pop("completion_evidence", None)
    body.pop("completion", None)
    body.setdefault("status", "queued")
    body.setdefault("dependencies", [])
    return body


def _compare_existing(existing_body, task):
    """Return list of conflict descriptions between a control record and its registry task."""
    diffs = []
    a = _comparable_task_body(existing_body)
    b = _comparable_task_body(task)
    for key in sorted(set(a) | set(b)):
        if a.get(key) != b.get(key):
            diffs.append(key)
    if task.get("status") == "completed":
        ev = existing_body.get("completion") if isinstance(existing_body, dict) else None
        expected = task.get("completion_evidence") or {}
        if not isinstance(ev, dict):
            diffs.append("missing_completion_record")
        elif ev.get("evidence_digest") != expected.get("evidence_digest"):
            diffs.append("completion_evidence_digest_mismatch")
    else:
        if isinstance(existing_body, dict) and existing_body.get("status") == "completed":
            diffs.append("queued_task_marked_completed_in_control")
        if isinstance(existing_body, dict) and "completion" in existing_body:
            diffs.append("queued_task_has_completion_record")
    return diffs


def blocker_to_control(src):
    """Map a blockers-register record into the existing blocker-resolution registry schema."""
    if not isinstance(src, dict) or not str(src.get("id", "")).startswith(("BLK-", "SCOPE-", "RET-", "GAP-")):
        raise SyncError("blocker record lacks valid id")
    bid = src["id"]
    spec = BLOCKER_SYNC_MAP.get(bid)
    if spec is None:
        spec = {
            "category": "administrative",
            "selected_strategy": "apply_owner_authority",
            "affected_projects": ALL_CANONICAL,
            "resource_requirements": [],
            "closure_criteria": [str(src.get("required_action") or "resolve blocker with evidence")],
        }
    status_raw = str(src.get("status", "OPEN")).upper()
    status = BLOCKER_STATUS_MAP.get(status_raw, "open")
    strategies = [spec["selected_strategy"]]
    for alt in ("apply_owner_authority", "collect_verification_evidence", "repair_and_retest"):
        if alt not in strategies:
            strategies.append(alt)
    record = {
        "blocker_id": bid,
        "title": str(src.get("title") or bid),
        "category": spec["category"],
        "affected_projects": list(spec["affected_projects"]),
        "severity": str(src.get("severity", "medium")).lower(),
        "root_cause": str(src.get("evidence") or src.get("affects") or "see source register"),
        "resolution_strategies": strategies,
        "selected_strategy": spec["selected_strategy"],
        "resource_requirements": list(spec["resource_requirements"]),
        "authorisation_status": "standing_owner_authority:AUTH-018,AUTH-019,POL-SCOPE-0001,POL-RESOURCE-0001,POL-XREPO-0001",
        "closure_criteria": list(spec["closure_criteria"]),
        "status": status,
        "dependencies": [],
        "affected_requirements": [],
        "affected_tasks": [],
        "source_register": "programme/tracking/blockers-register.json",
        "source_id": bid,
        "affects": src.get("affects"),
        "evidence": src.get("evidence"),
        "required_action": src.get("required_action"),
    }
    return record


def build_plan(store, tasks_doc, blockers_doc=None):
    """Compute a non-mutating reconciliation plan against current control state."""
    analysis = analyse_tasks(tasks_doc)
    if not analysis["ok"]:
        raise SyncError("task registry validation failed: " + "; ".join(analysis["errors"]))
    listed = store.list_tasks()
    control_ids = {t["task_id"] for t in listed["tasks"]}
    tasks = tasks_doc["tasks"]
    missing = []
    conflicts = []
    preserved_completed = []
    already_queued = []
    for task in sorted(tasks, key=lambda x: x["task_id"]):
        tid = task["task_id"]
        if tid not in control_ids:
            if task.get("status", "queued") != "queued":
                # Registry declarations are not execution evidence. Preserve
                # existing completed control records, never reconstruct or
                # activate them from a static task registry.
                conflicts.append({"task_id": tid, "differences": ["missing_historical_state_requires_verified_restore"]})
            else:
                missing.append(task)
            continue
        rec = store.get_task(tid)
        # ProgrammeControlStore.get_task returns the record fields plus derived status/lease.
        body = rec.get("body", {})
        diffs = _compare_existing(body, task)
        if diffs:
            conflicts.append({"task_id": tid, "differences": diffs})
        elif task.get("status") == "completed":
            preserved_completed.append(tid)
        else:
            already_queued.append(tid)
    blockers = []
    blockers_missing = []
    blockers_present = []
    blockers_conflict = []
    if blockers_doc is not None:
        existing_blockers = {b["blocker_id"]: b for b in store.list_blockers()["blockers"]}
        for src in sorted(blockers_doc.get("blockers", []), key=lambda b: b.get("id", "")):
            record = blocker_to_control(src)
            blockers.append(record)
            bid = record["blocker_id"]
            if bid not in existing_blockers:
                blockers_missing.append(record)
            else:
                # Compare using the public list_blockers summary fields.
                summary = existing_blockers[bid]
                keys = ("blocker_id", "title", "category", "status", "severity", "selected_strategy")
                diffs = [k for k in keys if summary.get(k) != record.get(k)]
                if diffs:
                    blockers_conflict.append({"blocker_id": bid, "differences": diffs})
                else:
                    blockers_present.append(bid)
    return {
        "analysis": analysis,
        "control_revision": listed["revision"],
        "control_task_count": len(control_ids),
        "missing_tasks": missing,
        "conflicts": conflicts,
        "preserved_completed": sorted(preserved_completed),
        "already_queued": sorted(already_queued),
        "blockers_desired": blockers,
        "blockers_missing": blockers_missing,
        "blockers_present": sorted(blockers_present),
        "blockers_conflicts": blockers_conflict,
        "ok": not conflicts and not blockers_conflict,
    }


def apply_sync(control_dir, tasks_path, blockers_path=None, receipt_path=None,
               session=SYNC_SESSION_DEFAULT, dry_run=False, store=None, fail_after=None):
    """Synchronise registry tasks and blockers into control state via existing APIs.

    fail_after is a test hook: stop after N successful creates so restart safety can be verified.
    """
    store = store or PC.ProgrammeControlStore(control_dir)
    tasks_doc = _load_json(tasks_path)
    blockers_doc = _load_json(blockers_path) if blockers_path else None
    started = time.time()
    plan = build_plan(store, tasks_doc, blockers_doc)
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "session": session,
        "started_at": started,
        "dry_run": bool(dry_run),
        "control_dir": control_dir,
        "sources": {"tasks": tasks_path, "blockers": blockers_path},
        "before": {
            "control_revision": plan["control_revision"],
            "control_task_count": plan["control_task_count"],
            "control_blocker_count": len(store.list_blockers()["blockers"]),
        },
        "analysis": plan["analysis"],
        "plan": {
            "missing_task_count": len(plan["missing_tasks"]),
            "missing_task_ids_sha256": _sha256(sorted(t["task_id"] for t in plan["missing_tasks"])),
            "preserved_completed": plan["preserved_completed"],
            "already_queued_count": len(plan["already_queued"]),
            "conflicts": plan["conflicts"],
            "blockers_missing": [b["blocker_id"] for b in plan["blockers_missing"]],
            "blockers_present": plan["blockers_present"],
            "blockers_conflicts": plan["blockers_conflicts"],
        },
        "applied": False,
        "registered_tasks": [],
        "registered_blockers": [],
        "task_register_calls": 0,
        "error": None,
    }
    health = store.journal_health()
    receipt["before"]["journal_valid"] = health["ok"]
    receipt["before"]["journal_health"] = health
    if not health["ok"]:
        receipt["error"] = "programme journal preflight failed: " + health["error"]
        receipt["finished_at"] = time.time()
        receipt["receipt_digest"] = _sha256(receipt)
        if receipt_path:
            _write_receipt(receipt_path, receipt)
        return receipt
    if not plan["ok"]:
        receipt["error"] = "conflicts prevent synchronisation"
        if receipt_path:
            _write_receipt(receipt_path, receipt)
        return receipt
    if dry_run:
        receipt["after"] = receipt["before"]
        if receipt_path:
            _write_receipt(receipt_path, receipt)
        return receipt

    created_count = 0
    try:
        # Prefer dependency order so each registration is meaningful when inspected mid-run.
        by_id = {t["task_id"]: t for t in plan["missing_tasks"]}
        completed_ids = set(plan["preserved_completed"]) | {
            t["task_id"] for t in tasks_doc["tasks"] if t.get("status") == "completed"}
        ordered, visiting = [], set()

        def emit(tid):
            if tid in visiting or tid not in by_id:
                return
            visiting.add(tid)
            for dep in by_id[tid].get("dependencies", []) or []:
                emit(dep)
            ordered.append(by_id[tid])

        for tid in sorted(by_id):
            emit(tid)
        for task in ordered:
            receipt["task_register_calls"] += 1
            res = store.register_task(copy.deepcopy(task), session=session)
            if res.get("created"):
                receipt["registered_tasks"].append(task["task_id"])
                created_count += 1
                if fail_after is not None and created_count >= fail_after:
                    raise SyncError("injected partial failure after %d registrations" % created_count)
        for blocker in plan["blockers_missing"]:
            res = store.register_blocker(copy.deepcopy(blocker), session=session)
            if res.get("created"):
                receipt["registered_blockers"].append(blocker["blocker_id"])
        receipt["applied"] = True
    except Exception as exc:  # preserve partial receipt; re-run is idempotent
        receipt["error"] = "%s: %s" % (type(exc).__name__, exc)
    # Post-state audit (always read back authoritative files)
    after_list = store.list_tasks()
    status_counts = {}
    for t in after_list["tasks"]:
        status_counts[t["status"]] = status_counts.get(t["status"], 0) + 1
    health = store.journal_health()
    if not health["ok"]:
        # Earlier creates may already be durable. Preserve exact IDs in the
        # receipt, but never report successful application on suspect history.
        receipt["applied"] = False
        error = "programme journal post-state check failed: " + health["error"]
        receipt["error"] = (receipt["error"] + "; " + error) if receipt["error"] else error
    receipt["after"] = {
        "control_revision": after_list["revision"],
        "control_task_count": len(after_list["tasks"]),
        "status_counts": status_counts,
        "control_blocker_count": len(store.list_blockers()["blockers"]),
        "journal_events": health["events"],
        "journal_all_digests_valid": health["ok"],
        "journal_health": health,
    }
    receipt["verified"] = {
        "registered_task_count": len(after_list["tasks"]),
        "expected_registry_total": plan["analysis"]["task_count"],
        "completed": status_counts.get("completed", 0),
        "queued": status_counts.get("queued", 0),
        "completed_evidence_preserved": all(
            (store.get_task(t["task_id"]).get("body", {}).get("completion", {}) or {}).get("evidence_digest")
            == (t.get("completion_evidence") or {}).get("evidence_digest")
            for t in tasks_doc["tasks"] if t.get("status") == "completed"),
        "journal_valid": health["ok"],
    }
    receipt["finished_at"] = time.time()
    receipt["receipt_digest"] = _sha256({k: v for k, v in receipt.items() if k != "receipt_digest"})
    if receipt_path:
        _write_receipt(receipt_path, receipt)
    return receipt


def _write_receipt(path, receipt):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".sync-receipt-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2, sort_keys=True, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Stage 38 programme registry synchronisation")
    parser.add_argument("--root", default=os.getcwd(), help="Aetherius_One repository root")
    parser.add_argument("--control-dir", default=None)
    parser.add_argument("--tasks", default=None)
    parser.add_argument("--blockers", default=None)
    parser.add_argument("--receipt", default=None)
    parser.add_argument("--session", default=SYNC_SESSION_DEFAULT)
    parser.add_argument("--apply", action="store_true", help="apply (default is dry-run)")
    args = parser.parse_args(argv)
    root = args.root
    control_dir = args.control_dir or os.path.join(root, "programme", "control-state")
    tasks = args.tasks or os.path.join(root, "programme", "TASKS.json")
    blockers = args.blockers or os.path.join(root, "programme", "tracking", "blockers-register.json")
    receipt = args.receipt or os.path.join(root, "programme", "reconciliation", "stage38-control-sync-receipt.json")
    result = apply_sync(control_dir, tasks, blockers if os.path.exists(blockers) else None,
                        receipt_path=receipt, session=args.session, dry_run=not args.apply)
    print(json.dumps({"dry_run": result["dry_run"], "applied": result["applied"],
                      "missing_tasks": result["plan"]["missing_task_count"],
                      "registered_tasks": len(result["registered_tasks"]),
                      "registered_blockers": len(result["registered_blockers"]),
                      "error": result["error"], "after": result.get("after")}, indent=2, sort_keys=True))
    return 0 if (result["error"] is None and result.get("verified", {}).get("journal_valid", True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
