"""Reusable security foundation for generated applications (stdlib primitives).

Uses established PBKDF2-HMAC-SHA256 password hashing and opaque random session
identifiers; deny-by-default RBAC and ownership checks; expiry/revocation;
login throttling; audit redaction. Not yet wired into generated app generators.
"""
from __future__ import annotations
import hashlib, hmac, os, secrets, time

PBKDF2_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 3600

class AuthError(PermissionError): pass

def hash_password(password: str, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS):
    if not isinstance(password, str) or len(password) < 8: raise ValueError("password must be at least 8 characters")
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    return {"algorithm": "pbkdf2_hmac_sha256", "iterations": iterations, "salt": salt.hex(), "hash": dk.hex()}

def verify_password(password: str, record: dict) -> bool:
    if not isinstance(record, dict) or record.get("algorithm") != "pbkdf2_hmac_sha256": return False
    try:
        salt = bytes.fromhex(record["salt"]); expected = bytes.fromhex(record["hash"])
        dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, int(record["iterations"]), dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception: return False

class SessionStore:
    def __init__(self, ttl=SESSION_TTL_SECONDS, clock=None):
        self.ttl = ttl; self.clock = clock or time.time; self.sessions = {}
    def create(self, user_id, role="user"):
        sid = secrets.token_urlsafe(32)
        self.sessions[sid] = {"user_id": user_id, "role": role, "created": self.clock(),
                              "expires": self.clock() + self.ttl, "revoked": False}
        return sid
    def validate(self, sid):
        s = self.sessions.get(sid)
        if not s: raise AuthError("unauthenticated")
        if s["revoked"]: raise AuthError("session revoked")
        if s["expires"] <= self.clock(): s["revoked"] = True; raise AuthError("session expired")
        return dict(s)
    def revoke(self, sid):
        if sid in self.sessions: self.sessions[sid]["revoked"] = True
    def revoke_all(self, user_id):
        for s in self.sessions.values():
            if s["user_id"] == user_id: s["revoked"] = True

ROLE_PERMISSIONS = {"user": {"resource.read", "resource.create_own"}, "admin": {"resource.read", "resource.create_own", "admin.manage", "admin.delete_any"}}

def authorize(session, permission, resource_owner=None, user_id=None):
    role = (session or {}).get("role"); perms = ROLE_PERMISSIONS.get(role, set())
    if permission not in perms: raise AuthError("forbidden")
    if permission.endswith("_own") and resource_owner is not None and resource_owner != (user_id or session.get("user_id")):
        raise AuthError("forbidden resource ownership")
    return True

class LoginRateLimiter:
    def __init__(self, max_attempts=5, window_seconds=300, clock=None):
        self.max_attempts = max_attempts; self.window = window_seconds; self.clock = clock or time.time; self.attempts = {}
    def check(self, key):
        now = self.clock(); arr = [t for t in self.attempts.get(key, []) if now - t < self.window]
        self.attempts[key] = arr
        if len(arr) >= self.max_attempts: raise AuthError("rate limit exceeded")
    def record_failure(self, key):
        self.attempts.setdefault(key, []).append(self.clock())
    def record_success(self, key): self.attempts.pop(key, None)

SENSITIVE_KEYS = {"password", "token", "session", "secret", "authorization", "cookie", "api_key"}
def redact(obj):
    if isinstance(obj, dict):
        return {k: ("[REDACTED]" if any(s in str(k).lower() for s in SENSITIVE_KEYS) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list): return [redact(v) for v in obj]
    return obj
