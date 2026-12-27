#!/usr/bin/env python3
"""Stage 81 qualification: authenticated Project & Research Manager."""
from __future__ import annotations
import argparse, json, os, socket, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Client:
    def __init__(self, base):
        self.base = base; self.cookie = None; self.csrf = None
    def call(self, method, path, body=None, csrf=True, timeout=5):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if self.cookie: headers["Cookie"] = "sid=" + self.cookie
        if csrf and self.csrf: headers["X-CSRF-Token"] = self.csrf
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace"); code = r.status; sc = r.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace"); code = e.code; sc = e.headers.get("Set-Cookie", "")
        try: payload = json.loads(raw)
        except Exception: payload = raw
        if sc:
            for part in sc.split(";"):
                if part.strip().startswith("sid="):
                    val = part.strip()[4:]; self.cookie = None if (not val or "Max-Age=0" in sc) else val
        if isinstance(payload, dict) and payload.get("csrf_token"): self.csrf = payload["csrf_token"]
        return code, payload
    def login(self, email, password):
        code, payload = self.call("POST", "/api/auth/login", {"email": email, "password": password}, csrf=False)
        if code == 200: self.csrf = payload.get("csrf_token")
        return code, payload
    def logout(self): return self.call("POST", "/api/auth/logout", {})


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
    port = free_port(); proc, base = start_server(app, port); pid = t1 = t2 = None
    try:
        c = Client(base)
        st, b = c.call("GET", "/api/health", csrf=False); checks["health"] = st == 200 and b.get("ok") is True
        st, b = c.call("GET", "/api/projects", csrf=False); checks["unauthenticated_api_refused"] = st == 401
        st, b = c.call("GET", "/", csrf=False); checks["frontend_has_login"] = st == 200 and isinstance(b, str) and "login-form" in b and "X-CSRF-Token" in b
        st, b = c.call("POST", "/api/auth/register", {"email": "bad-email", "password": "correcthorse1"}, csrf=False); checks["invalid_registration_rejected"] = st == 400
        st, b = c.call("POST", "/api/auth/register", {"email": "alice@example.test", "password": "correcthorse1"}, csrf=False); checks["register_user"] = st == 201
        st, b = c.call("POST", "/api/auth/register", {"email": "alice@example.test", "password": "anotherpass"}, csrf=False); checks["duplicate_registration_rejected"] = st == 409
        st, b = c.call("POST", "/api/auth/login", {"email": "alice@example.test", "password": "wrong"}, csrf=False); checks["invalid_login_rejected"] = st == 401
        st, b = c.call("POST", "/api/auth/login", {"email": "alice@example.test", "password": "correcthorse1"}, csrf=False); checks["valid_login"] = st == 200 and b["user"]["email"] == "alice@example.test"
        c.csrf = b.get("csrf_token")
        st, b = c.call("GET", "/api/auth/me"); checks["auth_me"] = st == 200 and b["user"]["role"] == "user"
        st, b = c.call("POST", "/api/projects", {"name": "CSRF blocked"}, csrf=False); checks["csrf_required"] = st == 403
        st, b = c.call("GET", "/api/projects"); checks["initial_projects_empty"] = st == 200 and b.get("projects") == []
        st, b = c.call("POST", "/api/projects", {"name": ""}); checks["invalid_project_rejected"] = st == 400
        st, b = c.call("POST", "/api/projects", {"name": "Stage81 Research", "description": "Authenticated project"}); api_log.append({"path": "/api/projects", "status": st, "body": b}); checks["create_project"] = st == 201; pid = b["project"]["id"]
        st, b = c.call("GET", "/api/projects"); checks["list_projects"] = st == 200 and len(b["projects"]) == 1
        st, b = c.call("POST", f"/api/projects/{pid}/tasks", {"title": "Literature review", "status": "todo"}); api_log.append({"path": f"/api/projects/{pid}/tasks", "status": st, "body": b}); checks["create_task_1"] = st == 201; t1 = b["task"]["id"]
        st, b = c.call("POST", f"/api/projects/{pid}/tasks", {"title": "Draft protocol", "status": "in_progress"}); checks["create_task_2"] = st == 201; t2 = b["task"]["id"]
        st, b = c.call("PATCH", f"/api/tasks/{t1}", {"status": "done"}); checks["update_status_and_progress"] = st == 200 and b["project"]["progress_percent"] == 50.0
        st, b = c.call("PATCH", f"/api/tasks/{t2}", {"status": "invalid"}); checks["invalid_status_rejected"] = st == 400
        st, b = c.call("POST", f"/api/projects/{pid}/tasks", {"title": ""}); checks["invalid_task_title_rejected"] = st == 400
        st, b = c.call("POST", f"/api/projects/{pid}/notes", {"content": "Initial evidence note."}); checks["create_note"] = st == 201
        st, b = c.call("POST", f"/api/projects/{pid}/notes", {"content": ""}); checks["invalid_note_rejected"] = st == 400
        st, b = c.call("GET", f"/api/projects/{pid}/notes"); checks["list_notes"] = st == 200 and len(b["notes"]) == 1
        st, b = c.call("GET", f"/api/projects/{pid}"); checks["project_detail"] = st == 200 and b["project"]["task_count"] == 2
        st, b = c.call("GET", "/../backend/server.py", csrf=False); checks["path_traversal_refused"] = st == 404
        st, b = c.call("GET", "/api/unknown"); checks["unknown_api_404"] = st == 404
        # user 2 isolation & admin RBAC
        c2 = Client(base); st, b = c2.call("POST", "/api/auth/register", {"email": "bob@example.test", "password": "bobpassword1"}, csrf=False); checks["register_user2"] = st == 201
        st, b = c2.login("bob@example.test", "bobpassword1"); checks["login_user2"] = st == 200; c2.csrf = b.get("csrf_token")
        st, b = c2.call("GET", "/api/projects"); checks["user2_sees_no_user1_projects"] = st == 200 and b["projects"] == []
        st, b = c2.call("GET", f"/api/projects/{pid}"); checks["cross_user_project_forbidden"] = st == 403
        st, b = c2.call("POST", f"/api/projects/{pid}/tasks", {"title": "intrusion"}); checks["cross_user_task_forbidden"] = st == 403
        st, b = c2.call("PATCH", f"/api/tasks/{t1}", {"status": "todo"}); checks["cross_user_task_update_forbidden"] = st == 403
        st, b = c2.call("GET", "/api/admin/users"); checks["regular_user_admin_forbidden"] = st == 403
        adm = Client(base); st, b = adm.login("admin@example.test", "adminpass123"); checks["admin_login"] = st == 200; adm.csrf = b.get("csrf_token")
        st, b = adm.call("GET", "/api/admin/users"); checks["admin_users_allowed"] = st == 200 and len(b["users"]) >= 3
        st, b = adm.call("GET", f"/api/projects/{pid}"); checks["admin_can_access_project"] = st == 200 and b["project"]["progress_percent"] == 50.0
        st, b = c.logout(); checks["logout_success"] = st == 200 and c.cookie is None
        st, b = c.call("GET", "/api/projects", csrf=False); checks["after_logout_refused"] = st == 401
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
    proc2, base2 = start_server(app, port); client = Client(base2)
    try:
        st, b = client.login("alice@example.test", "correcthorse1"); checks["relogin_after_restart"] = st == 200
        client.csrf = b.get("csrf_token") if st == 200 else None
        st, b = client.call("GET", f"/api/projects/{pid}"); p = b.get("project", {}) if isinstance(b, dict) else {}
        checks["restart_persistence"] = st == 200 and p.get("progress_percent") == 50.0 and len(p.get("tasks", [])) == 2 and len(p.get("notes", [])) == 1
        st, b = client.call("PATCH", f"/api/tasks/{t2}", {"status": "done"}); checks["progress_after_restart_update"] = st == 200 and b["project"]["progress_percent"] == 100.0
        if args.screenshots:
            try:
                from playwright.sync_api import sync_playwright
                sd = Path(args.screenshots); sd.mkdir(parents=True, exist_ok=True)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True); page = browser.new_page(viewport={"width": 1150, "height": 900}); errs = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.goto(base2, wait_until="networkidle")
                    page.wait_for_selector("#login-form")
                    page.fill("#login-email", "alice@example.test"); page.fill("#login-password", "correcthorse1")
                    page.click("#login-submit"); page.wait_for_selector("#auth-screen", state="hidden")
                    page.wait_for_selector("text=Stage81 Research")
                    page.screenshot(path=str(sd / "01-secure-project-dashboard.png"), full_page=True)
                    page.fill("#project-name", "Browser Secure Project"); page.fill("#project-desc", "Authenticated browser workflow")
                    page.click("#create-project"); page.wait_for_selector("text=Project created.")
                    page.wait_for_selector("text=Browser Secure Project")
                    page.fill("#task-title", "Browser-secure task"); page.select_option("#task-status", "in_progress")
                    page.click("#add-task"); page.wait_for_selector("text=Browser-secure task")
                    page.screenshot(path=str(sd / "02-secure-project-detail.png"), full_page=True)
                    shots = [str(sd / "01-secure-project-dashboard.png"), str(sd / "02-secure-project-detail.png")]
                    checks["browser_ui_interaction"] = len(errs) == 0; browser.close()
            except Exception as exc:
                checks["browser_ui_interaction"] = False; api_log.append({"browser_error": type(exc).__name__ + ": " + str(exc)[:300]})
    finally:
        proc2.terminate()
        try: proc2.wait(timeout=5)
        except Exception: proc2.kill()
    port3 = free_port(); proc3, base3 = start_server(app, port3, {"SESSION_TTL_SECONDS": "1"})
    try:
        c3 = Client(base3); st, b = c3.login("alice@example.test", "correcthorse1"); checks["expiry_login"] = st == 200
        c3.csrf = b.get("csrf_token") if st == 200 else None
        time.sleep(1.2); st, b = c3.call("GET", "/api/projects"); checks["expired_session_refused"] = st == 401
    finally:
        proc3.terminate()
        try: proc3.wait(timeout=5)
        except Exception: proc3.kill()
    html = (app / "static" / "index.html").read_text()
    checks["no_admin_credentials_in_frontend"] = "adminpass123" not in html and "admin@example.test" not in html
    report = {"schema": "aetherius.secure-project-qualification/v1",
              "classification": "LOCAL_REAL_PROCESS_HTTP_BROWSER_AUTH_RBAC_CSRF_OWNERSHIP",
              "app_dir": str(app), "checks": checks, "ok": all(checks.values()), "api_evidence": api_log, "screenshots": shots,
              "auth_included": True, "public_deployment_allowed": False,
              "limitations": ["controlled local qualification, not production security certification", "public deployment still refused"],
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True); Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "checks": checks}, sort_keys=True)); return 0 if report["ok"] else 1


if __name__ == "__main__": raise SystemExit(main())
