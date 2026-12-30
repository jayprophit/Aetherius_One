#!/usr/bin/env python3
"""Generated Inventory & Equipment Manager with authentication/RBAC/ownership."""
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
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid": return v
        return None
    def _auth(self):
        return AUTH.authenticate(self._token())
    def _require_csrf(self, session):
        AUTH.require_csrf(session, self.headers.get("X-CSRF-Token", ""))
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
        if isinstance(e, db.ConflictError): return self._json(409, {"error": str(e)})
        if isinstance(e, db.ValidationError): return self._json(400, {"error": str(e)})
        return self._json(500, {"error": "internal server error"})
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        u = urlparse(self.path); path = u.path; q = parse_qs(u.query)
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "inventory-equipment-manager"})
            if not path.startswith("/api/"): return self._static(path)
            session = self._auth()
            if path == "/api/auth/me": return self._json(200, {"user": {"id": session["id"], "email": session["email"], "role": session["role"]}, "csrf_token": session["csrf_token"]})
            if path == "/api/admin/users": return self._json(200, {"users": AUTH.list_users(session)})
            cat_ids = AUTH.owned_ids("category", session); item_ids = AUTH.owned_ids("item", session)
            if path == "/api/categories": return self._json(200, {"categories": DATABASE.list_categories(cat_ids)})
            if path == "/api/dashboard": return self._json(200, DATABASE.dashboard(item_ids, cat_ids))
            if path == "/api/items":
                low = q.get("low_stock", ["false"])[0].lower() == "true"
                return self._json(200, {"items": DATABASE.list_items(q.get("q", [""])[0], q.get("category_id", [None])[0], low, item_ids)})
            m = re.fullmatch(r"/api/items/(\d+)", path)
            if m:
                iid = int(m.group(1)); AUTH.require_access("item", iid, session); return self._json(200, {"item": DATABASE.get_item(iid)})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/auth/register":
                user = AUTH.register(body.get("email"), body.get("password")); return self._json(201, {"user": user})
            if path == "/api/auth/login":
                out = AUTH.login(body.get("email"), body.get("password"), client_key=self.client_address[0] if self.client_address else "local")
                return self._json(200, {"user": out["user"], "csrf_token": out["csrf_token"], "expires_at": out["expires_at"]}, self._cookie(out["token"]))
            session = self._auth(); self._require_csrf(session)
            if path == "/api/auth/logout":
                AUTH.logout(self._token()); return self._json(200, {"ok": True}, self._cookie("", clear=True))
            if path == "/api/categories":
                c = DATABASE.create_category(body.get("name")); AUTH.claim("category", c["id"], session["id"]); AUTH.audit(session["id"], "category_created", c["id"]); return self._json(201, {"category": c})
            if path == "/api/items":
                cid = body.get("category_id")
                try: cid_int = int(cid)
                except (TypeError, ValueError): raise db.ValidationError("category_id must be an integer")
                AUTH.require_access("category", cid_int, session)
                item = DATABASE.create_item(body.get("name"), body.get("sku"), cid_int, body.get("quantity", 0), body.get("low_stock_threshold", 0), body.get("unit", "units"))
                AUTH.claim("item", item["id"], session["id"]); AUTH.audit(session["id"], "item_created", item["id"]); return self._json(201, {"item": item})
            m = re.fullmatch(r"/api/items/(\d+)/movements", path)
            if m:
                iid = int(m.group(1)); AUTH.require_access("item", iid, session)
                out = DATABASE.record_movement(iid, body.get("delta"), body.get("reason")); AUTH.audit(session["id"], "stock_movement", iid); return self._json(201, out)
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_PATCH(self):
        return self._json(405, {"error": "method not allowed"})

def make_server(host="127.0.0.1", port=8788): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8788)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
