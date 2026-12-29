"""Local parent-observed unittest process receipts.

No independent reviewer or hostile-filesystem isolation is implied. Receipts
bind observed child exit/counters and the declared source scope to local task
identity. Only the trusted local coordinator constructs these receipts.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from .local_json_state import canonical

SCHEMA = "aetherius.local-unittest-process-receipt/v1"
HEX = re.compile(r"[0-9a-f]{64}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
NODE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,255}")
COUNTERS = ("total", "successful", "failed", "errors", "skipped", "expected_failures", "unexpected_successes")
MAX_FILES = 4096
MAX_SCOPE_BYTES = 64 * 1024 * 1024
MAX_CHILD_IDS = 512
METRIC_KEYS = set(COUNTERS) | {"started_ids_sha256", "successful_ids_sha256", "identity_valid"}
RECEIPT_KEYS = {"schema", "task_id", "worker_id", "input_digest", "target", "scope_before_sha256",
                "scope_after_sha256", "process_returncode", "metrics", "process_error", "passed",
                "receipt_digest"}


class ProcessEvidenceError(ValueError):
    pass


def _hash(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def safe_target(target):
    return (isinstance(target, str) and len(target) <= 240 and target.endswith(".py")
            and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p)
                    for p in target[:-3].split("/")))


def scope_snapshot(root, paths):
    """Hash a bounded manifest of the declared local paths; no file content exported."""
    root = Path(root).resolve()
    files = set()
    for rel in paths:
        if (not isinstance(rel, str) or any(p in ("", ".", "..") for p in rel.split("/"))
                or "\\" in rel):
            raise ProcessEvidenceError("invalid test evidence scope")
        path = root / rel
        if path.resolve() != path:
            raise ProcessEvidenceError("symlinked test evidence scope")
        if path.is_file():
            files.add(path)
        elif path.is_dir():
            for directory, dirs, names in os.walk(path):
                # Bytecode is not source; the credential-stripped child also
                # suppresses bytecode generation. All other regular files count.
                dirs[:] = sorted(d for d in dirs if d != "__pycache__")
                for name in dirs + names:
                    candidate = Path(directory) / name
                    if candidate.is_symlink():
                        raise ProcessEvidenceError("symlinked scoped evidence file")
                for name in names:
                    files.add(Path(directory) / name)
                    if len(files) > MAX_FILES:
                        raise ProcessEvidenceError("test evidence scope exceeds file bound")
        else:
            raise ProcessEvidenceError("missing test evidence scope")
        if len(files) > MAX_FILES:
            raise ProcessEvidenceError("test evidence scope exceeds file bound")
    total = 0
    manifest = []
    for path in sorted(files):
        if not path.is_file() or path.resolve() != path:
            raise ProcessEvidenceError("nonregular scoped evidence file")
        size = path.stat().st_size
        if size > MAX_SCOPE_BYTES - total:
            raise ProcessEvidenceError("test evidence scope exceeds byte bound")
        with open(path, "rb") as fh:
            raw = fh.read(MAX_SCOPE_BYTES - total + 1)
        if len(raw) != size or len(raw) > MAX_SCOPE_BYTES - total:
            raise ProcessEvidenceError("scoped evidence changed while reading")
        total += len(raw)
        manifest.append({"path": path.relative_to(root).as_posix(), "bytes": len(raw),
                         "sha256": hashlib.sha256(raw).hexdigest()})
    return _hash(manifest)


def child_metrics(doc, target):
    """Reconstruct metrics from strict bounded child callbacks, not its success label."""
    if not isinstance(doc, dict) or doc.get("schema") != "aetherius.local-unittest-child/v1" or doc.get("target") != target:
        raise ProcessEvidenceError("child result identity invalid")
    if set(doc) != {"schema", "target", "started_ids", "successful_ids", *COUNTERS}:
        raise ProcessEvidenceError("child result fields invalid")
    if any(type(doc[k]) is not int or not 0 <= doc[k] <= MAX_CHILD_IDS for k in COUNTERS):
        raise ProcessEvidenceError("child counters invalid")
    started, successful = doc["started_ids"], doc["successful_ids"]
    if any(not isinstance(items, list) or len(items) > MAX_CHILD_IDS
           or any(not isinstance(x, str) or not NODE.fullmatch(x) for x in items)
           for items in (started, successful)):
        raise ProcessEvidenceError("child identities invalid")
    if len(started) != doc["total"] or len(successful) != doc["successful"]:
        raise ProcessEvidenceError("child identities/counters differ")
    prefix = target[:-3].replace("/", ".") + "."
    identity = (len(set(started)) == len(started) and len(set(successful)) == len(successful)
                and all(x.startswith(prefix) for x in started) and set(successful) <= set(started))
    return {**{k: doc[k] for k in COUNTERS}, "started_ids_sha256": _hash(started),
            "successful_ids_sha256": _hash(successful), "identity_valid": identity}


def receipt_passed(receipt):
    metrics = receipt["metrics"]
    return (receipt["process_error"] is None and receipt["process_returncode"] == 0
            and receipt["scope_before_sha256"] == receipt["scope_after_sha256"]
            and isinstance(metrics, dict) and metrics["identity_valid"] is True
            and metrics["total"] > 0 and metrics["successful"] == metrics["total"]
            and metrics["started_ids_sha256"] == metrics["successful_ids_sha256"]
            and not any(metrics[k] for k in COUNTERS if k not in ("total", "successful")))


def validate_receipt(receipt, *, task_id, worker_id, input_digest, target, passed):
    if not isinstance(receipt, dict) or set(receipt) != RECEIPT_KEYS:
        raise ProcessEvidenceError("process receipt fields invalid")
    if (receipt["schema"] != SCHEMA or receipt["task_id"] != task_id or receipt["worker_id"] != worker_id
            or receipt["input_digest"] != input_digest or receipt["target"] != target
            or not all(isinstance(v, str) and IDENT.fullmatch(v) for v in (task_id, worker_id))
            or not isinstance(input_digest, str) or not DIGEST.fullmatch(input_digest)
            or not safe_target(target)):
        raise ProcessEvidenceError("process receipt task/target binding invalid")
    if not isinstance(receipt["scope_before_sha256"], str) or not HEX.fullmatch(receipt["scope_before_sha256"]):
        raise ProcessEvidenceError("process source scope digest invalid")
    after = receipt["scope_after_sha256"]
    if after is not None and (not isinstance(after, str) or not HEX.fullmatch(after)):
        raise ProcessEvidenceError("process final scope digest invalid")
    rc = receipt["process_returncode"]
    if rc is not None and (type(rc) is not int or not -(2**31) <= rc < 2**31):
        raise ProcessEvidenceError("child return code invalid")
    if receipt["process_error"] not in (None, "timeout", "launch_failed", "malformed_child", "scope_unavailable"):
        raise ProcessEvidenceError("process error classification invalid")
    metrics = receipt["metrics"]
    if metrics is not None:
        if (not isinstance(metrics, dict) or set(metrics) != METRIC_KEYS
                or any(type(metrics[k]) is not int or not 0 <= metrics[k] <= MAX_CHILD_IDS for k in COUNTERS)
                or type(metrics["identity_valid"]) is not bool
                or any(not isinstance(metrics[k], str) or not HEX.fullmatch(metrics[k])
                       for k in ("started_ids_sha256", "successful_ids_sha256"))):
            raise ProcessEvidenceError("receipt metrics invalid")
    if type(receipt["passed"]) is not bool or type(passed) is not bool or receipt["passed"] != passed:
        raise ProcessEvidenceError("receipt result binding invalid")
    if receipt["passed"] != receipt_passed(receipt):
        raise ProcessEvidenceError("process outcome contradicts receipt")
    if receipt["receipt_digest"] != "sha256:" + _hash({k:v for k,v in receipt.items() if k != "receipt_digest"}):
        raise ProcessEvidenceError("process receipt digest mismatch")
    return receipt


def build_receipt(*, task_id, worker_id, input_digest, target, before, after, returncode, metrics, error):
    receipt = {"schema": SCHEMA, "task_id": task_id, "worker_id": worker_id, "input_digest": input_digest,
               "target": target, "scope_before_sha256": before, "scope_after_sha256": after,
               "process_returncode": returncode, "metrics": metrics, "process_error": error}
    receipt["passed"] = receipt_passed(receipt)
    receipt["receipt_digest"] = "sha256:" + _hash(receipt)
    return validate_receipt(receipt, task_id=task_id, worker_id=worker_id, input_digest=input_digest,
                            target=target, passed=receipt["passed"])
