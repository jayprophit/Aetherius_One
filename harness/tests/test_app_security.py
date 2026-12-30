import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.app_security import (hash_password, verify_password, SessionStore, authorize, AuthError,
                                  LoginRateLimiter, redact)

class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t

class AppSecurityTests(unittest.TestCase):
    def test_password_hash_and_verify(self):
        rec = hash_password("correct horse battery")
        self.assertEqual(rec["algorithm"], "pbkdf2_hmac_sha256")
        self.assertNotIn("correct horse", str(rec)); self.assertTrue(verify_password("correct horse battery", rec))
        self.assertFalse(verify_password("wrong password", rec)); self.assertFalse(verify_password("x", {"algorithm": "bad"}))
        with self.assertRaises(ValueError): hash_password("short")
    def test_session_expiry_revocation_and_logout(self):
        c = Clock(); ss = SessionStore(ttl=10, clock=c); sid = ss.create("u1")
        s = ss.validate(sid); self.assertEqual(s["user_id"], "u1")
        c.t += 5; ss.revoke(sid)
        with self.assertRaises(AuthError): ss.validate(sid)
        sid2 = ss.create("u2"); c.t += 11
        with self.assertRaises(AuthError): ss.validate(sid2)
    def test_deny_by_default_rbac_and_ownership(self):
        s = {"user_id": "u1", "role": "user"}
        self.assertTrue(authorize(s, "resource.create_own", resource_owner="u1"))
        with self.assertRaises(AuthError): authorize(s, "resource.create_own", resource_owner="u2")
        with self.assertRaises(AuthError): authorize(s, "admin.manage")
        with self.assertRaises(AuthError): authorize({}, "resource.read")
        self.assertTrue(authorize({"user_id": "a", "role": "admin"}, "admin.manage"))
    def test_rate_limit_and_redaction(self):
        c = Clock(); rl = LoginRateLimiter(max_attempts=3, window_seconds=60, clock=c)
        for _ in range(3): rl.check("u1"); rl.record_failure("u1")
        with self.assertRaises(AuthError): rl.check("u1")
        c.t += 61; rl.check("u1")
        safe = redact({"password": "secret", "nested": {"token": "abc", "name": "ok"}})
        self.assertEqual(safe, {"password": "[REDACTED]", "nested": {"token": "[REDACTED]", "name": "ok"}})
if __name__ == "__main__": unittest.main()
