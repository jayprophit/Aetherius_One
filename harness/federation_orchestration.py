"""Stage 108: live Aetherius ONE federation orchestration adapter.

Connects the authoritative ``ProgrammeControlStore`` (harness/programme_control.py)
to independent Hive Mind federation nodes over the ``aetherius.federation/v1``
HTTP protocol, and from there to authenticated engineering capabilities served by
Agent-Bridge (for example ``engineering.file_read``).

Flow per programme task:

    ProgrammeControlStore task
      -> lease (authoritative store lease, session-scoped)
      -> Hive Mind federation peer discovery (/discover)
      -> authenticated delegation (POST /task, trust token, stable federation task id)
      -> structured engineering result
      -> evidence validation (runtime, protocol version, byte length, SHA-256, content)
      -> durable evidence record + digest
      -> ProgrammeControlStore.complete_task(evidence_digest=...)

Transport-level success is never treated as functional success: the returned
result must pass the caller's verification specification before the task can be
completed, otherwise the lease is released as ``blocked`` and the failure is
classified and persisted.

The adapter does not create a competing task authority; every task-state
transition goes through ProgrammeControlStore. Durable request state lives next
to the programme-control state (``federation-requests.json``), evidence records
under ``federation-evidence/`` and peer registrations in ``federation-peers.json``.

Stdlib only. No credentials are written into evidence records, and trust tokens
are stored only in the peer registration file (mode 0600), never in evidence.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from harness.capability_result_contracts import validate_capability_result, test_request_digest
from harness.programme_control import (
    ProgrammeControlError,
    ProgrammeControlStore,
    RevisionConflict,
    TaskExists,
)

SCHEMA = "aetherius.federation-orchestration/v1"
REQUEST_SCHEMA = "aetherius.federation-request/v1"
EVIDENCE_SCHEMA = "aetherius.federation-evidence/v1"
PEER_SCHEMA = "aetherius.federation-peer-registration/v1"
FEDERATION_PROTOCOL = "aetherius.federation/v1"
SOURCE_PROJECT = "Aetherius_One"
REQUEST_FILE = "federation-requests.json"
PEER_FILE = "federation-peers.json"
EVIDENCE_DIR = "federation-evidence"

# Error classification vocabulary (returned in outcomes and persisted).
ERROR_CODES = (
    "missing_capability",
    "unknown_peer",
    "invalid_authentication",
    "invalid_task_identity",
    "peer_unavailable",
    "timeout",
    "malformed_response",
    "evidence_mismatch",
    "unexpected_runtime",
    "conflict",
    "cancelled",
    "lease_expired",
    "lease_conflict",
    "interrupted",
    "reconciliation_required",
    "store_error",
)


class OrchestrationError(ValueError):
    def __init__(self, message, code="store_error", details=None):
        super().__init__(message)
        self.code = code if code in ERROR_CODES else "store_error"
        self.details = details or {}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _sha256_obj(obj):
    return _sha256_bytes(_canon(obj))


def _now(now=None):
    if now is None:
        now = time.time()
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(float(now)):
        raise OrchestrationError("time must be finite", "store_error")
    return float(now)


def _atomic_write_json(path, payload):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".fo-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path, default):
    if not os.path.exists(path):
        return copy.deepcopy(default)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _handoff_token(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def _handoff_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _strict_handoff_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    def bad_constant(_):
        raise ValueError("non-finite JSON constant")

    with open(path, encoding="utf-8") as file:
        result = json.load(file, object_pairs_hook=pairs, parse_constant=bad_constant)
    # Also rejects floating-point overflow, invalid Unicode or non-finite nested data.
    json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if not isinstance(result, dict):
        raise ValueError("JSON object required")
    return result


class HttpFederationClient:
    """Minimal aetherius.federation/v1 HTTP client (stdlib urllib)."""

    def __init__(self, timeout=10.0):
        self.timeout = float(timeout)

    def discover(self, endpoint, *, timeout=None):
        url = endpoint.rstrip("/") + "/discover"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def delegate(self, endpoint, request, *, timeout=None):
        url = endpoint.rstrip("/") + "/task"
        data = json.dumps(request).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))


def _classify_http_failure(exc, body_error=None):
    """Map transport/HTTP failures onto the error_classification vocabulary."""
    if isinstance(exc, urllib.error.HTTPError):
        code = getattr(exc, "code", None)
        if code == 403:
            return "invalid_authentication"
        if code in (400, 404, 422):
            if body_error in ("capability_unavailable", "missing_capability"):
                return "missing_capability"
            if body_error in ("permission_denied", "wrong_target"):
                return "invalid_authentication"
            if body_error in ("invalid_request", "wrong_target"):
                return "invalid_task_identity"
            return "malformed_response"
        return "peer_unavailable"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, TimeoutError):
            return "timeout"
        return "peer_unavailable"
    if isinstance(exc, (ValueError, json.JSONDecodeError)):
        return "malformed_response"
    return "peer_unavailable"


def _http_error_body(exc):
    try:
        raw = exc.read().decode("utf-8", "replace")
        body = json.loads(raw)
        if isinstance(body, dict):
            return body
    except Exception:
        pass
    return {}


def validate_result(output, response, verify):
    """Verify a returned engineering result against the caller's specification.

    Returns a list of failure dicts ``{"code", "detail"}``; empty means valid.
    ``verify`` keys (all optional):
      expected_source_runtime, expected_protocol_version, expected_node_id,
      expected_project_id, expected_bytes, expected_sha256,
      content_contains (list of substrings), manifest_fields (dict equal check),
      require_json_manifest (bool).
    """
    failures = []
    verify = verify or {}
    if not isinstance(response, dict):
        return [{"code": "malformed_response", "detail": "response is not an object"}]
    if not isinstance(output, dict):
        return [{"code": "malformed_response", "detail": "result output is not an object"}]
    if output.get("ok") is False:
        err = output.get("error") if isinstance(output.get("error"), dict) else {}
        failures.append({"code": "remote_reported_failure",
                         "detail": "capability reported failure: %s" % str(err.get("code", "error"))[:120]})

    if "expected_node_id" in verify and response.get("node_id") != verify["expected_node_id"]:
        failures.append({"code": "unexpected_runtime",
                         "detail": "node_id %r != %r" % (response.get("node_id"), verify["expected_node_id"])})
    if "expected_project_id" in verify and response.get("project_id") != verify["expected_project_id"]:
        failures.append({"code": "unexpected_runtime",
                         "detail": "project_id %r != %r" % (response.get("project_id"), verify["expected_project_id"])})
    if "expected_source_runtime" in verify and output.get("source_runtime") != verify["expected_source_runtime"]:
        failures.append({"code": "unexpected_runtime",
                         "detail": "source_runtime %r != %r" % (output.get("source_runtime"), verify["expected_source_runtime"])})
    if "expected_protocol_version" in verify and output.get("protocol_version") != verify["expected_protocol_version"]:
        failures.append({"code": "malformed_response",
                         "detail": "protocol_version %r != %r" % (output.get("protocol_version"), verify["expected_protocol_version"])})

    content = output.get("content")
    content_bytes = None
    if isinstance(content, str):
        content_bytes = content.encode("utf-8")
    if "expected_bytes" in verify:
        if content_bytes is None:
            failures.append({"code": "malformed_response", "detail": "content missing for byte check"})
        elif output.get("bytes") != verify["expected_bytes"] or len(content_bytes) != verify["expected_bytes"]:
            failures.append({"code": "evidence_mismatch",
                             "detail": "bytes reported %r actual %d expected %r" % (
                                 output.get("bytes"), len(content_bytes), verify["expected_bytes"])})
    if "expected_sha256" in verify:
        if content_bytes is None:
            failures.append({"code": "malformed_response", "detail": "content missing for digest check"})
        else:
            actual = _sha256_bytes(content_bytes)
            if output.get("sha256") != actual:
                failures.append({"code": "evidence_mismatch",
                                 "detail": "reported sha256 does not match returned content"})
            if actual != verify["expected_sha256"]:
                failures.append({"code": "evidence_mismatch",
                                 "detail": "content sha256 %s != expected %s" % (actual, verify["expected_sha256"])})
    for needle in verify.get("content_contains", []) or []:
        if not isinstance(content, str) or needle not in content:
            failures.append({"code": "evidence_mismatch", "detail": "content missing required text: %r" % (needle,)})
    if verify.get("require_json_manifest") or verify.get("manifest_fields"):
        if not isinstance(content, str):
            failures.append({"code": "malformed_response", "detail": "manifest content missing"})
        else:
            try:
                manifest = json.loads(content)
            except ValueError:
                manifest = None
                failures.append({"code": "malformed_response", "detail": "manifest content is not valid JSON"})
            if isinstance(manifest, dict):
                for key, expected in (verify.get("manifest_fields") or {}).items():
                    if manifest.get(key) != expected:
                        failures.append({"code": "evidence_mismatch",
                                         "detail": "manifest field %r %r != %r" % (key, manifest.get(key), expected)})
            elif manifest is not None:
                failures.append({"code": "malformed_response", "detail": "manifest is not a JSON object"})
    return failures


class FederationOrchestrator:
    """Connects ProgrammeControlStore tasks to Hive Mind federation peers."""

    def __init__(self, store, session, *, client=None, clock=None):
        if not isinstance(store, ProgrammeControlStore):
            raise OrchestrationError("ProgrammeControlStore required", "store_error")
        if not isinstance(session, str) or not session:
            raise OrchestrationError("session identity required", "store_error")
        self.store = store
        self.session = session
        self.state_dir = store.state_dir
        self.client = client or HttpFederationClient()
        self._clock = clock or time.time
        self.requests_path = os.path.join(self.state_dir, REQUEST_FILE)
        self.peers_path = os.path.join(self.state_dir, PEER_FILE)
        self.evidence_dir = os.path.join(self.state_dir, EVIDENCE_DIR)

    # ----- introspection -----

    def capabilities(self):
        return {"schema": SCHEMA, "federation_protocol": FEDERATION_PROTOCOL,
                "source_project": SOURCE_PROJECT, "task_authority": "ProgrammeControlStore",
                "peer_discovery": True, "authenticated_delegation": True,
                "evidence_validation": True, "durable_requests": True,
                "idempotency_keys": True, "cancellation": True, "recovery": True,
                "error_classification": list(ERROR_CODES)}

    # ----- durable request state -----

    def _load_requests(self):
        return _read_json(self.requests_path, {"schema": REQUEST_SCHEMA, "requests": {}})

    def _save_requests(self, data):
        data["schema"] = REQUEST_SCHEMA
        _atomic_write_json(self.requests_path, data)

    def _load_peers(self):
        return _read_json(self.peers_path, {"schema": PEER_SCHEMA, "peers": {}})

    def _save_peers(self, data):
        data["schema"] = PEER_SCHEMA
        _atomic_write_json(self.peers_path, data)
        try:
            os.chmod(self.peers_path, 0o600)
        except OSError:
            pass

    # ----- peer registry -----

    def register_peer(self, endpoint, trust_token, *, node_id=None, expect_project=None,
                      timeout=None):
        """Discover a federation node and register it as an authenticated peer."""
        if not isinstance(endpoint, str) or not endpoint.startswith(("http://", "https://")):
            raise OrchestrationError("http endpoint required", "unknown_peer")
        if not isinstance(trust_token, str) or not trust_token:
            raise OrchestrationError("trust token required", "invalid_authentication")
        try:
            descriptor = self.client.discover(endpoint, timeout=timeout)
        except Exception as exc:
            raise OrchestrationError("peer discovery failed: " + type(exc).__name__,
                                     _classify_http_failure(exc), {"endpoint": endpoint})
        if not isinstance(descriptor, dict) or descriptor.get("protocol_version") != FEDERATION_PROTOCOL:
            raise OrchestrationError("unexpected federation protocol", "malformed_response")
        pid = descriptor.get("node_id")
        if not isinstance(pid, str) or not pid:
            raise OrchestrationError("peer descriptor missing node_id", "malformed_response")
        if node_id is not None and pid != node_id:
            raise OrchestrationError("peer identity mismatch", "unexpected_runtime",
                                     {"expected": node_id, "actual": pid})
        if expect_project is not None and descriptor.get("project_id") != expect_project:
            raise OrchestrationError("peer project mismatch", "unexpected_runtime",
                                     {"expected": expect_project, "actual": descriptor.get("project_id")})
        caps = descriptor.get("capabilities")
        if not isinstance(caps, list):
            raise OrchestrationError("peer descriptor capabilities invalid", "malformed_response")
        data = self._load_peers()
        data["peers"][pid] = {"endpoint": endpoint.rstrip("/"), "trust_token": trust_token,
                              "descriptor": descriptor, "registered_at": _now(self._clock())}
        self._save_peers(data)
        return copy.deepcopy(descriptor)

    def peers(self):
        data = self._load_peers()
        return {pid: {"endpoint": rec["endpoint"], "descriptor": copy.deepcopy(rec["descriptor"])}
                for pid, rec in data["peers"].items()}

    def capability_map(self):
        out = {}
        for pid, rec in self.peers().items():
            for cap in rec["descriptor"].get("capabilities", []):
                out.setdefault(cap, []).append(pid)
        for cap in out:
            out[cap].sort()
        return out

    # ----- evidence -----

    def _evidence_path(self, task_id):
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(task_id))
        return os.path.join(self.evidence_dir, safe + ".json")

    def evidence_for(self, task_id):
        path = self._evidence_path(task_id)
        if not os.path.exists(path):
            raise OrchestrationError("no evidence recorded for task " + str(task_id), "store_error")
        with open(path, encoding="utf-8") as f:
            evidence = json.load(f)
        digest = evidence.get("evidence_digest")
        body = {k: v for k, v in evidence.items() if k != "evidence_digest"}
        actual = "sha256:" + _sha256_obj(body)
        return {"evidence": evidence, "digest": digest, "digest_valid": actual == digest}

    def export_review_handoff(self, task_id):
        """Return only a verified local file-read binding, without dispatch or mutation.

        This is not an independent review, authenticated attestation or evidence
        that a subsequently changed task remains completed.
        """
        def require(condition):
            if not condition:
                raise ValueError("handoff binding invalid")

        def authoritative():
            # Store getter supplies task authority; strict decoding additionally
            # refuses ambiguous persisted state (the regular getter uses JSON).
            current = self.store.get_task(task_id)
            snapshot = _strict_handoff_json(self.store.state_path)
            body = current.get("body")
            require(isinstance(body, dict) and body.get("task_id") == task_id)
            require(current.get("status") == "completed" and current.get("lease") is None
                    and body.get("status") == "completed")
            require(snapshot.get("tasks", {}).get(task_id, {}).get("body") == body
                    and task_id not in snapshot.get("leases", {}))
            completion = body.get("completion")
            require(isinstance(completion, dict))
            digest = completion.get("evidence_digest")
            require(isinstance(digest, str) and digest.startswith("sha256:") and _handoff_hash(digest[7:]))
            return body, digest

        try:
            require(_handoff_token(task_id) and task_id.startswith("TASK-"))
            first_body, digest = authoritative()
            path = self._evidence_path(task_id)
            require(os.path.realpath(path) == os.path.join(os.path.realpath(self.evidence_dir), task_id + ".json")
                    and os.path.realpath(self.evidence_dir) == os.path.join(os.path.realpath(self.state_dir), EVIDENCE_DIR)
                    and os.path.isfile(path))
            record = _strict_handoff_json(path)
            require(record.get("schema") == EVIDENCE_SCHEMA and record.get("task_id") == task_id
                    and record.get("capability") == "engineering.file_read"
                    and record.get("source_runtime") == SOURCE_PROJECT)
            require(record.get("evidence_digest") == digest
                    and "sha256:" + _sha256_obj({k: v for k, v in record.items() if k != "evidence_digest"}) == digest)
            idem = record.get("idempotency_key")
            payload_sha = record.get("payload_sha256")
            node = record.get("destination_node")
            runtime = record.get("destination_runtime")
            require(all(_handoff_token(value) for value in (idem, node, runtime)) and _handoff_hash(payload_sha))
            fed_id = record.get("federation_task_id")
            require(fed_id == "%s|engineering.file_read|%s" % (idem, payload_sha[:16]))
            requests = _strict_handoff_json(self.requests_path)
            require(requests.get("schema") == REQUEST_SCHEMA)
            req = requests.get("requests", {}).get(idem)
            require(isinstance(req, dict) and req.get("schema") == REQUEST_SCHEMA and req.get("state") == "completed")
            require(all(req.get(key) == value for key, value in {
                "task_id": task_id, "idempotency_key": idem, "federation_task_id": fed_id,
                "capability": "engineering.file_read", "source_project": SOURCE_PROJECT,
                "payload_sha256": payload_sha, "peer_id": node, "destination_runtime": runtime,
                "evidence_digest": digest, "correlation_id": record.get("correlation_id")
            }.items()))
            require(isinstance(req.get("payload"), dict) and _sha256_obj(req["payload"]) == payload_sha)
            result = record.get("result")
            require(isinstance(result, dict) and result.get("ok") is True)
            require(record.get("result_runtime") == result.get("source_runtime") == "Agent-Bridge"
                    and record.get("result_protocol_version") == result.get("protocol_version") == "agent-bridge.v1")
            require(isinstance(result.get("content"), str))
            data = result["content"].encode("utf-8")
            result_bytes = result.get("bytes")
            result_sha = result.get("sha256")
            require(type(result_bytes) is int and 0 <= result_bytes <= 2**63 - 1
                    and result_bytes == len(data) and _handoff_hash(result_sha) and _sha256_bytes(data) == result_sha)
            verification = req.get("verify")
            validation = record.get("validation")
            require(isinstance(verification, dict) and isinstance(validation, dict)
                    and validation.get("ok") is True and validation.get("checks") == sorted(verification))
            require(not validate_result(result, {"node_id": node, "project_id": runtime}, verification))
            require(authoritative() == (first_body, digest))
            handoff = {
                "schema": "aetherius.federation-review-handoff/v1", "task_id": task_id,
                "federation_task_id": fed_id, "capability": "engineering.file_read",
                "destination_node": node, "destination_runtime": runtime,
                "result_runtime": "Agent-Bridge", "result_protocol_version": "agent-bridge.v1",
                "evidence_digest": digest, "result_sha256": result_sha, "result_bytes": result_bytes,
                "scope": "verified-local-file-read-not-independent-acceptance",
            }
            handoff["handoff_digest"] = "sha256:" + _sha256_obj(handoff)
            return handoff
        except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError) as exc:
            raise OrchestrationError("local review handoff refused: invalid or unavailable evidence binding",
                                     "evidence_mismatch") from None

    # ----- dispatch -----

    def _failure(self, request, code, detail):
        request["state"] = "failed"
        request["error"] = {"code": code, "detail": str(detail)[:500]}
        request["updated_at"] = _now(self._clock())
        return {"ok": False, "task_id": request["task_id"], "status": "failed",
                "error": copy.deepcopy(request["error"]), "classification": code,
                "federation_task_id": request["federation_task_id"]}

    def _release(self, task_id, status, lease_id):
        if not lease_id:
            return
        try:
            self.store.release_lease(task_id, session=self.session, status=status,
                                     now=self._clock(), lease_id=lease_id)
        except ProgrammeControlError:
            pass

    def dispatch_task(self, task_id, *, capability, payload, peer_id=None, lease_seconds=300.0,
                      timeout=None, verify=None, correlation_id=None, idempotency_key=None,
                      expected_revision=None, now=None, manage_lease=True, expected_lease_id=None):
        """Lease a programme task, delegate it through Hive Mind, verify, complete."""
        at = _now(now if now is not None else self._clock())
        if not isinstance(capability, str) or not capability:
            raise OrchestrationError("capability required", "missing_capability")
        if not isinstance(payload, dict):
            raise OrchestrationError("payload must be an object", "store_error")
        if capability == "engineering.test_execute" and test_request_digest(payload) is None:
            return {"ok": False, "task_id": task_id, "status": "failed",
                    "classification": "invalid_test_request",
                    "error": {"code": "invalid_test_request",
                              "detail": "explicit bounded unittest and input selection required; not dispatched"}}
        idem = idempotency_key if idempotency_key is not None else task_id
        if not isinstance(idem, str) or not idem:
            raise OrchestrationError("idempotency key required", "store_error")
        payload_digest = _sha256_obj(payload)
        requests = self._load_requests()
        existing = requests["requests"].get(idem)

        if existing is not None:
            if (existing.get("task_id") != task_id or existing.get("capability") != capability
                    or existing.get("payload_sha256") != payload_digest
                    or (existing.get("verify") or {}) != (verify or {})
                    or (peer_id is not None and existing.get("peer_id") not in (None, peer_id))):
                raise OrchestrationError(
                    "conflicting request for idempotency key %s: task, capability, payload, verification or peer differs" % idem,
                    "conflict",
                    {"task_id": existing.get("task_id"), "capability": existing.get("capability")})
            if existing.get("state") == "completed":
                # A pre-contract historical completion is not automatically
                # proof of functional success on replay. Recheck the exact
                # retained evidence, not a fresh dispatch or cached label.
                if manage_lease and capability.startswith("engineering.") and capability != "engineering.file_read":
                    try:
                        ev = self.evidence_for(task_id)
                        record = ev["evidence"]
                        valid, _, _ = validate_capability_result(capability, record["result"], payload)
                        authoritative = self.store.get_task(task_id)
                        if (not ev["digest_valid"] or not valid
                                or record.get("task_id") != task_id or record.get("payload_sha256") != payload_digest
                                or record.get("capability") != capability
                                or record.get("evidence_digest") != existing.get("evidence_digest")
                                or authoritative.get("status") != "completed"
                                or authoritative.get("body",{}).get("completion",{}).get("evidence_digest") != existing.get("evidence_digest")):
                            raise ValueError("retained completion evidence does not meet contract")
                    except (OSError, ValueError, KeyError, TypeError, ProgrammeControlError):
                        return {"ok": False, "task_id":task_id, "status":"failed",
                                "classification":"reconciliation_required",
                                "error":{"code":"reconciliation_required",
                                         "detail":"historical completion evidence not contract-qualified; no replay"}}
                result = copy.deepcopy(existing)
                result["duplicate_suppressed"] = True
                result["ok"] = True
                result["status"] = "completed"
                return result
            if existing.get("state") == "cancelled":
                return {"ok": False, "task_id": existing["task_id"], "status": "cancelled",
                        "error": {"code": "cancelled", "detail": "request was cancelled"},
                        "classification": "cancelled",
                        "federation_task_id": existing.get("federation_task_id")}
            # A retry must remain on the original authority. A different peer
            # could execute the same logical operation as a completely new task.
            bound_peer = existing.get("peer_id")
            if bound_peer:
                peer_id = bound_peer
            elif existing.get("state") in ("dispatched", "interrupted", "failed") and capability in (
                    "engineering.implement", "engineering.checkpoint", "engineering.test_execute"):
                return {"ok": False, "task_id": task_id, "status": "failed",
                        "classification": "reconciliation_required",
                        "error": {"code": "reconciliation_required",
                                  "detail": "uncertain mutating dispatch lacks bound peer"}}
            request = existing
            request["attempts"] = int(request.get("attempts", 0)) + 1
        else:
            fed_task_id = "%s|%s|%s" % (idem, capability, payload_digest[:16])
            request = {"schema": REQUEST_SCHEMA, "task_id": task_id, "idempotency_key": idem,
                       "correlation_id": correlation_id or ("corr-" + _sha256_obj(
                           {"task": task_id, "idem": idem, "cap": capability})[:24]),
                       "federation_task_id": fed_task_id, "capability": capability,
                       "payload": copy.deepcopy(payload), "payload_sha256": payload_digest,
                       "source_project": SOURCE_PROJECT, "verify": copy.deepcopy(verify or {}),
                       "state": "prepared", "attempts": 1, "created_at": at, "updated_at": at}

        # Acquire the authoritative lease before any dispatch (unless the caller, e.g.
        # the scheduler adapter, already owns it and supplies expected_lease_id).
        try:
            if not manage_lease:
                current = self.store.get_task(task_id, now=at)
                held = current.get("lease") or {}
                if (not expected_lease_id or held.get("lease_id") != expected_lease_id
                        or held.get("session") != self.session or held.get("expires_at", 0) <= at):
                    return self._store_failure(request, "lease_conflict",
                                               "caller does not hold the expected active lease")
                lease = {"lease": {"lease_id": expected_lease_id, "expires_at": held["expires_at"]}}
            elif expected_revision is not None:
                lease = self.store.acquire_lease(task_id, session=self.session,
                                                 lease_seconds=lease_seconds, now=at,
                                                 expected_revision=expected_revision)
            else:
                lease = self.store.acquire_lease(task_id, session=self.session,
                                                 lease_seconds=lease_seconds, now=at)
        except RevisionConflict as exc:
            return self._store_failure(request, "conflict", str(exc))
        except ProgrammeControlError as exc:
            message = str(exc)
            if "unknown task" in message:
                code = "invalid_task_identity"
            elif "expired" in message:
                code = "lease_expired"
            elif "leased by" in message:
                code = "lease_conflict"
            else:
                code = "store_error"
            return self._store_failure(request, code, message)
        request["lease_id"] = lease["lease"]["lease_id"]
        request["lease_expires_at"] = lease["lease"]["expires_at"]

        peers_data = self._load_peers()
        selected = None
        if peer_id is not None:
            rec = peers_data["peers"].get(peer_id)
            if rec is None:
                return self._fail_with_release(requests, request, "unknown_peer", "unknown peer: " + str(peer_id), release=manage_lease)
            selected = (peer_id, rec)
        else:
            candidates = []
            for pid, rec in peers_data["peers"].items():
                if capability in (rec["descriptor"].get("capabilities") or []):
                    candidates.append((pid, rec))
            if not candidates:
                return self._fail_with_release(requests, request, "missing_capability",
                                               "no registered peer advertises " + capability, release=manage_lease)
            candidates.sort(key=lambda item: item[0])
            selected = candidates[0]
        pid, peer_rec = selected
        if capability not in (peer_rec["descriptor"].get("capabilities") or []):
            return self._fail_with_release(requests, request, "missing_capability",
                                           "peer %s does not advertise %s" % (pid, capability), release=manage_lease)
        bound_endpoint = request.get("destination_endpoint")
        bound_project = request.get("destination_runtime")
        if ((bound_endpoint and bound_endpoint != peer_rec["endpoint"])
                or (bound_project and bound_project != peer_rec["descriptor"].get("project_id"))):
            return self._fail_with_release(requests, request, "reconciliation_required",
                                           "previous dispatch authority changed endpoint/project; do not replay",
                                           release=manage_lease)
        request["peer_id"] = pid
        request["destination_runtime"] = peer_rec["descriptor"].get("project_id")
        request["destination_endpoint"] = peer_rec["endpoint"]
        request["federation_task_id"] = request.get("federation_task_id") or (
            "%s|%s|%s" % (idem, capability, payload_digest[:16]))

        request["state"] = "dispatched"
        request["dispatch_started_at"] = _now(self._clock())
        request["updated_at"] = _now(self._clock())
        requests["requests"][idem] = request
        self._save_requests(requests)

        wire = {"protocol_version": FEDERATION_PROTOCOL, "task_id": request["federation_task_id"],
                "source_node": "Aetherius_One", "source_project": SOURCE_PROJECT,
                "target_node": pid, "target_project": peer_rec["descriptor"].get("project_id"),
                "capability": capability, "payload": payload,
                "trust_token": peer_rec["trust_token"]}
        try:
            response = self.client.delegate(peer_rec["endpoint"], wire, timeout=timeout)
        except Exception as exc:
            code = _classify_http_failure(exc, _http_error_body(exc).get("error") if isinstance(exc, urllib.error.HTTPError) else None)
            return self._fail_with_release(requests, request, code, "%s: %s" % (type(exc).__name__, exc), release=manage_lease)

        if not isinstance(response, dict) or response.get("task_id") != request["federation_task_id"]:
            return self._fail_with_release(requests, request, "malformed_response",
                                           "response missing or mismatched task_id", release=manage_lease)
        if response.get("status") != "completed":
            err = response.get("error") if isinstance(response.get("error"), dict) else {}
            code = err.get("code", "malformed_response")
            mapped = {"capability_unavailable": "missing_capability",
                      "permission_denied": "invalid_authentication",
                      "wrong_target": "invalid_authentication",
                      "invalid_request": "invalid_task_identity"}.get(code, "malformed_response")
            return self._fail_with_release(requests, request, mapped,
                                           "%s: %s" % (code, err.get("message", "remote failure")), release=manage_lease)

        output = response.get("output")
        failures = validate_result(output, response, request.get("verify") or {})
        if failures:
            primary = "evidence_mismatch"
            if any(f["code"] == "unexpected_runtime" for f in failures):
                primary = "unexpected_runtime"
            request["validation_failures"] = failures
            outcome = self._fail_with_release(requests, request, primary,
                                              "; ".join(f["detail"] for f in failures)[:500], release=manage_lease)
            outcome["validation_failures"] = failures
            return outcome

        # Scheduler-owned dispatches intentionally return the envelope to the
        # scheduler's stricter adapter, which owns the task completion. The
        # direct route is also an authority and must apply the same functional
        # contracts before it writes completion evidence.
        if manage_lease and capability.startswith("engineering.") and capability != "engineering.file_read":
            valid, classification, why = validate_capability_result(capability, output, payload)
            if not valid:
                request["validation_failures"] = [{"code": classification, "detail": why}]
                return self._fail_with_release(requests, request, classification,
                                               "capability contract rejected result: " + why, release=True)

        # Fence slow or superseded responses before writing the canonical
        # evidence path. The final completion/release also uses the exact lease.
        if manage_lease:
            at_now = _now(self._clock())
            current = self.store.get_task(task_id, now=at_now)
            held = current.get("lease") or {}
            if (held.get("session") != self.session or held.get("lease_id") != request["lease_id"]
                    or held.get("expires_at", 0) <= at_now):
                return self._fail_with_release(requests, request, "lease_expired",
                                               "authoritative lease no longer current; response held",
                                               release=False)

        evidence_body = {"schema": EVIDENCE_SCHEMA, "task_id": task_id,
                         "correlation_id": request["correlation_id"],
                         "idempotency_key": idem,
                         "federation_task_id": request["federation_task_id"],
                         "capability": capability,
                         "source_runtime": SOURCE_PROJECT,
                         "destination_runtime": request.get("destination_runtime"),
                         "destination_node": pid,
                         "result_runtime": output.get("source_runtime"),
                         "result_protocol_version": output.get("protocol_version"),
                         "payload_sha256": payload_digest,
                         "result": copy.deepcopy(output),
                         "response_evidence": copy.deepcopy(response.get("evidence") or {}),
                         "duplicate_suppressed_by_peer": bool(response.get("duplicate_suppressed")),
                         "validation": {"ok": True, "checks": sorted((request.get("verify") or {}).keys())},
                         "recorded_at": _now(self._clock())}
        digest = "sha256:" + _sha256_obj(evidence_body)
        evidence = dict(evidence_body)
        evidence["evidence_digest"] = digest
        os.makedirs(self.evidence_dir, exist_ok=True)
        _atomic_write_json(self._evidence_path(task_id), evidence)
        request["evidence_digest"] = digest
        request["evidence_path"] = self._evidence_path(task_id)
        if not manage_lease:
            request["state"] = "awaiting_completion"
            request["completed_at"] = _now(self._clock())
            request["updated_at"] = request["completed_at"]
            requests["requests"][idem] = request
            self._save_requests(requests)
            return {"ok": True, "task_id": task_id, "status": "awaiting_completion",
                    "classification": "completed", "evidence_digest": digest,
                    "evidence_path": request["evidence_path"],
                    "federation_task_id": request["federation_task_id"],
                    "correlation_id": request["correlation_id"], "peer_id": pid,
                    "destination_runtime": request.get("destination_runtime"),
                    "result_runtime": output.get("source_runtime"),
                    "result": copy.deepcopy(output), "duplicate_suppressed": bool(response.get("duplicate_suppressed"))}
        try:
            completed = self.store.complete_task(task_id, session=self.session,
                                                 evidence_digest=digest,
                                                 result_summary="federated %s via %s" % (capability, pid),
                                                 now=self._clock(), lease_id=request["lease_id"])
        except ProgrammeControlError as exc:
            return self._fail_with_release(requests, request, "store_error", str(exc))
        request["state"] = "completed"
        request["completed_at"] = _now(self._clock())
        request["updated_at"] = request["completed_at"]
        request.pop("error", None)
        requests["requests"][idem] = request
        self._save_requests(requests)
        return {"ok": True, "task_id": task_id, "status": "completed",
                "classification": "completed", "evidence_digest": digest,
                "evidence_path": request["evidence_path"],
                "federation_task_id": request["federation_task_id"],
                "correlation_id": request["correlation_id"],
                "peer_id": pid, "destination_runtime": request.get("destination_runtime"),
                "result_runtime": output.get("source_runtime"),
                "programme_revision": completed["revision"],
                "duplicate_suppressed": bool(response.get("duplicate_suppressed"))}

    def _store_failure(self, request, code, detail):
        request["state"] = "failed"
        request["error"] = {"code": code, "detail": str(detail)[:500]}
        request["updated_at"] = _now(self._clock())
        requests = self._load_requests()
        requests["requests"][request["idempotency_key"]] = request
        self._save_requests(requests)
        return {"ok": False, "task_id": request["task_id"], "status": "failed",
                "classification": code, "error": copy.deepcopy(request["error"]),
                "federation_task_id": request.get("federation_task_id")}

    def _fail_with_release(self, requests, request, code, detail, release=True):
        outcome = self._failure(request, code, detail)
        if release:
            self._release(request["task_id"], "blocked", request.get("lease_id"))
        requests["requests"][request["idempotency_key"]] = request
        self._save_requests(requests)
        return outcome

    def dispatch_next_eligible(self, *, capability, **kwargs):
        """Dispatch the first eligible task from the authoritative ready queue."""
        ready = self.store.eligible_tasks(session=self.session, now=self._clock())
        if not ready:
            return None
        task_id = ready[0]["task_id"]
        body = self.store.get_task(task_id, now=self._clock())["body"]
        payload = body.get("federation_payload")
        if not isinstance(payload, dict):
            raise OrchestrationError("task %s has no federation_payload" % task_id, "store_error")
        verify = body.get("federation_verify") if isinstance(body.get("federation_verify"), dict) else {}
        return self.dispatch_task(task_id, capability=capability, payload=payload, verify=verify, **kwargs)

    # ----- cancellation and recovery -----

    def cancel_task(self, task_id, *, reason="cancelled by operator", now=None):
        at = _now(now if now is not None else self._clock())
        requests = self._load_requests()
        changed = False
        for idem, request in requests["requests"].items():
            if request.get("task_id") != task_id:
                continue
            if request.get("state") in ("prepared", "dispatched", "interrupted"):
                request["state"] = "cancelled"
                request["error"] = {"code": "cancelled", "detail": str(reason)[:500]}
                request["updated_at"] = at
                changed = True
        if changed:
            self._save_requests(requests)
        try:
            self.store.release_lease(task_id, session=self.session, status="cancelled", now=at)
            released = True
        except ProgrammeControlError as exc:
            released = False
            detail = str(exc)
        if not changed and not released:
            return {"ok": False, "task_id": task_id, "classification": "store_error",
                    "error": {"code": "store_error", "detail": "no owned lease or in-flight request"}}
        return {"ok": True, "task_id": task_id, "status": "cancelled", "lease_released": released,
                "classification": "cancelled"}

    def recover(self, *, now=None):
        """Recover after interruption: expire stale leases, mark interrupted dispatches."""
        at = _now(now if now is not None else self._clock())
        recovered = self.store.recover_expired_leases(now=at, session=self.session)
        requests = self._load_requests()
        interrupted = []
        changed = False
        for idem, request in requests["requests"].items():
            if request.get("state") == "dispatched":
                request["state"] = "interrupted"
                request["updated_at"] = at
                interrupted.append(request["task_id"])
                changed = True
        if changed:
            self._save_requests(requests)
        return {"schema": SCHEMA, "expired_leases": recovered["recovered"],
                "interrupted_requests": interrupted, "revision": recovered["revision"]}
