"""Cross-device pairing, signed requests, revocation and offline conflict-safe sync.

Scope: portable protocol/runtime foundation for the Android/iPad companion interface.
It does not claim a native Android client, hardware-backed keys or a production transport.
"""
from __future__ import annotations
import hashlib, hmac, json, secrets, sqlite3, time
from pathlib import Path


class CrossDeviceError(PermissionError):
    def __init__(self, message, code="denied"):
        super().__init__(message); self.code = code


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


class DeviceRegistry:
    """Authoritative pairing registry. Only hashes of secrets/tokens are persisted."""
    def __init__(self, db_path, clock=None):
        self.db_path = str(db_path); self.clock = clock or time.time
        self.init_schema()

    def _conn(self):
        con = sqlite3.connect(self.db_path, timeout=10); con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON"); return con

    def init_schema(self):
        with self._conn() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS pairings (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              code_hash TEXT UNIQUE NOT NULL,
              expires_at REAL NOT NULL,
              used INTEGER NOT NULL DEFAULT 0,
              capabilities TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS devices (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              token_hash TEXT UNIQUE NOT NULL,
              capabilities TEXT NOT NULL,
              active INTEGER NOT NULL DEFAULT 1,
              revoked_at REAL,
              created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nonces (
              device_id TEXT NOT NULL,
              nonce TEXT NOT NULL,
              expires_at REAL NOT NULL,
              PRIMARY KEY (device_id, nonce)
            );
            CREATE TABLE IF NOT EXISTS records (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL,
              revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS projects (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              owner_device_id TEXT NOT NULL,
              created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_devices (
              project_id TEXT NOT NULL,
              device_id TEXT NOT NULL,
              PRIMARY KEY (project_id, device_id)
            );
            CREATE TABLE IF NOT EXISTS pending_approvals (
              id TEXT PRIMARY KEY,
              payload_digest TEXT NOT NULL,
              scope TEXT NOT NULL,
              expires_at REAL NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending',
              decision TEXT,
              decided_by_device_id TEXT,
              decided_at REAL,
              created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS approval_audit (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              approval_id TEXT NOT NULL,
              device_id TEXT NOT NULL,
              decision TEXT NOT NULL,
              payload_digest TEXT NOT NULL,
              decided_at REAL NOT NULL
            );
            """)

    ALLOWED_CAPABILITIES = {"read", "write", "task.submit", "sync.push", "approval.decide"}

    def create_pairing_code(self, ttl_seconds=120, capabilities=None):
        if ttl_seconds <= 0 or ttl_seconds > 600: raise ValueError("invalid pairing ttl")
        caps = ["read"] if capabilities is None else capabilities
        if not isinstance(caps, list) or not caps or any(c not in self.ALLOWED_CAPABILITIES for c in caps):
            raise ValueError("pairing capabilities must be a non-empty authorised subset")
        caps = sorted(set(caps))
        code = "%06d" % secrets.randbelow(1000000)
        now = self.clock()
        with self._conn() as con:
            con.execute("INSERT INTO pairings(code_hash,expires_at,capabilities) VALUES (?,?,?)",
                        (_digest(code), now + ttl_seconds, json.dumps(caps)))
        return code

    def pair(self, code, device_name, capabilities):
        if not device_name or len(device_name) > 120: raise CrossDeviceError("invalid device name", "validation")
        if not isinstance(capabilities, list) or not capabilities or any(c not in self.ALLOWED_CAPABILITIES for c in capabilities):
            raise CrossDeviceError("invalid capabilities", "validation")
        now = self.clock(); token = secrets.token_urlsafe(32); device_id = "dev_" + secrets.token_hex(8)
        with self._conn() as con:
            row = con.execute("SELECT * FROM pairings WHERE code_hash=? AND used=0", (_digest(code),)).fetchone()
            if not row or row["expires_at"] < now: raise CrossDeviceError("pairing code expired or unknown", "pairing")
            issued = set(json.loads(row["capabilities"]))
            requested = set(capabilities)
            if not requested.issubset(issued):
                raise CrossDeviceError("requested capabilities exceed owner-issued pairing authorisation", "forbidden")
            cur = con.execute("UPDATE pairings SET used=1 WHERE id=? AND used=0", (row["id"],))
            if cur.rowcount != 1: raise CrossDeviceError("pairing code already used", "pairing")
            con.execute("INSERT INTO devices(id,name,token_hash,capabilities,active,created_at) VALUES (?,?,?,?,1,?)",
                        (device_id, device_name, _digest(token), json.dumps(sorted(requested)), now))
        return {"device_id": device_id, "token": token, "capabilities": sorted(requested)}

    def create_project(self, project_id, name, owner_device_id):
        """Owner-authorised server-side setup; not exposed as a device operation."""
        if not project_id or not name or len(name) > 160: raise CrossDeviceError("invalid project", "validation")
        with self._conn() as con:
            owner = con.execute("SELECT 1 FROM devices WHERE id=? AND active=1", (owner_device_id,)).fetchone()
            if not owner: raise CrossDeviceError("owner device not active", "not_found")
            con.execute("INSERT INTO projects(id,name,owner_device_id,created_at) VALUES (?,?,?,?)",
                        (project_id, name, owner_device_id, self.clock()))
            con.execute("INSERT OR IGNORE INTO project_devices(project_id,device_id) VALUES (?,?)", (project_id, owner_device_id))

    def grant_project(self, project_id, device_id):
        """Owner-authorised project ACL grant; not exposed as a device operation."""
        with self._conn() as con:
            if not con.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
                raise CrossDeviceError("project not found", "not_found")
            if not con.execute("SELECT 1 FROM devices WHERE id=? AND active=1", (device_id,)).fetchone():
                raise CrossDeviceError("device not active", "not_found")
            con.execute("INSERT OR IGNORE INTO project_devices(project_id,device_id) VALUES (?,?)", (project_id, device_id))

    def list_projects(self, device_id):
        with self._conn() as con:
            rows = con.execute("SELECT p.id,p.name,p.owner_device_id FROM projects p JOIN project_devices pd ON pd.project_id=p.id WHERE pd.device_id=? ORDER BY p.id", (device_id,)).fetchall()
        return [{"id": r["id"], "name": r["name"], "owner_device_id": r["owner_device_id"]} for r in rows]

    def register_pending_approval(self, approval_id, payload_digest, scope, ttl_seconds=300):
        if not approval_id or not payload_digest or len(payload_digest) != 64 or not scope:
            raise CrossDeviceError("invalid pending approval", "validation")
        if ttl_seconds <= 0 or ttl_seconds > 3600: raise ValueError("invalid approval ttl")
        with self._conn() as con:
            con.execute("INSERT INTO pending_approvals(id,payload_digest,scope,expires_at,created_at) VALUES (?,?,?,?,?)",
                        (approval_id, payload_digest, scope, self.clock() + ttl_seconds, self.clock()))



    def authenticate(self, device_id, token):
        with self._conn() as con:
            row = con.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
            if not row or row["active"] != 1 or not hmac.compare_digest(row["token_hash"], _digest(token)):
                raise CrossDeviceError("device unauthenticated or revoked", "unauthenticated")
            return {"device_id": row["id"], "name": row["name"], "capabilities": json.loads(row["capabilities"])}

    def revoke(self, device_id):
        with self._conn() as con:
            cur = con.execute("UPDATE devices SET active=0, revoked_at=? WHERE id=? AND active=1", (self.clock(), device_id))
            if cur.rowcount != 1: raise CrossDeviceError("device not found or already revoked", "not_found")

    def _consume_nonce(self, device_id, nonce):
        if not nonce or len(nonce) > 160: raise CrossDeviceError("invalid nonce", "validation")
        now = self.clock()
        with self._conn() as con:
            con.execute("DELETE FROM nonces WHERE expires_at < ?", (now,))
            try:
                con.execute("INSERT INTO nonces(device_id,nonce,expires_at) VALUES (?,?,?)", (device_id, nonce, now + 600))
            except sqlite3.IntegrityError:
                raise CrossDeviceError("replayed request nonce", "replay")


class CompanionServer:
    """Verifies signed client requests and applies explicitly allowed operations."""
    def __init__(self, registry):
        self.registry = registry

    def request(self, *, device_id, token, operation, payload, nonce, timestamp):
        if operation not in {"capabilities", "project.list", "record.put", "record.get", "sync.pull", "sync.push", "approval.decide"}:
            raise CrossDeviceError("unsupported operation", "validation")
        if abs(self.registry.clock() - float(timestamp)) > 300:
            raise CrossDeviceError("stale request timestamp", "stale")
        device = self.registry.authenticate(device_id, token)
        msg = _canon({"device_id": device_id, "operation": operation, "payload": payload, "nonce": nonce, "timestamp": timestamp})
        expected = hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()
        # Caller must supply signature through transport helper; server checks in request_signed.
        raise CrossDeviceError("use request_signed", "internal")

    def request_signed(self, envelope):
        device_id = envelope.get("device_id"); token = envelope.get("token")
        operation = envelope.get("operation"); payload = envelope.get("payload")
        nonce = envelope.get("nonce"); timestamp = envelope.get("timestamp")
        signature = envelope.get("signature")
        if operation not in {"capabilities", "project.list", "record.put", "record.get", "sync.pull", "sync.push", "approval.decide"}:
            raise CrossDeviceError("unsupported operation", "validation")
        if not isinstance(payload, dict): raise CrossDeviceError("payload must be object", "validation")
        if nonce and isinstance(nonce, str) and nonce.startswith("server-locked"):
            raise CrossDeviceError("reserved nonce namespace", "validation")
        try: ts = float(timestamp)
        except Exception: raise CrossDeviceError("invalid timestamp", "validation")
        if abs(self.registry.clock() - ts) > 300: raise CrossDeviceError("stale request timestamp", "stale")
        device = self.registry.authenticate(device_id, token)
        msg = _canon({"device_id": device_id, "operation": operation, "payload": payload, "nonce": nonce, "timestamp": timestamp})
        expected = hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()
        if not isinstance(signature, str) or not hmac.compare_digest(expected, signature):
            raise CrossDeviceError("invalid request signature", "signature")
        required = {"capabilities": None, "project.list": "read", "record.get": "read", "sync.pull": "read",
                    "record.put": "write", "sync.push": "sync.push", "approval.decide": "approval.decide"}[operation]
        if required and required not in device["capabilities"]:
            raise CrossDeviceError("operation not permitted for device capability", "forbidden")
        self.registry._consume_nonce(device_id, nonce)
        if operation == "capabilities": return {"device_id": device_id, "capabilities": device["capabilities"]}
        if operation == "project.list": return {"projects": self.registry.list_projects(device_id)}
        if operation == "record.get":
            return self._record_get(payload.get("key"))
        if operation == "record.put":
            return self._record_put(payload.get("key"), payload.get("value"), payload.get("base_revision", 0))
        if operation == "sync.pull":
            return self._sync_pull(payload.get("since_revision", 0))
        if operation == "sync.push":
            return self._sync_push(payload.get("changes", []))
        if operation == "approval.decide":
            return self._decide_approval(device_id, payload)

    def _decide_approval(self, device_id, payload):
        approval_id = payload.get("approval_id"); digest = payload.get("payload_digest")
        decision = payload.get("decision"); scope_claim = payload.get("scope")
        if not isinstance(approval_id, str) or not approval_id: raise CrossDeviceError("approval_id required", "validation")
        if not isinstance(digest, str) or len(digest) != 64: raise CrossDeviceError("valid payload_digest required", "validation")
        if decision not in {"approve", "reject"}: raise CrossDeviceError("decision must be approve or reject", "validation")
        now = self.registry.clock()
        with self.registry._conn() as con:
            row = con.execute("SELECT * FROM pending_approvals WHERE id=?", (approval_id,)).fetchone()
            if not row: raise CrossDeviceError("approval request not found", "not_found")
            if row["status"] != "pending": raise CrossDeviceError("approval already decided", "conflict")
            if row["expires_at"] < now: raise CrossDeviceError("approval request expired", "stale")
            if not hmac.compare_digest(row["payload_digest"], digest):
                raise CrossDeviceError("payload digest does not match authoritative request", "conflict")
            if scope_claim is not None and scope_claim != row["scope"]:
                raise CrossDeviceError("scope does not match authoritative request", "conflict")
            cur = con.execute("UPDATE pending_approvals SET status=?, decision=?, decided_by_device_id=?, decided_at=? WHERE id=? AND status='pending'",
                              ("decided", decision, device_id, now, approval_id))
            if cur.rowcount != 1: raise CrossDeviceError("approval already applied", "conflict")
            con.execute("INSERT INTO approval_audit(approval_id,device_id,decision,payload_digest,decided_at) VALUES (?,?,?,?,?)",
                        (approval_id, device_id, decision, digest, now))
        return {"accepted": True, "approval_id": approval_id, "payload_digest": digest,
                "decision": decision, "persisted": True, "scope": row["scope"], "applied_once": True}

    def _record_get(self, key):
        if not key or not isinstance(key, str): raise CrossDeviceError("key required", "validation")
        with self.registry._conn() as con:
            row = con.execute("SELECT * FROM records WHERE key=?", (key,)).fetchone()
        return {"record": dict(row) if row else None}

    def _record_put(self, key, value, base_revision):
        if not key or not isinstance(key, str): raise CrossDeviceError("key required", "validation")
        if not isinstance(value, str): raise CrossDeviceError("value must be string", "validation")
        with self.registry._conn() as con:
            row = con.execute("SELECT * FROM records WHERE key=?", (key,)).fetchone()
            current_rev = row["revision"] if row else 0
            if int(base_revision or 0) != current_rev:
                raise CrossDeviceError("revision conflict; owner resolution required", "conflict")
            new_rev = current_rev + 1
            if row:
                con.execute("UPDATE records SET value=?, revision=? WHERE key=?", (value, new_rev, key))
            else:
                con.execute("INSERT INTO records(key,value,revision) VALUES (?,?,?)", (key, value, new_rev))
        return {"record": {"key": key, "value": value, "revision": new_rev}}

    def _sync_pull(self, since_revision):
        with self.registry._conn() as con:
            rows = con.execute("SELECT * FROM records WHERE revision>? ORDER BY revision", (int(since_revision or 0),)).fetchall()
        return {"records": [dict(r) for r in rows]}

    def _sync_push(self, changes):
        if not isinstance(changes, list) or len(changes) > 500: raise CrossDeviceError("invalid changes batch", "validation")
        results = []
        for change in changes:
            try:
                res = self._record_put(change.get("key"), change.get("value"), change.get("base_revision", 0))
                results.append({"key": change.get("key"), "ok": True, "revision": res["record"]["revision"]})
            except CrossDeviceError as e:
                results.append({"key": change.get("key"), "ok": False, "code": e.code, "error": str(e)})
        return {"results": results, "atomic": False, "conflicts_require_owner_resolution": any(not r["ok"] for r in results)}


class CompanionClient:
    def __init__(self, server, device_id, token):
        self.server = server; self.device_id = device_id; self.token = token
        self._counter = 0

    def call(self, operation, payload=None, nonce=None):
        self._counter += 1
        nonce = nonce or secrets.token_hex(16) + ":" + str(self._counter)
        timestamp = self.server.registry.clock()
        payload = payload or {}
        msg = _canon({"device_id": self.device_id, "operation": operation, "payload": payload, "nonce": nonce, "timestamp": timestamp})
        sig = hmac.new(self.token.encode(), msg, hashlib.sha256).hexdigest()
        return self.server.request_signed({"device_id": self.device_id, "token": self.token, "operation": operation,
                                           "payload": payload, "nonce": nonce, "timestamp": timestamp, "signature": sig})

    def queue(self, op, payload):
        """Build a signed offline intention; server verifies nonce at actual delivery time."""
        self._counter += 1; nonce = "offline:" + secrets.token_hex(16) + ":" + str(self._counter)
        timestamp = self.server.registry.clock(); payload = payload or {}
        msg = _canon({"device_id": self.device_id, "operation": op, "payload": payload, "nonce": nonce, "timestamp": timestamp})
        sig = hmac.new(self.token.encode(), msg, hashlib.sha256).hexdigest()
        return {"device_id": self.device_id, "token": self.token, "operation": op, "payload": payload,
                "nonce": nonce, "timestamp": timestamp, "signature": sig}

    def deliver(self, envelope):
        return self.server.request_signed(envelope)


def save_offline_queue(path, envelopes):
    """Atomically persist signed offline intentions with owner-only permissions."""
    if not isinstance(envelopes, list) or len(envelopes) > 1000:
        raise ValueError("invalid offline queue")
    import os, tempfile
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".offline-", dir=str(p.parent))
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"schema": "aetherius.cross-device-offline-queue/v1", "envelopes": envelopes}, f, sort_keys=True)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p)
        os.chmod(p, 0o600)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def load_offline_queue(path):
    p = Path(path)
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema") != "aetherius.cross-device-offline-queue/v1" or not isinstance(data.get("envelopes"), list):
        raise CrossDeviceError("invalid offline queue file", "validation")
    return data["envelopes"]
