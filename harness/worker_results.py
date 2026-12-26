"""Durable worker result persistence (Stage 62, S60-F008 / go_task_save).

``go_task_save`` is a small, dependency-free persistence component for completed
worker responses.  It:

* writes the sanitised raw response to a restricted (0700 dir / 0600 file) area,
  then atomically publishes a structured record (temp file + fsync + rename);
* records the full provenance required by the programme: worker/task/parent/batch
  identities, repository/base commit, digests, provider/model, timestamps,
  deliverable, validation status, evidence references, resource consumption and
  retry state;
* redacts credentials/authorisation material and drops private provider reasoning
  before anything reaches disk;
* exposes only validated, sanitised deliverables through its public views;
* is idempotent for identical retries, rejects conflicting duplicates, verifies
  output digests and recovers completed results from a fresh process/session.

Pure standard library.  No network or subprocess use.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

SCHEMA = "aetherius.worker-task-result/v1"
RAW_SCHEMA = "aetherius.worker-task-raw/v1"
PUBLISHABLE_STATUSES = {"validated", "accepted"}
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")

# Keys whose values are never persisted (private provider reasoning or credential headers).
DROP_KEYS = {
    "reasoning", "reasoning_content", "reasoning_signature", "thinking",
    "thinking_signature", "chain_of_thought", "internal_thoughts", "private_reasoning",
    "authorization", "proxy-authorization", "proxy_authorization", "cookie", "set-cookie",
    "api_key", "apikey", "api-key", "access_token", "refresh_token", "password", "secret",
}

SECRET_PATTERNS = [
    re.compile(r"(?i)\b(?:authorization|proxy-authorization)\s*[:=]\s*(?:bearer\s+|basic\s+)?[^\s,;\"']+"),
    re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|token)\s*[:=]\s*[^\s,;\"']+"),
]
REDACTED = "[REDACTED]"


class WorkerResultError(ValueError):
    """Invalid worker result input or on-disk record."""


class TaskResultConflict(WorkerResultError):
    """A completed result for this task already exists with different content."""


def _canonical(obj) -> bytes:
    if isinstance(obj, (bytes, bytearray)):
        return bytes(obj)
    if isinstance(obj, str):
        return obj.encode("utf-8")
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _redact_text(text: str) -> tuple[str, int]:
    count = 0
    for pat in SECRET_PATTERNS:
        text, n = pat.subn(REDACTED, text)
        count += n
    return text, count


def sanitise(value, _depth: int = 0):
    """Recursively drop private reasoning/credential keys and redact secret values.

    Returns ``(sanitised_value, redaction_count)``.
    """
    if _depth > 32:
        raise WorkerResultError("response nesting too deep")
    if isinstance(value, dict):
        out, redactions = {}, 0
        for k, v in value.items():
            ks = str(k)
            if ks.lower() in DROP_KEYS:
                redactions += 1
                continue
            if ks.lower() in ("headers", "request_headers", "response_headers") and isinstance(v, dict):
                # Drop sensitive header entries but keep harmless metadata.
                hv, hr = {}, 0
                for hk, hval in v.items():
                    if str(hk).lower() in DROP_KEYS or str(hk).lower() in ("x-api-key", "x-auth-token"):
                        hr += 1
                    else:
                        q, r = sanitise(hval, _depth + 1)
                        hv[str(hk)] = q
                        hr += r
                out[ks] = hv
                redactions += hr
                continue
            sv, r = sanitise(v, _depth + 1)
            out[ks] = sv
            redactions += r
        return out, redactions
    if isinstance(value, (list, tuple)):
        out, redactions = [], 0
        for item in value:
            sv, r = sanitise(item, _depth + 1)
            out.append(sv)
            redactions += r
        return out, redactions
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, (bytes, bytearray)):
        try:
            text, r = _redact_text(bytes(value).decode("utf-8"))
            return text, r
        except UnicodeDecodeError:
            return "[BINARY REDACTED]", 1
    if value is None or isinstance(value, (bool, int, float)):
        return value, 0
    return str(value), 0


def _require_id(name, value, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or not SAFE_ID_RE.fullmatch(value):
        raise WorkerResultError(f"{name} must match ^[A-Za-z0-9][A-Za-z0-9._-]{{0,127}}$")
    return value


def _require_str(name, value, limit=512):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise WorkerResultError(f"{name} must be a non-empty string up to {limit} characters")
    return value.strip()


def _require_digest(name, value):
    if not isinstance(value, str) or not DIGEST_RE.fullmatch(value):
        raise WorkerResultError(f"{name} must be a sha256:<64 lowercase hex> digest")
    return value


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        try:
            dfd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass  # directory fsync unsupported on some mobile filesystems
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _store_dirs(store_dir):
    root = Path(store_dir)
    records = root / "records"
    raw = root / "raw"
    for d in (root, records, raw):
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    return root, records, raw


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        raise WorkerResultError(f"cannot read stored worker result {path.name}: {e}")


def public_view(record: dict) -> dict:
    """Return the externally publishable summary: no raw response, no unvalidated deliverable."""
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        raise WorkerResultError("not a worker result record")
    out = {
        "schema": record["schema"],
        "worker_id": record["worker_id"],
        "task_id": record["task_id"],
        "parent_task_id": record.get("parent_task_id"),
        "batch_id": record["batch_id"],
        "repository": record["repository"],
        "base_commit": record["base_commit"],
        "input_digest": record["input_digest"],
        "output_digest": record["output_digest"],
        "provider": record["provider"],
        "model": record["model"],
        "started_at": record["started_at"],
        "completed_at": record["completed_at"],
        "validation_status": record["validation_status"],
        "evidence_references": record.get("evidence_references", []),
        "resource_consumption": record.get("resource_consumption", {}),
        "retry_state": record.get("retry_state", {}),
        "raw_response_ref": record.get("raw_response_ref"),
        "raw_response_sha256": record.get("raw_response_sha256"),
        "published": bool(record.get("published")),
        "redactions": record.get("redactions", 0),
        "saved_at": record.get("saved_at"),
    }
    if record.get("published"):
        out["structured_deliverable"] = record.get("structured_deliverable")
    else:
        out["withheld_reason"] = "deliverable withheld: validation status is not publishable"
    return out


def go_task_save(
    store_dir,
    *,
    worker_id,
    task_id,
    batch_id,
    repository,
    base_commit,
    input_digest,
    raw_response,
    provider,
    model,
    started_at,
    completed_at,
    validation_status="validated",
    parent_task_id=None,
    structured_deliverable=None,
    output_digest=None,
    evidence_references=None,
    resource_consumption=None,
    retry_state=None,
) -> dict:
    """Persist a completed worker response immediately and atomically.

    Returns a public summary dict.  Identical retries return the existing record with
    ``duplicate=True`` (no second write).  A different result for the same task_id
    raises :class:`TaskResultConflict`.
    """
    worker_id = _require_id("worker_id", worker_id)
    task_id = _require_id("task_id", task_id)
    parent_task_id = _require_id("parent_task_id", parent_task_id, allow_none=True)
    batch_id = _require_id("batch_id", batch_id)
    repository = _require_str("repository", repository)
    base_commit = _require_str("base_commit", base_commit, 64)
    if not COMMIT_RE.fullmatch(base_commit):
        raise WorkerResultError("base_commit must be a 40- or 64-character lowercase hex commit")
    input_digest = _require_digest("input_digest", input_digest)
    provider = _require_str("provider", provider, 128)
    model = _require_str("model", model, 128)
    started_at = _require_str("started_at", started_at, 64)
    completed_at = _require_str("completed_at", completed_at, 64)
    validation_status = _require_str("validation_status", validation_status, 32)
    if not re.fullmatch(r"[a-z_]+", validation_status):
        raise WorkerResultError("validation_status must be a lowercase status token")
    if output_digest is not None:
        output_digest = _require_digest("output_digest", output_digest)

    sanitised_raw, redactions = sanitise(raw_response)
    raw_bytes = _canonical(sanitised_raw)
    computed_output_digest = _sha256_hex(raw_bytes)
    if output_digest is not None and output_digest != computed_output_digest:
        raise WorkerResultError("output_digest does not match the sanitised raw response digest")
    output_digest = computed_output_digest

    deliverable_source = sanitised_raw if structured_deliverable is None else structured_deliverable
    sanitised_deliverable, more_redactions = sanitise(deliverable_source)
    redactions += more_redactions
    publishable = validation_status in PUBLISHABLE_STATUSES
    evidence = sanitise(evidence_references or [])[0]
    resources = sanitise(resource_consumption or {})[0]
    retries = sanitise(retry_state or {})[0]
    if not isinstance(evidence, list):
        raise WorkerResultError("evidence_references must be a list")
    if not isinstance(resources, dict):
        raise WorkerResultError("resource_consumption must be an object")
    if not isinstance(retries, dict):
        raise WorkerResultError("retry_state must be an object")

    root, records_dir, raw_dir = _store_dirs(store_dir)
    record_path = records_dir / (task_id + ".json")
    raw_path = raw_dir / (task_id + ".json")

    if record_path.exists():
        existing = _load_json(record_path)
        if not isinstance(existing, dict) or existing.get("schema") != SCHEMA:
            raise WorkerResultError("existing record is malformed")
        if existing.get("input_digest") == input_digest and existing.get("output_digest") == output_digest:
            view = public_view(existing)
            view["duplicate"] = True
            return view
        raise TaskResultConflict(
            f"task {task_id} already has a completed result with different digests; refusing to overwrite"
        )

    raw_doc = {
        "schema": RAW_SCHEMA,
        "worker_id": worker_id,
        "task_id": task_id,
        "input_digest": input_digest,
        "output_digest": output_digest,
        "raw_response": sanitised_raw,
        "redactions": redactions,
    }
    raw_doc_bytes = _canonical(raw_doc)
    raw_sha = _sha256_hex(raw_doc_bytes)

    record = {
        "schema": SCHEMA,
        "worker_id": worker_id,
        "task_id": task_id,
        "parent_task_id": parent_task_id,
        "batch_id": batch_id,
        "repository": repository,
        "base_commit": base_commit,
        "input_digest": input_digest,
        "output_digest": output_digest,
        "provider": provider,
        "model": model,
        "started_at": started_at,
        "completed_at": completed_at,
        "validation_status": validation_status,
        "published": publishable,
        "evidence_references": evidence,
        "resource_consumption": resources,
        "retry_state": retries,
        "raw_response_ref": f"raw/{task_id}.json",
        "raw_response_sha256": raw_sha,
        "redactions": redactions,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if publishable:
        record["structured_deliverable"] = sanitised_deliverable

    # Raw first (restricted), then atomic record publication.  A crash between the
    # two leaves no visible completed record; a retry will rewrite both safely.
    _atomic_write(raw_path, raw_doc_bytes)
    _atomic_write(record_path, (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    view = public_view(record)
    view["duplicate"] = False
    return view


def load_result(store_dir, task_id, verify_raw=True) -> dict:
    """Load and verify one completed worker result as a public view."""
    task_id = _require_id("task_id", task_id)
    root = Path(store_dir)
    record_path = root / "records" / (task_id + ".json")
    if not record_path.is_file():
        raise WorkerResultError(f"no completed worker result recorded for task {task_id}")
    record = _load_json(record_path)
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        raise WorkerResultError("stored record is malformed")
    if record.get("task_id") != task_id:
        raise WorkerResultError("stored record task_id mismatch")
    if verify_raw:
        raw_ref = record.get("raw_response_ref")
        if not isinstance(raw_ref, str) or not raw_ref.startswith("raw/") or ".." in raw_ref:
            raise WorkerResultError("stored raw_response_ref is invalid")
        raw_path = root / raw_ref
        if not raw_path.is_file():
            raise WorkerResultError("stored raw response is missing")
        if _sha256_hex(raw_path.read_bytes()) != record.get("raw_response_sha256"):
            raise WorkerResultError("stored raw response digest mismatch (tampered or corrupt)")
    return public_view(record)


def list_results(store_dir) -> list:
    """List all completed public result summaries, ordered by completion time then task id."""
    root = Path(store_dir)
    records_dir = root / "records"
    if not records_dir.is_dir():
        return []
    out = []
    for p in sorted(records_dir.glob("*.json")):
        out.append(load_result(store_dir, p.stem))
    out.sort(key=lambda r: (r.get("completed_at", ""), r["task_id"]))
    return out


def recover_completed(store_dir) -> list:
    """Recovery entry point for a fresh session/process: all durably completed results."""
    return list_results(store_dir)
