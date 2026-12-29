"""Stage 109D: capability-specific result contracts (S109D-F011/F012 remediation).

Transport success (validated federation envelope, evidence digest, HTTP 200) is NOT
functional success. Each engineering capability has a contract checked here before the
scheduler may complete a task or release dependent tasks. Unknown capabilities never
auto-complete.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath

DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
PLAN_ROLES = ["requirements_analyst", "backend_engineer", "test_engineer", "independent_reviewer"]
EXEC_FAIL_STATUSES = ("isolation_unavailable", "execution_unavailable", "timeout", "failed",
                      "sandbox_limit_exceeded", "error")


def _canon_sha(obj):
    return "sha256:" + hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _digest_ok(value):
    return isinstance(value, str) and bool(DIGEST_RE.fullmatch(value))


def _hex_ok(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _safe_path(value):
    # Require unambiguous, canonical workspace-relative identities.
    return (isinstance(value, str) and bool(value) and "\x00" not in value
            and "\\" not in value and not value.startswith("/")
            and all(part not in ("", ".", "..") for part in value.split("/"))
            and PurePosixPath(value).as_posix() == value)


def _fail(classification, detail):
    return False, classification, detail


def validate_capability_result(capability, envelope, payload=None):
    """Return (ok, classification, detail). envelope is the capability service envelope
    as returned through the federation route: {"ok": bool, "result": {...}, ...}."""
    payload = payload if isinstance(payload, dict) else {}
    if not isinstance(capability, str) or not capability.startswith("engineering."):
        return _fail("unknown_capability_contract", "capability %r has no result contract" % (capability,))
    if not isinstance(envelope, dict):
        return _fail("malformed_capability_envelope", "envelope is not an object")
    if envelope.get("ok") is not True:
        err = envelope.get("error") if isinstance(envelope.get("error"), dict) else {}
        code = str(err.get("code") or "capability_failed")
        return _fail(code, "capability reported failure: " + code)
    result = envelope.get("result")
    if not isinstance(result, dict):
        return _fail("malformed_capability_result", "capability result is not an object")

    if capability == "engineering.test_execute":
        status = result.get("status")
        if status != "passed":
            cls = status if status in EXEC_FAIL_STATUSES else "test_execution_not_passed"
            return _fail(str(cls), "test_execute status=%r executed=%r" % (status, result.get("executed")))
        if result.get("executed") is not True:
            return _fail("test_not_executed", "test_execute did not actually execute (executed=%r)" % (result.get("executed"),))
        if type(result.get("exit_code")) is not int or result.get("exit_code") != 0:
            return _fail("test_exit_code_invalid", "exit_code=%r" % (result.get("exit_code"),))
        if result.get("verified") is not True:
            return _fail("test_not_verified", "verified=%r" % (result.get("verified"),))
        sb = result.get("sandbox") if isinstance(result.get("sandbox"), dict) else {}
        if sb.get("required_isolation") is not True or sb.get("network") != "isolated" \
                or sb.get("mode") in (None, "", "none") or sb.get("workspace") != "copy":
            return _fail("isolation_not_confirmed", "sandbox=%r" % (sb,))
        return True, "completed", ""

    if capability == "engineering.verify":
        if result.get("digest_valid") is not True:
            return _fail("verification_failed", "checkpoint digest_valid=%r" % (result.get("digest_valid"),))
        if result.get("valid") is False:
            return _fail("verification_failed", "checkpoint valid=false")
        cp = result.get("checkpoint_id")
        if not isinstance(cp, str) or not cp.startswith("cp_"):
            return _fail("malformed_capability_result", "checkpoint_id missing or malformed")
        # F014: bind the verified checkpoint identity to the requested operation and task.
        if "checkpoint_id" in payload and payload["checkpoint_id"] != cp:
            return _fail("checkpoint_identity_mismatch", "result checkpoint_id does not match requested checkpoint")
        record = result.get("checkpoint")
        if not isinstance(record, dict):
            return _fail("checkpoint_identity_mismatch", "returned checkpoint content missing")
        if record.get("checkpoint_id") != cp:
            return _fail("checkpoint_identity_mismatch",
                         "embedded checkpoint_id %r != requested %r" % (record.get("checkpoint_id"), cp))
        if not _digest_ok(record.get("digest")):
            return _fail("malformed_capability_result", "embedded checkpoint digest malformed")
        body = {k: v for k, v in record.items() if k != "digest"}
        if record["digest"] != _canon_sha(body):
            return _fail("verification_failed", "embedded checkpoint digest does not match content")
        task_id = record.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            return _fail("checkpoint_identity_mismatch", "embedded task_id missing")
        expected_task = payload.get("expected_task_id")
        if not isinstance(expected_task, str) or not expected_task:
            return _fail("checkpoint_identity_mismatch",
                         "verify payload must state expected_task_id for ownership binding")
        if task_id != expected_task:
            return _fail("checkpoint_identity_mismatch",
                         "checkpoint belongs to task %r, expected %r" % (task_id, expected_task))
        return True, "completed", ""

    if capability == "engineering.checkpoint":
        cp = result.get("checkpoint") if isinstance(result.get("checkpoint"), dict) else {}
        if not isinstance(cp.get("checkpoint_id"), str) or not cp["checkpoint_id"].startswith("cp_"):
            return _fail("malformed_capability_result", "checkpoint missing checkpoint_id")
        if not _digest_ok(cp.get("digest")):
            return _fail("malformed_capability_result", "checkpoint digest malformed")
        if cp["digest"] != _canon_sha({k: v for k, v in cp.items() if k != "digest"}):
            return _fail("content_digest_mismatch", "checkpoint digest does not bind content")
        wanted_task = payload.get("task_id")
        if not isinstance(wanted_task, str) or not wanted_task or cp.get("task_id") != wanted_task:
            return _fail("checkpoint_identity_mismatch", "checkpoint task is not the explicitly requested task")
        files = payload.get("files", [])
        recorded = cp.get("file_digests")
        if (not isinstance(files, list) or len(files) > 200 or not all(_safe_path(f) for f in files)
                or len(set(files)) != len(files) or not isinstance(recorded, dict)
                or set(recorded) != set(files) or not all(_hex_ok(d) for d in recorded.values())
                or cp.get("schema") != "ergynth.engineering-checkpoint/v1"
                or cp.get("note") != str(payload.get("note") or "")[:2000]):
            return _fail("checkpoint_identity_mismatch", "checkpoint files, schema, or note do not match request")
        return True, "completed", ""

    if capability == "engineering.discover":
        if not isinstance(result.get("files"), list) or type(result.get("count")) is not int:
            return _fail("malformed_capability_result", "discover files/count missing")
        if result["count"] != len(result["files"]):
            return _fail("malformed_capability_result", "discover count does not match files length")
        if not _digest_ok(result.get("tree_digest")):
            return _fail("malformed_capability_result", "tree_digest malformed")
        return True, "completed", ""

    if capability == "engineering.source_read":
        content = result.get("content")
        if not isinstance(content, str):
            return _fail("malformed_capability_result", "content missing")
        data = content.encode("utf-8")
        if result.get("sha256") != hashlib.sha256(data).hexdigest():
            return _fail("content_digest_mismatch", "source_read sha256 does not match content")
        if type(result.get("bytes")) is not int or result["bytes"] != len(data):
            return _fail("content_digest_mismatch", "source_read bytes does not match content length")
        if not _safe_path(payload.get("path")) or result.get("path") != payload["path"]:
            return _fail("source_identity_mismatch", "source_read returned a different path")
        limit = payload.get("max_bytes", 200000)
        if type(limit) is not int or not 1 <= limit <= 250000 or len(data) > limit:
            return _fail("source_identity_mismatch", "source_read returned bytes outside request limit")
        if type(result.get("truncated")) is not bool:
            return _fail("malformed_capability_result", "source_read truncation status missing")
        return True, "completed", ""

    if capability == "engineering.test_discover":
        if not isinstance(result.get("tests"), list) or type(result.get("count")) is not int:
            return _fail("malformed_capability_result", "tests/count missing")
        if result["count"] != len(result["tests"]):
            return _fail("malformed_capability_result", "test_discover count does not match tests length")
        return True, "completed", ""

    if capability == "engineering.plan":
        plan = result.get("plan")
        if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
            return _fail("malformed_capability_result", "plan structure missing")
        roles = [s.get("role") for s in plan["steps"] if isinstance(s, dict)]
        if roles != PLAN_ROLES:
            return _fail("malformed_capability_result", "plan roles mismatch: %r" % (roles,))
        if not _digest_ok(result.get("plan_digest")) or result["plan_digest"] != _canon_sha(plan):
            return _fail("content_digest_mismatch", "plan_digest does not match canonical plan content")
        return True, "completed", ""

    if capability == "engineering.work_package":
        if not isinstance(result.get("work_package_id"), str) or not result["work_package_id"].startswith("wp_"):
            return _fail("malformed_capability_result", "work_package_id missing")
        if not _digest_ok(result.get("work_package_digest")):
            return _fail("malformed_capability_result", "work_package_digest malformed")
        return True, "completed", ""

    if capability == "engineering.implement":
        changed = result.get("changed")
        if not isinstance(changed, list) or not changed:
            return _fail("apply_failed", "implement changed no files")
        edits, allowed = payload.get("edits"), payload.get("allowed_paths")
        if (not isinstance(edits, list) or not 1 <= len(edits) <= 50
                or not isinstance(allowed, list) or not allowed
                or not all(_safe_path(p) for p in allowed)):
            return _fail("effect_identity_mismatch", "explicit safe edit scope is required")
        requested = {}
        for edit in edits:
            if not isinstance(edit, dict) or not _safe_path(edit.get("path")):
                return _fail("effect_identity_mismatch", "invalid edit path")
            path = edit["path"]
            if path in requested or not any(path == p or path.startswith(p + "/") for p in allowed):
                return _fail("effect_identity_mismatch", "duplicate or out-of-scope edit path")
            requested[path] = edit
        if type(result.get("files_changed")) is not int or result["files_changed"] != len(changed):
            return _fail("effect_identity_mismatch", "changed file count mismatch")
        seen, material = set(), []
        for row in changed:
            if not isinstance(row, dict) or not _safe_path(row.get("path")):
                return _fail("effect_identity_mismatch", "invalid changed path")
            path, before, after = row["path"], row.get("before_sha256"), row.get("after_sha256")
            if (path in seen or path not in requested or not _hex_ok(before) or not _hex_ok(after)
                    or type(row.get("existed")) is not bool):
                return _fail("effect_identity_mismatch", "unexpected, duplicate, or malformed effect")
            if not row["existed"] and before != hashlib.sha256(b"").hexdigest():
                return _fail("effect_identity_mismatch", "new file has nonempty prior digest")
            edit = requested[path]
            if "content" in edit and (not isinstance(edit["content"], str)
                    or after != hashlib.sha256(edit["content"].encode("utf-8")).hexdigest()):
                return _fail("effect_identity_mismatch", "after digest differs from requested content")
            # Find/replace receipts bind claimed before/after digests; the
            # original bytes are not returned, so this is not independent proof.
            seen.add(path)
            material.append([path, before, after])
        if seen != set(requested) or [m[0] for m in material] != sorted(requested):
            return _fail("effect_identity_mismatch", "effects do not exactly match requested canonical paths")
        if result.get("diff_digest") != _canon_sha(material):
            return _fail("content_digest_mismatch", "diff digest does not bind the reported effects")
        return True, "completed", ""

    return _fail("unknown_capability_contract", "no contract for capability " + capability)
