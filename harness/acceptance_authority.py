"""Atomic authorised acceptance authority for Aetherius ONE independent evidence.

Acceptance requires a cryptographically signed one-use challenge from an
enrolled reviewer identity (distinct from owner/controller/verifier), bound to
the exact acceptance request digest, decision, reason and policy version.
Decisions are recorded atomically under the state lock; replay, stale evidence,
duplicate acceptance and unsigned/text-only authority fail closed.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from .identity import IdentityError, IdentityStore
from .store import JsonStore

DOC = "acceptance_authority"
SCHEMA = "aetherius.acceptance-registry/v1"
SHA_RE = re.compile(r"sha256:[0-9a-f]{64}")
COMMIT_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
ACCEPTANCE_ID_RE = re.compile(r"ACC-[A-Z0-9]+(?:-[A-Z0-9]+)*-[0-9]{4}")
DECISIONS = frozenset({"accept", "reject"})


class AcceptanceError(ValueError):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(obj):
    return "sha256:" + hashlib.sha256(canonical(obj)).hexdigest()


def _request_digest(request):
    return digest({k: v for k, v in request.items() if k != "request_digest"})


def validate_request(request, *, now=None):
    fields = {"acceptance_id", "request_id", "requirement_ids", "candidate_commit", "criteria_digest",
              "verification_evidence_digest", "attestation_evidence_digest", "verification_verified",
              "attestation_verified", "eligible_for_independent_acceptance", "controller_id", "verifier_id",
              "reviewer_id", "policy_version", "valid_until"}
    if not isinstance(request, dict) or set(request) != fields:
        raise AcceptanceError("invalid acceptance request fields")
    if not isinstance(request["acceptance_id"], str) or not ACCEPTANCE_ID_RE.fullmatch(request["acceptance_id"]):
        raise AcceptanceError("invalid acceptance_id")
    if not isinstance(request["request_id"], str) or not request["request_id"].startswith("VR-"):
        raise AcceptanceError("invalid verification request_id")
    reqs = request["requirement_ids"]
    if not isinstance(reqs, list) or not reqs or len(set(reqs)) != len(reqs) or any(
            not isinstance(x, str) or not re.fullmatch(r"[A-Z]{2,6}-[0-9]{3,6}", x) for x in reqs):
        raise AcceptanceError("invalid requirement_ids")
    if not isinstance(request["candidate_commit"], str) or not COMMIT_RE.fullmatch(request["candidate_commit"]):
        raise AcceptanceError("invalid candidate_commit")
    for key in ("criteria_digest", "verification_evidence_digest", "attestation_evidence_digest"):
        if not isinstance(request[key], str) or not SHA_RE.fullmatch(request[key]):
            raise AcceptanceError("invalid " + key)
    for key in ("verification_verified", "attestation_verified", "eligible_for_independent_acceptance"):
        if type(request[key]) is not bool or request[key] is not True:
            raise AcceptanceError("acceptance requires verified, attested and eligible evidence: " + key)
    for key in ("controller_id", "verifier_id", "reviewer_id", "policy_version"):
        if not isinstance(request[key], str) or not request[key].strip() or len(request[key]) > 512:
            raise AcceptanceError("invalid " + key)
    if request["controller_id"] == request["verifier_id"]:
        raise AcceptanceError("controller and verifier identities must differ")
    if request["reviewer_id"] in (request["controller_id"], request["verifier_id"]):
        raise AcceptanceError("acceptance reviewer must be distinct from controller and verifier")
    if type(request["valid_until"]) is not int or request["valid_until"] <= 0:
        raise AcceptanceError("invalid valid_until")
    if now is not None and now > request["valid_until"]:
        raise AcceptanceError("acceptance request expired")
    return request


class AcceptanceAuthority:
    def __init__(self, root, owner_key=None):
        self.store = JsonStore(root)
        self.identity = IdentityStore(root, owner_key=owner_key)

    def _empty(self):
        return {"schema": SCHEMA, "requests": {}, "decisions": {}, "accepted_requirements": {}, "audit": []}

    def _read(self):
        d = self.store.read(DOC, self._empty())
        if not isinstance(d, dict) or d.get("schema") != SCHEMA or not isinstance(d.get("requests"), dict) \
                or not isinstance(d.get("decisions"), dict) or not isinstance(d.get("accepted_requirements"), dict) \
                or not isinstance(d.get("audit"), list):
            raise AcceptanceError("malformed acceptance registry")
        return d

    def prepare_request_authorization(self, request, owner_id, *, ttl=300):
        """Create a one-use owner challenge for authenticating an acceptance request."""
        validate_request(request)
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise AcceptanceError("owner_id required")
        rd = _request_digest(request)
        try:
            ch = self.identity.request_challenge("owner", owner_id, "acceptance.request", rd, ttl=ttl)
        except IdentityError as exc:
            raise AcceptanceError("owner identity unavailable for request authorization: " + str(exc)) from exc
        return {"request_digest": rd, "challenge": ch["payload"]}

    def record_request(self, request, signed_payload, signature_b64, *, now=None):
        """Record an acceptance request only with an authenticated owner signature bound to its digest."""
        now = int(time.time()) if now is None else int(now)
        validate_request(request, now=now)
        rd = _request_digest(request)
        if not isinstance(signed_payload, dict) or signed_payload.get("role") != "owner" \
                or signed_payload.get("action") != "acceptance.request" \
                or signed_payload.get("binding_digest") != rd:
            raise AcceptanceError("owner-signed acceptance request authorization required")
        lock = self.store.lock(DOC, timeout=10)
        try:
            d = self._read()
            if request["acceptance_id"] in d["requests"]:
                raise AcceptanceError("duplicate acceptance id")
            if request["acceptance_id"] in d["decisions"]:
                raise AcceptanceError("acceptance already decided")
            try:
                verified = self.identity.verify(signed_payload, signature_b64, action="acceptance.request",
                                                binding_digest=rd)
            except IdentityError as exc:
                raise AcceptanceError("acceptance request authorization failed: " + str(exc)) from exc
            if not verified.get("verified") or verified.get("role") != "owner":
                raise AcceptanceError("owner signature not verified")
            rec = dict(request)
            rec["request_digest"] = rd
            rec["recorded_at"] = now
            rec["state"] = "pending"
            rec["authorized_by"] = verified["actor"]
            rec["authorization_challenge_id"] = signed_payload.get("challenge_id")
            d["requests"][request["acceptance_id"]] = rec
            d["audit"].append({"at": now, "event": "acceptance_requested", "acceptance_id": request["acceptance_id"],
                               "request_digest": rd, "requirement_ids": request["requirement_ids"],
                               "authorized_by": verified["actor"]})
            self.store.write(DOC, d)
            return rec
        finally:
            self.store.unlock(lock)

    def prepare_decision(self, acceptance_id, decision, reason, reviewer_id, *, ttl=300, now=None):
        now = int(time.time()) if now is None else int(now)
        if decision not in DECISIONS:
            raise AcceptanceError("decision must be accept or reject")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2048:
            raise AcceptanceError("decision reason required")
        d = self._read()
        req = d["requests"].get(acceptance_id)
        if req is None:
            raise AcceptanceError("unknown acceptance request")
        if acceptance_id in d["decisions"]:
            raise AcceptanceError("acceptance already decided")
        if now > req["valid_until"]:
            raise AcceptanceError("acceptance request expired")
        if reviewer_id != req["reviewer_id"]:
            raise AcceptanceError("reviewer is not the authorised acceptance identity")
        binding = {"acceptance_id": acceptance_id, "request_digest": req["request_digest"],
                   "decision": decision, "reason": reason, "policy_version": req["policy_version"],
                   "reviewer_id": reviewer_id}
        bd = digest(binding)
        try:
            ch = self.identity.request_challenge("reviewer", reviewer_id, "acceptance.decide", bd, ttl=ttl)
        except IdentityError as exc:
            raise AcceptanceError("reviewer identity unavailable: " + str(exc)) from exc
        return {"binding": binding, "binding_digest": bd, "challenge": ch["payload"]}

    def record_decision(self, acceptance_id, signed_payload, signature_b64, *, decision, reason,
                        policy_version, current_candidates=None, now=None):
        now = int(time.time()) if now is None else int(now)
        if decision not in DECISIONS:
            raise AcceptanceError("decision must be accept or reject")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2048:
            raise AcceptanceError("decision reason required")
        lock = self.store.lock(DOC, timeout=10)
        try:
            d = self._read()
            req = d["requests"].get(acceptance_id)
            if req is None:
                raise AcceptanceError("unknown acceptance request")
            if acceptance_id in d["decisions"]:
                raise AcceptanceError("acceptance decision already recorded (replay refused)")
            if now > req["valid_until"]:
                raise AcceptanceError("acceptance request expired")
            if policy_version != req["policy_version"]:
                raise AcceptanceError("acceptance policy version mismatch")
            if current_candidates is not None:
                for rid in req["requirement_ids"]:
                    if current_candidates.get(rid) != req["candidate_commit"]:
                        raise AcceptanceError("stale acceptance evidence for requirement " + rid)
            if not isinstance(signed_payload, dict):
                raise AcceptanceError("signed payload must be an object")
            reviewer_id = req["reviewer_id"]
            if signed_payload.get("actor") != reviewer_id or signed_payload.get("role") != "reviewer":
                raise AcceptanceError("reviewer identity mismatch")
            if signed_payload.get("action") != "acceptance.decide":
                raise AcceptanceError("challenge action mismatch")
            binding = {"acceptance_id": acceptance_id, "request_digest": req["request_digest"],
                       "decision": decision, "reason": reason, "policy_version": policy_version,
                       "reviewer_id": reviewer_id}
            bd = digest(binding)
            if signed_payload.get("binding_digest") != bd:
                raise AcceptanceError("acceptance binding digest mismatch")
            try:
                verified = self.identity.verify(signed_payload, signature_b64, action="acceptance.decide",
                                                binding_digest=bd)
            except IdentityError as exc:
                raise AcceptanceError("acceptance signature verification failed: " + str(exc)) from exc
            if not verified.get("verified") or verified.get("role") != "reviewer" or verified.get("actor") != reviewer_id:
                raise AcceptanceError("reviewer signature not verified")
            if decision == "accept":
                if not (req["verification_verified"] and req["attestation_verified"]
                        and req["eligible_for_independent_acceptance"]):
                    raise AcceptanceError("acceptance requires verified, attested and eligible evidence")
                for rid in req["requirement_ids"]:
                    if rid in d["accepted_requirements"]:
                        raise AcceptanceError("requirement already independently accepted: " + rid)
            record = {
                "acceptance_id": acceptance_id, "request_id": req["request_id"],
                "requirement_ids": req["requirement_ids"], "candidate_commit": req["candidate_commit"],
                "criteria_digest": req["criteria_digest"],
                "verification_evidence_digest": req["verification_evidence_digest"],
                "attestation_evidence_digest": req["attestation_evidence_digest"],
                "policy_version": policy_version, "decision": decision,
                "accepted": decision == "accept", "status": "accepted" if decision == "accept" else "rejected",
                "reviewer_id": verified["actor"], "reviewer_role": verified["role"],
                "challenge_id": signed_payload.get("challenge_id"), "binding_digest": bd,
                "reason": reason, "recorded_at": now,
            }
            record["decision_digest"] = digest(record)
            d["decisions"][acceptance_id] = record
            d["requests"][acceptance_id]["state"] = record["status"]
            if decision == "accept":
                for rid in req["requirement_ids"]:
                    d["accepted_requirements"][rid] = {
                        "acceptance_id": acceptance_id, "candidate_commit": req["candidate_commit"],
                        "decision_digest": record["decision_digest"], "accepted_at": now,
                    }
            d["audit"].append({"at": now, "event": "acceptance_" + record["status"],
                               "acceptance_id": acceptance_id, "decision_digest": record["decision_digest"],
                               "reviewer_id": verified["actor"], "requirement_ids": req["requirement_ids"]})
            self.store.write(DOC, d)
            return record
        finally:
            self.store.unlock(lock)

    def revoke_decision(self, acceptance_id, signed_payload, signature_b64, *, reviewer_id, reason, now=None):
        now = int(time.time()) if now is None else int(now)
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2048:
            raise AcceptanceError("revocation reason required")
        lock = self.store.lock(DOC, timeout=10)
        try:
            d = self._read()
            rec = d["decisions"].get(acceptance_id)
            if rec is None: raise AcceptanceError("unknown acceptance decision")
            if rec["status"] == "revoked": raise AcceptanceError("acceptance already revoked")
            if req_reviewer := d["requests"].get(acceptance_id, {}).get("reviewer_id"):
                if reviewer_id != req_reviewer: raise AcceptanceError("reviewer identity mismatch")
            binding = {"acceptance_id": acceptance_id, "action": "revoke", "reason": reason, "reviewer_id": reviewer_id}
            bd = digest(binding)
            if not isinstance(signed_payload, dict) or signed_payload.get("actor") != reviewer_id \
                    or signed_payload.get("role") != "reviewer" or signed_payload.get("action") != "acceptance.revoke" \
                    or signed_payload.get("binding_digest") != bd:
                raise AcceptanceError("revocation challenge binding mismatch")
            try:
                verified = self.identity.verify(signed_payload, signature_b64, action="acceptance.revoke", binding_digest=bd)
            except IdentityError as exc:
                raise AcceptanceError("revocation signature verification failed: " + str(exc)) from exc
            if not verified.get("verified"):
                raise AcceptanceError("revocation signature not verified")
            rec["status"] = "revoked"
            rec["revoked_at"] = now
            rec["revocation_reason"] = reason
            for rid in rec["requirement_ids"]:
                if d["accepted_requirements"].get(rid, {}).get("acceptance_id") == acceptance_id:
                    del d["accepted_requirements"][rid]
            d["audit"].append({"at": now, "event": "acceptance_revoked", "acceptance_id": acceptance_id,
                               "reviewer_id": reviewer_id, "reason": reason})
            self.store.write(DOC, d)
            return rec
        finally:
            self.store.unlock(lock)

    def prepare_revocation(self, acceptance_id, reason, reviewer_id, *, ttl=300):
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2048:
            raise AcceptanceError("revocation reason required")
        d = self._read()
        req = d["requests"].get(acceptance_id)
        rec = d["decisions"].get(acceptance_id)
        if req is None or rec is None:
            raise AcceptanceError("unknown acceptance decision")
        if rec.get("status") == "revoked":
            raise AcceptanceError("acceptance already revoked")
        if reviewer_id != req["reviewer_id"]:
            raise AcceptanceError("reviewer identity mismatch")
        binding = {"acceptance_id": acceptance_id, "action": "revoke", "reason": reason, "reviewer_id": reviewer_id}
        bd = digest(binding)
        try:
            ch = self.identity.request_challenge("reviewer", reviewer_id, "acceptance.revoke", bd, ttl=ttl)
        except IdentityError as exc:
            raise AcceptanceError("reviewer identity unavailable: " + str(exc)) from exc
        return {"binding": binding, "binding_digest": bd, "challenge": ch["payload"]}

    def summary(self):
        d = self._read()
        return {"schema": SCHEMA, "pending": sum(1 for r in d["requests"].values() if r.get("state") == "pending"),
                "accepted_requirements": sorted(d["accepted_requirements"]), "decision_count": len(d["decisions"]),
                "audit_events": len(d["audit"])}
