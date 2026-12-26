"""Stage 65 bounded hierarchical delegation runtime.

Four persistent logical leads (A-D) may delegate at most two bounded specialist
subtasks.  This module enforces lead ownership, depth <= 1 (no recursive worker
proliferation), disjoint write scopes (no conflicting writes), per-child budgets
whose sum fits the parent budget, unique worker/task identities, durable child
results via ``production_worker.execute_worker_task`` -> ``go_task_save`` and
durable parent integration.  It reuses worker_results atomic storage and adds no
duplicate orchestration service.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from . import production_worker as pw
from . import worker_results as wr

LEADS = {
    "LEAD-A": "requirements acceptance, evidence and remediation",
    "LEAD-B": "Genesis, Genesis Model and AI runtime",
    "LEAD-C": "Aetherius OS, kernel, AUDF and Tri-Compute",
    "LEAD-D": "Agent Bridge, Aetherius ONE, IDE Workspace, MAT, Ergynth and cross-repository integration",
}
MAX_CHILDREN = 2
DELEGATION_SCHEMA = "aetherius.delegation/v1"


class DelegationError(ValueError):
    pass


def _atomic_write(path: Path, data: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _paths_overlap(a: list, b: list) -> list:
    conflicts = []
    for p in a:
        for q in b:
            if p == q or p.startswith(q + "/") or q.startswith(p + "/"):
                conflicts.append((p, q))
    return conflicts


class DelegationRuntime:
    def __init__(self, store_dir):
        self.store_dir = Path(store_dir)
        self.dir = self.store_dir / "delegations"
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
            os.chmod(self.store_dir, 0o700)
        except OSError:
            pass

    def _path(self, parent_task_id):
        return self.dir / (parent_task_id + ".json")

    def plan(self, parent_task: dict, subtasks: list) -> dict:
        """Validate a parent lead task and up to two bounded child tasks."""
        parent = pw.validate_task(parent_task)
        if parent.get("lead_id") not in LEADS:
            raise DelegationError("parent task must carry a persistent lead_id A-D")
        # A child may never be the parent of another delegation (depth limit 1).
        if parent.get("parent_task_id") not in (None, "", "PROGRAMME", "PROGRAMME-CONTROL"):
            raise DelegationError("delegation depth limit exceeded: parent itself is a delegated subtask")
        if not isinstance(subtasks, list) or not (1 <= len(subtasks) <= MAX_CHILDREN):
            raise DelegationError(f"a lead may submit 1..{MAX_CHILDREN} specialist subtasks")
        children = []
        for raw in subtasks:
            if not isinstance(raw, dict):
                raise DelegationError("subtask must be an object")
            child = copy.deepcopy(raw)
            child["parent_task_id"] = parent["task_id"]
            child["lead_id"] = parent["lead_id"]
            child["batch_id"] = parent["batch_id"]
            if child.get("repository") not in (None, parent["repository"]):
                # Cross-repository subtasks are permitted only if explicitly listed in context/scope? Keep same repo initial.
                pass
            norm = pw.validate_task(child)
            if norm["worker_id"] == parent["worker_id"]:
                raise DelegationError("subtask worker_id must differ from parent worker_id")
            if norm["task_id"] == parent["task_id"]:
                raise DelegationError("subtask task_id must differ from parent task_id")
            if not norm.get("authorised_paths"):
                raise DelegationError("subtask must declare authorised_paths")
            child_paths = norm["authorised_paths"]
            parent_paths = parent.get("authorised_paths") or []
            if parent_paths:
                for cp in child_paths:
                    if not any(cp == pp or cp.startswith(pp + "/") for pp in parent_paths):
                        raise DelegationError(f"subtask path {cp!r} outside parent authorised_paths")
            child_budget = norm["resource_budget"]["max_tokens"]
            children.append(norm)
        ids = [c["task_id"] for c in children]
        workers = [c["worker_id"] for c in children]
        scopes = [c["scope"] for c in children]
        for label, vals in (("task_id", ids), ("worker_id", workers), ("scope", scopes)):
            if len(vals) != len(set(vals)):
                raise DelegationError(f"duplicate subtask {label}")
        # Disjoint write scopes prevent conflicting writes between concurrent subtasks.
        if len(children) == 2:
            conflicts = _paths_overlap(children[0]["authorised_paths"], children[1]["authorised_paths"])
            if conflicts:
                raise DelegationError(f"conflicting subtask write scopes: {conflicts}")
        total_budget = sum(c["resource_budget"]["max_tokens"] for c in children)
        parent_budget = parent["resource_budget"]["max_tokens"]
        if total_budget > parent_budget:
            raise DelegationError(
                f"subtask token budgets sum to {total_budget}, exceeding parent budget {parent_budget}"
            )
        record = {
            "schema": DELEGATION_SCHEMA,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "lead_id": parent["lead_id"],
            "lead_role": LEADS[parent["lead_id"]],
            "parent_task_id": parent["task_id"],
            "parent_worker_id": parent["worker_id"],
            "parent_budget_tokens": parent_budget,
            "subtask_budget_tokens": total_budget,
            "max_children": MAX_CHILDREN,
            "depth_limit": 1,
            "children": children,
            "status": "planned",
            "child_output_digests": {},
            "integration_output_digest": None,
        }
        return record

    def save_plan(self, record: dict) -> Path:
        p = self._path(record["parent_task_id"])
        _atomic_write(p, json.dumps(record, indent=1, sort_keys=True) + "\n")
        return p

    def delegate(self, parent_task, subtasks) -> dict:
        if self.store_dir.exists():
            pass
        record = self.plan(parent_task, subtasks)
        p = self._path(record["parent_task_id"])
        if p.exists():
            existing = json.loads(p.read_text())
            if existing.get("status") not in ("planned",):
                raise DelegationError("delegation already exists for this parent task")
        self.save_plan(record)
        return record

    def load(self, parent_task_id) -> dict:
        p = self._path(parent_task_id)
        if not p.is_file():
            raise DelegationError("delegation record not found")
        return json.loads(p.read_text())

    def run_child(self, parent_task_id, child_task_id, transport) -> dict:
        record = self.load(parent_task_id)
        child = next((c for c in record["children"] if c["task_id"] == child_task_id), None)
        if child is None:
            raise DelegationError("child task is not part of this delegation")
        if record["status"] == "completed":
            raise DelegationError("delegation already completed")
        view = pw.execute_worker_task(self.store_dir, child, transport)
        record["child_output_digests"][child_task_id] = view["output_digest"]
        record["status"] = "children_in_progress"
        self.save_plan(record)
        return view

    def integrate(self, parent_task, parent_task_id) -> dict:
        record = self.load(parent_task_id)
        parent = pw.validate_task(parent_task)
        if parent["task_id"] != parent_task_id:
            raise DelegationError("parent task identity does not match delegation record")
        children = record["children"]
        results = []
        for c in children:
            if c["task_id"] not in record["child_output_digests"]:
                raise DelegationError(f"child {c['task_id']} has no durable completed result")
            try:
                view = wr.load_result(self.store_dir, c["task_id"])
            except Exception as e:
                raise DelegationError(f"child {c['task_id']} durable result unavailable: {e}")
            if view.get("parent_task_id") != parent_task_id:
                raise DelegationError(f"child {c['task_id']} parent binding mismatch")
            if view.get("output_digest") != record["child_output_digests"][c["task_id"]]:
                raise DelegationError(f"child {c['task_id']} digest changed after completion")
            results.append(view)
        # Detect conflicting changed files across integrated deliverables.
        changed = []
        for r in results:
            deliverable = r.get("structured_deliverable") or {}
            for f in deliverable.get("changed_files") or []:
                if not isinstance(f, str):
                    continue
                for prev_child, prev in changed:
                    if f == prev:
                        raise DelegationError(f"conflicting write: {f} changed by {prev_child} and {r['task_id']}")
                changed.append((r["task_id"], f))
        summary = {
            "parent_task_id": parent_task_id,
            "lead_id": record["lead_id"],
            "children": [{"task_id": r["task_id"], "worker_id": r["worker_id"],
                          "output_digest": r["output_digest"], "published": r["published"],
                          "summary": (r.get("structured_deliverable") or {}).get("summary")
                                     or (r.get("structured_deliverable") or {}).get("deliverable", "")[:300]}
                         for r in results],
            "changed_files": [f for _, f in changed],
            "child_count": len(results),
            "all_children_published": all(r.get("published") for r in results),
            "independent_review_required": True,
            "auto_merge": False,
        }
        raw = {"schema": "aetherius.delegation-integration/v1", "parent_task_id": parent_task_id,
               "children": [{"task_id": r["task_id"], "output_digest": r["output_digest"]} for r in results],
               "integrated_summary": summary}
        view = wr.go_task_save(
            self.store_dir,
            worker_id=parent["worker_id"],
            task_id=parent_task_id,
            parent_task_id=parent["parent_task_id"],
            batch_id=parent["batch_id"],
            repository=parent["repository"],
            base_commit=parent["base_commit"],
            input_digest=pw.input_digest(parent),
            raw_response=raw,
            structured_deliverable={"kind": "delegated_integration", **summary, "untrusted_model_output": True},
            provider=parent["provider"],
            model=parent["model"],
            started_at=record["created_at"],
            completed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            validation_status="validated",
            evidence_references=[
                {"kind": "delegation_record", "ref": str(self._path(parent_task_id)),
                 "sha256": hashlib.sha256(self._path(parent_task_id).read_bytes()).hexdigest()},
                {"kind": "child_results", "children": [{"task_id": r["task_id"], "output_digest": r["output_digest"]}
                                                       for r in results]},
                {"kind": "independent_review", "required": True, "auto_merged": False},
            ],
            resource_consumption={"children": len(results),
                                  "subtask_budget_tokens": record["subtask_budget_tokens"]},
            retry_state={"attempt": 1, "completed": True},
        )
        record["status"] = "completed"
        record["integration_output_digest"] = view["output_digest"]
        self.save_plan(record)
        return {"delegation": record, "summary": view, "result": summary}


def lead_summary() -> list:
    return [{"lead_id": k, "role": v, "max_children": MAX_CHILDREN, "depth_limit": 1}
            for k, v in LEADS.items()]
