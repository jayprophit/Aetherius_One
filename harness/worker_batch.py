"""Validated, injection-safe worker batch planning (Stage 62, S60-F002/F003).

GitHub Actions ``workflow_dispatch`` inputs are attacker-controlled strings when the
workflow is reachable by untrusted users.  They must never be interpolated into shell
script text.  This module validates dispatch inputs against strict allowlists and
emits a matrix of *distinct* tasks (scope + task identity).  The workflow consumes
it through environment variables only.

Pure standard library; importable on the iPad runtime and on clean runners.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

MAX_WORKERS = 8
ALLOWED_WORKERS = (1, 2, 4, 8)
MAX_BATCH_ID = 64
MAX_TASK_ID = 64
MAX_SCOPE = 128
MAX_MANIFEST = 8192

BATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# A unittest target inside harness.tests only.  Identifiers and dots only: no
# whitespace, quotes, "$", backticks, semicolons, pipes, ampersands, slashes,
# leading dashes or path traversal.
SCOPE_RE = re.compile(r"^harness\.tests\.test_[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+){0,2}$")


class InputValidationError(ValueError):
    """Raised when a dispatch input or manifest fails a strict allowlist."""


def _bounded_str(name: str, value, limit: int, required: bool = True) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise InputValidationError(f"{name} must be a string")
    if len(value) > limit:
        raise InputValidationError(f"{name} exceeds maximum length {limit}")
    value = value.strip()
    if required and not value:
        raise InputValidationError(f"{name} is required")
    return value


def validate_batch_id(batch_id) -> str:
    s = _bounded_str("batch_id", batch_id, MAX_BATCH_ID)
    if not BATCH_ID_RE.fullmatch(s):
        raise InputValidationError("batch_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    return s


def validate_task_id(task_id) -> str:
    s = _bounded_str("task_id", task_id, MAX_TASK_ID)
    if not TASK_ID_RE.fullmatch(s):
        raise InputValidationError("task_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    return s


def validate_scope(scope) -> str:
    s = _bounded_str("scope", scope, MAX_SCOPE)
    if not SCOPE_RE.fullmatch(s):
        raise InputValidationError(
            "scope must be an allowlisted harness.tests.test_* unittest target (identifiers/dots only)"
        )
    return s


def validate_workers(workers) -> int:
    s = _bounded_str("workers", "" if workers is None else str(workers), 2)
    if not re.fullmatch(r"[0-9]+", s):
        raise InputValidationError("workers must be one of 1, 2, 4 or 8")
    n = int(s)
    if n not in ALLOWED_WORKERS:
        raise InputValidationError("workers must be one of 1, 2, 4 or 8")
    return n


def _parse_manifest(manifest) -> list:
    if manifest is None:
        return []
    if not isinstance(manifest, str):
        raise InputValidationError("manifest must be a JSON string")
    if len(manifest) > MAX_MANIFEST:
        raise InputValidationError(f"manifest exceeds maximum length {MAX_MANIFEST}")
    text = manifest.strip()
    if not text:
        return []
    try:
        # Reject duplicate object keys rather than silently keeping the last value.
        def no_dups(pairs):
            out = {}
            for k, v in pairs:
                if k in out:
                    raise InputValidationError(f"manifest object has duplicate key {k!r}")
                out[k] = v
            return out
        data = json.loads(text, object_pairs_hook=no_dups)
    except InputValidationError:
        raise
    except Exception as e:
        raise InputValidationError(f"manifest is not valid JSON: {e}")
    if not isinstance(data, list):
        raise InputValidationError("manifest must be a JSON array of task objects")
    if not (1 <= len(data) <= MAX_WORKERS):
        raise InputValidationError(f"manifest must contain 1..{MAX_WORKERS} tasks")
    tasks = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise InputValidationError(f"manifest[{index}] must be an object")
        extra = set(item) - {"task_id", "scope"}
        if extra:
            raise InputValidationError(f"manifest[{index}] has unexpected keys: {sorted(extra)}")
        tasks.append({
            "task_id": validate_task_id(item.get("task_id")),
            "scope": validate_scope(item.get("scope")),
        })
    return tasks


def plan_batch(workers, batch_id, scope="", manifest="") -> dict:
    """Validate dispatch inputs and return a deterministic distinct-task plan.

    * ``manifest`` (optional JSON array) assigns one unique task_id and scope per
      matrix entry.  Its length must equal ``workers`` and neither field may repeat.
    * Without a manifest, only a single worker is permitted with the legacy
      ``scope`` input; requesting multiple workers with one scope is rejected so
      duplicate workloads cannot be dispatched.
    """
    batch = validate_batch_id(batch_id)
    n = validate_workers(workers)
    tasks = _parse_manifest(manifest)
    if tasks:
        if len(tasks) != n:
            raise InputValidationError("manifest task count must equal workers")
    else:
        if n != 1:
            raise InputValidationError("workers > 1 requires a manifest of distinct task scopes")
        tasks = [{"task_id": f"{batch}-T-1", "scope": validate_scope(scope)}]
    task_ids = [t["task_id"] for t in tasks]
    scopes = [t["scope"] for t in tasks]
    if len(set(task_ids)) != len(task_ids):
        raise InputValidationError("manifest contains duplicate task_id assignments")
    if len(set(scopes)) != len(scopes):
        raise InputValidationError("manifest contains duplicate scope assignments (duplicate workloads rejected)")
    matrix = []
    for i, t in enumerate(tasks, 1):
        matrix.append({
            "worker": i,
            "worker_index": str(i),
            "worker_id": f"W-{i}",
            "task_id": t["task_id"],
            "scope": t["scope"],
        })
    return {"batch_id": batch, "workers": n, "tasks": matrix}


def matrix_output(plan: dict) -> str:
    """Single-line JSON suitable for the GITHUB_OUTPUT ``matrix=`` key."""
    value = json.dumps({"include": plan["tasks"]}, separators=(",", ":"), sort_keys=True)
    if "\n" in value or "\r" in value:
        raise InputValidationError("internal error: generated matrix contains a line break")
    return value


def _github_output_path() -> Path:
    raw = os.environ.get("GITHUB_OUTPUT", "")
    if not raw:
        raise InputValidationError("GITHUB_OUTPUT is not set")
    return Path(raw)


def cmd_plan() -> int:
    try:
        plan = plan_batch(
            os.environ.get("WORKERS", ""),
            os.environ.get("BATCH_ID", ""),
            os.environ.get("SCOPE", ""),
            os.environ.get("MANIFEST", ""),
        )
    except InputValidationError as e:
        print(f"::error::invalid worker batch input: {e}", file=sys.stderr)
        return 2
    out = _github_output_path()
    with out.open("a", encoding="utf-8") as fh:
        fh.write("matrix=" + matrix_output(plan) + "\n")
        fh.write("workers=" + str(plan["workers"]) + "\n")
        fh.write("batch_id=" + plan["batch_id"] + "\n")
    print(f"validated worker batch {plan['batch_id']}: {plan['workers']} distinct task(s)")
    return 0


def cmd_check_worker() -> int:
    try:
        task = validate_task_id(os.environ.get("TASK_ID", ""))
        scope = validate_scope(os.environ.get("SCOPE", ""))
        batch = validate_batch_id(os.environ.get("BATCH_ID", ""))
        worker = _bounded_str("WORKER_ID", os.environ.get("WORKER_ID", ""), 16)
        if not re.fullmatch(r"W-[1-8]", worker):
            raise InputValidationError("WORKER_ID must match W-[1-8]")
    except InputValidationError as e:
        print(f"::error::invalid worker assignment: {e}", file=sys.stderr)
        return 2
    print(f"worker {worker} batch={batch} task={task} scope={scope}")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["plan"]:
        return cmd_plan()
    if argv == ["check-worker"]:
        return cmd_check_worker()
    print("usage: python3 -m harness.worker_batch plan|check-worker", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
