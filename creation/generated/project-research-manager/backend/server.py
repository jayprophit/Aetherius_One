#!/usr/bin/env python3
"""Generated Project Research Manager HTTP server with authentication/RBAC/ownership."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import db, auth

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)
AUTH = auth.AuthService(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj, headers=None):
        raw = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(raw)
    def _body(self):
        try: n = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError: n = -1
        if n < 0 or n > 200000: raise db.ValidationError("invalid request body size")
        try: data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError: raise db.ValidationError("invalid JSON body")
        if not isinstance(data, dict): raise db.ValidationError("JSON body must be an object")
        return data
    def _token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid": return v
        return None
    def _auth(self): return AUTH.authenticate(self._token())
    def _require_csrf(self, session): AUTH.require_csrf(session, self.headers.get("X-CSRF-Token", ""))
    def _cookie(self, token, clear=False):
        if clear: return {"Set-Cookie": "sid=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"}
        return {"Set-Cookie": "sid=" + token + "; Path=/; HttpOnly; SameSite=Strict"}
    def _err(self, e):
        code = getattr(e, "code", "error")
        if isinstance(e, auth.AuthError):
            if code == "validation": status = 400
            elif code == "conflict": status = 409
            elif code == "rate_limit": status = 429
            elif code in ("unauthenticated", "invalid_credentials"): status = 401
            else: status = 403
            return self._json(status, {"error": str(e), "code": code})
        if isinstance(e, db.NotFoundError): return self._json(404, {"error": str(e)})
        if isinstance(e, db.ValidationError): return self._json(400, {"error": str(e)})
        return self._json(500, {"error": "internal server error"})
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "project-research-manager"})
            if not path.startswith("/api/"): return self._static(path)
            session = self._auth()
            if path == "/api/auth/me": return self._json(200, {"user": {"id": session["id"], "email": session["email"], "role": session["role"]}, "csrf_token": session["csrf_token"]})
            if path == "/api/admin/users": return self._json(200, {"users": AUTH.list_users(session)})
            project_ids = AUTH.owned_ids("project", session)
            if path == "/api/projects": return self._json(200, {"projects": DATABASE.list_projects(project_ids)})
            m = re.fullmatch(r"/api/projects/(\\d+)", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session); return self._json(200, {"project": DATABASE.get_project(pid)})
            m = re.fullmatch(r"/api/projects/(\\d+)/notes", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session); return self._json(200, {"notes": DATABASE.list_notes(pid)})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/auth/register": return self._json(201, {"user": AUTH.register(body.get("email"), body.get("password"))})
            if path == "/api/auth/login":
                out = AUTH.login(body.get("email"), body.get("password"), client_key=self.client_address[0] if self.client_address else "local")
                return self._json(200, {"user": out["user"], "csrf_token": out["csrf_token"], "expires_at": out["expires_at"]}, self._cookie(out["token"]))
            session = self._auth(); self._require_csrf(session)
            if path == "/api/auth/logout": AUTH.logout(self._token()); return self._json(200, {"ok": True}, self._cookie("", clear=True))
            if path == "/api/projects":
                p = DATABASE.create_project(body.get("name"), body.get("description", "")); AUTH.claim("project", p["id"], session["id"]); AUTH.audit(session["id"], "project_created", p["id"]); return self._json(201, {"project": p})
            m = re.fullmatch(r"/api/projects/(\\d+)/tasks", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session)
                t = DATABASE.create_task(pid, body.get("title"), body.get("status", "todo")); AUTH.audit(session["id"], "task_created", t["id"]); return self._json(201, {"task": t, "project": DATABASE.get_project(pid)})
            m = re.fullmatch(r"/api/projects/(\\d+)/notes", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session)
                n = DATABASE.add_note(pid, body.get("content")); AUTH.audit(session["id"], "note_created", n["id"]); return self._json(201, {"note": n})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_PATCH(self):
        path = urlparse(self.path).path
        try:
            body = self._body(); session = self._auth(); self._require_csrf(session)
            m = re.fullmatch(r"/api/tasks/(\\d+)", path)
            if not m: return self._json(404, {"error": "not found"})
            tid = int(m.group(1)); pid = DATABASE.task_project_id(tid); AUTH.require_access("project", pid, session)
            t = DATABASE.update_task(tid, status=body.get("status"), title=body.get("title")); AUTH.audit(session["id"], "task_updated", tid); return self._json(200, {"task": t, "project": DATABASE.get_project(pid)})
        except Exception as e: return self._err(e)

def make_server(host="127.0.0.1", port=8787): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
