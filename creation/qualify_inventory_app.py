#!/usr/bin/env python3
"""Stage 80 qualification: authenticated Inventory & Equipment Manager."""
from __future__ import annotations
import argparse, http.cookiejar, json, os, socket, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Client:
    def __init__(self, base):
        self.base = base; self.cookie = None; self.csrf = None
    def call(self, method, path, body=None, csrf=True, timeout=5, extra_headers=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if self.cookie: headers["Cookie"] = "sid=" + self.cookie
        if csrf and self.csrf: headers["X-CSRF-Token"] = self.csrf
        if extra_headers: headers.update(extra_headers)
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace"); code = r.status
                sc = r.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace"); code = e.code; sc = e.headers.get("Set-Cookie", "")
        try: payload = json.loads(raw)
        except Exception: payload = raw
        if sc:
            for part in sc.split(";"):
                if part.strip().startswith("sid="):
                    val = part.strip()[4:]
                    self.cookie = None if (not val or "Max-Age=0" in sc) else val
        if isinstance(payload, dict) and payload.get("csrf_token"): self.csrf = payload["csrf_token"]
        return code, payload
    def login(self, email, password):
        code, payload = self.call("POST", "/api/auth/login", {"email": email, "password": password}, csrf=False)
        if code == 200: self.csrf = payload.get("csrf_token")
        return code, payload
    def logout(self):
        return self.call("POST", "/api/auth/logout", {})


def start_server(app_dir, port, extra_env=None):
    env = dict(os.environ, APP_DB=str(Path(app_dir) / "data" / "app.db"), PYTHONDONTWRITEBYTECODE="1",
               APP_ADMIN_EMAIL="admin@example.test", APP_ADMIN_PASSWORD="adminpass123")
    if extra_env: env.update(extra_env)
    proc = subprocess.Popen([sys.executable, str(Path(app_dir) / "backend" / "server.py"), "--port", str(port)],
                            cwd=str(app_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base = "http://127.0.0.1:%d" % port; deadline = time.time() + 15
    while time.time() < deadline:
        if proc.poll() is not None: raise RuntimeError("server exited: " + (proc.stderr.read() or "")[:500])
        try:
            st, body = Client(base).call("GET", "/api/health", timeout=1)
            if st == 200 and body.get("ok"): return proc, base
        except Exception: pass
        time.sleep(0.15)
    proc.kill(); raise RuntimeError("server not healthy")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--app-dir", required=True); ap.add_argument("--out", required=True); ap.add_argument("--screenshots", default="")
    args = ap.parse_args(); app = Path(args.app_dir).resolve(); checks = {}; api_log = []; shots = []
    port = free_port(); proc, base = start_server(app, port); ids = {}
    try:
        c = Client(base)
        st, b = c.call("GET", "/api/health", csrf=False); checks["health"] = st == 200 and b.get("ok") is True
        st, b = c.call("GET", "/api/items", csrf=False); checks["unauthenticated_api_refused"] = st == 401
        st, b = c.call("GET", "/", csrf=False); checks["frontend_has_login"] = st == 200 and isinstance(b, str) and "login-form" in b and "X-CSRF-Token" in b
        st, b = c.call("POST", "/api/auth/register", {"email": "bad-email", "password": "correcthorse1"}, csrf=False); checks["invalid_registration_rejected"] = st == 400
        st, b = c.call("POST", "/api/auth/register", {"email": "alice@example.test", "password": "correcthorse1"}, csrf=False); checks["register_user"] = st == 201
        st, b = c.call("POST", "/api/auth/register", {"email": "alice@example.test", "password": "anotherpass"}, csrf=False); checks["duplicate_registration_rejected"] = st == 409
        st, b = c.call("POST", "/api/auth/login", {"email": "alice@example.test", "password": "wrong"}, csrf=False); checks["invalid_login_rejected"] = st == 401
        st, b = c.call("POST", "/api/auth/login", {"email": "alice@example.test", "password": "correcthorse1"}, csrf=False); api_log.append({"path": "/api/auth/login", "status": st, "user": b.get("user")}); checks["valid_login"] = st == 200 and b["user"]["email"] == "alice@example.test"
        c.cookie = c.cookie; c.csrf = b["csrf_token"]
        st, b = c.call("GET", "/api/auth/me"); checks["auth_me"] = st == 200 and b["user"]["role"] == "user"
        st, b = c.call("POST", "/api/categories", {"name": "Sensors"}, csrf=False); checks["csrf_required"] = st == 403
        st, b = c.call("GET", "/api/items"); checks["initial_items_empty"] = st == 200 and b.get("items") == []
        st, b = c.call("POST", "/api/categories", {"name": "Sensors"}); checks["create_category_1"] = st == 201; c1 = b["category"]["id"]
        st, b = c.call("POST", "/api/categories", {"name": "Sensors"}); checks["duplicate_category_rejected"] = st == 409
        st, b = c.call("POST", "/api/categories", {"name": "Cables"}); checks["create_category_2"] = st == 201; c2 = b["category"]["id"]
        st, b = c.call("POST", "/api/items", {"name": "Temperature sensor", "sku": "SN-001", "category_id": c1, "quantity": 5, "low_stock_threshold": 2, "unit": "units"})
        api_log.append({"method": "POST", "path": "/api/items", "status": st, "body": b}); checks["create_item"] = st == 201; item = b["item"]["id"]
        st, b = c.call("POST", "/api/items", {"name": "Dup sensor", "sku": "sn-001", "category_id": c1, "quantity": 1}); checks["duplicate_sku_rejected"] = st == 409
        st, b = c.call("POST", "/api/items", {"name": "Bad quantity", "sku": "BAD-1", "category_id": c1, "quantity": -1}); checks["negative_quantity_rejected"] = st == 400
        st, b = c.call("POST", "/api/items", {"name": "USB cable", "sku": "CB-010", "category_id": c2, "quantity": 20, "low_stock_threshold": 5}); checks["create_second_item"] = st == 201; item2 = b["item"]["id"]
        st, b = c.call("POST", f"/api/items/{item}/movements", {"delta": 3, "reason": "Purchase"}); checks["stock_add"] = st == 201 and b["item"]["quantity"] == 8
        st, b = c.call("POST", f"/api/items/{item}/movements", {"delta": -7, "reason": "Issue to lab"}); checks["stock_remove"] = st == 201 and b["item"]["quantity"] == 1 and b["item"]["low_stock"] is True
        st, b = c.call("POST", f"/api/items/{item}/movements", {"delta": -5, "reason": "Too many"}); checks["negative_stock_rejected"] = st == 400
        st, b = c.call("POST", f"/api/items/{item}/movements", {"delta": 0, "reason": "zero"}); checks["zero_movement_rejected"] = st == 400
        st, b = c.call("GET", f"/api/items/{item}"); checks["movement_not_applied_on_rejection"] = st == 200 and b["item"]["quantity"] == 1 and len(b["item"]["movements"]) == 2
        st, b = c.call("GET", "/api/items?q=sensor"); checks["search_filter"] = st == 200 and len(b["items"]) == 1
        st, b = c.call("GET", f"/api/items?category_id={c2}"); checks["category_filter"] = st == 200 and len(b["items"]) == 1
        st, b = c.call("GET", "/api/items?low_stock=true"); checks["low_stock_filter"] = st == 200 and [x["id"] for x in b["items"]] == [item]
        st, b = c.call("GET", "/api/dashboard"); checks["dashboard_summary"] = st == 200 and b["summary"] == {"item_count": 2, "total_units": 21, "low_stock_count": 1, "category_count": 2}
        st, b = c.call("POST", "/api/items", {"name": "Bad category", "sku": "BAD-C", "category_id": 99999, "quantity": 1}); checks["invalid_category_rejected"] = st in (400, 403)
        st, b = c.call("GET", "/../backend/server.py", csrf=False); checks["path_traversal_refused"] = st == 404
        # user 2 isolation and admin RBAC
        c2c = Client(base); st, b = c2c.call("POST", "/api/auth/register", {"email": "bob@example.test", "password": "bobpassword1"}, csrf=False); checks["register_user2"] = st == 201
        st, b = c2c.login("bob@example.test", "bobpassword1"); checks["login_user2"] = st == 200; c2c.csrf = b["csrf_token"]
        st, b = c2c.call("GET", "/api/items"); checks["user2_sees_no_user1_items"] = st == 200 and b["items"] == []
        st, b = c2c.call("GET", f"/api/items/{item}"); checks["cross_user_item_forbidden"] = st == 403
        st, b = c2c.call("POST", f"/api/items/{item}/movements", {"delta": 1, "reason": "intrusion"}); checks["cross_user_movement_forbidden"] = st == 403
        st, b = c2c.call("GET", "/api/admin/users"); checks["regular_user_admin_forbidden"] = st == 403
        adm = Client(base); st, b = adm.login("admin@example.test", "adminpass123"); checks["admin_login"] = st == 200; adm.csrf = b["csrf_token"]
        st, b = adm.call("GET", "/api/admin/users"); checks["admin_users_allowed"] = st == 200 and len(b["users"]) >= 3
        st, b = adm.call("GET", f"/api/items/{item}"); checks["admin_can_access_item"] = st == 200 and b["item"]["quantity"] == 1
        # logout revokes session
        st, b = c.logout(); checks["logout_success"] = st == 200 and c.cookie is None
        st, b = c.call("GET", "/api/items", csrf=False); checks["after_logout_refused"] = st == 401
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
    # Restart persistence + browser UI with fresh login
    proc2, base2 = start_server(app, port); client = Client(base2)
    try:
        st, b = client.login("alice@example.test", "correcthorse1"); checks["relogin_after_restart"] = st == 200
        client.csrf = b.get("csrf_token") if st == 200 else None
        st, b = client.call("GET", f"/api/items/{item}"); it = b.get("item", {}) if isinstance(b, dict) else {}
        checks["restart_persistence"] = st == 200 and it.get("quantity") == 1 and len(it.get("movements", [])) == 2
        st, b = client.call("GET", "/api/dashboard"); checks["restart_dashboard"] = st == 200 and b["summary"]["total_units"] == 21 and b["summary"]["low_stock_count"] == 1
        if args.screenshots:
            try:
                from playwright.sync_api import sync_playwright
                sd = Path(args.screenshots); sd.mkdir(parents=True, exist_ok=True)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True); page = browser.new_page(viewport={"width": 1200, "height": 900}); errs = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.goto(base2, wait_until="networkidle")
                    page.wait_for_selector("#login-form")
                    page.fill("#login-email", "alice@example.test"); page.fill("#login-password", "correcthorse1")
                    page.click("#login-submit")
                    page.wait_for_selector("#auth-screen", state="hidden")
                    page.wait_for_selector("text=Sensors")
                    page.screenshot(path=str(sd / "01-secure-inventory-dashboard.png"), full_page=True)
                    page.fill("#category-name", "Browser Category"); page.click("#create-category")
                    page.wait_for_selector("#category-msg:has-text('Category added.')")
                    page.fill("#item-name", "Browser Multimeter"); page.fill("#item-sku", "BR-900")
                    page.select_option("#item-category", label="Browser Category")
                    page.fill("#item-qty", "1"); page.fill("#item-low", "2"); page.fill("#item-unit", "units")
                    page.click("#create-item"); page.wait_for_selector("text=Item registered: Browser Multimeter")
                    page.wait_for_selector("text=Browser Multimeter")
                    art = page.locator("article", has_text="Browser Multimeter").first; art.locator("button").click()
                    page.fill("#movement-delta", "4"); page.fill("#movement-reason", "Browser restock")
                    page.click("#record-movement"); page.wait_for_selector("#movement-msg:has-text('Movement recorded')")
                    page.screenshot(path=str(sd / "02-secure-inventory-movement.png"), full_page=True)
                    shots = [str(sd / "01-secure-inventory-dashboard.png"), str(sd / "02-secure-inventory-movement.png")]
                    checks["browser_ui_interaction"] = len(errs) == 0
                    browser.close()
            except Exception as exc:
                checks["browser_ui_interaction"] = False; api_log.append({"browser_error": type(exc).__name__ + ": " + str(exc)[:300]})
    finally:
        proc2.terminate()
        try: proc2.wait(timeout=5)
        except Exception: proc2.kill()
    # Expired session refused on a short-TTL server instance
    port3 = free_port(); proc3, base3 = start_server(app, port3, {"SESSION_TTL_SECONDS": "1"})
    try:
        c3 = Client(base3); st, b = c3.login("alice@example.test", "correcthorse1"); checks["expiry_login"] = st == 200
        c3.csrf = b.get("csrf_token") if st == 200 else None
        time.sleep(1.2); st, b = c3.call("GET", "/api/items"); checks["expired_session_refused"] = st == 401
    finally:
        proc3.terminate()
        try: proc3.wait(timeout=5)
        except Exception: proc3.kill()
    report = {"schema": "aetherius.secure-inventory-qualification/v1",
              "classification": "LOCAL_REAL_PROCESS_HTTP_BROWSER_AUTH_RBAC_CSRF_OWNERSHIP",
              "app_dir": str(app), "checks": checks, "ok": all(checks.values()), "api_evidence": api_log, "screenshots": shots,
              "auth_included": True, "public_deployment_allowed": False,
              "limitations": ["controlled local qualification, not production security certification", "public deployment still gated/refused"],
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True); Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "checks": checks}, sort_keys=True)); return 0 if report["ok"] else 1


if __name__ == "__main__": raise SystemExit(main())
