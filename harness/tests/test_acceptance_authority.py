"""Atomic authorised acceptance authority positive/negative controls."""
import base64
import hashlib
import tempfile
import unittest

from harness import acceptance_authority as AA
from harness import identity


def _enc_int(n):
    b = n.to_bytes((n.bit_length() + 7) // 8 or 1, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return b"\x02" + bytes([len(b)]) + b


def sign(d, msg):
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    k = 0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef
    R = identity._mul(k, (identity.GX, identity.GY))
    r = R[0] % identity.N
    s = (identity._inv(k, identity.N) * (e + r * d)) % identity.N
    body = _enc_int(r) + _enc_int(s)
    return base64.b64encode(b"\x30" + bytes([len(body)]) + body).decode()


def pub_for(d):
    R = identity._mul(d, (identity.GX, identity.GY))
    return base64.b64encode(R[0].to_bytes(32, "big") + R[1].to_bytes(32, "big")).decode()


def digest(tag):
    return "sha256:" + hashlib.sha256(tag.encode()).hexdigest()


def make_request(aid="ACC-INF-616-0001", **kw):
    r = {
        "acceptance_id": aid,
        "request_id": "VR-INF-616-0001",
        "requirement_ids": ["INF-616"],
        "candidate_commit": "b" * 64,
        "criteria_digest": digest("criteria"),
        "verification_evidence_digest": digest("verification"),
        "attestation_evidence_digest": digest("attestation"),
        "verification_verified": True,
        "attestation_verified": True,
        "eligible_for_independent_acceptance": True,
        "controller_id": "aetherius-one-controller",
        "verifier_id": "github-actions:aone-independent-verify",
        "reviewer_id": "kai",
        "policy_version": "acceptance-policy-v1",
        "valid_until": 2000,
    }
    r.update(kw)
    return r


class AcceptanceAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = AA.AcceptanceAuthority(self.tmp.name, owner_key="owner-key")
        self.a.identity.enroll("owner", "jonathan", pub_for(1), owner_key="owner-key")
        self.a.identity.enroll("reviewer", "kai", pub_for(2), owner_key="owner-key")

    def _sign_decision(self, aid, decision="accept", reason="Evidence qualified", d=2, now=1000, **req_kw):
        self._record_request(make_request(aid, **req_kw), now=now - 100)
        prep = self.a.prepare_decision(aid, decision, reason, "kai", ttl=300, now=now)
        sig = sign(d, identity.canonical(prep["challenge"]))
        return prep, sig, reason

    def _record_request(self, request, *, now=1000):
        prep = self.a.prepare_request_authorization(request, "jonathan", ttl=300)
        sig = sign(1, identity.canonical(prep["challenge"]))
        return self.a.record_request(request, prep["challenge"], sig, now=now)

    def test_positive_atomic_acceptance_persists_and_audits(self):
        prep, sig, reason = self._sign_decision("ACC-INF-616-0001")
        rec = self.a.record_decision("ACC-INF-616-0001", prep["challenge"], sig, decision="accept",
                                     reason=reason, policy_version="acceptance-policy-v1",
                                     current_candidates={"INF-616": "b" * 64}, now=1100)
        self.assertTrue(rec["accepted"])
        self.assertEqual(rec["status"], "accepted")
        self.assertEqual(rec["reviewer_role"], "reviewer")
        self.assertEqual(rec["reviewer_id"], "kai")
        self.assertEqual(rec["binding_digest"], prep["binding_digest"])
        # Reload from disk: accepted state is atomic and persistent.
        again = AA.AcceptanceAuthority(self.tmp.name, owner_key="owner-key")
        self.assertEqual(again.summary()["accepted_requirements"], ["INF-616"])
        self.assertEqual(again.summary()["decision_count"], 1)
        self.assertGreaterEqual(again.summary()["audit_events"], 2)

    def test_replay_and_duplicate_acceptance_refused(self):
        prep, sig, reason = self._sign_decision("ACC-INF-616-0001")
        self.a.record_decision("ACC-INF-616-0001", prep["challenge"], sig, decision="accept",
                               reason=reason, policy_version="acceptance-policy-v1", now=1100)
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0001", prep["challenge"], sig, decision="accept",
                                   reason=reason, policy_version="acceptance-policy-v1", now=1101)
        with self.assertRaises(AA.AcceptanceError):
            self.a.prepare_decision("ACC-INF-616-0001", "accept", reason, "kai", now=1102)
        prep2, sig2, reason2 = self._sign_decision("ACC-INF-616-0002", now=1200)
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0002", prep2["challenge"], sig2, decision="accept",
                                   reason=reason2, policy_version="acceptance-policy-v1", now=1300)

    def test_unsigned_text_and_wrong_signer_rejected(self):
        prep, sig, reason = self._sign_decision("ACC-INF-616-0001")
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0001", prep["challenge"], sig[:-4] + "AAAA", decision="accept",
                                   reason=reason, policy_version="acceptance-policy-v1", now=1100)
        # Re-challenge after failed signature (the failed challenge may be consumed or not).
        prep2 = self.a.prepare_decision("ACC-INF-616-0001", "accept", reason, "kai", now=1101)
        bad_sig = sign(1, identity.canonical(prep2["challenge"]))  # owner key, not reviewer key
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0001", prep2["challenge"], bad_sig, decision="accept",
                                   reason=reason, policy_version="acceptance-policy-v1", now=1102)
        # Text-only request has no reviewer signature method in this authority.
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0001", {"authorization": "standing-owner-authority:accept"},
                                   "not-a-signature", decision="accept", reason=reason,
                                   policy_version="acceptance-policy-v1", now=1103)

    def test_ineligible_or_expired_or_stale_evidence_rejected(self):
        for aid, kw in (("ACC-INF-616-0001", {"verification_verified": False}),
                        ("ACC-INF-616-0002", {"attestation_verified": False}),
                        ("ACC-INF-616-0003", {"eligible_for_independent_acceptance": False})):
            with self.assertRaises(AA.AcceptanceError):
                self._record_request(make_request(aid, **kw), now=900)
        with self.assertRaises(AA.AcceptanceError):
            self._record_request(make_request("ACC-INF-616-0004", valid_until=500), now=900)
        prep, sig, reason = self._sign_decision("ACC-INF-616-0005")
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0005", prep["challenge"], sig, decision="accept",
                                   reason=reason, policy_version="acceptance-policy-v1",
                                   current_candidates={"INF-616": "c" * 64}, now=1100)
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0005", prep["challenge"], sig, decision="accept",
                                   reason=reason, policy_version="acceptance-policy-v1", now=5000)

    def test_rejection_recorded_without_accepting_and_revocation(self):
        prep, sig, reason = self._sign_decision("ACC-INF-616-0001", decision="reject", reason="Insufficient evidence")
        rec = self.a.record_decision("ACC-INF-616-0001", prep["challenge"], sig, decision="reject",
                                     reason="Insufficient evidence", policy_version="acceptance-policy-v1", now=1100)
        self.assertFalse(rec["accepted"])
        self.assertEqual(rec["status"], "rejected")
        self.assertEqual(self.a.summary()["accepted_requirements"], [])

        prep, sig, reason = self._sign_decision("ACC-INF-616-0006")
        self.a.record_decision("ACC-INF-616-0006", prep["challenge"], sig, decision="accept",
                               reason=reason, policy_version="acceptance-policy-v1", now=1300)
        self.assertEqual(self.a.summary()["accepted_requirements"], ["INF-616"])
        rev = self.a.prepare_revocation("ACC-INF-616-0006", "Superseded", "kai", ttl=300)
        rsig = sign(2, identity.canonical(rev["challenge"]))
        out = self.a.revoke_decision("ACC-INF-616-0006", rev["challenge"], rsig, reviewer_id="kai",
                                     reason="Superseded", now=1400)
        self.assertEqual(out["status"], "revoked")
        self.assertEqual(self.a.summary()["accepted_requirements"], [])
        with self.assertRaises(AA.AcceptanceError):
            self.a.prepare_revocation("ACC-INF-616-0006", "again", "kai")

    def test_prepared_inf616_acceptance_request_is_valid_and_unaccepted(self):
        from pathlib import Path
        import json
        p = Path(__file__).resolve().parents[2] / "programme/verification/acceptance/ACC-INF-616-0001.request.json"
        req = json.loads(p.read_text(encoding="utf-8"))
        AA.validate_request(req, now=1798650000)
        self.assertEqual(req["requirement_ids"], ["INF-616"])
        self.assertTrue(req["verification_verified"] and req["attestation_verified"])
        self.assertEqual(req["policy_version"], "aone-acceptance-policy-v1")
        self.assertNotIn(req["reviewer_id"], (req["controller_id"], req["verifier_id"]))

    def test_request_identity_separation_and_policy_version(self):
        with self.assertRaises(AA.AcceptanceError):
            AA.validate_request(make_request(reviewer_id="aetherius-one-controller"), now=900)
        with self.assertRaises(AA.AcceptanceError):
            self._record_request(make_request(controller_id="same", verifier_id="same"), now=900)
        prep, sig, reason = self._sign_decision("ACC-INF-616-0007")
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_decision("ACC-INF-616-0007", prep["challenge"], sig, decision="accept",
                                   reason=reason, policy_version="other-policy", now=1100)


    def test_acceptance_request_requires_authenticated_owner_signature(self):
        req = make_request("ACC-INF-616-0008")
        prep = self.a.prepare_request_authorization(req, "jonathan", ttl=300)
        # Unsigned/text-only request refused
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_request(req, {"authorization": "standing-owner-authority"}, "not-a-signature", now=1000)
        # Wrong signer (reviewer key instead of owner key) refused
        bad = sign(2, identity.canonical(prep["challenge"]))
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_request(req, prep["challenge"], bad, now=1000)
        # Tampered request digest refused
        good = sign(1, identity.canonical(prep["challenge"]))
        tampered = make_request("ACC-INF-616-0008", candidate_commit="c" * 64)
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_request(tampered, prep["challenge"], good, now=1000)
        # Valid signed request accepted once, replay of same owner challenge refused
        self._record_request(req, now=1000)
        with self.assertRaises(AA.AcceptanceError):
            self.a.record_request(req, prep["challenge"], good, now=1001)

    def test_revoked_reviewer_cannot_prepare_decision_and_rotation_requires_new_key(self):
        prep_req = self.a.prepare_request_authorization(make_request("ACC-INF-616-0009"), "jonathan", ttl=300)
        self.a.record_request(make_request("ACC-INF-616-0009"), prep_req["challenge"],
                               sign(1, identity.canonical(prep_req["challenge"])), now=900)
        self.a.identity.revoke("reviewer", "kai", owner_key="owner-key")
        with self.assertRaises(AA.AcceptanceError):
            self.a.prepare_decision("ACC-INF-616-0009", "accept", "ok", "kai", now=1000)
        self.a.identity.enroll("reviewer", "kai", pub_for(3), owner_key="owner-key")
        req10 = make_request("ACC-INF-616-0010")
        rp = self.a.prepare_request_authorization(req10, "jonathan", ttl=300)
        self.a.record_request(req10, rp["challenge"], sign(1, identity.canonical(rp["challenge"])), now=1100)
        prep = self.a.prepare_decision("ACC-INF-616-0010", "accept", "rotated reviewer ok", "kai", ttl=300, now=1200)
        sig = sign(3, identity.canonical(prep["challenge"]))
        rec = self.a.record_decision("ACC-INF-616-0010", prep["challenge"], sig, decision="accept",
                                     reason="rotated reviewer ok", policy_version="acceptance-policy-v1", now=1300)
        self.assertTrue(rec["accepted"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
