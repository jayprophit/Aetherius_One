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
READ_MAX_FILES = 500
READ_MAX_HASH_BYTES = 250000
TEST_FILE_RE = re.compile(r"(?:test_.*\.py|.*_test\.py|.*\.test\.(?:js|ts|tsx))")
ENGINEERING_CAPABILITIES = {"engineering." + c for c in (
    "discover", "source_read", "test_discover", "plan", "work_package",
    "implement", "test_execute", "checkpoint", "verify")}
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
            and "\\" not in value and not value.startswith("/") and not re.match(r"^[A-Za-z]:", value)
            and all(part not in ("", ".", "..") for part in value.split("/"))
            and PurePosixPath(value).as_posix() == value)


def _fail(classification, detail):
    return False, classification, detail


def test_request_digest(payload):
    """Return the pinned provider's normalized unittest argv digest or None.

    Enforce explicit input selection *before* dispatch. The provider's v1
    receipt binds argv, not selected file identities; explicit_selection and
    copy statistics are provider assertions, not independent file attestation.
    """
    if not isinstance(payload, dict):
        return None
    argv, paths = payload.get("argv"), payload.get("include_paths")
    timeout = payload.get("timeout_seconds", 120)
    if (not isinstance(argv, list) or len(argv) < 4 or not all(isinstance(a, str) for a in argv)
            or argv[0] not in ("python", "python3") or argv[1:3] != ["-m", "unittest"]
            or not isinstance(paths, list) or not 1 <= len(paths) <= 100
            or not all(_safe_path(path) for path in paths) or len(set(paths)) != len(paths)
            or any(a != b and b.startswith(a + "/") for a in paths for b in paths)
            or type(timeout) is not int or not 1 <= timeout <= 300):
        return None
    rest = argv[3:]
    i, selected = 0, False
    while i < len(rest):
        token = rest[i]
        if token == "-v":
            i += 1
            continue
        if token == "discover":
            if selected:
                return None
            selected = True
            i += 1
            flags = set()
            while i < len(rest):
                flag = rest[i]
                if flag not in ("-s", "-p", "-t") or flag in flags or i + 1 >= len(rest):
                    return None
                flags.add(flag)
                value = rest[i + 1]
                if flag == "-p":
                    if not re.fullmatch(r"[A-Za-z0-9_*?.\-]{1,100}", value):
                        return None
                elif not _safe_path(value) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}", value):
                    return None
                i += 2
            break
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}", token) or ".." in token:
            return None
        selected = True
        i += 1
    return _canon_sha(argv[1:])[7:] if selected else None


def _reported_nonempty_unittest(result):
    # Pinned provider captures the bounded stderr tail. Standard unittest
    # reports the run count here; a zero-exit empty/all-skipped run is not
    # functional success. This is not cryptographic test attestation.
    tail = result.get("stderr_tail")
    if not isinstance(tail, str) or len(tail) > 2000:
        return False
    match = re.search(r"(?:^|\n)Ran ([0-9]{1,9}) tests? in [0-9]+(?:\.[0-9]+)?s\n\s*OK(?: \(skipped=([0-9]{1,9})\))?\s*\Z", tail)
    return bool(match and int(match[1]) > int(match[2] or 0))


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
                or sb.get("mode") != "bwrap" or sb.get("workspace") != "copy":
            return _fail("isolation_not_confirmed", "sandbox=%r" % (sb,))
        expected = test_request_digest(payload)
        if expected is None:
            return _fail("invalid_test_request", "explicit bounded unittest and input selection required")
        if result.get("argv_sha256") != expected:
            return _fail("test_identity_mismatch", "normalized argv digest differs from request")
        if (any(sb.get(key) is not True for key in ("git_dir_absent", "aetherius_state_absent",
                                                  "writes_contained", "explicit_selection"))
                or type(sb.get("files_copied")) is not int or not 1 <= sb["files_copied"] <= 2000
                or type(sb.get("bytes_copied")) is not int or not 0 <= sb["bytes_copied"] <= 50*1024*1024
                or any(type(sb.get(key)) is not int or sb[key] < 0
                       for key in ("symlinks_skipped", "excluded_credentials"))
                or type(result.get("duration_ms")) is not int or result["duration_ms"] < 0):
            return _fail("isolation_not_confirmed", "explicit bounded copy evidence missing or invalid")
        if not _reported_nonempty_unittest(result):
            return _fail("test_count_unconfirmed", "no positive non-skipped unittest count in receipt")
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
        files, count, truncated = result.get("files"), result.get("count"), result.get("truncated")
        limit = payload.get("max_files", 200)
        if (not isinstance(files, list) or type(count) is not int or count != len(files)
                or type(limit) is not int or not 1 <= limit <= READ_MAX_FILES or count > limit
                or type(truncated) is not bool or (truncated and count != limit)):
            return _fail("discovery_identity_mismatch", "discovery count, limit, or truncation is invalid")
        seen, material = set(), []
        for row in files:
            if not isinstance(row, dict) or not _safe_path(row.get("path")):
                return _fail("discovery_identity_mismatch", "malformed or unsafe discovered path")
            path, size, sha = row["path"], row.get("bytes"), row.get("sha256")
            if (path in seen or type(size) is not int or size < 0 or "sha256" not in row
                    or (size <= READ_MAX_HASH_BYTES and not _hex_ok(sha))
                    or (size > READ_MAX_HASH_BYTES and sha is not None)):
                return _fail("discovery_identity_mismatch", "duplicate path or invalid file metadata")
            seen.add(path)
            material.append([path, size, sha])
        if result.get("tree_digest") != _canon_sha(material):
            return _fail("content_digest_mismatch", "tree_digest does not bind reported inventory")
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
        tests, count = result.get("tests"), result.get("count")
        if (not isinstance(tests, list) or type(count) is not int or count != len(tests)
                or count > READ_MAX_FILES or type(result.get("truncated")) is not bool
                or not all(_safe_path(p) and TEST_FILE_RE.fullmatch(PurePosixPath(p).name) for p in tests)
                or len(set(tests)) != count):
            return _fail("discovery_identity_mismatch", "invalid, unsafe, or duplicate test discovery")
        if result.get("tests_digest") != _canon_sha(tests):
            return _fail("content_digest_mismatch", "tests_digest does not bind reported test inventory")
        return True, "completed", ""

    if capability == "engineering.plan":
        plan = result.get("plan")
        if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
            return _fail("malformed_capability_result", "plan structure missing")
        goal, criteria, steps = payload.get("goal"), payload.get("acceptance_criteria"), plan["steps"]
        if (not isinstance(goal, str) or not 10 <= len(goal) <= 2000
                or not isinstance(criteria, list) or not criteria
                or not all(isinstance(c, str) and c for c in criteria)
                or plan.get("goal") != goal or plan.get("acceptance_criteria") != criteria):
            return _fail("plan_identity_mismatch", "plan goal/criteria not bound to explicit request")
        if len(steps) != len(PLAN_ROLES):
            return _fail("malformed_capability_result", "plan step count mismatch")
        for i, (step, role) in enumerate(zip(steps, PLAN_ROLES)):
            if (not isinstance(step, dict) or type(step.get("idx")) is not int or step["idx"] != i
                    or step.get("role") != role or not isinstance(step.get("action"), str)
                    or not step["action"].strip() or not isinstance(step.get("depends_on"), list)
                    or not all(type(dep) is int for dep in step["depends_on"])
                    or step["depends_on"] != ([] if i == 0 else [i - 1])):
                return _fail("plan_identity_mismatch", "plan role, action, or dependency order mismatch")
        if result.get("plan_digest") != _canon_sha(plan):
            return _fail("content_digest_mismatch", "plan_digest does not match canonical plan content")
        return True, "completed", ""

    if capability == "engineering.work_package":
        package = result.get("work_package")
        if not isinstance(package, dict):
            return _fail("malformed_capability_result", "embedded work package missing")
        goal, paths, caps = payload.get("goal"), payload.get("allowed_paths"), payload.get("capabilities")
        criteria, budget = payload.get("acceptance_criteria"), payload.get("budget", {})
        deadline, base = payload.get("deadline_seconds", 600), payload.get("base_commit", "")
        if (not all(isinstance(payload.get(key), str) and payload[key] for key in ("task_id", "requirement_id", "repository"))
                or not isinstance(goal, str) or not 10 <= len(goal) <= 4000
                or not isinstance(paths, list) or not paths or not all(_safe_path(p) for p in paths)
                or not isinstance(caps, list) or not caps
                or not all(isinstance(c, str) and c in ENGINEERING_CAPABILITIES for c in caps)
                or not isinstance(criteria, list) or not criteria or not all(isinstance(c, str) and c for c in criteria)
                or not isinstance(base, str) or (base and not re.fullmatch(r"[0-9a-f]{7,64}", base))
                or not isinstance(budget, dict) or type(budget.get("max_steps", 10)) is not int
                or not 1 <= budget.get("max_steps", 10) <= 50
                or type(deadline) is not int or not 1 <= deadline <= 3600):
            return _fail("work_package_identity_mismatch", "explicit bounded work package request required")
        expected = {"task_id": payload["task_id"], "requirement_id": payload["requirement_id"],
                    "goal": goal, "repository": payload["repository"], "base_commit": base,
                    "allowed_paths": sorted(set(paths)), "acceptance_criteria": list(criteria),
                    "capabilities": sorted(set(caps)), "budget": {"max_steps": budget.get("max_steps", 10)},
                    "deadline_seconds": deadline, "source_runtime": "Ergynth",
                    "protocol_version": "ergynth.engineering-capability/v1"}
        expected_digest = _canon_sha(expected)
        if _canon_sha(package) != expected_digest:
            return _fail("work_package_identity_mismatch", "package content differs from canonical request")
        if (result.get("work_package_digest") != expected_digest
                or result.get("work_package_id") != "wp_" + expected_digest[7:23]):
            return _fail("content_digest_mismatch", "work package digest or derived id mismatch")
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
