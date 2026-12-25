"""Operational HTTP endpoint for Aetherius Visual Studio (VS-F025/VS-F029).

Pure standard library. Serves the static visual editor and mounts the authenticated
VisualExecutionService dispatcher on loopback or an explicitly bound interface.
No credentials are persisted; authentication is delegated to the injected verifier.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

try:
    from . import visual_studio as vs
    from .visual_service import VisualExecutionService
except ImportError:  # direct test import
    import visual_studio as vs
    from visual_service import VisualExecutionService

MAX_BODY_BYTES = 2_000_000


class VisualHttpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, *, service: VisualExecutionService,
                 static_root: str):
        self.service = service
        self.static_root = os.path.realpath(static_root)
        super().__init__(addr, handler)


class VisualHttpHandler(BaseHTTPRequestHandler):
    server_version = "AetheriusVisualStudio/1.0"

    def log_message(self, fmt, *args):
        # Do not log credential headers or request bodies.
        super().log_message(fmt, *args)

    def _send_bytes(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
                         "img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: dict):
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def do_GET(self):
        path = urlparse(self.path).path
        files = {
            "/": ("visual-studio/index.html", "text/html; charset=utf-8"),
            "/visual-studio/": ("visual-studio/index.html", "text/html; charset=utf-8"),
            "/visual-studio/index.html": ("visual-studio/index.html", "text/html; charset=utf-8"),
            "/visual-studio/block-manifest.json": ("visual-studio/block-manifest.json", "application/json; charset=utf-8"),
        }
        if path not in files:
            self._json(404, {"ok": False, "error": "not_found"})
            return
        rel, ctype = files[path]
        full = os.path.realpath(os.path.join(self.server.static_root, rel))
        root = os.path.realpath(self.server.static_root)
        if not (full == root or full.startswith(root + os.sep)) or not os.path.isfile(full):
            self._json(404, {"ok": False, "error": "not_found"})
            return
        if os.path.getsize(full) > MAX_BODY_BYTES:
            self._json(413, {"ok": False, "error": "file_too_large"})
            return
        with open(full, "rb") as f:
            data = f.read()
        self._send_bytes(200, data, ctype)

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/visual/validate", "/api/visual/execute"):
            self._json(404, {"ok": False, "error": "not_found"})
            return
        actor = self.headers.get("X-Aetherius-Actor")
        proof = self.headers.get("X-Aetherius-Proof")
        length_raw = self.headers.get("Content-Length")
        try:
            length = int(length_raw or "0")
        except ValueError:
            self._json(400, {"ok": False, "error": "invalid_content_length"})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._json(413, {"ok": False, "error": "body_too_large"})
            return
        try:
            raw = self.rfile.read(length)
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"ok": False, "error": "invalid_json"})
            return
        out = self.server.service.dispatch("POST", path, body, actor or "", proof)
        if out.get("ok"):
            status = 200
        elif out.get("error") == "authentication_failed":
            status = 401
        elif out.get("error") in ("actor_required", "actor_mismatch"):
            status = 403
        elif out.get("error") in ("method_not_allowed", "not_found"):
            status = 405 if out.get("error") == "method_not_allowed" else 404
        elif out.get("error") == "body_must_be_object":
            status = 400
        else:
            status = 400
        self._json(status, out)

    def do_PUT(self):
        self._json(405, {"ok": False, "error": "method_not_allowed"})

    do_DELETE = do_PUT
    do_PATCH = do_PUT


def make_server(*, engine_factory, identity_verifier, static_root: str,
                host: str = "127.0.0.1", port: int = 0) -> VisualHttpServer:
    service = VisualExecutionService(engine_factory, identity_verifier)
    return VisualHttpServer((host, int(port)), VisualHttpHandler,
                            service=service, static_root=static_root)
