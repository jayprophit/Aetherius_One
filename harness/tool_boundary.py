"""Universal tool/MCP execution security boundary (candidate Agent Bridge contract).

Pure standard-library, deny-by-default policy and evidence layer around tool registration,
MCP message/session validation, delegated permissions, owner approvals, isolation verification,
secret redaction and audit. It does not implement a transport, start containers, call a network,
or execute untrusted code. Execution callbacks are injected by a real isolated worker adapter or
by an explicitly marked deterministic test fixture.
"""
import copy
import hashlib
import json
import os
import re
import time
import uuid

from . import mcp
from .approvals import Approvals
from .plugins import ALLOWED_PERMISSIONS, FORBIDDEN_PERMISSIONS
from .policy import Policy
from .store import JsonStore
from .storage import JsonExecutionStore

TOOL_MANIFEST_SCHEMA = "tool-manifest/v1"
TOOL_REGISTRY_SCHEMA = "tool-registry/v1"
TOOL_BOUNDARY_SCHEMA = "tool-boundary/v1"
SUPPORTED_MCP_VERSIONS = {"2025-03-26"}
SIDE_EFFECTS = {
    "read_only", "local_write", "external_write", "network", "credential_access",
    "personal_data", "financial", "device_control", "privileged", "destructive", "persistent",
}
SIDE_EFFECT_MIN_LEVEL = {
    "read_only": 1, "local_write": 3, "external_write": 5, "network": 5,
    "credential_access": 6, "personal_data": 6, "financial": 7,
    "device_control": 6, "privileged": 7, "destructive": 7, "persistent": 6,
}
APPROVAL_REQUIRED = {
    "external_write", "network", "credential_access", "personal_data", "financial",
    "device_control", "privileged", "destructive", "persistent",
}
TRUST_REQUIRED = {"financial", "device_control", "privileged", "destructive", "persistent"}
TRUST_STATES = {"untrusted", "reviewed"}
ISOLATED_ENVIRONMENTS = {
    "github-actions-container", "gvisor", "firecracker", "docker-container", "podman-container",
    "vm", "microvm", "cabbox-linux",
}
ALL_ENVIRONMENTS = ISOLATED_ENVIRONMENTS | {"simulated"}
FILESYSTEM_MODES = {"none", "read", "write"}
TOOL_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")
SERVER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
PROJECT_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,63}$")
VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){1,2}([-+][A-Za-z0-9.-]+)?$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
CAPABILITY_RE = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(?:api[_-]?key|token|secret|password|passwd|authorization|credential)\s*[:=]\s*[\"']?[^\s\"',;}]+"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9._~+/-]{8,}=*"),
]
MAX_MANIFEST_BYTES = 200_000
MAX_JSON_VALUE_BYTES = 200_000


class ToolBoundaryError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__("%s: %s" % (code, message))


class ToolRegistrationError(ToolBoundaryError):
    def __init__(self, message):
        super().__init__("registration_error", message)


class ToolProtocolError(ToolBoundaryError):
    def __init__(self, message):
        super().__init__("protocol_error", message)


class ToolPolicyDenied(ToolBoundaryError):
    def __init__(self, message):
        super().__init__("policy_denied", message)


class ToolIsolationError(ToolBoundaryError):
    def __init__(self, message):
        super().__init__("isolation_unavailable", message)


class ToolExecutionError(ToolBoundaryError):
    pass


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_bytes(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest_obj(obj):
    return _sha256_bytes(_canonical(obj))


def _contains_secret(value):
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, default=str)
    return any(rx.search(text) for rx in SECRET_PATTERNS)


def redact_text(text):
    if not isinstance(text, str):
        text = str(text)
    out = text
    for rx in SECRET_PATTERNS:
        out = rx.sub("[REDACTED]", out)
    return out


def sanitize_value(value, depth=0):
    """Recursively redact credential-like strings; preserves JSON-compatible shape."""
    if depth > 32:
        raise ToolExecutionError("output_invalid", "output nesting too deep")
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [sanitize_value(v, depth + 1) for v in value[:10000]]
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:10000]:
            if not isinstance(k, str):
                out[str(k)] = sanitize_value(v, depth + 1)
            else:
                out[redact_text(k)] = sanitize_value(v, depth + 1)
        return out
    raise ToolExecutionError("output_invalid", "output must be JSON-serialisable")


def _validate_schema_definition(schema, path="schema"):
    reasons = []
    if not isinstance(schema, dict):
        return ["%s must be an object" % path]
    allowed = {"type", "properties", "required", "additionalProperties", "items", "enum",
               "minLength", "maxLength", "minimum", "maximum", "pattern", "description"}
    if set(schema) - allowed:
        reasons.append("%s contains unsupported keywords: %s" % (path, sorted(set(schema) - allowed)))
    st = schema.get("type")
    if st not in {"object", "string", "integer", "number", "boolean", "array", "null"}:
        reasons.append("%s type unsupported: %r" % (path, st))
    if st == "object":
        props = schema.get("properties", {})
        if not isinstance(props, dict):
            reasons.append("%s properties must be an object" % path)
        else:
            for k, v in props.items():
                if not isinstance(k, str) or not k or len(k) > 128:
                    reasons.append("%s invalid property name" % path)
                else:
                    reasons.extend(_validate_schema_definition(v, path + ".properties." + k))
        req = schema.get("required", [])
        if not isinstance(req, list) or any(not isinstance(x, str) for x in req):
            reasons.append("%s required must be a list of strings" % path)
        if schema.get("additionalProperties") not in (None, True, False):
            reasons.append("%s additionalProperties must be boolean" % path)
    if st == "array":
        if "items" in schema:
            reasons.extend(_validate_schema_definition(schema["items"], path + ".items"))
    if st == "string":
        for k in ("minLength", "maxLength"):
            if k in schema and (not isinstance(schema[k], int) or schema[k] < 0):
                reasons.append("%s.%s must be non-negative integer" % (path, k))
        if "pattern" in schema:
            try:
                re.compile(schema["pattern"])
            except Exception:
                reasons.append("%s.pattern invalid regex" % path)
    if st in ("integer", "number"):
        for k in ("minimum", "maximum"):
            if k in schema and (not isinstance(schema[k], (int, float)) or isinstance(schema[k], bool)):
                reasons.append("%s.%s must be numeric" % (path, k))
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        reasons.append("%s.enum must be non-empty list" % path)
    return reasons


def validate_value(value, schema, path="$"):
    reasons = []
    st = schema.get("type") if isinstance(schema, dict) else None
    if st == "object":
        if not isinstance(value, dict):
            return ["%s must be object" % path]
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                reasons.append("%s missing required %s" % (path, req))
        for k, v in value.items():
            if not isinstance(k, str):
                reasons.append("%s keys must be strings" % path); continue
            if k in props:
                reasons.extend(validate_value(v, props[k], "%s.%s" % (path, k)))
            elif schema.get("additionalProperties") is False:
                reasons.append("%s unexpected property %s" % (path, k))
    elif st == "array":
        if not isinstance(value, list):
            return ["%s must be array" % path]
        if "items" in schema:
            for i, v in enumerate(value[:10000]):
                reasons.extend(validate_value(v, schema["items"], "%s[%d]" % (path, i)))
    elif st == "string":
        if not isinstance(value, str):
            return ["%s must be string" % path]
        if len(value) < schema.get("minLength", 0):
            reasons.append("%s too short" % path)
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            reasons.append("%s too long" % path)
        if "pattern" in schema and not re.search(schema["pattern"], value):
            reasons.append("%s does not match pattern" % path)
    elif st == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return ["%s must be integer" % path]
        if "minimum" in schema and value < schema["minimum"]: reasons.append("%s below minimum" % path)
        if "maximum" in schema and value > schema["maximum"]: reasons.append("%s above maximum" % path)
    elif st == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return ["%s must be number" % path]
        if "minimum" in schema and value < schema["minimum"]: reasons.append("%s below minimum" % path)
        if "maximum" in schema and value > schema["maximum"]: reasons.append("%s above maximum" % path)
    elif st == "boolean":
        if not isinstance(value, bool): return ["%s must be boolean" % path]
    elif st == "null":
        if value is not None: return ["%s must be null" % path]
    if "enum" in schema and value not in schema["enum"]:
        reasons.append("%s not in enum" % path)
    return reasons


def unsanitised_manifest_secret(manifest):
    try:
        blob = _canonical(manifest)
    except Exception:
        return True
    return bool(any(rx.search(blob.decode("utf-8", "replace")) for rx in SECRET_PATTERNS))


def validate_tool_manifest(manifest):
    reasons = []
    if not isinstance(manifest, dict):
        return {"ok": False, "reasons": ["manifest must be an object"], "manifest_digest": None}
    allowed = {
        "schema", "tool_id", "version", "server_id", "provider", "description",
        "input_schema", "output_schema", "permissions", "capabilities", "side_effect",
        "provenance_digest", "resource_requirements", "supported_environments", "allowed_projects",
    }
    extra = set(manifest) - allowed
    missing = allowed - set(manifest)
    if extra: reasons.append("unknown manifest fields: %s" % sorted(extra))
    if missing: reasons.append("missing manifest fields: %s" % sorted(missing))
    if manifest.get("schema") != TOOL_MANIFEST_SCHEMA:
        reasons.append("invalid tool manifest schema")
    if not isinstance(manifest.get("tool_id"), str) or not TOOL_ID_RE.fullmatch(manifest.get("tool_id", "")):
        reasons.append("invalid tool_id")
    if not isinstance(manifest.get("server_id"), str) or not SERVER_ID_RE.fullmatch(manifest.get("server_id", "")):
        reasons.append("invalid server_id")
    if not isinstance(manifest.get("provider"), str) or not manifest.get("provider", "").strip() or len(manifest.get("provider", "")) > 128:
        reasons.append("provider required")
    if not isinstance(manifest.get("version"), str) or not VERSION_RE.fullmatch(manifest.get("version", "")):
        reasons.append("invalid version")
    if not isinstance(manifest.get("description"), str) or not manifest.get("description", "").strip():
        reasons.append("description required")
    elif len(manifest.get("description", "")) > 2048:
        reasons.append("description too long")
    if not isinstance(manifest.get("provenance_digest"), str) or not DIGEST_RE.fullmatch(manifest.get("provenance_digest", "")):
        reasons.append("provenance_digest must be sha256")
    isch = manifest.get("input_schema")
    if not isinstance(isch, dict) or isch.get("type") != "object":
        reasons.append("input_schema must be an object schema")
    else:
        reasons.extend(_validate_schema_definition(isch, "input_schema"))
    osch = manifest.get("output_schema")
    if not isinstance(osch, dict) or osch.get("type") != "object":
        reasons.append("output_schema must be an object schema")
    else:
        reasons.extend(_validate_schema_definition(osch, "output_schema"))
    perms = manifest.get("permissions")
    if not isinstance(perms, list) or not perms or any(not isinstance(p, str) for p in perms):
        reasons.append("permissions must be a non-empty list")
    else:
        for p in perms:
            if p in FORBIDDEN_PERMISSIONS or p not in ALLOWED_PERMISSIONS:
                reasons.append("permission refused: %s" % p)
        if "none" in perms and len(perms) > 1:
            reasons.append("permission none cannot be combined")
    caps = manifest.get("capabilities")
    if not isinstance(caps, list) or any(not isinstance(c, str) or not CAPABILITY_RE.fullmatch(c) for c in caps):
        reasons.append("capabilities must be a list of safe identifiers")
    if manifest.get("side_effect") not in SIDE_EFFECTS:
        reasons.append("invalid side_effect")
    rr = manifest.get("resource_requirements")
    if not isinstance(rr, dict):
        reasons.append("resource_requirements must be an object")
    else:
        rr_allowed = {"network", "filesystem", "max_seconds", "max_output_bytes", "cpu", "memory_mb", "pids", "writable_dirs"}
        if set(rr) - rr_allowed: reasons.append("unknown resource_requirements fields")
        if not isinstance(rr.get("network"), bool): reasons.append("resource_requirements.network must be boolean")
        if rr.get("filesystem") not in FILESYSTEM_MODES: reasons.append("resource_requirements.filesystem invalid")
        for k, lo, hi in (("max_seconds", 1, 3600), ("max_output_bytes", 1, 200000), ("cpu", 1, 64), ("memory_mb", 32, 131072), ("pids", 1, 4096)):
            v = rr.get(k)
            if isinstance(v, bool) or not isinstance(v, int) or v < lo or v > hi:
                reasons.append("resource_requirements.%s out of range" % k)
        wd = rr.get("writable_dirs", [])
        if not isinstance(wd, list) or any(not isinstance(x, str) or os.path.isabs(x) or ".." in x.replace("\\", "/").split("/") for x in wd):
            reasons.append("resource_requirements.writable_dirs must be safe relative paths")
    envs = manifest.get("supported_environments")
    if not isinstance(envs, list) or not envs or any(e not in ALL_ENVIRONMENTS for e in envs):
        reasons.append("supported_environments invalid")
    proj = manifest.get("allowed_projects")
    if not isinstance(proj, list) or not proj or any(not isinstance(p, str) or not PROJECT_RE.fullmatch(p) for p in proj):
        reasons.append("allowed_projects must be a non-empty list of project ids")
    if unsanitised_manifest_secret(manifest):
        reasons.append("credential-like material rejected in manifest")
    try:
        blob = _canonical(manifest)
        if len(blob) > MAX_MANIFEST_BYTES:
            reasons.append("manifest exceeds maximum size")
    except Exception:
        reasons.append("manifest is not JSON serialisable")
        blob = b""
    return {"ok": not reasons, "reasons": reasons, "manifest_digest": _sha256_bytes(blob) if blob else None}


def make_tool_manifest(tool_id, version, server_id, provider, description, input_schema,
                       output_schema=None, permissions=None, capabilities=None,
                       side_effect="read_only", provenance_digest=None,
                       resource_requirements=None, supported_environments=None,
                       allowed_projects=None):
    rr = {"network": False, "filesystem": "none", "max_seconds": 10,
          "max_output_bytes": 65536, "cpu": 1, "memory_mb": 256, "pids": 32, "writable_dirs": []}
    rr.update(resource_requirements or {})
    m = {
        "schema": TOOL_MANIFEST_SCHEMA, "tool_id": tool_id, "version": version,
        "server_id": server_id, "provider": provider, "description": str(description)[:2048],
        "input_schema": input_schema or {"type": "object", "properties": {}, "additionalProperties": False},
        "output_schema": output_schema or {"type": "object", "properties": {}, "additionalProperties": True},
        "permissions": list(permissions or ["none"]), "capabilities": list(capabilities or []),
        "side_effect": side_effect,
        "provenance_digest": provenance_digest or digest_obj({"server_id": server_id, "tool_id": tool_id, "version": version}),
        "resource_requirements": rr,
        "supported_environments": list(supported_environments or ["github-actions-container"]),
        "allowed_projects": list(allowed_projects or ["PROJ-PI-AGENT"]),
    }
    return m


def manifest_from_mcp_tool(mcp_tool, server_id, provider, version, permissions,
                           side_effect="read_only", **kw):
    """Build a tool-manifest/v1 for one untrusted MCP tools/list descriptor."""
    descs = mcp.tool_descriptors_from_mcp([mcp_tool])
    t = descs[0]
    return make_tool_manifest(
        tool_id=t["name"], version=version, server_id=server_id, provider=provider,
        description=t["description"], input_schema=t["input_schema"],
        permissions=permissions, side_effect=side_effect,
        provenance_digest=digest_obj(mcp_tool), **kw)


def tool_key(manifest):
    return "%s/%s@%s" % (manifest["server_id"], manifest["tool_id"], manifest["version"])


class ToolRegistry:
    """Durable tool manifest registry; no code is executed by registration."""
    DOC = "tool_registry"

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.store = JsonStore(root)
        self._d = self._load()

    def _load(self):
        d = self.store.read(self.DOC, {"schema": TOOL_REGISTRY_SCHEMA, "tools": {}, "history": []})
        if not isinstance(d, dict) or d.get("schema") != TOOL_REGISTRY_SCHEMA:
            d = {"schema": TOOL_REGISTRY_SCHEMA, "tools": {}, "history": []}
        d.setdefault("tools", {}); d.setdefault("history", [])
        return d

    def _audit(self, event, **kw):
        rec = {"at": _now(), "event": event}; rec.update(kw)
        self.store.append_jsonl("audit", rec)

    def _reload(self):
        self._d = self._load()

    def register(self, manifest, actor="bridge"):
        v = validate_tool_manifest(manifest)
        if not v["ok"]:
            raise ToolRegistrationError("invalid manifest: " + "; ".join(v["reasons"]))
        key = tool_key(manifest)
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            self._reload()
            rec = self._d["tools"].get(key)
            if rec and rec.get("manifest_digest") == v["manifest_digest"]:
                return {"tool": rec, "idempotent": True, "changed": False, "digest": v["manifest_digest"]}
            now = _now()
            if rec:
                old_digest = rec.get("manifest_digest")
                history = list(rec.get("history") or [])
                history.append({"digest": old_digest, "manifest": rec.get("manifest"), "replaced_at": now})
                rec = {"key": key, "manifest": copy.deepcopy(manifest), "manifest_digest": v["manifest_digest"],
                       "state": "pending_review", "trust": "untrusted", "registered_at": rec.get("registered_at") or now,
                       "registered_by": rec.get("registered_by") or actor, "updated_at": now,
                       "generation": int(rec.get("generation", 1)) + 1, "history": history[-10:]}
                self._d["tools"][key] = rec
                self._d["history"].append({"at": now, "event": "definition_changed", "key": key,
                                           "previous_digest": old_digest, "digest": v["manifest_digest"], "by": actor})
                self.store.write(self.DOC, self._d)
                self._audit("tool_definition_changed", tool_key=key, previous_digest=old_digest,
                            manifest_digest=v["manifest_digest"], by=actor)
                return {"tool": rec, "idempotent": False, "changed": True, "digest": v["manifest_digest"]}
            rec = {"key": key, "manifest": copy.deepcopy(manifest), "manifest_digest": v["manifest_digest"],
                   "state": "active", "trust": "untrusted", "registered_at": now,
                   "registered_by": actor, "updated_at": now, "generation": 1, "history": []}
            self._d["tools"][key] = rec
            self._d["history"].append({"at": now, "event": "registered", "key": key,
                                       "manifest_digest": v["manifest_digest"], "by": actor})
            self.store.write(self.DOC, self._d)
            self._audit("tool_registered", tool_key=key, manifest_digest=v["manifest_digest"], by=actor)
            return {"tool": rec, "idempotent": False, "changed": False, "digest": v["manifest_digest"]}
        finally:
            self.store.unlock(lock)

    def get(self, key, require_active=True):
        self._reload()
        rec = self._d["tools"].get(key)
        if not rec:
            raise ToolPolicyDenied("tool is not registered: %s" % key)
        if require_active and rec.get("state") != "active":
            raise ToolPolicyDenied("tool is not active (%s): %s" % (rec.get("state"), key))
        return rec

    def list(self, state=None):
        self._reload()
        rows = [r for _, r in sorted(self._d["tools"].items())]
        return [r for r in rows if state is None or r.get("state") == state]

    def _set_state(self, key, state, actor, reason=""):
        if actor != "owner":
            raise ToolPolicyDenied("only owner may change tool state")
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            self._reload()
            rec = self._d["tools"].get(key)
            if not rec: raise ToolRegistrationError("no such tool: %s" % key)
            rec["state"] = state; rec["updated_at"] = _now(); rec["state_reason"] = str(reason)[:200]
            self.store.write(self.DOC, self._d)
            self._audit("tool_state_changed", tool_key=key, state=state, by=actor, reason=rec["state_reason"])
            return rec
        finally:
            self.store.unlock(lock)

    def revoke(self, key, actor="owner", reason=""):
        return self._set_state(key, "revoked", actor, reason)

    def disable(self, key, actor="owner", reason=""):
        return self._set_state(key, "disabled", actor, reason)

    def enable(self, key, actor="owner", reason=""):
        self._reload()
        rec = self._d["tools"].get(key)
        if not rec: raise ToolRegistrationError("no such tool: %s" % key)
        if rec.get("state") == "pending_review":
            raise ToolPolicyDenied("changed definition requires explicit owner review acceptance")
        return self._set_state(key, "active", actor, reason)

    def accept_definition_change(self, key, actor="owner"):
        if actor != "owner": raise ToolPolicyDenied("only owner may accept a changed definition")
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            self._reload()
            rec = self._d["tools"].get(key)
            if not rec: raise ToolRegistrationError("no such tool: %s" % key)
            if rec.get("state") != "pending_review":
                raise ToolPolicyDenied("tool is not pending review")
            rec["state"] = "active"; rec["updated_at"] = _now()
            self.store.write(self.DOC, self._d)
            self._audit("tool_definition_accepted", tool_key=key, manifest_digest=rec["manifest_digest"], by=actor)
            return rec
        finally:
            self.store.unlock(lock)

    def set_trust(self, key, trust, actor="owner"):
        if actor != "owner": raise ToolPolicyDenied("only owner may set trust")
        if trust not in TRUST_STATES: raise ToolRegistrationError("invalid trust state")
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            self._reload()
            rec = self._d["tools"].get(key)
            if not rec: raise ToolRegistrationError("no such tool: %s" % key)
            rec["trust"] = trust; rec["updated_at"] = _now()
            self.store.write(self.DOC, self._d)
            self._audit("tool_trust_changed", tool_key=key, trust=trust, by=actor)
            return rec
        finally:
            self.store.unlock(lock)

    def integrity_check(self):
        self._reload()
        errors = []
        for key, rec in self._d["tools"].items():
            m = rec.get("manifest")
            v = validate_tool_manifest(m)
            if not v["ok"]: errors.append("%s: invalid manifest: %s" % (key, "; ".join(v["reasons"])))
            elif v["manifest_digest"] != rec.get("manifest_digest"):
                errors.append("%s: manifest digest mismatch" % key)
            elif key != tool_key(m):
                errors.append("%s: key mismatch" % key)
        return {"ok": not errors, "errors": errors, "count": len(self._d["tools"])}


class MCPSession:
    """Bounded MCP JSON-RPC session gate; no transport/network is started."""
    def __init__(self, server_id, max_message_bytes=65536, max_pending=16, timeout_s=30.0):
        if not isinstance(server_id, str) or not SERVER_ID_RE.fullmatch(server_id):
            raise ToolProtocolError("invalid MCP server_id")
        self.server_id = server_id
        self.max_message_bytes = int(max_message_bytes)
        self.max_pending = int(max_pending)
        self.timeout_s = float(timeout_s)
        self.session_id = "mcp-" + uuid.uuid4().hex[:16]
        self.protocol_version = None
        self.closed = False
        self.pending = {}
        self.seen_request_ids = set()
        self.incoming_cache = {}
        self.tool_catalog = None
        self.tool_digest = None
        self.tool_definitions = {}

    def _require_open(self):
        if self.closed: raise ToolProtocolError("MCP session is closed")

    def _check_size(self, msg):
        blob = _canonical(msg)
        if len(blob) > self.max_message_bytes:
            raise ToolProtocolError("MCP message exceeds size limit")
        return blob

    def negotiate(self, client_version, capabilities=None):
        self._require_open()
        if client_version not in SUPPORTED_MCP_VERSIONS:
            raise ToolProtocolError("unsupported MCP protocol version")
        if capabilities is not None and not isinstance(capabilities, dict):
            raise ToolProtocolError("client capabilities must be an object")
        self.protocol_version = client_version
        return {"protocolVersion": client_version, "server_id": self.server_id,
                "session_id": self.session_id, "capabilities": {"tools": {"listChanged": True}}}

    def _check_method(self, method):
        if method == "initialize":
            return
        if not self.protocol_version:
            raise ToolProtocolError("protocol negotiation required before method: %s" % method)
        if method not in mcp.ALLOWED_METHODS:
            raise ToolProtocolError("unsupported MCP method: %s" % method)

    def create_request(self, method, params=None, request_id=None, now=None):
        self._require_open()
        self._check_method(method)
        if request_id is None:
            request_id = "req-" + uuid.uuid4().hex[:12]
        if isinstance(request_id, bool) or not isinstance(request_id, (str, int)):
            raise ToolProtocolError("invalid request id")
        if request_id in self.seen_request_ids or request_id in self.pending:
            raise ToolProtocolError("duplicate request id")
        if len(self.pending) >= self.max_pending:
            raise ToolProtocolError("too many pending MCP requests")
        msg = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            if not isinstance(params, (dict, list)):
                raise ToolProtocolError("params must be object or list")
            msg["params"] = params
        self._check_size(msg)
        v = mcp.validate_message(msg)
        if not v["ok"]:
            raise ToolProtocolError("invalid MCP request: " + "; ".join(v["reasons"]))
        self.seen_request_ids.add(request_id)
        self.pending[request_id] = {"method": method, "created": time.monotonic() if now is None else float(now)}
        return msg

    def accept_response(self, msg, now=None):
        self._require_open()
        self._check_size(msg)
        v = mcp.validate_message(msg)
        if not v["ok"]:
            raise ToolProtocolError("invalid MCP response: " + "; ".join(v["reasons"]))
        if "result" not in msg and "error" not in msg:
            raise ToolProtocolError("MCP response requires result or error")
        rid = msg.get("id")
        if rid not in self.pending:
            raise ToolProtocolError("unexpected or duplicate MCP response id")
        item = self.pending.pop(rid)
        tnow = time.monotonic() if now is None else float(now)
        if tnow - item["created"] > self.timeout_s:
            raise ToolProtocolError("MCP request timed out")
        if "error" in msg:
            return {"ok": False, "id": rid, "error": redact_text(str(msg["error"].get("message", "remote error"))[:300])}
        return {"ok": True, "id": rid, "result": msg.get("result")}

    def expire_pending(self, now=None):
        self._require_open()
        tnow = time.monotonic() if now is None else float(now)
        expired = [rid for rid, item in self.pending.items() if tnow - item["created"] > self.timeout_s]
        for rid in expired:
            self.pending.pop(rid, None)
        return expired

    def process_incoming(self, msg, handler, now=None):
        """Handle one inbound request, reject malformed/unsupported calls, de-duplicate by id."""
        self._require_open()
        self._check_size(msg)
        v = mcp.validate_message(msg)
        if not v["ok"]:
            raise ToolProtocolError("invalid MCP request: " + "; ".join(v["reasons"]))
        if "method" not in msg:
            raise ToolProtocolError("inbound message must be a request")
        self._check_method(msg["method"])
        if msg.get("id") in self.incoming_cache:
            return copy.deepcopy(self.incoming_cache[msg.get("id")])
        if not callable(handler):
            raise ToolProtocolError("request handler must be callable")
        try:
            result = handler(msg["method"], msg.get("params") or {})
            resp = {"jsonrpc": "2.0", "id": msg.get("id"), "result": result}
            if "id" not in msg:
                return resp
            self._check_size(resp)
            self.incoming_cache[msg.get("id")] = copy.deepcopy(resp)
            return resp
        except ToolBoundaryError:
            raise
        except Exception:
            raise ToolProtocolError("MCP request handler failed")

    def accept_tool_list(self, tools, allow_change=False):
        self._require_open()
        self._check_method("tools/list")
        descs = mcp.tool_descriptors_from_mcp(tools)
        definitions = {t["name"]: digest_obj(t) for t in descs}
        full_digest = digest_obj(definitions)
        if self.tool_catalog is not None:
            changed = sorted(set(self.tool_definitions) ^ set(definitions))
            changed += sorted(k for k in set(self.tool_definitions) & set(definitions)
                              if self.tool_definitions[k] != definitions[k])
            if changed and not allow_change:
                raise ToolProtocolError("unexpected MCP tool-definition change: " + ",".join(changed))
        self.tool_catalog = copy.deepcopy(descs)
        self.tool_definitions = definitions
        self.tool_digest = full_digest
        return {"ok": True, "digest": full_digest, "tools": copy.deepcopy(descs)}

    def close(self):
        self.closed = True
        self.pending.clear()
        self.incoming_cache.clear()


class ToolBoundary:
    """Deny-by-default execution authorization + evidence wrapper around an injected executor.

    Execution request/delegation/cancellation state is stored in the single authoritative
    JsonExecutionStore document (`tool_executions` section), not a separate writable store.
    Delegation call reservation and request creation occur in one transaction; external callback
    execution remains outside that transaction and is reconciled conservatively on failure.
    """
    DOC = "tool_executions"
    SECTION_SCHEMA = "tool-executions/v1"

    def __init__(self, root, registry=None, policy=None, approvals=None,
                 allow_simulated=False, max_delegation_depth=3, clock=None):
        self.root = os.path.abspath(root)
        self.exec_store = JsonExecutionStore(root)
        self.store = self.exec_store.store
        self.registry = registry or ToolRegistry(root)
        self.policy = policy or Policy(root)
        self.approvals = approvals or Approvals(root)
        self.allow_simulated = bool(allow_simulated)
        self.max_delegation_depth = int(max_delegation_depth)
        self.clock = clock or time.monotonic

    def _default_state(self):
        return {"schema": self.SECTION_SCHEMA, "emergency_stop": False, "stop_reason": None,
                "requests": {}, "delegations": {}, "cancelled": []}

    def _validate_state(self, sec):
        if not isinstance(sec, dict) or sec.get("schema") != self.SECTION_SCHEMA:
            raise ToolExecutionError("state_invalid", "tool execution state has invalid schema")
        for k in ("requests", "delegations"):
            if not isinstance(sec.get(k), dict):
                raise ToolExecutionError("state_invalid", "tool execution state missing %s" % k)
        if not isinstance(sec.get("cancelled"), list) or not isinstance(sec.get("emergency_stop"), bool):
            raise ToolExecutionError("state_invalid", "tool execution state malformed")
        return sec

    def _read_state(self):
        doc = self.exec_store.read()
        sec = doc.get(self.DOC)
        if sec is None:
            return self._default_state()
        return self._validate_state(sec)

    def _mutate(self, fn):
        def wrapped(doc):
            sec = doc.get(self.DOC)
            if sec is None:
                sec = self._default_state()
            self._validate_state(sec)
            result = fn(sec)
            doc[self.DOC] = sec
            return result
        return self.exec_store.transact(wrapped, internal=True)

    def _audit(self, **record):
        rec = {"at": _now(), "event": "tool_execution"}
        rec.update(record)
        self.store.append_jsonl("audit", rec)

    def emergency_stop(self, actor="owner", reason=""):
        if actor != "owner":
            raise ToolPolicyDenied("only owner may trigger emergency stop")
        reason = str(reason)[:200]
        def tx(sec):
            sec["emergency_stop"] = True; sec["stop_reason"] = reason
            return {"stopped": True, "reason": reason}
        out = self._mutate(tx)
        self._audit(event="tool_boundary_emergency_stop", by=actor, reason=reason, status="stopped")
        return out

    def clear_emergency_stop(self, actor="owner", reason=""):
        if actor != "owner":
            raise ToolPolicyDenied("only owner may clear emergency stop")
        def tx(sec):
            sec["emergency_stop"] = False; sec["stop_reason"] = None
            return {"stopped": False}
        out = self._mutate(tx)
        self._audit(event="tool_boundary_emergency_stop_cleared", by=actor, reason=str(reason)[:200], status="cleared")
        return out

    def cancel_request(self, request_id, actor="owner", reason=""):
        rid = str(request_id)
        def tx(sec):
            if rid not in sec["cancelled"]:
                sec["cancelled"].append(rid)
            rec = sec["requests"].get(rid)
            if rec and rec.get("status") == "in_progress":
                rec["status"] = "cancelled"; rec["failure_class"] = "cancelled"; rec["finished_at"] = _now()
            return {"request_id": rid, "cancelled": True}
        out = self._mutate(tx)
        self._audit(event="tool_boundary_cancel", request_id=rid, by=actor, reason=str(reason)[:200], status="cancelled")
        return out

    def _is_cancelled(self, request_id, context):
        sec = self._read_state()
        if request_id in sec.get("cancelled", []):
            return True
        fn = context.get("cancel_check")
        if callable(fn):
            try:
                return bool(fn())
            except Exception:
                return True
        return False

    def _validate_context(self, context):
        if not isinstance(context, dict): raise ToolPolicyDenied("execution context required")
        pid = context.get("project_id")
        if not isinstance(pid, str) or not PROJECT_RE.fullmatch(pid):
            raise ToolPolicyDenied("valid project_id required in execution context")
        agent = context.get("agent_id")
        if not isinstance(agent, str) or not agent:
            raise ToolPolicyDenied("agent_id required in execution context")
        dp = context.get("delegated_permissions")
        if not isinstance(dp, list) or any(not isinstance(x, str) for x in dp):
            raise ToolPolicyDenied("delegated_permissions list required in execution context")
        env = context.get("execution_environment")
        if env not in ALL_ENVIRONMENTS:
            raise ToolPolicyDenied("execution_environment is required and must be known")
        return pid, agent, set(dp), env

    def _verify_isolation(self, rec, context, env):
        manifest = rec["manifest"]
        if env not in manifest["supported_environments"]:
            raise ToolIsolationError("tool does not declare support for execution environment %s" % env)
        if env == "simulated":
            if not self.allow_simulated or context.get("simulated") is not True:
                raise ToolIsolationError("simulated execution requires explicit boundary and context simulation flags")
            return {"mode": "simulated", "verified": False, "simulated_isolation": True,
                    "mechanism": "simulated", "note": "deterministic test fixture only; not OS isolation"}
        proof = context.get("isolation_proof")
        if not proof:
            raise ToolIsolationError("isolated execution requires a valid worker isolation proof")
        try:
            from .worker_adapters import validate_isolation_proof
            v = validate_isolation_proof(proof, now=context.get("isolation_now"),
                                         expected=context.get("isolation_expected"))
        except Exception:
            raise ToolIsolationError("isolation proof validation failed")
        if not isinstance(v, dict) or not v.get("ok"):
            raise ToolIsolationError("isolation proof rejected: " + "; ".join((v or {}).get("reasons", [])[:3]))
        return {"mode": "isolated", "verified": True, "simulated_isolation": False,
                "mechanism": proof.get("mechanism"), "proof_digest": proof.get("evidence_digest")}

    def _request_digest(self, rec, arguments, context, permissions):
        principal = {
            "tool_key": rec["key"], "manifest_digest": rec["manifest_digest"],
            "project_id": context["project_id"], "task_id": context.get("task_id"),
            "workflow_id": context.get("workflow_id"), "agent_id": context["agent_id"],
            "session_id": context.get("session_id"), "arguments": arguments,
            "permissions": sorted(permissions), "side_effect": rec["manifest"]["side_effect"],
            "skill_clearance_digest": context.get("skill_clearance_digest"),
            "contract_version": context.get("contract_version"),
        }
        return digest_obj(principal)

    def approval_resource(self, rec_or_key, manifest_digest=None):
        if isinstance(rec_or_key, dict):
            return rec_or_key["key"] + "#" + rec_or_key["manifest_digest"]
        if not manifest_digest:
            raise ToolPolicyDenied("manifest_digest required for approval resource")
        return str(rec_or_key) + "#" + manifest_digest

    def approval_action(self, side_effect):
        return "tool:" + side_effect

    def delegate_context(self, parent_context, child_agent_id, requested_permissions,
                         max_calls=1, project_id=None):
        if not isinstance(parent_context, dict):
            raise ToolPolicyDenied("parent context required")
        parent_perms = set(parent_context.get("delegated_permissions") or [])
        req = set(requested_permissions or [])
        if not isinstance(child_agent_id, str) or not child_agent_id:
            raise ToolPolicyDenied("child_agent_id required")
        if not req or not req.issubset(parent_perms):
            raise ToolPolicyDenied("delegation cannot escalate permissions beyond parent")
        if isinstance(max_calls, bool) or not isinstance(max_calls, int) or max_calls < 1:
            raise ToolPolicyDenied("delegation max_calls must be positive integer")
        depth = int(parent_context.get("delegation_depth", 0)) + 1
        if depth > self.max_delegation_depth:
            raise ToolPolicyDenied("delegation depth limit exceeded")
        if project_id is not None and project_id != parent_context.get("project_id"):
            raise ToolPolicyDenied("delegation cannot cross project boundary")
        did = "del-" + uuid.uuid4().hex[:12]
        def tx(sec):
            parent_id = parent_context.get("delegation_id")
            remaining = None
            if parent_id:
                prec = sec["delegations"].get(parent_id)
                if not prec or prec.get("revoked"):
                    raise ToolPolicyDenied("parent delegation is not active")
                remaining = int(prec["max_calls"]) - int(prec.get("calls_used", 0))
                if remaining <= 0:
                    raise ToolPolicyDenied("parent delegation call budget exhausted")
            if remaining is not None and max_calls > remaining:
                raise ToolPolicyDenied("child delegation exceeds parent remaining call budget")
            child = copy.deepcopy(parent_context)
            child.update({"agent_id": child_agent_id, "delegated_permissions": sorted(req),
                          "delegation_depth": depth, "delegation_id": did,
                          "max_tool_calls": max_calls, "parent_delegation_id": parent_id})
            child.pop("approval_id", None); child.pop("cancel_check", None)
            sec["delegations"][did] = {"id": did, "parent_id": parent_id,
                                       "agent_id": child_agent_id, "project_id": parent_context.get("project_id"),
                                       "max_calls": max_calls, "calls_used": 0, "revoked": False,
                                       "created_at": _now()}
            return child
        child = self._mutate(tx)
        self._audit(event="tool_delegation", delegation_id=did,
                    parent_id=parent_context.get("delegation_id"), agent_id=child_agent_id,
                    project_id=parent_context.get("project_id"), max_calls=max_calls, status="granted")
        return child

    def revoke_delegation(self, delegation_id, actor="owner"):
        if actor != "owner": raise ToolPolicyDenied("only owner may revoke delegation")
        def tx(sec):
            rec = sec["delegations"].get(delegation_id)
            if not rec: raise ToolPolicyDenied("unknown delegation")
            rec["revoked"] = True; rec["revoked_at"] = _now()
            return rec
        rec = self._mutate(tx)
        self._audit(event="tool_delegation_revoked", delegation_id=delegation_id, by=actor, status="revoked")
        return rec

    def authorize(self, key, arguments, context, requested_permissions=None):
        """Validate policy only; does not consume approvals or execute."""
        if not isinstance(key, str) or "/" not in key:
            raise ToolPolicyDenied("invalid tool key")
        pid, agent, delegated, env = self._validate_context(context)
        if self._read_state().get("emergency_stop"):
            raise ToolPolicyDenied("tool execution is stopped by owner emergency stop")
        rec = self.registry.get(key)
        manifest = rec["manifest"]
        if pid not in manifest["allowed_projects"]:
            raise ToolPolicyDenied("tool is not authorised for project %s" % pid)
        if not isinstance(arguments, dict):
            raise ToolPolicyDenied("arguments must be an object")
        if len(_canonical(arguments)) > MAX_JSON_VALUE_BYTES:
            raise ToolPolicyDenied("arguments exceed maximum size")
        if _contains_secret(arguments):
            raise ToolPolicyDenied("arguments must not contain credential-like values")
        errs = validate_value(arguments, manifest["input_schema"])
        if errs:
            raise ToolPolicyDenied("input schema rejected: " + "; ".join(errs[:5]))
        needed = set(manifest["permissions"])
        if requested_permissions is not None:
            if not isinstance(requested_permissions, list) or not set(requested_permissions).issubset(needed):
                raise ToolPolicyDenied("requested permissions exceed tool declaration")
        if needed != {"none"} and not needed.issubset(delegated):
            raise ToolPolicyDenied("delegated permissions do not cover required tool permissions")
        side_effect = manifest["side_effect"]
        level = self.policy.level_of(agent)
        if level < SIDE_EFFECT_MIN_LEVEL[side_effect]:
            raise ToolPolicyDenied("agent level insufficient for side_effect %s" % side_effect)
        if side_effect in TRUST_REQUIRED and rec.get("trust") != "reviewed":
            raise ToolPolicyDenied("%s tools require owner-reviewed trust state" % side_effect)
        if side_effect in APPROVAL_REQUIRED and not context.get("approval_id"):
            raise ToolPolicyDenied("owner approval required for side_effect %s" % side_effect)
        if side_effect == "network" and not manifest["resource_requirements"].get("network"):
            raise ToolPolicyDenied("network side effect not declared in resource_requirements")
        isolation = self._verify_isolation(rec, context, env)
        rdigest = self._request_digest(rec, arguments, context, needed)
        return {"ok": True, "tool": rec, "manifest": manifest, "manifest_digest": rec["manifest_digest"],
                "request_digest": rdigest, "isolation": isolation,
                "approval_resource": self.approval_resource(rec),
                "approval_action": self.approval_action(side_effect)}

    def execute(self, key, arguments, context, executor, request_id=None, approval_id=None):
        if not callable(executor):
            raise ToolExecutionError("executor_required", "no executor supplied")
        if not isinstance(context, dict):
            raise ToolPolicyDenied("context required")
        ctx = copy.deepcopy(context)
        if approval_id is not None: ctx["approval_id"] = approval_id
        if request_id is None: request_id = "tr-" + uuid.uuid4().hex[:16]
        if not isinstance(request_id, str) or not request_id:
            raise ToolExecutionError("invalid_request", "invalid request id")
        rec = None
        executor_started = False
        try:
            auth = self.authorize(key, arguments, ctx)
            rec = auth["tool"]; manifest = auth["manifest"]; side_effect = manifest["side_effect"]
            # Atomic local intent + delegation-call reservation in the single execution store.
            def begin(sec):
                if request_id in sec["requests"]:
                    raise ToolExecutionError("duplicate_request", "request id already recorded")
                if sec.get("emergency_stop"):
                    raise ToolPolicyDenied("tool execution is stopped by owner emergency stop")
                if request_id in sec.get("cancelled", []):
                    raise ToolExecutionError("cancelled", "request was cancelled before execution")
                did = ctx.get("delegation_id")
                if did:
                    d = sec["delegations"].get(did)
                    if not d or d.get("revoked"):
                        raise ToolPolicyDenied("delegation is revoked or missing")
                    used = int(d.get("calls_used", 0))
                    if used >= int(d.get("max_calls", 0)):
                        raise ToolPolicyDenied("delegation call budget exhausted")
                    d["calls_used"] = used + 1; d["last_used_at"] = _now()
                sec["requests"][request_id] = {
                    "status": "in_progress", "started_at": _now(), "tool_key": key,
                    "manifest_digest": auth["manifest_digest"], "request_digest": auth["request_digest"],
                    "project_id": ctx["project_id"], "task_id": ctx.get("task_id"),
                    "workflow_id": ctx.get("workflow_id"), "agent_id": ctx["agent_id"],
                    "delegation_id": did, "delegation_reserved": bool(did),
                }
            self._mutate(begin)
            if self._is_cancelled(request_id, ctx):
                raise ToolExecutionError("cancelled", "request was cancelled before execution")
            if side_effect in APPROVAL_REQUIRED:
                aid = ctx.get("approval_id")
                if not aid or self.approvals is None:
                    raise ToolPolicyDenied("owner approval required for side_effect %s" % side_effect)
                ok = self.approvals.consume(aid, ctx["agent_id"], self.approval_action(side_effect),
                                            task=ctx.get("task_id"), resource=auth["approval_resource"],
                                            payload_digest=auth["request_digest"], nonce=ctx.get("approval_nonce"))
                if not ok:
                    raise ToolPolicyDenied("owner approval invalid, expired, revoked, reused or binding mismatch")
            started = self.clock()
            executor_started = True
            try:
                raw_result = executor(copy.deepcopy(arguments), copy.deepcopy(ctx))
            except Exception:
                raise ToolExecutionError("executor_failed", "tool executor failed")
            elapsed = max(0.0, self.clock() - started)
            if elapsed > manifest["resource_requirements"]["max_seconds"]:
                raise ToolExecutionError("timeout", "tool execution exceeded max_seconds")
            if self._is_cancelled(request_id, ctx):
                raise ToolExecutionError("cancelled", "request was cancelled during execution")
            errs = validate_value(raw_result, manifest["output_schema"])
            if errs:
                raise ToolExecutionError("output_schema_invalid", "output schema rejected: " + "; ".join(errs[:5]))
            blob = _canonical(raw_result)
            if len(blob) > manifest["resource_requirements"]["max_output_bytes"]:
                raise ToolExecutionError("output_limit", "tool output exceeds max_output_bytes")
            sanitized = sanitize_value(raw_result)
            result_digest = digest_obj(sanitized)
            self._finish_request(request_id, "completed", result_digest=result_digest)
            self._audit(event="tool_execution", request_id=request_id, tool_key=key,
                        manifest_digest=auth["manifest_digest"], request_digest=auth["request_digest"],
                        policy_decision="allow", approval_id=ctx.get("approval_id"), side_effect=side_effect,
                        project_id=ctx["project_id"], task_id=ctx.get("task_id"), workflow_id=ctx.get("workflow_id"),
                        agent_id=ctx["agent_id"], execution_environment=ctx["execution_environment"],
                        isolation_mode=auth["isolation"]["mode"],
                        simulated_isolation=auth["isolation"]["simulated_isolation"],
                        result_digest=result_digest, status="completed", failure_class=None,
                        budget_ref=ctx.get("budget_ref"))
            return {"ok": True, "request_id": request_id, "tool_key": key,
                    "manifest_digest": auth["manifest_digest"], "request_digest": auth["request_digest"],
                    "result": sanitized, "result_digest": result_digest,
                    "isolation": auth["isolation"],
                    "simulated_isolation": auth["isolation"]["simulated_isolation"]}
        except ToolBoundaryError as e:
            status = "denied" if isinstance(e, ToolPolicyDenied) else "failed"
            try:
                self._finish_request(request_id, status, failure_class=e.code,
                                     release_delegation=(not executor_started), create_if_missing=True)
            except Exception:
                pass
            self._audit(event="tool_execution", request_id=request_id, tool_key=key,
                        manifest_digest=(rec or {}).get("manifest_digest"),
                        policy_decision="deny" if isinstance(e, ToolPolicyDenied) else "error",
                        project_id=ctx.get("project_id"), task_id=ctx.get("task_id"), workflow_id=ctx.get("workflow_id"),
                        agent_id=ctx.get("agent_id"), execution_environment=ctx.get("execution_environment"),
                        side_effect=(rec or {}).get("manifest", {}).get("side_effect"),
                        status=status, failure_class=e.code, error=redact_text(e.message)[:300])
            raise
        except Exception:
            try:
                self._finish_request(request_id, "failed", failure_class="internal_error",
                                     release_delegation=(not executor_started), create_if_missing=True)
            except Exception:
                pass
            self._audit(event="tool_execution", request_id=request_id, tool_key=key,
                        status="failed", failure_class="internal_error")
            raise ToolExecutionError("internal_error", "tool boundary failed safely")

    def _finish_request(self, request_id, status, failure_class=None, result_digest=None,
                        release_delegation=False, create_if_missing=False):
        def tx(sec):
            rec = sec["requests"].get(request_id)
            if rec is None and not create_if_missing:
                rec = {}
                sec["requests"][request_id] = rec
            if rec is None:
                return
            if rec.get("terminal"):
                return
            if rec.get("delegation_reserved") and release_delegation and rec.get("delegation_id"):
                did = rec["delegation_id"]
                d = sec["delegations"].get(did)
                if d and int(d.get("calls_used", 0)) > 0:
                    d["calls_used"] = int(d["calls_used"]) - 1
                rec["delegation_reserved"] = False
            rec.update({"status": status, "finished_at": _now(), "failure_class": failure_class,
                        "result_digest": result_digest})
            if status in ("completed", "failed", "denied", "cancelled", "uncertain"):
                rec["terminal"] = True
        self._mutate(tx)

    def request_record(self, request_id):
        return copy.deepcopy(self._read_state()["requests"].get(request_id))

    def capabilities(self):
        return {"tool_registry": True, "tool_policy_boundary": True, "mcp_session_contract": True,
                "mcp_transport_execution": False, "os_sandbox": False, "container_isolation": False,
                "simulated_executor_requires_flag": True,
                "execution_state_authority": "JsonExecutionStore",
                "note": "deny-by-default policy/evidence boundary; real execution requires qualified isolated worker"}
