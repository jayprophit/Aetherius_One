#!/usr/bin/env python3
"""Generated Project Research Manager HTTP server (stdlib only)."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import db

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(raw)
    def _body(self):
        try: n = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError: n = -1
        if n < 0 or n > 200000: raise db.ValidationError("invalid request body size")
        try: data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError: raise db.ValidationError("invalid JSON body")
        if not isinstance(data, dict): raise db.ValidationError("JSON body must be an object")
        return data
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents and candidate != STATIC.resolve(): return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "application/octet-stream"
        if candidate.suffix == ".css": ctype = "text/css"
        if candidate.suffix == ".js": ctype = "application/javascript"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "project-research-manager"})
            if path == "/api/projects": return self._json(200, {"projects": DATABASE.list_projects()})
            m = re.fullmatch(r"/api/projects/(\d+)", path)
            if m: return self._json(200, {"project": DATABASE.get_project(int(m.group(1)))})
            m = re.fullmatch(r"/api/projects/(\d+)/notes", path)
            if m: return self._json(200, {"notes": DATABASE.list_notes(int(m.group(1)))})
            if path.startswith("/api/"): return self._json(404, {"error": "not found"})
            return self._static(path)
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/projects":
                p = DATABASE.create_project(body.get("name"), body.get("description", "")); return self._json(201, {"project": p})
            m = re.fullmatch(r"/api/projects/(\d+)/tasks", path)
            if m:
                t = DATABASE.create_task(int(m.group(1)), body.get("title"), body.get("status", "todo"))
                return self._json(201, {"task": t, "project": DATABASE.get_project(int(m.group(1)))})
            m = re.fullmatch(r"/api/projects/(\d+)/notes", path)
            if m:
                n = DATABASE.add_note(int(m.group(1)), body.get("content")); return self._json(201, {"note": n})
            return self._json(404, {"error": "not found"})
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_PATCH(self):
        path = urlparse(self.path).path
        try:
            body = self._body(); m = re.fullmatch(r"/api/tasks/(\d+)", path)
            if not m: return self._json(404, {"error": "not found"})
            t = DATABASE.update_task(int(m.group(1)), status=body.get("status"), title=body.get("title"))
            return self._json(200, {"task": t, "project": DATABASE.get_project(t["project_id"])})
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})

def make_server(host="127.0.0.1", port=8787):
    return ThreadingHTTPServer((host, port), Handler)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(); server = make_server(args.host, args.port)
    print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__ == "__main__":
    main()
