"""Stage 63 production worker execution + durable persistence (S60-F008 activation).

Connects an authorised OpenCode Go inference transport to ``go_task_save``.  Every
completed provider response is validated as untrusted output and persisted before a
summary is returned.  The module itself does not perform network I/O: the live
transport is injected by the qualified Pi extension gateway (or by tests), so the
credential stays in the extension/Keychain boundary and is never stored or printed.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from . import worker_results as wr

PROVIDER = "opencode-go"
DEFAULT_MODEL = "glm-5.3-flash"
ROUTING_ORDER = ("glm-5.3-flash", "deepseek-v4.1-flash", "deepseek-v4-pro")
ALLOWED_MODELS = {"glm-5.3-flash", "glm-5.3", "glm-5.3-fast", "deepseek-v4.1-flash", "deepseek-v4-pro"}
ALLOWED_PERMISSIONS = {
    "inference_only", "read_context", "propose_text", "propose_patch",
    "propose_review", "request_tests", "propose_evidence",
    "inspect_repository", "generate_patch", "apply_patch", "run_tests", "request_review",
}
MAX_TEXT = 20_000
MAX_INSTRUCTION = 8_000
MAX_CONTEXT = 20_000
MAX_CRITERIA = 24
MAX_EVIDENCE = 24
MAX_BUDGET_TOKENS = 4096
MAX_ATTEMPTS = 3

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
SCOPE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
SESSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")

# Credential-like material must never be accepted as a deliverable.  Patterns are
# assembled from fragments so repository secret scanning never flags this module.
SECRET_PATTERNS = [
    re.compile("s" + r"k-[A-Za-z0-9_-]{20,}"),
    re.compile("g" + r"hp_[A-Za-z0-9]{20,}"),
    re.compile("git" + r"hub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]


class ProductionWorkerError(ValueError):
    """Invalid production task definition or transport response."""


def authorised_models():
    models = set(ALLOWED_MODELS)
    for key in ("OPENCODE_GO_MODEL", "OPENCODE_GO_ADVANCED_MODEL", "OPENCODE_GO_FLASH_MODEL"):
        value = os.environ.get(key)
        if value:
            models.add(value)
    return models


def _str(name, value, limit, required=True):
    if not isinstance(value, str):
        raise ProductionWorkerError(f"{name} must be a string")
    if len(value) > limit:
        raise ProductionWorkerError(f"{name} exceeds maximum length {limit}")
    value = value.strip()
    if required and not value:
        raise ProductionWorkerError(f"{name} is required")
    return value


def _str_list(name, value, max_items, max_len):
    if not isinstance(value, list) or not value:
        raise ProductionWorkerError(f"{name} must be a non-empty list")
    if len(value) > max_items:
        raise ProductionWorkerError(f"{name} exceeds maximum of {max_items} entries")
    out = []
    for i, item in enumerate(value):
        if not isinstance(item, str) or not item.strip() or len(item) > max_len:
            raise ProductionWorkerError(f"{name}[{i}] must be a non-empty string up to {max_len} characters")
        out.append(item.strip())
    return out


def validate_task(task) -> dict:
    """Normalise and strictly validate one production worker assignment."""
    if not isinstance(task, dict):
        raise ProductionWorkerError("task must be an object")
    required = {
        "worker_id", "task_id", "parent_task_id", "batch_id", "repository",
        "base_commit", "scope", "instruction", "context", "acceptance_criteria",
        "tool_permissions", "resource_budget", "evidence_requirements", "provider",
    }
    allowed = required | {"session_id", "lead_id", "model", "authorised_paths"}
    missing = sorted(required - set(task))
    if missing:
        raise ProductionWorkerError(f"task missing required fields: {missing}")
    unknown = sorted(set(task) - allowed)
    if unknown:
        raise ProductionWorkerError(f"task has unexpected fields: {unknown}")
    out = {
        "worker_id": _str("worker_id", task["worker_id"], 128),
        "task_id": _str("task_id", task["task_id"], 128),
        "parent_task_id": _str("parent_task_id", task["parent_task_id"], 128),
        "batch_id": _str("batch_id", task["batch_id"], 128),
        "repository": _str("repository", task["repository"], 128),
        "base_commit": _str("base_commit", task["base_commit"], 64),
        "scope": _str("scope", task["scope"], 128),
        "instruction": _str("instruction", task["instruction"], MAX_INSTRUCTION),
        "context": _str("context", task["context"], MAX_CONTEXT),
        "acceptance_criteria": _str_list("acceptance_criteria", task["acceptance_criteria"], MAX_CRITERIA, 500),
        "evidence_requirements": _str_list("evidence_requirements", task["evidence_requirements"], MAX_EVIDENCE, 500),
        "provider": _str("provider", task["provider"], 32),
        "model": _str("model", task.get("model") or DEFAULT_MODEL, 128),
    }
    for field in ("worker_id", "task_id", "parent_task_id", "batch_id"):
        if not ID_RE.fullmatch(out[field]):
            raise ProductionWorkerError(f"{field} has invalid characters/format")
    if not REPO_RE.fullmatch(out["repository"]):
        raise ProductionWorkerError("repository must be owner/name")
    if not COMMIT_RE.fullmatch(out["base_commit"]):
        raise ProductionWorkerError("base_commit must be 40 or 64 lowercase hex characters")
    if not SCOPE_RE.fullmatch(out["scope"]) or ".." in out["scope"]:
        raise ProductionWorkerError("scope has invalid characters/format")
    perms = _str_list("tool_permissions", task["tool_permissions"], 12, 64)
    invalid_perms = sorted(set(perms) - ALLOWED_PERMISSIONS)
    if invalid_perms:
        raise ProductionWorkerError(f"unauthorised tool_permissions: {invalid_perms}")
    out["tool_permissions"] = perms
    budget = task["resource_budget"]
    if not isinstance(budget, dict):
        raise ProductionWorkerError("resource_budget must be an object")
    unknown_budget = sorted(set(budget) - {"max_tokens", "max_attempts", "timeout_seconds"})
    if unknown_budget:
        raise ProductionWorkerError(f"resource_budget has unknown keys: {unknown_budget}")
    max_tokens = budget.get("max_tokens")
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or not (1 <= max_tokens <= MAX_BUDGET_TOKENS):
        raise ProductionWorkerError(f"resource_budget.max_tokens must be 1..{MAX_BUDGET_TOKENS}")
    max_attempts = budget.get("max_attempts", 1)
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not (1 <= max_attempts <= MAX_ATTEMPTS):
        raise ProductionWorkerError(f"resource_budget.max_attempts must be 1..{MAX_ATTEMPTS}")
    out["resource_budget"] = {"max_tokens": max_tokens, "max_attempts": max_attempts}
    if "timeout_seconds" in budget:
        timeout = budget["timeout_seconds"]
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not (1 <= timeout <= 300):
            raise ProductionWorkerError("resource_budget.timeout_seconds must be 1..300")
        out["resource_budget"]["timeout_seconds"] = timeout
    if out["provider"] != PROVIDER:
        raise ProductionWorkerError(f"provider must be {PROVIDER}")
    if out["model"] == "auto":
        out["model"] = DEFAULT_MODEL
    if out["model"] not in authorised_models():
        raise ProductionWorkerError(f"model {out['model']!r} is not an authorised OpenCode Go model")
    if "session_id" in task:
        sid = _str("session_id", task["session_id"], 128)
        if not SESSION_RE.fullmatch(sid):
            raise ProductionWorkerError("session_id has invalid characters/format")
        out["session_id"] = sid
    else:
        out["session_id"] = f"stage63-{out['worker_id']}-{out['task_id']}"
    if "lead_id" in task:
        out["lead_id"] = _str("lead_id", task["lead_id"], 128)
        if not ID_RE.fullmatch(out["lead_id"]):
            raise ProductionWorkerError("lead_id has invalid characters/format")
    if "authorised_paths" in task:
        paths = _str_list("authorised_paths", task["authorised_paths"], 32, 200)
        clean = []
        for i, rel in enumerate(paths):
            rel = rel.strip()
            if rel.startswith("/") or "\\" in rel or ".." in rel.split("/") or rel in (".", ""):
                raise ProductionWorkerError(f"authorised_paths[{i}] must be a safe relative path")
            rel = rel.rstrip("/")
            if not rel or not re.fullmatch(r"[A-Za-z0-9_.@+\-/]+", rel):
                raise ProductionWorkerError(f"authorised_paths[{i}] has invalid characters")
            if rel not in clean:
                clean.append(rel)
        out["authorised_paths"] = clean
    return out


def input_digest(task: dict) -> str:
    data = json.dumps(task, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def build_prompt(task: dict) -> str:
    criteria = "\n".join(f"- {c}" for c in task["acceptance_criteria"])
    evidence = "\n".join(f"- {e}" for e in task["evidence_requirements"])
    return (
        "You are a bounded Aetherius ONE production worker. Produce a concrete, "
        "repository-grounded engineering deliverable for the assigned scope. Do not claim "
        "tests were run; mark uncertainty explicitly. Never output credentials or private reasoning.\n\n"
        f"Worker: {task['worker_id']}\nTask: {task['task_id']}\nParent: {task['parent_task_id']}\n"
        f"Repository: {task['repository']} @ {task['base_commit']}\nScope: {task['scope']}\n\n"
        f"Instruction:\n{task['instruction']}\n\nAcceptance criteria:\n{criteria}\n\n"
        f"Evidence requirements:\n{evidence}\n\nAuthorised context:\n{task['context']}"
    )

def _extract_text(response: dict) -> tuple[str, str | None]:
    if isinstance(response.get("text"), str):
        text = response["text"]
        return text.strip(), response.get("model") if isinstance(response.get("model"), str) else None
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return "", response.get("model") if isinstance(response.get("model"), str) else None
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    else:
        text = ""
    model = response.get("model") if isinstance(response.get("model"), str) else None
    return text.strip(), model


def response_diagnostics(task: dict, response) -> dict:
    """Extract protocol diagnostics without returning private reasoning content."""
    if not isinstance(response, dict):
        return {"finish_reason": None, "reasoning_tokens": 0, "completion_tokens": 0,
                "prompt_tokens": 0, "total_tokens": 0, "model": None}
    choices = response.get("choices")
    finish = None
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        finish = choices[0].get("finish_reason")
    usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
    details = usage.get("completion_tokens_details")
    if not isinstance(details, dict):
        details = {}
    reasoning = details.get("reasoning_tokens")
    if not isinstance(reasoning, int) or isinstance(reasoning, bool):
        reasoning = 0
    completion = usage.get("completion_tokens")
    if not isinstance(completion, int) or isinstance(completion, bool):
        completion = 0
    prompt = usage.get("prompt_tokens")
    if not isinstance(prompt, int) or isinstance(prompt, bool):
        prompt = 0
    total = usage.get("total_tokens")
    if not isinstance(total, int) or isinstance(total, bool):
        total = prompt + completion
    model = response.get("model") if isinstance(response.get("model"), str) else None
    return {"finish_reason": finish, "reasoning_tokens": reasoning, "completion_tokens": completion,
            "prompt_tokens": prompt, "total_tokens": total, "model": model}


def validate_response(task: dict, response) -> tuple[bool, list[str], str]:
    """Treat provider output as untrusted; return (valid, reasons, sanitised text)."""
    reasons = []
    if not isinstance(response, dict):
        return False, ["response must be an object"], ""
    status = response.get("http_status", response.get("status"))
    if not isinstance(status, int) or isinstance(status, bool) or not (200 <= status < 300):
        reasons.append(f"provider HTTP status {status!r} is not success")
    if response.get("error"):
        reasons.append("provider response contains an error")
    text, model = _extract_text(response)
    if model is not None and model != task["model"]:
        reasons.append(f"provider model {model!r} does not match assigned model {task['model']!r}")
    diag = response_diagnostics(task, response)
    exhausted = diag["finish_reason"] == "length" and diag["reasoning_tokens"] >= diag["completion_tokens"] > 0
    if not text:
        if exhausted:
            reasons.append("response deliverable is empty (reasoning_tokens_exhausted finish_reason=length)")
        else:
            reasons.append("response deliverable is empty")
    if len(text) > MAX_TEXT:
        reasons.append(f"response deliverable exceeds {MAX_TEXT} characters")
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            reasons.append("response deliverable contains credential-like material")
            break
    return (not reasons), reasons, text

def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def execute_worker_task(store_dir, task, transport, *, started_at=None, completed_at=None) -> dict:
    """Run one production task, persist immediately via go_task_save, then return summary."""
    if not callable(transport):
        raise ProductionWorkerError("inference transport must be callable")
    norm = validate_task(task)
    digest_in = input_digest(norm)
    prompt = build_prompt(norm)
    started = time.time() if started_at is None else float(started_at)
    try:
        response = transport(prompt, norm)
    except Exception as e:
        response = {"http_status": 0, "error": f"transport failure: {str(e)[:300]}", "provider": norm["provider"]}
    completed = time.time() if completed_at is None else float(completed_at)
    valid, reasons, text = validate_response(norm, response)
    diag = response_diagnostics(norm, response)
    elapsed_ms = max(0, int((completed - started) * 1000))

    deliverable = {
        "kind": "engineering_proposal",
        "task_id": norm["task_id"],
        "scope": norm["scope"],
        "repository": norm["repository"],
        "base_commit": norm["base_commit"],
        "deliverable": text,
        "untrusted_model_output": True,
        "acceptance_criteria_considered": norm["acceptance_criteria"],
    }
    usage = response.get("usage") if isinstance(response, dict) and isinstance(response.get("usage"), dict) else {}
    evidence = [
        {
            "kind": "provider_task",
            "provider": norm["provider"],
            "model": norm["model"],
            "session_id": norm["session_id"],
            "http_status": response.get("http_status", response.get("status")) if isinstance(response, dict) else None,
            "response_id": response.get("id") if isinstance(response, dict) else None,
            "finish_reason": diag["finish_reason"],
            "reasoning_tokens": diag["reasoning_tokens"],
            "completion_tokens": diag["completion_tokens"],
            "total_tokens": diag["total_tokens"],
        },
        {"kind": "acceptance_criteria_snapshot", "criteria": norm["acceptance_criteria"]},
    ]
    if not valid:
        evidence.append({"kind": "rejection_reasons", "reasons": reasons[:10]})
    # Mandatory persistence: go_task_save writes atomically (or raises) before return.
    view = wr.go_task_save(
        store_dir,
        worker_id=norm["worker_id"],
        task_id=norm["task_id"],
        parent_task_id=norm["parent_task_id"],
        batch_id=norm["batch_id"],
        repository=norm["repository"],
        base_commit=norm["base_commit"],
        input_digest=digest_in,
        raw_response=response,
        structured_deliverable=deliverable,
        provider=norm["provider"],
        model=norm["model"],
        started_at=_iso(started),
        completed_at=_iso(completed),
        validation_status="validated" if valid else "rejected_output",
        evidence_references=evidence,
        resource_consumption={"provider_usage": usage, "max_tokens": norm["resource_budget"]["max_tokens"],
                              "elapsed_ms": elapsed_ms, "total_tokens": diag["total_tokens"],
                              "reasoning_tokens": diag["reasoning_tokens"]},
        retry_state={"attempt": 1, "max_attempts": norm["resource_budget"]["max_attempts"], "valid": valid},
    )
    view = dict(view)
    view["validation"] = {"valid": valid, "reasons": reasons}
    view["persisted_immediately"] = True
    return view


def run_replenished_batch(store_dir, tasks, transport, concurrency: int = 4) -> dict:
    """Bounded async queue: each completed task persists and releases its slot for the next.

    This is the in-process automatic replenishment primitive; no worker waits for an
    unrelated slow worker before another eligible task starts.
    """
    if not isinstance(tasks, list) or not tasks:
        raise ProductionWorkerError("tasks must be a non-empty list")
    if not isinstance(concurrency, int) or isinstance(concurrency, bool) or not (1 <= concurrency <= 8):
        raise ProductionWorkerError("concurrency must be 1..8")
    normalised = [validate_task(t) for t in tasks]
    lock = threading.Lock()
    active = 0
    peak = 0
    results = []
    errors = []

    def run_one(item):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            return execute_worker_task(store_dir, item, transport)
        finally:
            with lock:
                active -= 1
                # completing result persisted in execute_worker_task; slot released

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(run_one, t): t["task_id"] for t in normalised}
        for fut in concurrent.futures.as_completed(futures):
            rid = futures[fut]
            try:
                results.append(fut.result())
            except Exception as e:
                errors.append({"task_id": rid, "error": str(e)[:300]})
    results.sort(key=lambda r: r["task_id"])
    return {
        "schema": "aetherius.production-worker-batch/v1",
        "batch_id": normalised[0]["batch_id"],
        "tasks_submitted": len(normalised),
        "tasks_persisted": len(results),
        "errors": errors,
        "peak_concurrency": peak,
        "results": results,
    }



def run_structured_task_with_fallback(store_dir, task, transports, *, max_attempts=None) -> dict:
    """Run a structured task; on rejected output route to an eligible alternative model.

    Attempt 1 uses the task's assigned model and task_id.  Retries are persisted as
    child task ids `<task_id>-retry<n>` with parent_task_id=`<task_id>` so durable
    duplicate detection is never bypassed.  No fallback occurs when budget is exhausted.
    """
    if not isinstance(task, dict):
        raise ProductionWorkerError("task must be an object")
    norm = validate_task(task)
    budget_attempts = norm["resource_budget"]["max_attempts"]
    limit = budget_attempts if max_attempts is None else max_attempts
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ProductionWorkerError("max_attempts must be a positive integer")
    models = [norm["model"]]
    for m in ROUTING_ORDER:
        if m not in models and m in authorised_models():
            models.append(m)
    for m in sorted(authorised_models()):
        if m not in models:
            models.append(m)
    candidates = models[:min(limit, len(models))]
    attempts = []
    final_summary = None
    for index, model in enumerate(candidates):
        attempt_task = dict(norm)
        attempt_task["model"] = model
        if index > 0:
            attempt_task["task_id"] = f"{norm['task_id']}-retry{index}"
            attempt_task["parent_task_id"] = norm["task_id"]
            attempt_task["session_id"] = f"{norm['session_id']}-r{index}"
        transport = transports.get(model) if isinstance(transports, dict) else transports
        if not callable(transport):
            attempts.append({"attempt": index + 1, "model": model, "task_id": attempt_task["task_id"],
                             "skipped": "no transport for model"})
            continue
        view = execute_worker_task(store_dir, attempt_task, transport)
        attempts.append({"attempt": index + 1, "model": model, "task_id": view["task_id"],
                         "output_digest": view["output_digest"], "valid": view["validation"]["valid"],
                         "reasons": view["validation"]["reasons"], "published": view["published"]})
        final_summary = view
        if view["validation"]["valid"]:
            break
    if final_summary is None:
        raise ProductionWorkerError("no eligible model transport available")
    return {"task_id": norm["task_id"], "valid": bool(final_summary["validation"]["valid"]),
            "final_task_id": final_summary["task_id"], "final_model": final_summary["model"],
            "attempts_used": len([a for a in attempts if not a.get("skipped")]),
            "attempts": attempts, "summary": final_summary}


def _parse_iso(ts):
    if not isinstance(ts, str):
        return None
    try:
        import datetime
        return datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
    except Exception:
        return None


def productivity_metrics(store_dir) -> dict:
    """Actual valid deliverables per token and per execution-time unit, by model."""
    records = wr.recover_completed(store_dir)
    totals = {"records": len(records), "validated_published": 0, "rejected_withheld": 0,
              "total_tokens": 0, "total_seconds": 0.0}
    by_model = {}
    for r in records:
        model = r.get("model") or "unknown"
        m = by_model.setdefault(model, {"records": 0, "validated_published": 0, "rejected_withheld": 0,
                                        "total_tokens": 0, "total_seconds": 0.0})
        m["records"] += 1
        totals["records"] = totals["records"]
        rc = r.get("resource_consumption") or {}
        usage = rc.get("provider_usage") if isinstance(rc.get("provider_usage"), dict) else {}
        toks = usage.get("total_tokens")
        if not isinstance(toks, int) or isinstance(toks, bool):
            toks = rc.get("total_tokens") if isinstance(rc.get("total_tokens"), int) and not isinstance(rc.get("total_tokens"), bool) else 0
        elapsed = rc.get("elapsed_ms")
        seconds = elapsed / 1000.0 if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) else None
        if seconds is None:
            a, b = _parse_iso(r.get("started_at")), _parse_iso(r.get("completed_at"))
            seconds = max(0.0, b - a) if a is not None and b is not None else 0.0
        m["total_tokens"] += toks
        m["total_seconds"] += seconds
        totals["total_tokens"] += toks
        totals["total_seconds"] += seconds
        if r.get("published") and r.get("validation_status") in wr.PUBLISHABLE_STATUSES:
            m["validated_published"] += 1
            totals["validated_published"] += 1
        else:
            m["rejected_withheld"] += 1
            totals["rejected_withheld"] += 1
    def enrich(d):
        rec = d["records"]
        d["valid_rate"] = round(d["validated_published"] / rec, 4) if rec else 0.0
        d["valid_per_1k_tokens"] = round(d["validated_published"] * 1000.0 / d["total_tokens"], 4) if d["total_tokens"] else 0.0
        d["total_seconds"] = round(d["total_seconds"], 3)
        d["validated_per_minute"] = round(d["validated_published"] * 60.0 / d["total_seconds"], 4) if d["total_seconds"] else 0.0
        return d
    enrich(totals)
    for m in by_model.values():
        enrich(m)
    return {"schema": "aetherius.production-worker-productivity/v1", "store_dir": str(store_dir),
            "totals": totals, "by_model": by_model}

def recover(store_dir) -> dict:
    """Fresh-process recovery view of all durably persisted production results."""
    items = wr.recover_completed(store_dir)
    return {
        "schema": "aetherius.production-worker-recovery/v1",
        "store_dir": str(store_dir),
        "recovered_count": len(items),
        "results": items,
    }


def save_response_payload(store_dir, payload: dict) -> dict:
    """Persist an already-obtained live provider response (used by the extension bridge)."""
    if not isinstance(payload, dict):
        raise ProductionWorkerError("payload must be an object")
    task = payload.get("task")
    response = payload.get("response")
    started = payload.get("started_at_epoch")
    completed = payload.get("completed_at_epoch")
    return execute_worker_task(store_dir, task, lambda _p, _t: response,
                               started_at=started, completed_at=completed)
