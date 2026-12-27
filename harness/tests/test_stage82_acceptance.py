"""Stage 82 acceptance evidence tests for scoped, already-implemented capabilities."""
import importlib.util, json, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness import app_change_manager as cm
from harness.application_builder import generate_from_idea
from harness.app_security import SessionStore, LoginRateLimiter, AuthError, redact
from harness.autonomy_protocol import AutonomyRuntime, MANDATORY_GATES

AUTH_PATH = ROOT / "creation" / "generated" / "inventory-equipment-manager" / "backend" / "auth.py"
IDEA = "Build a project and research management application with notes tasks and progress."


def load_generated_auth():
    spec = importlib.util.spec_from_file_location("generated_auth_stage82", AUTH_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestApplicationSecurityAcceptance(unittest.TestCase):
    """INF-349: generated application authentication, session, CSRF, RBAC and ownership controls."""

    def test_application_security_controls(self):
        with tempfile.TemporaryDirectory() as td:
            auth = load_generated_auth()
            svc = auth.AuthService(Path(td) / "app.db")
            u = svc.register("alice@example.test", "correct horse 1")
            self.assertEqual(u["email"], "alice@example.test")
            with self.assertRaises(auth.AuthError) as dup:
                svc.register("alice@example.test", "another password 2")
            self.assertEqual(dup.exception.code, "conflict")
            with self.assertRaises(auth.AuthError) as bad:
                svc.login("alice@example.test", "wrong password")
            self.assertEqual(bad.exception.code, "invalid_credentials")
            out = svc.login("alice@example.test", "correct horse 1", client_key="a")
            s = svc.authenticate(out["token"])
            self.assertEqual(s["email"], "alice@example.test")
            with self.assertRaises(auth.AuthError) as csrf:
                svc.require_csrf(s, "wrong-token")
            self.assertEqual(csrf.exception.code, "csrf")
            svc.require_csrf(s, out["csrf_token"])
            svc.claim("project", 7, s["id"])
            self.assertTrue(svc.can_access("project", 7, s))
            bob = svc.register("bob@example.test", "bob password 1")
            bob_s = svc.login("bob@example.test", "bob password 1", client_key="b")["token"]
            bob_session = svc.authenticate(bob_s)
            self.assertFalse(svc.can_access("project", 7, bob_session))
            with self.assertRaises(auth.AuthError) as forbidden:
                svc.require_access("project", 7, bob_session)
            self.assertEqual(forbidden.exception.code, "forbidden")
            with self.assertRaises(auth.AuthError) as admin:
                svc.list_users(s)
            self.assertEqual(admin.exception.code, "forbidden")
            self.assertTrue(svc.authenticate(out["token"]))
            svc.logout(out["token"])
            with self.assertRaises(auth.AuthError):
                svc.authenticate(out["token"])


class TestSecurityRegressionAcceptance(unittest.TestCase):
    """INF-393: regression controls for session revocation, rate limiting, secrets and forged tokens."""

    def test_security_regressions_refused(self):
        clock = [1000.0]
        ss = SessionStore(ttl=10, clock=lambda: clock[0])
        sid = ss.create("u1")
        self.assertEqual(ss.validate(sid)["user_id"], "u1")
        ss.revoke(sid)
        with self.assertRaises(AuthError):
            ss.validate(sid)
        clock[0] += 20
        sid2 = ss.create("u2")
        clock[0] += 11
        with self.assertRaises(AuthError):
            ss.validate(sid2)
        rl = LoginRateLimiter(max_attempts=2, window_seconds=30, clock=lambda: clock[0])
        rl.check("client"); rl.record_failure("client")
        rl.check("client"); rl.record_failure("client")
        with self.assertRaises(AuthError):
            rl.check("client")
        self.assertEqual(redact({"password": "p", "nested": {"token": "t", "ok": 1}}),
                         {"password": "[REDACTED]", "nested": {"token": "[REDACTED]", "ok": 1}})
        with tempfile.TemporaryDirectory() as td:
            auth = load_generated_auth(); svc = auth.AuthService(Path(td) / "app.db")
            svc.register("c@example.test", "secure password 1")
            with self.assertRaises(auth.AuthError):
                svc.authenticate("forged-session-token")
            for _ in range(5):
                try: svc.login("c@example.test", "bad password", client_key="attacker")
                except auth.AuthError: pass
            with self.assertRaises(auth.AuthError) as limited:
                svc.login("c@example.test", "secure password 1", client_key="attacker")
            self.assertEqual(limited.exception.code, "rate_limit")


class TestAgentCircuitBreakerAcceptance(unittest.TestCase):
    """INF-356: bounded retries, stagnation stops and mandatory gates as runtime circuit breakers."""

    def test_agent_circuit_breakers(self):
        rt = AutonomyRuntime(); rt.register_task("T1", mode="standard")
        for i in range(3):
            rec = rt.record_attempt("T1", False, "same transient error", checkpoint="cp-%d" % i)
        self.assertEqual(rec["attempts"], 3)
        self.assertTrue(rec["retry_blocked"])
        self.assertFalse(rt.may_retry("T1"))
        rt2 = AutonomyRuntime(); rt2.register_task("T2", mode="standard")
        for _ in range(5):
            rt2.record_attempt("T2", False, "same root error")
        self.assertTrue(rt2.requires_strategy_change("T2"))
        blocked = rt2.can_advance_gate("T2", ["testing"])
        self.assertFalse(blocked["allowed"])
        self.assertIn("security", blocked["missing"])
        self.assertTrue(rt2.can_advance_gate("T2", MANDATORY_GATES)["allowed"])
        with self.assertRaises(ValueError):
            AutonomyRuntime({"bypass_governance": True})
        with self.assertRaises(KeyError):
            rt.record_attempt("unknown-task", True, "x")


class TestCapabilityRollbackAcceptance(unittest.TestCase):
    """INF-098: capability change rollback restores pre-change state while preserving application data."""

    def test_capability_rollback_and_checkpoint_restore(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / "app"
            generate_from_idea(IDEA, app); cm.ensure_baseline(app)
            data = app / "data"; data.mkdir(exist_ok=True); (data / "keep.txt").write_text("durable user data")
            original = (app / "static" / "index.html").read_text()
            cid = cm.checkpoint(app, "before-change")
            (app / "static" / "index.html").write_text("corrupted")
            pre_change = (app / "static" / "index.html").read_text()
            def mutate(a): (a / "static" / "index.html").write_text("new capability")
            def verify(): raise RuntimeError("post-change verification failed")
            out = cm.apply_change_request(app, "rollback-req-1", mutate, verify, "failing capability change")
            self.assertEqual(out["status"], "failed_rolled_back")
            self.assertEqual((app / "static" / "index.html").read_text(), pre_change)
            self.assertEqual((data / "keep.txt").read_text(), "durable user data")
            cm.restore_checkpoint(app, cid)
            self.assertIn("Project Research Manager", (app / "static" / "index.html").read_text())
            self.assertEqual((data / "keep.txt").read_text(), "durable user data")


if __name__ == "__main__":
    unittest.main()
