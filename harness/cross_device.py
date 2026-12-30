"""Cross-device pairing, signed offline intentions, approvals and consistent incremental sync.

Scope: portable protocol/runtime foundation for companion clients. No native Android/iPad UI,
hardware-backed key storage or production transport is claimed. Stage 84 fixes:
S84-F001 credentials never persisted in offline queues; S84-F002 durable offline intentions
have separate freshness-checked delivery authentication; S84-F003 global journal cursor.
"""
from __future__ import annotations
import hashlib, hmac, json, os, secrets, sqlite3, tempfile, time
from pathlib import Path

OFFLINE_INTENT_TTL = 7 * 86400
DELIVERY_FRESHNESS = 300
SENSITIVE_OPERATIONS = {"approval.decide"}
FORBIDDEN_QUEUE_KEYS = {"token", "credential", "credentials", "password", "authorization", "auth_token"}


class CrossDeviceError(PermissionError):
    def __init__(self, message, code="denied"):
        super().__init__(message); self.code = code


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def _has_forbidden_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_QUEUE_KEYS or _has_forbidden_key(v):
                return True
    elif isinstance(obj, list):
        return any(_has_forbidden_key(v) for v in obj)
    return False


def _strip_forbidden(obj):
    removed = 0
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_QUEUE_KEYS:
                removed += 1
            else:
                v2, n = _strip_forbidden(v); out[k] = v2; removed += n
        return out, removed
    if isinstance(obj, list):
        out = []
        for v in obj:
            v2, n = _strip_forbidden(v); out.append(v2); removed += n
        return out, removed
    return obj, 0


class CredentialStore:
    """Credential service boundary. Platform implementations hold tokens outside queue files."""
    def get(self, device_id):
        raise NotImplementedError

    def put(self, device_id, token):
        raise NotImplementedError

    def delete(self, device_id):
        raise NotImplementedError


class InMemoryCredentialStore(CredentialStore):
    def __init__(self, initial=None):
        self._data = dict(initial or {})

    def get(self, device_id):
        if device_id not in self._data:
            raise CrossDeviceError("credential unavailable", "unauthenticated")
        return self._data[device_id]

    def put(self, device_id, token):
        self._data[device_id] = token

    def delete(self, device_id):
        self._data.pop(device_id, None)


class PlatformCredentialStore(CredentialStore):
    """Adapter for OS keychain/keyring services when the optional platform backend exists."""
    def __init__(self, service_name="aetherius-cross-device", backend=None):
        if backend is None:
            try:
                import keyring  # type: ignore
                backend = keyring
            except Exception as exc:
                raise RuntimeError("platform credential backend unavailable; use a native Keychain/Keystore adapter") from exc
        self.service = service_name; self.backend = backend

    def get(self, device_id):
        value = self.backend.get_password(self.service, device_id)
        if not value: raise CrossDeviceError("credential unavailable", "unauthenticated")
        return value

    def put(self, device_id, token):
        self.backend.set_password(self.service, device_id, token)

    def delete(self, device_id):
        try: self.backend.delete_password(self.service, device_id)
        except Exception: pass


class DeviceRegistry:
    """Authoritative pairing, device, project, approval, record and sync journal store."""
    ALLOWED_CAPABILITIES = {"read", "write", "task.submit", "sync.push", "approval.decide"}
    EMPTY_DELIVERY_MARKER = "server-locked"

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
              id INTEGER PRIMARY KEY AUTOINCREMENT, code_hash TEXT UNIQUE NOT NULL,
              expires_at REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0,
              capabilities TEXT NOT NULL DEFAULT '[\"read\"]'
            );
            CREATE TABLE IF NOT EXISTS devices (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
              capabilities TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
              revoked_at REAL, created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nonces (
              device_id TEXT NOT NULL, nonce TEXT NOT NULL, expires_at REAL NOT NULL,
              PRIMARY KEY (device_id, nonce)
            );
            CREATE TABLE IF NOT EXISTS records (
              key TEXT PRIMARY KEY, value TEXT NOT NULL, revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS change_journal (
              seq INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, revision INTEGER NOT NULL,
              deleted INTEGER NOT NULL DEFAULT 0, value TEXT, changed_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS projects (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, owner_device_id TEXT NOT NULL, created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_devices (
              project_id TEXT NOT NULL, device_id TEXT NOT NULL, PRIMARY KEY (project_id, device_id)
            );
            CREATE TABLE IF NOT EXISTS pending_approvals (
              id TEXT PRIMARY KEY, payload_digest TEXT NOT NULL, scope TEXT NOT NULL,
              expires_at REAL NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
              decision TEXT, decided_by_device_id TEXT, decided_at REAL, created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS approval_audit (
              id INTEGER PRIMARY KEY AUTOINCREMENT, approval_id TEXT NOT NULL,
              device_id TEXT NOT NULL, decision TEXT NOT NULL,
              payload_digest TEXT NOT NULL, decided_at REAL NOT NULL
            );
            """)
            self._migrate(con)

    def _migrate(self, con):
        # Stage 82/83 and earlier databases: add owner-issued capabilities if absent.
        cols = {r["name"] for r in con.execute("PRAGMA table_info(pairings)").fetchall()}
        if "capabilities" not in cols:
            con.execute("ALTER TABLE pairings ADD COLUMN capabilities TEXT NOT NULL DEFAULT '[\"read\"]'")
        # Backfill durable journal for pre-existing records without inventing duplicate seqs.
        if con.execute("SELECT COUNT(*) AS c FROM change_journal").fetchone()["c"] == 0:
            rows = con.execute("SELECT key,value,revision FROM records ORDER BY revision,key").fetchall()
            for r in rows:
                con.execute("INSERT INTO change_journal(key,revision,deleted,value,changed_at) VALUES (?,?,0,?,?)",
                            (r["key"], r["revision"], r["value"], self.clock()))

    def create_pairing_code(self, ttl_seconds=120, capabilities=None):
        if ttl_seconds <= 0 or ttl_seconds > 600: raise ValueError("invalid pairing ttl")
        caps = ["read"] if capabilities is None else capabilities
        if not isinstance(caps, list) or not caps or any(c not in self.ALLOWED_CAPABILITIES for c in caps):
            raise ValueError("pairing capabilities must be a non-empty authorised subset")
        caps = sorted(set(caps)); code = "%06d" % secrets.randbelow(1000000); now = self.clock()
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
            if not set(capabilities).issubset(set(json.loads(row["capabilities"]))):
                raise CrossDeviceError("requested capabilities exceed owner-issued pairing authorisation", "forbidden")
            cur = con.execute("UPDATE pairings SET used=1 WHERE id=? AND used=0", (row["id"],))
            if cur.rowcount != 1: raise CrossDeviceError("pairing code already used", "pairing")
            con.execute("INSERT INTO devices(id,name,token_hash,capabilities,active,created_at) VALUES (?,?,?,?,1,?)",
                        (device_id, device_name, _digest(token), json.dumps(sorted(set(capabilities))), now))
        return {"device_id": device_id, "token": token, "capabilities": sorted(set(capabilities))}

    def authenticate(self, device_id, token):
        if not isinstance(device_id, str) or not isinstance(token, str) or not token:
            raise CrossDeviceError("device unauthenticated or revoked", "unauthenticated")
        with self._conn() as con:
            row = con.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
            if not row or row["active"] != 1 or not hmac.compare_digest(row["token_hash"], _digest(token)):
                raise CrossDeviceError("device unauthenticated or revoked", "unauthenticated")
            return {"device_id": row["id"], "name": row["name"], "capabilities": json.loads(row["capabilities"])}

    def revoke(self, device_id):
        with self._conn() as con:
            cur = con.execute("UPDATE devices SET active=0, revoked_at=? WHERE id=? AND active=1", (self.clock(), device_id))
            if cur.rowcount != 1: raise CrossDeviceError("device not found or already revoked", "not_found")

    def create_project(self, project_id, name, owner_device_id):
        if not project_id or not name or len(name) > 160: raise CrossDeviceError("invalid project", "validation")
        with self._conn() as con:
            if not con.execute("SELECT 1 FROM devices WHERE id=? AND active=1", (owner_device_id,)).fetchone():
                raise CrossDeviceError("owner device not active", "not_found")
            con.execute("INSERT INTO projects(id,name,owner_device_id,created_at) VALUES (?,?,?,?)",
                        (project_id, name, owner_device_id, self.clock()))
            con.execute("INSERT OR IGNORE INTO project_devices(project_id,device_id) VALUES (?,?)", (project_id, owner_device_id))

    def grant_project(self, project_id, device_id):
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

    def _consume_nonce(self, device_id, nonce):
        if not isinstance(nonce, str) or not nonce or len(nonce) > 200 or nonce.startswith(self.EMPTY_DELIVERY_MARKER):
            raise CrossDeviceError("invalid nonce", "validation")
        now = self.clock()
        with self._conn() as con:
            con.execute("DELETE FROM nonces WHERE expires_at < ?", (now,))
            try:
                con.execute("INSERT INTO nonces(device_id,nonce,expires_at) VALUES (?,?,?)", (device_id, nonce, now + 8 * 86400))
            except sqlite3.IntegrityError:
                raise CrossDeviceError("replayed request nonce", "replay")


class CompanionServer:
    """Verifies signed offline intentions + fresh delivery proof, then applies operations."""
    OPERATIONS = {"capabilities", "project.list", "record.put", "record.get", "record.delete", "sync.pull", "sync.push", "approval.decide"}
    REQUIRED_CAPABILITY = {"capabilities": None, "project.list": "read", "record.get": "read", "sync.pull": "read",
                           "record.put": "write", "record.delete": "write", "sync.push": "sync.push", "approval.decide": "approval.decide"}

    def __init__(self, registry, delivery_freshness=DELIVERY_FRESHNESS, intent_ttl=OFFLINE_INTENT_TTL):
        self.registry = registry; self.delivery_freshness = delivery_freshness; self.intent_ttl = intent_ttl

    def _signature(self, token, fields):
        return hmac.new(token.encode(), _canon(fields), hashlib.sha256).hexdigest()

    def deliver(self, envelope, proof, credential):
        if not isinstance(envelope, dict) or not isinstance(proof, dict):
            raise CrossDeviceError("invalid delivery envelope", "validation")
        if _has_forbidden_key(envelope):
            raise CrossDeviceError("credential must not be present in envelope", "validation")
        device_id = envelope.get("device_id"); operation = envelope.get("operation"); payload = envelope.get("payload")
        if operation not in self.OPERATIONS or not isinstance(payload, dict):
            raise CrossDeviceError("unsupported operation or payload", "validation")
        if envelope.get("requires_reauth"):
            raise CrossDeviceError("legacy intention requires fresh reauthorisation", "reauth_required")
        now = self.registry.clock(); issued_at = envelope.get("issued_at")
        try: issued = float(issued_at)
        except Exception: raise CrossDeviceError("invalid issued_at", "validation")
        age = now - issued
        if age < -30 or age > self.intent_ttl:
            raise CrossDeviceError("offline intention expired", "stale")
        if operation in SENSITIVE_OPERATIONS and age > self.delivery_freshness:
            raise CrossDeviceError("sensitive operation requires fresh online reauthorisation", "reauth_required")
        device = self.registry.authenticate(device_id, credential)
        env_fields = {"device_id": device_id, "operation": operation, "payload": payload,
                      "nonce": envelope.get("nonce"), "issued_at": issued_at}
        if envelope.get("provenance") is not None:
            env_fields["provenance"] = envelope.get("provenance")
        if not hmac.compare_digest(str(envelope.get("signature") or ""), self._signature(credential, env_fields)):
            raise CrossDeviceError("invalid offline intention signature", "signature")
        try: proof_ts = float(proof.get("timestamp"))
        except Exception: raise CrossDeviceError("invalid delivery timestamp", "validation")
        if abs(now - proof_ts) > self.delivery_freshness:
            raise CrossDeviceError("stale delivery proof", "stale")
        proof_fields = {"device_id": device_id, "envelope_digest": _digest(_canon(env_fields)),
                        "timestamp": proof.get("timestamp"), "nonce": proof.get("nonce")}
        if not hmac.compare_digest(str(proof.get("signature") or ""), self._signature(credential, proof_fields)):
            raise CrossDeviceError("invalid delivery proof signature", "signature")
        required = self.REQUIRED_CAPABILITY[operation]
        if required and required not in device["capabilities"]:
            raise CrossDeviceError("operation not permitted for device capability", "forbidden")
        if operation in SENSITIVE_OPERATIONS and "approval.decide" not in device["capabilities"]:
            raise CrossDeviceError("approval permission required", "forbidden")
        self.registry._consume_nonce(device_id, "intent:" + str(envelope.get("nonce")))
        self.registry._consume_nonce(device_id, "delivery:" + str(proof.get("nonce")))
        return self._dispatch(device, operation, payload)

    def _dispatch(self, device, operation, payload):
        device_id = device["device_id"]
        if operation == "capabilities": return {"device_id": device_id, "capabilities": device["capabilities"]}
        if operation == "project.list": return {"projects": self.registry.list_projects(device_id)}
        if operation == "record.get": return self._record_get(payload.get("key"))
        if operation == "record.put": return self._record_put(payload.get("key"), payload.get("value"), payload.get("base_revision", 0))
        if operation == "record.delete": return self._record_delete(payload.get("key"), payload.get("base_revision", 0))
        if operation == "sync.pull": return self._sync_pull(payload.get("since_seq", payload.get("since_revision", 0)), payload.get("limit", 100))
        if operation == "sync.push": return self._sync_push(payload.get("changes", []))
        if operation == "approval.decide": return self._decide_approval(device_id, payload)
        raise CrossDeviceError("unsupported operation", "validation")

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
        now = self.registry.clock()
        with self.registry._conn() as con:
            row = con.execute("SELECT * FROM records WHERE key=?", (key,)).fetchone()
            current_rev = row["revision"] if row else 0
            if int(base_revision or 0) != current_rev:
                raise CrossDeviceError("revision conflict; owner resolution required", "conflict")
            new_rev = current_rev + 1
            if row: con.execute("UPDATE records SET value=?, revision=? WHERE key=?", (value, new_rev, key))
            else: con.execute("INSERT INTO records(key,value,revision) VALUES (?,?,?)", (key, value, new_rev))
            con.execute("INSERT INTO change_journal(key,revision,deleted,value,changed_at) VALUES (?,?,0,?,?)", (key, new_rev, value, now))
            seq = con.execute("SELECT last_insert_rowid() AS s").fetchone()["s"]
        return {"record": {"key": key, "value": value, "revision": new_rev, "seq": seq}}

    def _record_delete(self, key, base_revision):
        if not key or not isinstance(key, str): raise CrossDeviceError("key required", "validation")
        with self.registry._conn() as con:
            row = con.execute("SELECT * FROM records WHERE key=?", (key,)).fetchone()
            if not row: raise CrossDeviceError("record not found", "not_found")
            current_rev = row["revision"]
            if int(base_revision or 0) != current_rev: raise CrossDeviceError("revision conflict; owner resolution required", "conflict")
            new_rev = current_rev + 1
            con.execute("DELETE FROM records WHERE key=?", (key,))
            con.execute("INSERT INTO change_journal(key,revision,deleted,value,changed_at) VALUES (?,?,1,NULL,?)", (key, new_rev, self.registry.clock()))
            seq = con.execute("SELECT last_insert_rowid() AS s").fetchone()["s"]
        return {"record": {"key": key, "deleted": True, "revision": new_rev, "seq": seq}}

    def _sync_pull(self, since_seq, limit=100):
        try: since = int(since_seq); lim = int(limit)
        except Exception: raise CrossDeviceError("invalid sync cursor", "validation")
        if since < 0 or lim <= 0 or lim > 1000: raise CrossDeviceError("invalid sync cursor limits", "validation")
        with self.registry._conn() as con:
            rows = con.execute("SELECT * FROM change_journal WHERE seq>? ORDER BY seq LIMIT ?", (since, lim + 1)).fetchall()
            maxrow = con.execute("SELECT COALESCE(MAX(seq),0) AS m FROM change_journal").fetchone()["m"]
        has_more = len(rows) > lim; rows = rows[:lim]
        return {"records": [dict(r) for r in rows], "next_cursor": rows[-1]["seq"] if rows else since,
                "has_more": has_more, "latest_seq": maxrow}

    def _sync_push(self, changes):
        if not isinstance(changes, list) or len(changes) > 500: raise CrossDeviceError("invalid changes batch", "validation")
        results = []
        for change in changes:
            try:
                if change.get("delete"):
                    res = self._record_delete(change.get("key"), change.get("base_revision", 0))
                else:
                    res = self._record_put(change.get("key"), change.get("value"), change.get("base_revision", 0))
                results.append({"key": change.get("key"), "ok": True, "revision": res["record"]["revision"], "seq": res["record"]["seq"]})
            except CrossDeviceError as e:
                results.append({"key": change.get("key"), "ok": False, "code": e.code, "error": str(e)})
        with self.registry._conn() as con:
            latest = con.execute("SELECT COALESCE(MAX(seq),0) AS m FROM change_journal").fetchone()["m"]
        return {"results": results, "atomic": False, "latest_seq": latest,
                "conflicts_require_owner_resolution": any(not r["ok"] for r in results)}


class CompanionClient:
    """Signs offline intentions without embedding credentials; delivery uses fresh proof."""
    def __init__(self, server, device_id, token=None, credential_store=None):
        self.server = server; self.device_id = device_id
        self.credential_store = credential_store
        self.token = token
        if self.token is None and credential_store is not None:
            self.token = credential_store.get(device_id)
        if self.token is None: raise CrossDeviceError("credential required", "unauthenticated")
        if credential_store is not None: credential_store.put(device_id, self.token)
        self._counter = 0

    def _sig(self, credential, fields):
        return hmac.new(credential.encode(), _canon(fields), hashlib.sha256).hexdigest()

    def queue(self, operation, payload=None, issued_at=None, nonce=None, provenance=None):
        self._counter += 1
        issued_at = self.server.registry.clock() if issued_at is None else issued_at
        nonce = nonce or "intent-" + secrets.token_hex(16) + ":" + str(self._counter)
        payload = payload or {}
        fields = {"device_id": self.device_id, "operation": operation, "payload": payload, "nonce": nonce, "issued_at": issued_at}
        if provenance is not None: fields["provenance"] = provenance
        env = {"device_id": self.device_id, "operation": operation, "payload": payload,
               "nonce": nonce, "issued_at": issued_at, "signature": self._sig(self.token, fields)}
        if provenance is not None: env["provenance"] = provenance
        return env

    def reauthorize(self, envelope, credential=None):
        """Explicit fresh-credential reauthorisation of a migrated legacy offline intention."""
        credential = credential or (self.credential_store.get(self.device_id) if self.credential_store is not None else self.token)
        if envelope.get("device_id") != self.device_id:
            raise CrossDeviceError("legacy intention belongs to another device", "forbidden")
        if not envelope.get("requires_reauth"):
            raise CrossDeviceError("intention does not require legacy reauthorisation", "validation")
        op = envelope.get("operation"); payload = envelope.get("payload")
        if op in SENSITIVE_OPERATIONS:
            raise CrossDeviceError("sensitive legacy approval is quarantined and must be newly requested", "reauth_required")
        if op not in CompanionServer.OPERATIONS or not isinstance(payload, dict):
            raise CrossDeviceError("unsupported legacy intention", "validation")
        provenance = dict(envelope.get("provenance") or {})
        provenance["reauthorized_at"] = self.server.registry.clock()
        self._counter += 1
        nonce = "reauth-" + secrets.token_hex(16) + ":" + str(self._counter)
        issued_at = self.server.registry.clock()
        fields = {"device_id": self.device_id, "operation": op, "payload": payload, "nonce": nonce, "issued_at": issued_at, "provenance": provenance}
        return {"device_id": self.device_id, "operation": op, "payload": payload, "nonce": nonce,
                "issued_at": issued_at, "provenance": provenance, "signature": self._sig(credential, fields)}

    def deliver(self, envelope, credential=None):
        credential = credential or (self.credential_store.get(self.device_id) if self.credential_store is not None else self.token)
        now = self.server.registry.clock(); nonce = "delivery-" + secrets.token_hex(16) + ":" + str(self._counter)
        env_fields = {"device_id": envelope.get("device_id"), "operation": envelope.get("operation"), "payload": envelope.get("payload"),
                      "nonce": envelope.get("nonce"), "issued_at": envelope.get("issued_at")}
        if envelope.get("provenance") is not None: env_fields["provenance"] = envelope.get("provenance")
        proof_fields = {"device_id": self.device_id, "envelope_digest": _digest(_canon(env_fields)), "timestamp": now, "nonce": nonce}
        proof = {"timestamp": now, "nonce": nonce, "signature": self._sig(credential, proof_fields)}
        return self.server.deliver(envelope, proof, credential)

    def call(self, operation, payload=None):
        return self.deliver(self.queue(operation, payload))


def save_offline_queue(path, envelopes):
    """Atomically persist intentions only; credentials are refused and never written."""
    if not isinstance(envelopes, list) or len(envelopes) > 1000: raise ValueError("invalid offline queue")
    if _has_forbidden_key(envelopes):
        raise ValueError("offline queue must not contain credentials or authentication tokens")
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".offline-", dir=str(p.parent))
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"schema": "aetherius.cross-device-offline-queue/v2", "envelopes": envelopes}, f, sort_keys=True)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p); os.chmod(p, 0o600)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def _write_queue_v2(path, envelopes):
    p = Path(path); fd, tmp = tempfile.mkstemp(prefix=".offline-", dir=str(p.parent))
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"schema": "aetherius.cross-device-offline-queue/v2", "envelopes": envelopes}, f, sort_keys=True)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p); os.chmod(p, 0o600)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def _write_json_atomic(path, obj, mode=0o600):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".txn-", dir=str(p.parent))
    try:
        os.chmod(tmp, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, sort_keys=True); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p); os.chmod(p, mode)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def _migration_state_path(path):
    return Path(str(path) + ".migration-state.db")


def _migration_state_connect(db_path):
    con = sqlite3.connect(str(db_path), timeout=10)
    con.row_factory = sqlite3.Row
    os.chmod(str(db_path), 0o600)
    con.execute("""CREATE TABLE IF NOT EXISTS migration_state(
      id INTEGER PRIMARY KEY CHECK(id=1), status TEXT NOT NULL, original_json TEXT NOT NULL,
      migrated_json TEXT NOT NULL, quarantined_json TEXT NOT NULL, quarantine_path TEXT,
      outcomes_json TEXT NOT NULL, credentials_removed INTEGER NOT NULL,
      migrated_count INTEGER NOT NULL, quarantined_count INTEGER NOT NULL)""")
    return con


def _read_migration_state(db_path):
    if not db_path.is_file(): return None
    try:
        con = sqlite3.connect(str(db_path), timeout=10); con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM migration_state WHERE id=1").fetchone()
        result = dict(row) if row else None
        con.close()
    except sqlite3.DatabaseError as exc:
        raise CrossDeviceError("corrupt migration state; original queue left untouched", "migration_state_corrupt") from exc
    except Exception as exc:
        raise CrossDeviceError("unreadable migration state; original queue left untouched", "migration_state_corrupt") from exc
    if result is None:
        raise CrossDeviceError("invalid migration state; original queue left untouched", "migration_state_corrupt")
    return result


def _apply_migration_state(path, state):
    """Publish validated quarantine then active queue; safe to repeat after interruption."""
    quarantine = json.loads(state["quarantined_json"]); migrated = json.loads(state["migrated_json"])
    if _has_forbidden_key(quarantine) or _has_forbidden_key(migrated):
        raise CrossDeviceError("refusing to publish credentials in migration output", "validation")
    if quarantine:
        qp = Path(state["quarantine_path"])
        _write_json_atomic(qp, {"schema": "aetherius.cross-device-quarantine/v1", "quarantined": quarantine}, 0o600)
    _write_json_atomic(Path(path), {"schema": "aetherius.cross-device-offline-queue/v2", "envelopes": migrated}, 0o600)


def _finish_migration_state(db_path, state):
    con = sqlite3.connect(str(db_path), timeout=10)
    try:
        con.execute("UPDATE migration_state SET status='complete' WHERE id=1"); con.commit()
    finally:
        con.close()
    for suffix in ("", "-journal", "-wal", "-shm"):
        try: os.unlink(str(db_path) + suffix)
        except OSError: pass


def _result_from_state(state):
    migrated = json.loads(state["migrated_json"]); quarantined = json.loads(state["quarantined_json"])
    return {"schema": "aetherius.cross-device-migration/v1", "migrated": migrated, "quarantined": quarantined,
            "credentials_removed": int(state["credentials_removed"]),
            "outcomes": json.loads(state["outcomes_json"]),
            "migrated_count": int(state["migrated_count"]),
            "quarantined_count": int(state["quarantined_count"]),
            "quarantine_file": state.get("quarantine_path") if quarantined else None,
            "recovered_interrupted_migration": True}


def recover_migration(path):
    """Complete an interrupted prepared migration from durable sanitized state."""
    dbp = _migration_state_path(path)
    state = _read_migration_state(dbp)
    if state is None: return None
    if state["status"] not in ("prepared", "complete"):
        raise CrossDeviceError("invalid migration state status", "migration_state_corrupt")
    _apply_migration_state(path, state)
    result = _result_from_state(state)
    _finish_migration_state(dbp, state)
    return result


def migrate_legacy_queue(path):
    """Crash-consistent, credential-sanitising legacy queue migration.

    Original sanitized bytes and computed outputs are durably recorded in a 0600 SQLite
    migration-state journal before either output file is replaced. Every retry replays
    from that journal until quarantine and active queue are published, then removes it.
    """
    p = Path(path)
    dbp = _migration_state_path(p)
    # Recover any previously interrupted migration first (including after restart).
    if dbp.is_file():
        recovered = recover_migration(p)
        if recovered is not None:
            # If original call had no queue file this should not happen; otherwise return recovery outcome.
            return recovered
    if not p.is_file():
        return {"schema": "aetherius.cross-device-migration/v1", "migrated": [], "quarantined": [],
                "credentials_removed": 0, "outcomes": [], "migrated_count": 0, "quarantined_count": 0}
    data = json.loads(p.read_text(encoding="utf-8"))
    schema = data.get("schema", "aetherius.cross-device-offline-queue/v1") if isinstance(data, dict) else "unknown"
    envelopes = data.get("envelopes", []) if isinstance(data, dict) else []
    if not isinstance(envelopes, list):
        raise CrossDeviceError("invalid offline queue file", "validation")
    migrated = []; quarantined = []; outcomes = []; credentials_removed = 0
    sanitized_originals = []
    quarantine_path = p.with_name(p.stem + ".quarantine.json")
    existing_quarantine = []
    if quarantine_path.is_file():
        try:
            qd = json.loads(quarantine_path.read_text(encoding="utf-8"))
            if isinstance(qd.get("quarantined"), list): existing_quarantine = qd["quarantined"]
        except Exception:
            existing_quarantine = []
    for index, raw in enumerate(envelopes):
        if not isinstance(raw, dict):
            sanitized_originals.append({"index": index, "invalid": True})
            item = {"index": index, "reason": "unsupported_or_unverifiable", "detail": "envelope is not an object"}
            quarantined.append(item); outcomes.append({"index": index, "status": "quarantined", **item}); continue
        sanitized, removed = _strip_forbidden(raw); credentials_removed += removed
        sanitized_originals.append(sanitized)
        legacy = schema.endswith("/v1") or ("issued_at" not in sanitized and "timestamp" in sanitized)
        if not legacy:
            if sanitized.get("requires_reauth"):
                migrated.append(sanitized); outcomes.append({"index": index, "status": "awaiting_reauth", "operation": sanitized.get("operation")})
            else:
                migrated.append(sanitized); outcomes.append({"index": index, "status": "already_current", "operation": sanitized.get("operation")})
            continue
        operation = sanitized.get("operation"); payload = sanitized.get("payload"); ts = sanitized.get("timestamp")
        valid = operation in CompanionServer.OPERATIONS and isinstance(payload, dict) and isinstance(ts, (int, float))
        if not valid:
            item = {"index": index, "reason": "unsupported_or_unverifiable", "operation": operation,
                    "legacy_schema": schema, "legacy_timestamp": ts, "envelope": sanitized}
            quarantined.append(item); outcomes.append({"index": index, "status": "quarantined", "reason": item["reason"], "operation": operation})
            continue
        if operation in SENSITIVE_OPERATIONS:
            item = {"index": index, "reason": "sensitive_approval_requires_fresh_request", "operation": operation,
                    "legacy_schema": schema, "legacy_timestamp": ts, "envelope": sanitized}
            quarantined.append(item); outcomes.append({"index": index, "status": "quarantined", "reason": item["reason"], "operation": operation})
            continue
        provenance = {"legacy_schema": schema, "legacy_timestamp": ts, "legacy_nonce": sanitized.get("nonce"),
                      "legacy_operation": operation, "credential_fields_removed": removed > 0}
        converted = {"device_id": sanitized.get("device_id"), "operation": operation, "payload": payload,
                     "nonce": sanitized.get("nonce"), "issued_at": ts, "requires_reauth": True, "provenance": provenance}
        migrated.append(converted); outcomes.append({"index": index, "status": "awaiting_reauth", "operation": operation})
    all_quarantine = existing_quarantine + quarantined
    if _has_forbidden_key(all_quarantine) or _has_forbidden_key(migrated):
        raise CrossDeviceError("credential sanitisation failure before migration publication", "validation")
    # Persist durable migration state before touching output files (sanitized originals only).
    con = _migration_state_connect(dbp)
    try:
        con.execute("INSERT OR REPLACE INTO migration_state(id,status,original_json,migrated_json,quarantined_json,quarantine_path,outcomes_json,credentials_removed,migrated_count,quarantined_count) VALUES (1,'prepared',?,?,?,?,?,?,?,?)",
                    (json.dumps(sanitized_originals, sort_keys=True), json.dumps(migrated, sort_keys=True),
                     json.dumps(all_quarantine, sort_keys=True), str(quarantine_path), json.dumps(outcomes, sort_keys=True),
                     credentials_removed, len(migrated), len(quarantined)))
        con.commit()
    finally:
        con.close()
    state = _read_migration_state(dbp)
    _apply_migration_state(p, state)
    result = _result_from_state(state); result["recovered_interrupted_migration"] = False
    _finish_migration_state(dbp, state)
    return result


def load_offline_queue(path):
    p = Path(path)
    if not p.is_file(): return []
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema") not in ("aetherius.cross-device-offline-queue/v2", "aetherius.cross-device-offline-queue/v1"):
        raise CrossDeviceError("invalid offline queue file", "validation")
    envelopes = data.get("envelopes")
    if not isinstance(envelopes, list): raise CrossDeviceError("invalid offline queue file", "validation")
    if _has_forbidden_key(envelopes):
        raise CrossDeviceError("legacy offline queue contains a credential; run migrate_legacy_queue", "legacy_credential")
    return envelopes
