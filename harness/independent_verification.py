"""Independent verification request/result contract for Aetherius ONE.

Reuses the externally-invoked, clean-runner, network-isolated verification
pattern qualified in Ergynth (Stage 161/162 and keyless attestation), without
claiming that ordinary CI success is independent acceptance.

The contract separates:
- controller producing/preparing the candidate;
- independent verifier workflow/identity that verifies exact commit/tree/files,
  CI result, isolated tests and security scan;
- controller acceptance decision, which is never granted automatically here.
"""
from __future__ import annotations

import hashlib
import json
import re

REQUEST_SCHEMA = "aetherius.independent-verification-request/v1"
RESULT_SCHEMA = "aetherius.independent-verification-result/v1"
VERIFICATION_MODES = frozenset({"pre_merge_candidate", "merged_baseline"})
OUTCOMES = frozenset({"verified", "rejected"})
SHA_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
TREE_RE = SHA_RE
REQUEST_ID_RE = re.compile(r"VR-[A-Z0-9]+(?:-[A-Z0-9]+)*-[0-9]{4}")
REQUIREMENT_ID_RE = re.compile(r"[A-Z]{2,6}-[0-9]{3,6}")
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MODULE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
SHA256_DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")
AUTHORIZATION_PREFIXES = (
    "owner:", "owner-delegated:", "owner-authority:", "standing-owner-authority:",
)
REQUEST_FIELDS = frozenset({
    "schema", "request_id", "requirement_ids", "repository", "base_commit",
    "branch", "candidate_commit", "tree_sha", "ci_run_id", "verification_mode",
    "controller_id", "verifier_id", "verifier_workflow", "allowed_files",
    "test_modules", "criteria_digest", "authorization", "created_at",
})
REQUIRED_CHECKS = frozenset({
    "main_relation_valid",
    "branch_head_equals_commit",
    "commit_tree_equals_expected",
    "base_is_parent",
    "only_allowed_files_changed",
    "ci_run_success_for_commit",
    "all_ci_jobs_success",
    "docker_tests_passed",
    "security_scan_clean",
    "request_authorized",
})
RESULT_FIELDS = frozenset({
    "schema", "request_id", "repository", "base_commit", "branch",
    "candidate_commit", "tree_sha", "ci_run_id", "verification_mode",
    "verifier_id", "verifier_workflow", "generated_at", "changed_files",
    "checks", "docker_tests", "security_scan", "criteria_digest",
    "evidence_digest", "verified", "outcome",
})


class VerificationError(ValueError):
    pass


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise VerificationError("duplicate JSON key")
        out[key] = value
    return out


def load_json_strict(raw):
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = bytes(raw).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise VerificationError("invalid UTF-8 JSON") from exc
    try:
        return json.loads(raw, object_pairs_hook=_pairs)
    except VerificationError:
        raise
    except (TypeError, ValueError) as exc:
        raise VerificationError("malformed JSON") from exc


def _valid_path(value):
    if not isinstance(value, str) or not value or len(value) > 1024:
        return False
    if value.startswith("/") or "\\" in value or ":" in value or "\0" in value:
        return False
    return all(part not in ("", ".", "..") for part in value.split("/"))


def _text(value, limit=512):
    return isinstance(value, str) and 1 <= len(value.strip()) <= limit


def _string_list(value, *, path=False):
    return (isinstance(value, list) and bool(value)
            and all(_valid_path(x) if path else _text(x, 256) for x in value)
            and len(set(value)) == len(value))


def validate_request(request):
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise VerificationError("invalid independent verification request fields")
    if request["schema"] != REQUEST_SCHEMA:
        raise VerificationError("invalid independent verification request schema")
    if not isinstance(request["request_id"], str) or not REQUEST_ID_RE.fullmatch(request["request_id"]):
        raise VerificationError("invalid verification request id")
    reqs = request["requirement_ids"]
    if (not isinstance(reqs, list) or not reqs or len(set(reqs)) != len(reqs)
            or any(not isinstance(x, str) or not REQUIREMENT_ID_RE.fullmatch(x) for x in reqs)):
        raise VerificationError("invalid requirement_ids")
    if not isinstance(request["repository"], str) or not REPOSITORY_RE.fullmatch(request["repository"]):
        raise VerificationError("invalid repository")
    for key in ("base_commit", "candidate_commit"):
        if not isinstance(request[key], str) or not SHA_RE.fullmatch(request[key]):
            raise VerificationError("invalid " + key)
    if request["base_commit"] == request["candidate_commit"]:
        raise VerificationError("candidate must differ from base")
    if not isinstance(request["tree_sha"], str) or not TREE_RE.fullmatch(request["tree_sha"]):
        raise VerificationError("invalid tree_sha")
    if (not isinstance(request["branch"], str) or not request["branch"].strip()
            or request["branch"].startswith("/") or ".." in request["branch"]):
        raise VerificationError("invalid branch")
    ci = request["ci_run_id"]
    if isinstance(ci, bool) or not isinstance(ci, int) or ci <= 0:
        raise VerificationError("invalid ci_run_id")
    if request["verification_mode"] not in VERIFICATION_MODES:
        raise VerificationError("invalid verification_mode")
    for key in ("controller_id", "verifier_id"):
        if not _text(request[key]):
            raise VerificationError("invalid " + key)
    if request["verifier_id"] == request["controller_id"]:
        raise VerificationError("verifier identity must differ from controller identity")
    workflow = request["verifier_workflow"]
    if (not _text(workflow) or ".github/workflows/" not in workflow
            or not workflow.endswith((".yml", ".yaml"))):
        raise VerificationError("invalid verifier_workflow")
    if not _string_list(request["allowed_files"], path=True):
        raise VerificationError("invalid allowed_files")
    if not _string_list(request["test_modules"]):
        raise VerificationError("invalid test_modules")
    if any(not MODULE_RE.fullmatch(m) for m in request["test_modules"]):
        raise VerificationError("invalid test module name")
    if (not isinstance(request["criteria_digest"], str)
            or not SHA256_DIGEST_RE.fullmatch(request["criteria_digest"])):
        raise VerificationError("invalid criteria_digest")
    auth = request["authorization"]
    if not (_text(auth, 1024)
            and any(auth.startswith(prefix) and auth[len(prefix):].strip()
                    for prefix in AUTHORIZATION_PREFIXES)):
        raise VerificationError("owner authorization required")
    if not _text(request["created_at"], 64):
        raise VerificationError("invalid created_at")
    return request


def evidence_payload(result):
    if not isinstance(result, dict):
        raise VerificationError("result must be an object")
    payload = dict(result)
    payload.pop("evidence_digest", None)
    return payload


def compute_evidence_digest(result):
    payload = evidence_payload(result)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def validate_result(result):
    if not isinstance(result, dict) or set(result) != RESULT_FIELDS:
        raise VerificationError("invalid independent verification result fields")
    if result["schema"] != RESULT_SCHEMA:
        raise VerificationError("invalid independent verification result schema")
    if not isinstance(result["request_id"], str) or not REQUEST_ID_RE.fullmatch(result["request_id"]):
        raise VerificationError("invalid result request id")
    if not isinstance(result["repository"], str) or not REPOSITORY_RE.fullmatch(result["repository"]):
        raise VerificationError("invalid result repository")
    for key in ("base_commit", "candidate_commit"):
        if not isinstance(result[key], str) or not SHA_RE.fullmatch(result[key]):
            raise VerificationError("invalid result " + key)
    if not isinstance(result["tree_sha"], str) or not TREE_RE.fullmatch(result["tree_sha"]):
        raise VerificationError("invalid result tree_sha")
    if (not isinstance(result["branch"], str) or not result["branch"].strip()
            or ".." in result["branch"]):
        raise VerificationError("invalid result branch")
    ci = result["ci_run_id"]
    if isinstance(ci, bool) or not isinstance(ci, int) or ci <= 0:
        raise VerificationError("invalid result ci_run_id")
    if result["verification_mode"] not in VERIFICATION_MODES:
        raise VerificationError("invalid result verification_mode")
    for key in ("verifier_id", "verifier_workflow", "generated_at"):
        if not _text(result[key]):
            raise VerificationError("invalid result " + key)
    if not _string_list(result["changed_files"], path=True):
        raise VerificationError("invalid changed_files")
    checks = result["checks"]
    if not isinstance(checks, dict) or set(checks) != REQUIRED_CHECKS:
        raise VerificationError("invalid verification checks")
    if any(type(checks[k]) is not bool for k in REQUIRED_CHECKS):
        raise VerificationError("verification checks must be booleans")
    if not isinstance(result["docker_tests"], dict) or not isinstance(result["security_scan"], dict):
        raise VerificationError("invalid verification evidence blocks")
    if not isinstance(result["criteria_digest"], str) or not SHA256_DIGEST_RE.fullmatch(result["criteria_digest"]):
        raise VerificationError("invalid result criteria_digest")
    if not isinstance(result["evidence_digest"], str) or not SHA256_DIGEST_RE.fullmatch(result["evidence_digest"]):
        raise VerificationError("invalid evidence_digest")
    if result["evidence_digest"] != compute_evidence_digest(result):
        raise VerificationError("evidence digest mismatch")
    if type(result["verified"]) is not bool:
        raise VerificationError("verified must be boolean")
    if result["outcome"] not in OUTCOMES:
        raise VerificationError("invalid outcome")
    all_checks = all(checks.values())
    if result["verified"] != all_checks:
        raise VerificationError("verified flag contradicts checks")
    if (result["outcome"] == "verified") != result["verified"]:
        raise VerificationError("outcome contradicts verified flag")
    return result


def evaluate_result(request, result):
    """Evaluate a verified result against its request without granting acceptance."""
    validate_request(request)
    validate_result(result)
    binding = ("request_id", "repository", "base_commit", "branch", "candidate_commit",
               "tree_sha", "ci_run_id", "verification_mode", "verifier_id",
               "verifier_workflow", "criteria_digest")
    for key in binding:
        if request[key] != result[key]:
            raise VerificationError("result binding mismatch: " + key)
    if sorted(result["changed_files"]) != sorted(request["allowed_files"]):
        raise VerificationError("result changed_files mismatch")
    eligible = bool(result["verified"] and result["outcome"] == "verified"
                    and all(result["checks"].values()))
    reasons = []
    if not eligible:
        reasons = sorted(k for k, v in result["checks"].items() if not v)
        if result["outcome"] != "verified":
            reasons.append("outcome:" + result["outcome"])
    return {
        "eligible_for_independent_acceptance": eligible,
        "outcome": result["outcome"],
        "reasons": reasons,
        "evidence_digest": result["evidence_digest"],
        "acceptance_granted": False,
        "controller_acceptance_required": True,
        "independent_reviewer_identity": result["verifier_id"],
        "controller_identity": request["controller_id"],
    }
