"""Round 14 tests (PI-003/PI-008 partial): Secure Enclave-compatible P-256 challenge-response identity,
one-use action-bound owner receipts for budget limits/emergency-stop recovery, and negative cases."""
import base64, hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import identity, iface

def _enc_int(n):
    b = n.to_bytes((n.bit_length() + 7) // 8 or 1, "big")
    if b[0] & 0x80: b = b"\x00" + b
    return b"\x02" + bytes([len(b)]) + b

def _test_sign(d, msg):
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    k = 0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef
    R = identity._mul(k, (identity.GX, identity.GY)); r = R[0] % identity.N
    s = (identity._inv(k, identity.N) * (e + r * d)) % identity.N
    body = _enc_int(r) + _enc_int(s)
    return base64.b64encode(b"\x30" + bytes([len(body)]) + body).decode()

TEST_D = 1
TEST_PUB = base64.b64encode(identity.GX.to_bytes(32, "big") + identity.GY.to_bytes(32, "big")).decode()
ENCLAVE_VECTOR = {
    "public_key": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEP0y7NwJVctCDoaix9wbhlqnxV7b5/ecN06sCT6FeZ+xC212oxf9ZpZ0pfe2a6pm0SZTEh5ld5QOugmidnVoDoA==",
    "payload": {"purpose": "identity-unit-test-vector", "n": 1, "note": "public test vector only"},
    "signature": "MEUCIBLQWGSL7tT7sueGP0HvGKu1DGZ59tOT6EfQOI54job6AiEAq55yNMtEf2QOK7GDhj+w7gaiAOprCnxR7KX9fs6y31U=",
}

class TestRound14(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")
        self._old = os.environ.get("AETHERIUS_OWNER_KEY"); os.environ["AETHERIUS_OWNER_KEY"] = "test-owner-key"
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)

    def tearDown(self):
        if self._old is None: os.environ.pop("AETHERIUS_OWNER_KEY", None)
        else: os.environ["AETHERIUS_OWNER_KEY"] = self._old

    def test_real_secure_enclave_receipt_vector_verifies_and_tamper_fails(self):
        self.assertTrue(identity.verify_signature(ENCLAVE_VECTOR["public_key"], identity.canonical(ENCLAVE_VECTOR["payload"]), ENCLAVE_VECTOR["signature"]))
        with self.assertRaises(identity.IdentityError):
            identity.verify_signature(ENCLAVE_VECTOR["public_key"], b'{"n":2}', ENCLAVE_VECTOR["signature"])
        with self.assertRaises(identity.IdentityError):
            identity.verify_signature(ENCLAVE_VECTOR["public_key"], identity.canonical(ENCLAVE_VECTOR["payload"]), ENCLAVE_VECTOR["signature"][:-8] + "AAAAAAA=")
        with self.assertRaises(identity.IdentityError): identity.public_key_xy("bm90LWEta2V5")

    def test_enrollment_requires_owner_key_and_challenge_is_one_use_bound(self):
        st = identity.IdentityStore(self.st, owner_key="test-owner-key")
        with self.assertRaises(identity.IdentityError): st.enroll("owner", "jonathan", TEST_PUB, owner_key="wrong")
        st.enroll("owner", "jonathan", TEST_PUB, owner_key="test-owner-key")
        with self.assertRaises(identity.IdentityError): st.request_challenge("owner", "intruder", "x", "b")
        ch = st.request_challenge("owner", "jonathan", "budget.set_limits", "sha256:aa", ttl=60)["payload"]
        sig = _test_sign(TEST_D, identity.canonical(ch))
        # wrong binding refused and does NOT consume? refusal occurs before verify; still unused
        with self.assertRaises(identity.IdentityError): st.verify(ch, sig, binding_digest="sha256:bb")
        ok = st.verify(ch, sig, action="budget.set_limits", binding_digest="sha256:aa")
        self.assertTrue(ok["verified"]); self.assertEqual(ok["role"], "owner")
        with self.assertRaises(identity.IdentityError): st.verify(ch, sig, binding_digest="sha256:aa")  # replay
        stale = st.request_challenge("owner", "jonathan", "a", "b", ttl=-1)["payload"]
        with self.assertRaises(identity.IdentityError): st.verify(stale, _test_sign(TEST_D, identity.canonical(stale)))
        st.revoke("owner", "jonathan", owner_key="test-owner-key")
        with self.assertRaises(identity.IdentityError): st.request_challenge("owner", "jonathan", "a", "b")

    def test_iface_secure_enclave_receipt_authorises_budget_recovery(self):
        e = iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jonathan", "public_key": TEST_PUB, "owner_key": "test-owner-key"}}, workspace=self.ws)
        self.assertTrue(e["ok"], e.get("error"))
        from harness import schema
        self.assertTrue(schema.validate_state(self.st)["ok"], schema.validate_state(self.st)["errors"])
        bad = json.load(open(os.path.join(self.st, "state", "identities.json"))); bad["schema"] = "wrong"
        json.dump(bad, open(os.path.join(self.st, "state", "identities.json"), "w"))
        self.assertFalse(schema.validate_state(self.st)["ok"])
        iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jonathan", "public_key": TEST_PUB, "owner_key": "test-owner-key"}}, workspace=self.ws)
        limits = {"global": 4321}
        binding = identity.action_digest("budget.set_limits", {"limits": limits})
        ch = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jonathan", "action": "budget.set_limits", "binding_digest": binding, "ttl": 60}}, workspace=self.ws)
        self.assertTrue(ch["ok"], ch.get("error")); payload = ch["result"]["payload"]; sig = _test_sign(TEST_D, identity.canonical(payload))
        noauth = iface.dispatch({"op": "budget.set_limits", "args": {"limits": limits}}, workspace=self.ws)
        self.assertFalse(noauth["ok"])
        ok = iface.dispatch({"op": "budget.set_limits", "args": {"limits": limits, "owner_receipt": {"signed_payload": payload, "signature": sig}}}, workspace=self.ws)
        self.assertTrue(ok["ok"], ok.get("error")); self.assertEqual(ok["result"]["limits"]["global"], 4321)
        replay = iface.dispatch({"op": "budget.set_limits", "args": {"limits": limits, "owner_receipt": {"signed_payload": payload, "signature": sig}}}, workspace=self.ws)
        self.assertFalse(replay["ok"])
        # emergency stop recovery by signed receipt bound to reason
        iface.dispatch({"op": "budget.emergency_stop", "args": {"reason": "test stop"}}, workspace=self.ws)
        c2 = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jonathan", "action": "budget.clear_emergency_stop", "binding_digest": identity.action_digest("budget.clear_emergency_stop", {"reason": "owner reviewed"}), "ttl": 60}}, workspace=self.ws)
        p2 = c2["result"]["payload"]; s2 = _test_sign(TEST_D, identity.canonical(p2))
        wrong = iface.dispatch({"op": "budget.clear_stop", "args": {"reason": "different reason", "owner_receipt": {"signed_payload": p2, "signature": s2}}}, workspace=self.ws)
        self.assertFalse(wrong["ok"])
        good = iface.dispatch({"op": "budget.clear_stop", "args": {"reason": "owner reviewed", "owner_receipt": {"signed_payload": p2, "signature": s2}}}, workspace=self.ws)
        self.assertTrue(good["ok"], good.get("error")); self.assertFalse(good["result"]["emergency_stop"])

if __name__ == "__main__":
    unittest.main()
