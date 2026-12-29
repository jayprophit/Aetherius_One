"""Bounded hierarchical delegation, with local durable authority bindings.

Four persistent logical leads (A-D) may delegate at most two specialist
proposals inside their original repository revision, authorised paths,
permissions and declared resource ceiling. A delegation's normalized assignments
are immutable; a per-child durable claim prevents cooperating runtimes from
dispatching the same assignment twice. An uncertain claim is never blindly
retried. No external model execution, sandbox enforcement, distributed
consensus or independent acceptance is inferred by this local state machine.
"""
from __future__ import annotations

import copy
import hashlib
import re
import os
import time
import uuid
from pathlib import Path

from . import production_worker as pw
from . import worker_results as wr
from .local_json_state import LocalJsonState, LocalStateError, canonical

LEADS = {
    "LEAD-A": "requirements acceptance, evidence and remediation",
    "LEAD-B": "Genesis, Genesis Model and AI runtime",
    "LEAD-C": "Aetherius OS, kernel, AUDF and Tri-Compute",
    "LEAD-D": "Agent Bridge, Aetherius ONE, IDE Workspace, MAT, Ergynth and cross-repository integration",
}
MAX_CHILDREN = 2
DELEGATION_SCHEMA = "aetherius.delegation/v2"
_AUTH_FIELDS = ("worker_id", "task_id", "lead_id", "batch_id", "repository", "base_commit",
                "tool_permissions", "resource_budget", "session_id", "provider", "authorised_paths")
_RECORD_FIELDS = {"schema", "created_at", "lead_id", "lead_role", "parent_task_id",
                  "parent_worker_id", "parent_budget_tokens", "subtask_budget_tokens",
                  "max_children", "depth_limit", "children", "parent_authority",
                  "parent_input_digest", "plan_digest", "status", "claims",
                  "child_output_digests", "child_receipt_digests",
                  "integration_output_digest", "integration_receipt_digest"}
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_TOKEN = re.compile(r"[0-9a-f]{32}")


class DelegationError(ValueError):
    pass


def _digest(value):
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def _paths_overlap(a: list, b: list) -> list:
    return [(p, q) for p in a for q in b
            if p == q or p.startswith(q + "/") or q.startswith(p + "/")]


def _canonical_paths(paths):
    if not isinstance(paths, list) or not paths:
        raise DelegationError("explicit authorised_paths required")
    for p in paths:
        if (not isinstance(p, str) or any(part in ("", ".", "..") for part in p.split("/"))
                or not re.fullmatch(r"[A-Za-z0-9_.@+\-/]+", p)):
            raise DelegationError("noncanonical authorised path")
    if len(set(paths)) != len(paths):
        raise DelegationError("duplicate authorised paths")


def _inside(path, paths):
    return any(path == p or path.startswith(p + "/") for p in paths)


def _normalise(task):
    try:
        return pw.validate_task(task)
    except pw.ProductionWorkerError as exc:
        raise DelegationError(str(exc)) from exc


def _authority(parent):
    if parent.get("lead_id") not in LEADS:
        raise DelegationError("parent task must carry a persistent lead_id A-D")
    if parent.get("parent_task_id") not in (None, "", "PROGRAMME", "PROGRAMME-CONTROL"):
        raise DelegationError("delegation depth limit exceeded: parent itself is a delegated subtask")
    _canonical_paths(parent.get("authorised_paths"))
    return {k: copy.deepcopy(parent[k]) for k in _AUTH_FIELDS}


def _validate_children(authority, children):
    if not isinstance(children, list) or not 1 <= len(children) <= MAX_CHILDREN:
        raise DelegationError(f"a lead may submit 1..{MAX_CHILDREN} specialist subtasks")
    _canonical_paths(authority.get("authorised_paths"))
    budget = authority["resource_budget"]
    for child in children:
        # The stored task itself must be exact normalized worker input.
        if _normalise(child) != child:
            raise DelegationError("noncanonical child assignment")
        for field in ("repository", "base_commit", "provider", "lead_id", "batch_id"):
            if child[field] != authority[field]:
                raise DelegationError(f"child {field} outside parent authority")
        if child["parent_task_id"] != authority["task_id"]:
            raise DelegationError("child parent identity mismatch")
        for field in ("worker_id", "task_id", "session_id"):
            if child[field] == authority[field]:
                raise DelegationError(f"child {field} must differ from parent")
        _canonical_paths(child.get("authorised_paths"))
        if not all(_inside(p, authority["authorised_paths"]) for p in child["authorised_paths"]):
            raise DelegationError("child authorised_paths outside parent authority")
        if not set(child["tool_permissions"]) <= set(authority["tool_permissions"]):
            raise DelegationError("child tool_permissions widen parent authority")
        if child["resource_budget"]["max_attempts"] > budget["max_attempts"]:
            raise DelegationError("child attempt ceiling exceeds parent ceiling")
        if ("timeout_seconds" in budget and
                ("timeout_seconds" not in child["resource_budget"] or
                 child["resource_budget"]["timeout_seconds"] > budget["timeout_seconds"])):
            raise DelegationError("child timeout ceiling exceeds or omits parent ceiling")
    for field in ("task_id", "worker_id", "scope", "session_id"):
        values = [c[field] for c in children]
        if len(values) != len(set(values)):
            raise DelegationError(f"duplicate subtask {field}")
    if len(children) == 2 and _paths_overlap(children[0]["authorised_paths"], children[1]["authorised_paths"]):
        raise DelegationError("conflicting subtask write scopes")
    total = sum(c["resource_budget"]["max_tokens"] for c in children)
    if total > budget["max_tokens"]:
        raise DelegationError("subtask token budgets exceed parent budget")
    return total


def _plan_digest(record):
    return _digest({"schema": DELEGATION_SCHEMA, "parent_authority": record["parent_authority"],
                    "parent_input_digest": record["parent_input_digest"], "children": record["children"]})


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _validate_record(record, parent_task_id):
    if not isinstance(record, dict) or set(record) != _RECORD_FIELDS or record.get("schema") != DELEGATION_SCHEMA:
        raise DelegationError("invalid or legacy delegation state; explicit reconciliation required")
    a = record["parent_authority"]
    try:
        if (not isinstance(a, dict) or set(a) != set(_AUTH_FIELDS) or a["lead_id"] not in LEADS
                or not isinstance(a["tool_permissions"], list)
                or not isinstance(a["resource_budget"], dict)
                or not isinstance(record["created_at"], str) or not record["created_at"]
                or record["parent_task_id"] != parent_task_id or a["task_id"] != parent_task_id
                or record["parent_worker_id"] != a["worker_id"] or record["lead_id"] != a["lead_id"]
                or record["lead_role"] != LEADS[a["lead_id"]]
                or record["max_children"] != MAX_CHILDREN or record["depth_limit"] != 1
                or record["parent_budget_tokens"] != a["resource_budget"]["max_tokens"]
                or not _matches(_DIGEST, record["parent_input_digest"])
                or record["plan_digest"] != _plan_digest(record)):
            raise DelegationError("delegation plan identity or digest mismatch")
        total = _validate_children(a, record["children"])
        if total != record["subtask_budget_tokens"]:
            raise DelegationError("delegation budget mismatch")
        child_ids = {c["task_id"] for c in record["children"]}
        claims, outputs = record["claims"], record["child_output_digests"]
        receipts = record["child_receipt_digests"]
        if (not isinstance(claims, dict) or not isinstance(outputs, dict) or not isinstance(receipts, dict)
                or not set(claims) <= child_ids or not set(outputs) <= child_ids
                or set(receipts) != set(outputs) or set(claims) & set(outputs)
                or not all(_matches(_TOKEN, t) for t in claims.values())
                or not all(_matches(_DIGEST, d) for d in outputs.values())
                or not all(_matches(_DIGEST, d) for d in receipts.values())):
            raise DelegationError("invalid delegation claim/result state")
        status, integration = record["status"], record["integration_output_digest"]
        receipt = record["integration_receipt_digest"]
        if status == "planned":
            valid = not claims and not outputs and integration is None and receipt is None
        elif status == "children_in_progress":
            valid = bool(claims or outputs) and integration is None and receipt is None
        elif status == "completed":
            valid = (not claims and set(outputs) == child_ids and _matches(_DIGEST, integration)
                     and _matches(_DIGEST, receipt))
        else:
            valid = False
        if not valid:
            raise DelegationError("invalid delegation lifecycle")
    except (KeyError, TypeError, LocalStateError) as exc:
        raise DelegationError("invalid delegation state") from exc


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
        if not _matches(pw.ID_RE, parent_task_id):
            raise DelegationError("invalid parent task identity")
        return self.dir / (parent_task_id + ".json")

    def _state(self, parent_task_id):
        path = self._path(parent_task_id)
        def validate(record):
            # Missing file is a first initialization, not an empty stored file.
            if record == {} and not path.exists():
                return
            _validate_record(record, parent_task_id)
        try:
            return LocalJsonState(path, dict, validate)
        except LocalStateError as exc:
            raise DelegationError(str(exc)) from exc

    @staticmethod
    def _mutate(state, operation):
        try:
            return state.mutate(operation)
        except LocalStateError as exc:
            raise DelegationError(str(exc)) from exc

    @staticmethod
    def _require_record(record):
        if not record:
            raise DelegationError("delegation record not found")

    def plan(self, parent_task: dict, subtasks: list) -> dict:
        parent = _normalise(parent_task)
        authority = _authority(parent)
        if not isinstance(subtasks, list) or not 1 <= len(subtasks) <= MAX_CHILDREN:
            raise DelegationError(f"a lead may submit 1..{MAX_CHILDREN} specialist subtasks")
        children = []
        for raw in subtasks:
            if not isinstance(raw, dict):
                raise DelegationError("subtask must be an object")
            child = copy.deepcopy(raw)
            child["parent_task_id"] = parent["task_id"]
            child["lead_id"] = parent["lead_id"]
            child["batch_id"] = parent["batch_id"]
            children.append(_normalise(child))
        total = _validate_children(authority, children)
        record = {
            "schema": DELEGATION_SCHEMA,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "lead_id": parent["lead_id"], "lead_role": LEADS[parent["lead_id"]],
            "parent_task_id": parent["task_id"], "parent_worker_id": parent["worker_id"],
            "parent_authority": authority, "parent_input_digest": pw.input_digest(parent),
            "parent_budget_tokens": authority["resource_budget"]["max_tokens"],
            "subtask_budget_tokens": total, "max_children": MAX_CHILDREN, "depth_limit": 1,
            "children": children, "status": "planned", "claims": {},
            "child_output_digests": {}, "child_receipt_digests": {},
            "integration_output_digest": None, "integration_receipt_digest": None,
        }
        record["plan_digest"] = _plan_digest(record)
        _validate_record(record, parent["task_id"])
        return record

    def _register(self, record):
        pid = record["parent_task_id"]
        _validate_record(record, pid)
        if record["status"] != "planned":
            raise DelegationError("save_plan accepts only a fresh immutable plan")
        def register(stored):
            if stored:
                if stored["plan_digest"] != record["plan_digest"]:
                    raise DelegationError("delegation assignment already exists; refusing replacement")
            else:
                stored.update(copy.deepcopy(record))
            return stored
        return self._mutate(self._state(pid), register)

    def save_plan(self, record: dict, *, parent_task=None) -> Path:
        """Persist a prepared plan only with its exact normalized parent input."""
        if not isinstance(record, dict) or "parent_task_id" not in record or parent_task is None:
            raise DelegationError("save_plan requires the original parent task")
        parent = _normalise(parent_task)
        if (parent["task_id"] != record["parent_task_id"]
                or pw.input_digest(parent) != record.get("parent_input_digest")
                or _authority(parent) != record.get("parent_authority")):
            raise DelegationError("save_plan parent differs from original authority")
        self._register(record)
        return self._path(record["parent_task_id"])

    def delegate(self, parent_task, subtasks) -> dict:
        return self._register(self.plan(parent_task, subtasks))

    def load(self, parent_task_id) -> dict:
        try:
            record = self._state(parent_task_id).read()
        except LocalStateError as exc:
            raise DelegationError(str(exc)) from exc
        self._require_record(record)
        return record

    @staticmethod
    def _check_view(view, task):
        if not isinstance(view, dict):
            raise DelegationError("invalid durable result view")
        for field in ("worker_id", "task_id", "parent_task_id", "batch_id", "repository",
                      "base_commit", "provider", "model"):
            if view.get(field) != task[field]:
                raise DelegationError("durable result " + field + " binding mismatch")
        if view.get("input_digest") != pw.input_digest(task) or not _matches(_DIGEST, view.get("output_digest")):
            raise DelegationError("durable result input/output digest binding mismatch")

    def _bind_task_identity(self, task):
        # WorkerResultStore is keyed globally by task_id. Distinct parents
        # must not dispatch conflicting assignments with that same identity.
        # Reserve before dispatch; a crash can leave a reservation, but an
        # identical assignment alone may resume and reconcile.
        path = self.dir / (".assignment-" + task["task_id"] + ".json")
        expected = {"schema": "aetherius.delegation-assignment/v1",
                    "task_id": task["task_id"], "parent_task_id": task["parent_task_id"],
                    "worker_id": task["worker_id"], "input_digest": pw.input_digest(task)}
        def validate(record):
            if record == {} and not path.exists():
                return
            if (not isinstance(record, dict) or set(record) != set(expected)
                    or record["schema"] != expected["schema"]
                    or not all(_matches(pw.ID_RE, record[k]) for k in
                               ("task_id", "parent_task_id", "worker_id"))
                    or record["task_id"] != task["task_id"]
                    or not _matches(_DIGEST, record["input_digest"])):
                raise DelegationError("invalid or corrupt task assignment reservation")
        try:
            state = LocalJsonState(path, dict, validate)
        except LocalStateError as exc:
            raise DelegationError(str(exc)) from exc
        def bind(record):
            if record and record != expected:
                raise DelegationError("task identity already reserved for another assignment")
            record.update(expected)
        self._mutate(state, bind)

    def _result(self, task):
        path = self.store_dir / "records" / (task["task_id"] + ".json")
        if path.is_symlink():
            raise DelegationError("symlinked result record refused")
        if not path.exists():
            return None
        try:
            view = wr.load_result(self.store_dir, task["task_id"])
        except (ValueError, OSError, KeyError) as exc:
            raise DelegationError("durable result unavailable or corrupt") from exc
        self._check_view(view, task)
        return view

    @staticmethod
    def _finish_child(record, task_id, view):
        prior = record["child_output_digests"].get(task_id)
        receipt = _digest(view)
        if prior is not None and (prior != view["output_digest"]
                or record["child_receipt_digests"].get(task_id) != receipt):
            raise DelegationError("child result or receipt changed after completion")
        # Never downgrade an integrated parent on exact replay.
        if record["status"] != "completed":
            record["child_output_digests"][task_id] = view["output_digest"]
            record["child_receipt_digests"][task_id] = receipt
            record["claims"].pop(task_id, None)
            record["status"] = "children_in_progress"

    def run_child(self, parent_task_id, child_task_id, transport) -> dict:
        if not callable(transport):
            raise DelegationError("transport must be callable")
        state = self._state(parent_task_id)
        def claim(record):
            self._require_record(record)
            child = next((c for c in record["children"] if c["task_id"] == child_task_id), None)
            if child is None:
                raise DelegationError("child task is not part of this delegation")
            prior = self._result(child)
            self._bind_task_identity(child)
            if prior is not None:
                self._finish_child(record, child_task_id, prior)
                return {"view": prior}  # exact recovery; no second transport call
            if record["status"] == "completed" or child_task_id in record["child_output_digests"]:
                raise DelegationError("committed child result missing; refusing redispatch")
            if child_task_id in record["claims"]:
                raise DelegationError("unreconciled child claim; refusing blind redispatch")
            token = uuid.uuid4().hex
            record["claims"][child_task_id] = token
            record["status"] = "children_in_progress"
            return {"child": child, "token": token, "plan_digest": record["plan_digest"]}
        acquired = self._mutate(state, claim)
        if "view" in acquired:
            return dict(acquired["view"], duplicate=True)
        child, token = acquired["child"], acquired["token"]
        # Never hold a local storage lock across an injected transport call.
        # If dispatch/persistence raises, preserve the uncertain claim.
        view = pw.execute_worker_task(self.store_dir, child, transport)
        self._check_view(view, child)
        def finish(record):
            self._require_record(record)
            if record["plan_digest"] != acquired["plan_digest"]:
                raise DelegationError("delegation changed during child run")
            durable = self._result(child)
            if durable is None or durable["output_digest"] != view["output_digest"]:
                raise DelegationError("child result not durably bound")
            if (record["claims"].get(child_task_id) != token and
                    record["child_output_digests"].get(child_task_id) != durable["output_digest"]):
                raise DelegationError("child claim no longer current")
            self._finish_child(record, child_task_id, durable)
            return dict(view)
        return self._mutate(state, finish)

    def integrate(self, parent_task, parent_task_id) -> dict:
        parent = _normalise(parent_task)
        if parent["task_id"] != parent_task_id:
            raise DelegationError("parent task identity does not match delegation record")
        state = self._state(parent_task_id)
        def integrate_record(record):
            self._require_record(record)
            if (pw.input_digest(parent) != record["parent_input_digest"] or
                    _authority(parent) != record["parent_authority"]):
                raise DelegationError("parent task differs from original authority")
            results = []
            changed = []
            for child in record["children"]:
                cid = child["task_id"]
                if cid not in record["child_output_digests"]:
                    raise DelegationError(f"child {cid} has no durable completed result")
                view = self._result(child)
                if (view is None or view["output_digest"] != record["child_output_digests"][cid]
                        or _digest(view) != record["child_receipt_digests"][cid]):
                    raise DelegationError(f"child {cid} durable result/receipt digest changed or missing")
                if view.get("published") is not True or view.get("validation_status") not in wr.PUBLISHABLE_STATUSES:
                    raise DelegationError(f"child {cid} rejected; cannot integrate")
                deliverable = view.get("structured_deliverable")
                if not isinstance(deliverable, dict):
                    raise DelegationError("child deliverable unavailable")
                files = deliverable.get("changed_files", [])
                if not isinstance(files, list):
                    raise DelegationError("invalid child changed_files")
                if files:
                    _canonical_paths(files)
                for f in files:
                    if not _inside(f, child["authorised_paths"]):
                        raise DelegationError("child changed_files outside authority")
                    if _paths_overlap([f], [p for _, p in changed]):
                        raise DelegationError("conflicting child changed_files")
                    changed.append((cid, f))
                results.append(view)
            summary = {
                "parent_task_id": parent_task_id, "lead_id": record["lead_id"],
                "children": [{"task_id": r["task_id"], "worker_id": r["worker_id"],
                              "output_digest": r["output_digest"], "published": r["published"],
                              "summary": r["structured_deliverable"].get("summary")
                              or r["structured_deliverable"].get("deliverable", "")[:300]} for r in results],
                "changed_files": [f for _, f in changed], "child_count": len(results),
                "all_children_published": True, "independent_review_required": True,
                "auto_merge": False,
            }
            raw = {"schema": "aetherius.delegation-integration/v2", "parent_task_id": parent_task_id,
                   "parent_input_digest": record["parent_input_digest"], "plan_digest": record["plan_digest"],
                   "children": [{"task_id": r["task_id"], "output_digest": r["output_digest"],
                                 "receipt_digest": record["child_receipt_digests"][r["task_id"]]}
                                for r in results],
                   "integrated_summary": summary}
            prior = self._result(parent)
            self._bind_task_identity(parent)
            if record["status"] == "completed":
                if (prior is None or prior["output_digest"] != record["integration_output_digest"]
                        or _digest(prior) != record["integration_receipt_digest"]):
                    raise DelegationError("integrated parent durable result missing or changed")
            expected_deliverable = {"kind": "delegated_integration", **summary, "untrusted_model_output": True}
            # Preserve existing worker result idempotency and validate exact
            # persisted receipt; no external execution is performed here.
            try:
                view = wr.go_task_save(
                    self.store_dir, worker_id=parent["worker_id"], task_id=parent_task_id,
                    parent_task_id=parent["parent_task_id"], batch_id=parent["batch_id"],
                    repository=parent["repository"], base_commit=parent["base_commit"],
                    input_digest=record["parent_input_digest"], raw_response=raw,
                    structured_deliverable=expected_deliverable,
                    provider=parent["provider"], model=parent["model"], started_at=record["created_at"],
                    completed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    validation_status="validated",
                    evidence_references=[
                        {"kind": "delegation_plan", "ref": str(self._path(parent_task_id)),
                         "plan_digest": record["plan_digest"]},
                        {"kind": "child_results", "children": raw["children"]},
                        {"kind": "independent_review", "required": True, "auto_merged": False},
                    ],
                    resource_consumption={"children": len(results), "subtask_budget_tokens": record["subtask_budget_tokens"]},
                    retry_state={"attempt": 1, "completed": True},
                )
            except wr.WorkerResultError as exc:
                raise DelegationError("parent integration receipt conflict") from exc
            durable = self._result(parent)
            if (durable is None or durable["output_digest"] != view["output_digest"]
                    or durable.get("published") is not True
                    or durable.get("structured_deliverable") != wr.sanitise(expected_deliverable)[0]):
                raise DelegationError("parent integration result not durably bound")
            record["status"] = "completed"
            record["integration_output_digest"] = view["output_digest"]
            record["integration_receipt_digest"] = _digest(durable)
            return {"delegation": record, "summary": view, "result": summary}
        return self._mutate(state, integrate_record)


def lead_summary() -> list:
    return [{"lead_id": k, "role": v, "max_children": MAX_CHILDREN, "depth_limit": 1}
            for k, v in LEADS.items()]
