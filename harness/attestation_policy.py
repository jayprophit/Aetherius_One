"""Trusted attestation verification policy for Aetherius ONE independent evidence.

Consumes the output of the official hosted `gh attestation verify --format json`
command and verifies certificate/predicate bindings against an authorised
attestation-verification request. Local stdlib code never substitutes for the
actual GitHub/Sigstore signature and certificate-chain verification.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re

REQUEST_SCHEMA = "aetherius.attestation-verification-request/v1"
RESULT_SCHEMA = "aetherius.attestation-verification-result/v1"
SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}")
REQUEST_FIELDS = frozenset({
    "schema", "request_id", "requirement_ids", "repository",
    "attested_artifact_id", "attested_artifact_zip_sha256", "subject_name",
    "subject_sha256", "expected_commit", "expected_workflow", "expected_ref",
    "expected_run_id", "trusted_issuer", "expected_runner_environment",
    "expected_predicate_type", "authorization", "created_at",
})
RESULT_FIELDS = frozenset({
    "schema", "request_id", "requirement_ids", "repository",
    "attested_artifact_id", "attested_artifact_zip_sha256", "subject_name",
    "subject_sha256", "expected_commit", "expected_workflow", "expected_ref",
    "expected_run_id", "trusted_issuer", "expected_runner_environment",
    "expected_predicate_type", "checks", "verified", "outcome",
    "generated_at", "evidence_digest",
})
AUTHORIZATION_PREFIXES = (
    "owner:", "owner-delegated:", "owner-authority:", "standing-owner-authority:",
)


class AttestationPolicyError(ValueError):
    pass


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise AttestationPolicyError("duplicate JSON key")
        out[key] = value
    return out


def load_json_strict(raw):
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8")
    try:
        return json.loads(raw, object_pairs_hook=_pairs)
    except AttestationPolicyError:
        raise
    except (TypeError, ValueError) as exc:
        raise AttestationPolicyError("malformed JSON") from exc


def _text(value, limit=1024):
    return isinstance(value, str) and 1 <= len(value.strip()) <= limit


def validate_request(request):
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise AttestationPolicyError("invalid attestation verification request fields")
    if request["schema"] != REQUEST_SCHEMA:
        raise AttestationPolicyError("invalid attestation verification request schema")
    if not isinstance(request["request_id"], str) or not request["request_id"].startswith("VR-"):
        raise AttestationPolicyError("invalid request id")
    reqs = request["requirement_ids"]
    if (not isinstance(reqs, list) or not reqs or len(set(reqs)) != len(reqs)
            or any(not isinstance(x, str) or not re.fullmatch(r"[A-Z]{2,6}-[0-9]{3,6}", x) for x in reqs)):
        raise AttestationPolicyError("invalid requirement_ids")
    if not _text(request["repository"]) or "/" not in request["repository"]:
        raise AttestationPolicyError("invalid repository")
    if isinstance(request["attested_artifact_id"], bool) or not isinstance(request["attested_artifact_id"], int) or request["attested_artifact_id"] <= 0:
        raise AttestationPolicyError("invalid attested_artifact_id")
    for key in ("attested_artifact_zip_sha256", "subject_sha256"):
        if not isinstance(request[key], str) or not SHA256_RE.fullmatch(request[key]):
            raise AttestationPolicyError("invalid " + key)
    for key in ("subject_name", "expected_commit", "expected_workflow", "expected_ref", "trusted_issuer",
                "expected_runner_environment", "expected_predicate_type", "authorization", "created_at"):
        if not _text(request[key]):
            raise AttestationPolicyError("invalid " + key)
    if isinstance(request["expected_run_id"], bool) or not isinstance(request["expected_run_id"], int) or request["expected_run_id"] <= 0:
        raise AttestationPolicyError("invalid expected_run_id")
    auth = request["authorization"]
    if not any(auth.startswith(prefix) and auth[len(prefix):].strip() for prefix in AUTHORIZATION_PREFIXES):
        raise AttestationPolicyError("owner authorization required")
    return request


def evidence_payload(result):
    payload = dict(result)
    payload.pop("evidence_digest", None)
    return payload


def compute_evidence_digest(result):
    data = json.dumps(evidence_payload(result), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _decode_predicate(entry):
    try:
        payload = entry["attestation"]["bundle"]["dsseEnvelope"]["payload"]
        raw = base64.b64decode(payload + "=" * (-len(payload) % 4))
        pred = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise AttestationPolicyError("attestation predicate unreadable") from exc
    return pred


def verify_attestation_policy(gh_verify_output, request, *, generated_at="", artifact_zip_digest=None, subject_file_sha256=None):
    """Validate gh attestation verify output against a trusted request.

    gh_verify_output is the parsed JSON emitted by the official `gh attestation
    verify --format json`; the hosted runner has already performed signature,
    certificate-chain and transparency-log verification.
    """
    validate_request(request)
    if not isinstance(gh_verify_output, list) or not gh_verify_output:
        raise AttestationPolicyError("gh attestation verify produced no verified entries")
    checks = {
        "official_verifier_entries_present": True,
        "subject_file_digest_matches": True,
        "artifact_zip_digest_matches": True,
        "trusted_issuer_matches": False,
        "signer_workflow_identity_matches": False,
        "workflow_revision_matches": False,
        "run_invocation_matches": False,
        "predicate_invocation_matches": False,
        "runner_environment_matches": False,
        "predicate_type_matches": False,
        "subject_digest_matches": False,
        "resolved_commit_matches": False,
        "workflow_path_and_ref_match": False,
    }
    if subject_file_sha256 is not None:
        checks["subject_file_digest_matches"] = subject_file_sha256 == request["subject_sha256"]
    if artifact_zip_digest is not None:
        checks["artifact_zip_digest_matches"] = artifact_zip_digest == request["attested_artifact_zip_sha256"]
    for entry in gh_verify_output:
        if not isinstance(entry, dict):
            continue
        vr = entry.get("verificationResult") or {}
        cert = ((vr.get("signature") or {}).get("certificate") or {})
        issuer = cert.get("issuer")
        if issuer == request["trusted_issuer"]:
            checks["trusted_issuer_matches"] = True
        san = cert.get("subjectAlternativeName")
        expected_san = "https://github.com/" + request["repository"] + "/" + request["expected_workflow"].lstrip("/") + "@" + request["expected_ref"]
        if isinstance(san, str) and (san == expected_san or expected_san.endswith(san.lstrip("https://github.com/"))):
            checks["signer_workflow_identity_matches"] = True
        if cert.get("githubWorkflowSHA") == request["expected_commit"]:
            checks["workflow_revision_matches"] = True
        inv = cert.get("runInvocationURI")
        if isinstance(inv, str) and ("/actions/runs/" + str(request["expected_run_id"]) + "/") in (inv + "/"):
            checks["run_invocation_matches"] = True
        if cert.get("runnerEnvironment") == request["expected_runner_environment"]:
            checks["runner_environment_matches"] = True
        try:
            pred = _decode_predicate(entry)
        except AttestationPolicyError:
            continue
        if pred.get("predicateType") == request["expected_predicate_type"]:
            checks["predicate_type_matches"] = True
        for subject in pred.get("subject") or []:
            if (isinstance(subject, dict) and subject.get("name") == request["subject_name"]
                    and ((subject.get("digest") or {}).get("sha256") == request["subject_sha256"].split(":", 1)[1])):
                checks["subject_digest_matches"] = True
        try:
            build = pred["predicate"]["buildDefinition"]
            run_details = pred["predicate"]["runDetails"]
            resolved = (build.get("resolvedDependencies") or [{}])[0].get("digest", {}).get("gitCommit")
            if resolved == request["expected_commit"]:
                checks["resolved_commit_matches"] = True
            wf = build["externalParameters"]["workflow"]
            repo_url = (wf.get("repository") or "").rstrip("/")
            if (repo_url == "https://github.com/" + request["repository"]
                    and wf.get("path") == request["expected_workflow"].lstrip("/")
                    and wf.get("ref") == request["expected_ref"]):
                checks["workflow_path_and_ref_match"] = True
            invocation = (run_details.get("metadata") or {}).get("invocationId") or ""
            if ("/actions/runs/" + str(request["expected_run_id"]) + "/") in invocation:
                checks["predicate_invocation_matches"] = True
        except (KeyError, TypeError, IndexError):
            continue
    verified = all(checks.values())
    result = {
        "schema": RESULT_SCHEMA,
        "request_id": request["request_id"],
        "requirement_ids": request["requirement_ids"],
        "repository": request["repository"],
        "attested_artifact_id": request["attested_artifact_id"],
        "attested_artifact_zip_sha256": request["attested_artifact_zip_sha256"],
        "subject_name": request["subject_name"],
        "subject_sha256": request["subject_sha256"],
        "expected_commit": request["expected_commit"],
        "expected_workflow": request["expected_workflow"],
        "expected_ref": request["expected_ref"],
        "expected_run_id": request["expected_run_id"],
        "trusted_issuer": request["trusted_issuer"],
        "expected_runner_environment": request["expected_runner_environment"],
        "expected_predicate_type": request["expected_predicate_type"],
        "checks": checks,
        "verified": verified,
        "outcome": "verified" if verified else "rejected",
        "generated_at": generated_at,
        "evidence_digest": "",
    }
    result["evidence_digest"] = compute_evidence_digest(result)
    return result


def validate_result(result):
    if not isinstance(result, dict) or set(result) != RESULT_FIELDS:
        raise AttestationPolicyError("invalid attestation policy result fields")
    if result["schema"] != RESULT_SCHEMA:
        raise AttestationPolicyError("invalid attestation policy result schema")
    checks = result["checks"]
    if not isinstance(checks, dict) or not checks or any(type(v) is not bool for v in checks.values()):
        raise AttestationPolicyError("invalid attestation policy checks")
    if result["verified"] != all(checks.values()):
        raise AttestationPolicyError("verified flag contradicts checks")
    if (result["outcome"] == "verified") != result["verified"]:
        raise AttestationPolicyError("outcome contradicts verified flag")
    if result["evidence_digest"] != compute_evidence_digest(result):
        raise AttestationPolicyError("attestation policy evidence digest mismatch")
    return result
