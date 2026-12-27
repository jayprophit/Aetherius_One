#!/usr/bin/env python3
"""End-to-end qualification for the Stage 78 generated application."""
from __future__ import annotations
import argparse, json, os, socket, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def request(base, method, path, body=None, timeout=5):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try: payload = json.loads(raw)
            except Exception: payload = raw
            return r.status, payload
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try: payload = json.loads(raw)
        except Exception: payload = raw
        return e.code, payload


def start_server(app_dir, port, db_path=None):
    env = dict(os.environ, APP_DB=str(db_path or (Path(app_dir) / "data" / "app.db")), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen([sys.executable, str(Path(app_dir) / "backend" / "server.py"), "--port", str(port)],
                            cwd=str(app_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base = "http://127.0.0.1:%d" % port
    deadline = time.time() + 15
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("server exited early: " + (proc.stderr.read() or "")[:500])
        try:
            st, body = request(base, "GET", "/api/health", timeout=1)
            if st == 200 and body.get("ok"): return proc, base
        except Exception:
            pass
        time.sleep(0.15)
    proc.kill(); raise RuntimeError("server did not become healthy")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--screenshots", default="")
    args = ap.parse_args()
    app = Path(args.app_dir).resolve(); checks = {}; api_log = []; shots = []
    port = free_port(); proc, base = start_server(app, port)
    pid = t1 = t2 = None
    try:
        st, body = request(base, "GET", "/api/health"); checks["health"] = st == 200 and body.get("ok") is True
        st, body = request(base, "GET", "/api/projects"); checks["initial_projects_empty"] = st == 200 and body.get("projects") == []
        st, body = request(base, "POST", "/api/projects", {"name": ""}); checks["invalid_project_rejected"] = st == 400 and "error" in body
        st, body = request(base, "POST", "/api/projects", {"name": "Stage78 Research", "description": "Project and research management qualification"})
        api_log.append({"method": "POST", "path": "/api/projects", "status": st, "body": body})
        checks["create_project"] = st == 201 and body["project"]["id"] > 0
        pid = body["project"]["id"]
        st, body = request(base, "GET", "/api/projects"); checks["list_projects"] = st == 200 and len(body["projects"]) == 1
        st, body = request(base, "POST", "/api/projects/%d/tasks" % pid, {"title": "Literature review", "status": "todo"})
        api_log.append({"method": "POST", "path": "/api/projects/%d/tasks" % pid, "status": st, "body": body})
        checks["create_task_1"] = st == 201; t1 = body["task"]["id"]
        st, body = request(base, "POST", "/api/projects/%d/tasks" % pid, {"title": "Draft protocol", "status": "in_progress"})
        checks["create_task_2"] = st == 201; t2 = body["task"]["id"]
        st, body = request(base, "PATCH", "/api/tasks/%d" % t1, {"status": "done"})
        api_log.append({"method": "PATCH", "path": "/api/tasks/%d" % t1, "status": st, "body": body})
        checks["update_status_and_progress"] = st == 200 and body["project"]["progress_percent"] == 50.0
        st, body = request(base, "PATCH", "/api/tasks/%d" % t2, {"status": "invalid"}); checks["invalid_status_rejected"] = st == 400
        st, body = request(base, "POST", "/api/projects/%d/tasks" % pid, {"title": ""}); checks["invalid_task_title_rejected"] = st == 400
        st, body = request(base, "POST", "/api/projects/%d/notes" % pid, {"content": "Initial evidence note: needs review."})
        api_log.append({"method": "POST", "path": "/api/projects/%d/notes" % pid, "status": st, "body": body}); checks["create_note"] = st == 201
        st, body = request(base, "POST", "/api/projects/%d/notes" % pid, {"content": ""}); checks["invalid_note_rejected"] = st == 400
        st, body = request(base, "GET", "/api/projects/%d/notes" % pid); checks["list_notes"] = st == 200 and len(body["notes"]) == 1
        st, body = request(base, "GET", "/"); checks["frontend_served"] = st == 200 and isinstance(body, str) and "Project Research Manager" in body and "create-project" in body
        st, body = request(base, "GET", "/../backend/server.py"); checks["path_traversal_refused"] = st == 404
        st, body = request(base, "GET", "/api/unknown"); checks["unknown_api_404"] = st == 404
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
    proc2, base2 = start_server(app, port)
    try:
        st, body = request(base2, "GET", "/api/projects/%d" % pid)
        persisted = body.get("project", {}) if isinstance(body, dict) else {}
        checks["restart_persistence"] = (st == 200 and persisted.get("progress_percent") == 50.0
                                          and len(persisted.get("tasks", [])) == 2 and len(persisted.get("notes", [])) == 1)
        st, body = request(base2, "PATCH", "/api/tasks/%d" % t2, {"status": "done"})
        checks["progress_after_restart_update"] = st == 200 and body["project"]["progress_percent"] == 100.0
        if args.screenshots:
            try:
                from playwright.sync_api import sync_playwright
                shots_dir = Path(args.screenshots); shots_dir.mkdir(parents=True, exist_ok=True)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={"width": 1100, "height": 800})
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    page.goto(base2, wait_until="networkidle")
                    page.fill("#project-name", "Browser QA Project")
                    page.fill("#project-desc", "Created through the actual generated frontend")
                    page.click("#create-project")
                    page.wait_for_selector("text=Project created.")
                    page.wait_for_selector("text=Browser QA Project")
                    page.screenshot(path=str(shots_dir / "01-dashboard-projects.png"), full_page=True)
                    page.fill("#task-title", "Browser-created task")
                    page.select_option("#task-status", "in_progress")
                    page.click("#add-task")
                    page.wait_for_selector("text=Browser-created task")
                    page.screenshot(path=str(shots_dir / "02-project-detail.png"), full_page=True)
                    shots = [str(shots_dir / "01-dashboard-projects.png"), str(shots_dir / "02-project-detail.png")]
                    checks["browser_ui_interaction"] = len(errors) == 0
                    browser.close()
            except Exception as exc:
                checks["browser_ui_interaction"] = False
                api_log.append({"browser_error": type(exc).__name__ + ": " + str(exc)[:300]})
    finally:
        proc2.terminate()
        try: proc2.wait(timeout=5)
        except Exception: proc2.kill()
    report = {"schema": "aetherius.creation-vertical-slice-qualification/v1",
              "classification": "LOCAL_REAL_PROCESS_HTTP_SQLITE_AND_BROWSER_UI_IF_PLAYWRIGHT_AVAILABLE",
              "app_dir": str(app), "checks": checks, "ok": all(checks.values()),
              "api_evidence": api_log, "screenshots": shots,
              "auth_included": False, "public_deployment_allowed": False,
              "limitations": ["local controlled application", "authentication/public deployment excluded"],
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "checks": checks}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
