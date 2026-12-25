"""Round 15 tests: owner key-loss recovery via one-time hashed recovery codes."""
import base64, hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import identity, iface, schema

def _pub(d):
    pt = identity._mul(d, (identity.GX, identity.GY))
    return base64.b64encode(pt[0].to_bytes(32, "big") + pt[1].to_bytes(32, "big")).decode()

def _sign(d, msg):
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    k = 0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef
    r = identity._mul(k, (identity.GX, identity.GY))[0] % identity.N
    s = (identity._inv(k, identity.N) * (e + r * d)) % identity.N
    def enc_int(n):
        b = n.to_bytes((n.bit_length() + 7) // 8 or 1, "big")
        if b[0] & 0x80: b = b"\x00" + b
        return b"\x02" + bytes([len(b)]) + b
    body = enc_int(r) + enc_int(s)
    return base64.b64encode(b"\x30" + bytes([len(body)]) + body).decode()

class TestRound15(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = self.tmp.name; self.st = os.path.join(self.ws, ".harness-state")
        self._old = os.environ.get("AETHERIUS_OWNER_KEY"); os.environ["AETHERIUS_OWNER_KEY"] = "test-owner-key"
        iface.dispatch({"op": "project.seed_defaults", "args": {}}, workspace=self.ws)

    def tearDown(self):
        if self._old is None: os.environ.pop("AETHERIUS_OWNER_KEY", None)
        else: os.environ["AETHERIUS_OWNER_KEY"] = self._old

    def test_issue_requires_key_hashes_codes_and_never_stores_plaintext(self):
        no = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 4}}, workspace=self.ws)
        self.assertFalse(no["ok"])
        out = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 8, "owner_key": "test-owner-key"}}, workspace=self.ws)
        self.assertTrue(out["ok"], out.get("error")); codes = out["result"]["codes"]
        self.assertEqual(len(codes), 8); self.assertEqual(len(set(codes)), 8)
        raw = open(os.path.join(self.st, "state", "identities.json"), encoding="utf-8").read()
        self.assertNotIn(codes[0], raw); self.assertNotIn("AER-", raw)
        self.assertTrue(schema.validate_state(self.st)["ok"], schema.validate_state(self.st)["errors"])
        st = iface.dispatch({"op": "identity.recovery.status", "args": {}}, workspace=self.ws)
        self.assertEqual(st["result"]["remaining_codes"], 8)
        # reissue invalidates old codes
        c2 = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 2, "owner_key": "test-owner-key"}}, workspace=self.ws)["result"]["codes"]
        st = iface.dispatch({"op": "identity.recovery.status", "args": {}}, workspace=self.ws)
        self.assertEqual(st["result"]["remaining_codes"], 2)

    def test_redeem_rotates_key_revokes_challenges_and_is_single_use(self):
        iface.dispatch({"op": "identity.enroll", "args": {"role": "owner", "actor": "jonathan", "public_key": _pub(1), "owner_key": "test-owner-key"}}, workspace=self.ws)
        codes = iface.dispatch({"op": "identity.recovery.issue", "args": {"count": 2, "owner_key": "test-owner-key"}}, workspace=self.ws)["result"]["codes"]
        c = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jonathan", "action": "a", "binding_digest": "b", "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        # wrong code refused, nothing consumed
        bad = iface.dispatch({"op": "identity.recovery.redeem", "args": {"actor": "jonathan", "new_public_key": _pub(2), "recovery_code": "AER-WRONG"}}, workspace=self.ws)
        self.assertFalse(bad["ok"]); self.assertEqual(iface.dispatch({"op": "identity.recovery.status", "args": {}}, workspace=self.ws)["result"]["remaining_codes"], 2)
        # reviewer actor cannot be recovered
        rev = iface.dispatch({"op": "identity.recovery.redeem", "args": {"actor": "someone", "new_public_key": _pub(2), "recovery_code": codes[0]}}, workspace=self.ws)
        self.assertFalse(rev["ok"])
        red = iface.dispatch({"op": "identity.recovery.redeem", "args": {"actor": "jonathan", "new_public_key": _pub(2), "recovery_code": codes[0]}}, workspace=self.ws)
        self.assertTrue(red["ok"], red.get("error")); self.assertEqual(red["result"]["remaining_codes"], 1); self.assertEqual(red["result"]["challenges_revoked"], 1)
        self.assertEqual(iface.dispatch({"op": "identity.recovery.status", "args": {}}, workspace=self.ws)["result"]["remaining_codes"], 1)
        # used code replay refused
        igen = iface.dispatch({"op": "identity.recovery.redeem", "args": {"actor": "jonathan", "new_public_key": _pub(3), "recovery_code": codes[0]}}, workspace=self.ws)
        self.assertFalse(igen["ok"])
        # old challenge revoked; new challenge works only with new key (d=2)
        self.assertFalse(iface.dispatch({"op": "identity.verify", "args": {"signed_payload": c, "signature": _sign(1, identity.canonical(c))}}, workspace=self.ws)["ok"])
        c2 = iface.dispatch({"op": "identity.challenge", "args": {"role": "owner", "actor": "jonathan", "action": "a", "binding_digest": "b", "ttl": 60}}, workspace=self.ws)["result"]["payload"]
        oldsig = _sign(1, identity.canonical(c2))
        self.assertFalse(iface.dispatch({"op": "identity.verify", "args": {"signed_payload": c2, "signature": oldsig}}, workspace=self.ws)["ok"])
        newsig = _sign(2, identity.canonical(c2))
        self.assertTrue(iface.dispatch({"op": "identity.verify", "args": {"signed_payload": c2, "signature": newsig}}, workspace=self.ws)["ok"])

if __name__ == "__main__":
    unittest.main()
