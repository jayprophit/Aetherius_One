#!/usr/bin/env python3
"""Generated Inventory & Equipment Manager HTTP server (stdlib only)."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import db

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj):
        raw = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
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
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def _handle(self, fn):
        try: return fn()
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ConflictError as e: return self._json(409, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_GET(self):
        u = urlparse(self.path); path = u.path; q = parse_qs(u.query)
        def go():
            if path == "/api/health": return self._json(200, {"ok": True, "service": "inventory-equipment-manager"})
            if path == "/api/categories": return self._json(200, {"categories": DATABASE.list_categories()})
            if path == "/api/dashboard": return self._json(200, DATABASE.dashboard())
            if path == "/api/items":
                low = (q.get("low_stock", ["false"])[0].lower() == "true")
                return self._json(200, {"items": DATABASE.list_items(q.get("q", [""])[0], q.get("category_id", [None])[0], low)})
            m = re.fullmatch(r"/api/items/(\d+)", path)
            if m: return self._json(200, {"item": DATABASE.get_item(int(m.group(1)))})
            if path.startswith("/api/"): return self._json(404, {"error": "not found"})
            return self._static(path)
        return self._handle(go)
    def do_POST(self):
        path = urlparse(self.path).path
        def go():
            body = self._body()
            if path == "/api/categories":
                return self._json(201, {"category": DATABASE.create_category(body.get("name"))})
            if path == "/api/items":
                item = DATABASE.create_item(body.get("name"), body.get("sku"), body.get("category_id"), body.get("quantity", 0), body.get("low_stock_threshold", 0), body.get("unit", "units"))
                return self._json(201, {"item": item})
            m = re.fullmatch(r"/api/items/(\d+)/movements", path)
            if m:
                out = DATABASE.record_movement(int(m.group(1)), body.get("delta"), body.get("reason")); return self._json(201, out)
            return self._json(404, {"error": "not found"})
        return self._handle(go)

def make_server(host="127.0.0.1", port=8788): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8788)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
