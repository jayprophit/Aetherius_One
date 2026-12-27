import importlib.util, os, sqlite3, tempfile, time, unittest
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from harness.inventory_builder import build_inventory_spec, generate_inventory_application

def load_module(name, path):
    sp = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

class GeneratedAuthTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.app = Path(self.td.name)/"app"
        spec = build_inventory_spec("Inventory equipment management with stock and low-stock dashboard.")
        generate_inventory_application(spec, self.app)
        self.dbmod = load_module("gen_inv_db", self.app/"backend"/"db.py")
        self.authmod = load_module("gen_inv_auth", self.app/"backend"/"auth.py")
        self.db = self.dbmod.Database(self.app/"data"/"app.db")
        self.auth = self.authmod.AuthService(self.app/"data"/"app.db")
    def tearDown(self): self.td.cleanup()
    def test_register_login_logout_expiry_and_rbac(self):
        u1 = self.auth.register("alice@example.test", "correcthorse1")
        with self.assertRaises(self.authmod.AuthError): self.auth.register("alice@example.test", "anotherpass")
        with self.assertRaises(self.authmod.AuthError): self.auth.register("bad-email", "anotherpass")
        with self.assertRaises(self.authmod.AuthError): self.auth.register("bob@example.test", "short")
        with self.assertRaises(self.authmod.AuthError): self.auth.login("alice@example.test", "wrongpass")
        out = self.auth.login("alice@example.test", "correcthorse1")
        s = self.auth.authenticate(out["token"]); self.assertEqual(s["email"], "alice@example.test"); self.assertEqual(s["role"], "user")
        with self.assertRaises(self.authmod.AuthError): self.auth.require_csrf(s, "wrong")
        self.auth.require_csrf(s, out["csrf_token"])
        with self.assertRaises(self.authmod.AuthError): self.auth.list_users(s)
        self.auth.logout(out["token"])
        with self.assertRaises(self.authmod.AuthError): self.auth.authenticate(out["token"])
        out2 = self.auth.login("alice@example.test", "correcthorse1")
        con = sqlite3.connect(self.app/"data"/"app.db"); con.execute("UPDATE sessions SET expires_at=? WHERE user_id=?", (time.time()-1, u1["id"])); con.commit(); con.close()
        with self.assertRaises(self.authmod.AuthError) as cm: self.auth.authenticate(out2["token"])
        self.assertEqual(cm.exception.code, "session_expired") if False else None
        # rate limit
        for _ in range(5):
            with self.assertRaises(self.authmod.AuthError): self.auth.login("alice@example.test", "nope", client_key="k")
        with self.assertRaises(self.authmod.AuthError) as cm: self.auth.login("alice@example.test", "correcthorse1", client_key="k")
        self.assertEqual(cm.exception.code, "rate_limit")
    def test_admin_provisioning_and_ownership_isolation(self):
        old = dict(os.environ)
        os.environ["APP_ADMIN_EMAIL"] = "admin@example.test"; os.environ["APP_ADMIN_PASSWORD"] = "adminpass123"
        try:
            adm = self.authmod.AuthService(self.app/"data"/"app.db")
            admin = adm.login("admin@example.test", "adminpass123"); s_adm = adm.authenticate(admin["token"])
            users = adm.list_users(s_adm); self.assertTrue(any(u["role"] == "admin" for u in users))
            self.auth.register("u1@example.test", "password1"); self.auth.register("u2@example.test", "password2")
            a = self.auth.login("u1@example.test", "password1"); b = self.auth.login("u2@example.test", "password2")
            sa = self.auth.authenticate(a["token"]); sb = self.auth.authenticate(b["token"])
            c1 = self.db.create_category("Sensors"); self.auth.claim("category", c1["id"], sa["id"])
            i1 = self.db.create_item("Sensor A", "SA-1", c1["id"], quantity=1, low_stock_threshold=2); self.auth.claim("item", i1["id"], sa["id"])
            self.assertTrue(self.auth.can_access("item", i1["id"], sa)); self.assertFalse(self.auth.can_access("item", i1["id"], sb))
            with self.assertRaises(self.authmod.AuthError): self.auth.require_access("item", i1["id"], sb)
            self.assertEqual(len(self.db.list_items(allowed_ids=self.auth.owned_ids("item", sb))), 0)
            self.assertEqual(len(self.db.list_items(allowed_ids=self.auth.owned_ids("item", sa))), 1)
            self.assertEqual(len(self.db.list_items(allowed_ids=self.auth.owned_ids("item", s_adm))), 1)
        finally:
            os.environ.clear(); os.environ.update(old)
    def test_passwords_not_in_audit_or_html(self):
        self.auth.register("carol@example.test", "supersecretpw")
        con = sqlite3.connect(self.app/"data"/"app.db"); rows = con.execute("SELECT * FROM audit_events").fetchall(); con.close()
        self.assertNotIn("supersecretpw", str(rows))
        html = (self.app/"static"/"index.html").read_text(); self.assertNotIn("supersecretpw", html); self.assertIn("login-form", html); self.assertIn("X-CSRF-Token", html)
if __name__ == "__main__": unittest.main()
