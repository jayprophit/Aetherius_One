"""Safe plugin / MCP tool manifest registry (no execution).

This module closes the smallest safe slice of the plugin/MCP gap: a versioned manifest contract,
strict permission validation (no unrestricted/all permissions, no embedded secrets), a durable
registry with idempotent registration and disable state. It never launches a plugin, process or
network transport; execution requires a separately sandboxed runtime and owner approval.
"""
import hashlib
import json
import os
import re
import time

from .store import JsonStore

PLUGIN_SCHEMA = "plugin-manifest/v1"
DOC = "plugins"
ALLOWED_TRANSPORTS = {"builtin", "mcp-stdio", "mcp-http"}
ALLOWED_PERMISSIONS = {
    "read_file", "write_file", "run_tests", "network", "model_call", "send_message",
    "git_commit_local", "none",
}
FORBIDDEN_PERMISSIONS = {"*", "all", "unrestricted", "root", "shell", "spend_money", "change_policy"}
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_TOOL_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_.-]{0,63}$")
_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|BEGIN [A-Z ]*PRIVATE KEY)")

class PluginError(Exception):
    pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")

def validate_manifest(manifest):
    reasons = []
    if not isinstance(manifest, dict):
        return {"ok": False, "reasons": ["manifest must be an object"]}
    allowed_keys = {"schema", "name", "version", "description", "transport", "entrypoint",
                    "permissions", "tools", "sandbox_required", "license", "source_url"}
    extra = set(manifest) - allowed_keys
    if extra:
        reasons.append("unknown manifest fields: %s" % sorted(extra))
    if manifest.get("schema") != PLUGIN_SCHEMA:
        reasons.append("invalid plugin schema")
    name = manifest.get("name")
    if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
        reasons.append("invalid plugin name")
    version = manifest.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(\.[0-9]+){1,2}([-+][A-Za-z0-9.-]+)?", version):
        reasons.append("version must be semantic-like x.y or x.y.z")
    if not isinstance(manifest.get("description"), str) or not manifest.get("description", "").strip():
        reasons.append("description required")
    if manifest.get("transport") not in ALLOWED_TRANSPORTS:
        reasons.append("unsupported transport")
    entry = manifest.get("entrypoint")
    if entry is not None:
        if not isinstance(entry, str) or not entry or os.path.isabs(entry) or ".." in entry.split("/") or "\\" in entry:
            reasons.append("entrypoint must be a safe relative path")
    if manifest.get("transport") == "mcp-stdio" and not entry:
        reasons.append("mcp-stdio requires a relative entrypoint")
    if not isinstance(manifest.get("sandbox_required"), bool):
        reasons.append("sandbox_required must be boolean")
    perms = manifest.get("permissions")
    if not isinstance(perms, list) or any(not isinstance(p, str) for p in perms):
        reasons.append("permissions must be a list of strings")
    else:
        for p in perms:
            if p in FORBIDDEN_PERMISSIONS or p not in ALLOWED_PERMISSIONS:
                reasons.append("permission refused: %s" % p)
        if "none" in perms and len(perms) > 1:
            reasons.append("permission 'none' cannot be combined with other permissions")
    tools = manifest.get("tools")
    if not isinstance(tools, list) or not tools:
        reasons.append("at least one tool descriptor required")
    else:
        seen = set()
        for t in tools:
            if not isinstance(t, dict):
                reasons.append("tool descriptor must be an object"); continue
            if set(t) - {"name", "description", "input_schema"}:
                reasons.append("unknown tool descriptor fields")
            tn = t.get("name")
            if not isinstance(tn, str) or not _TOOL_RE.fullmatch(tn):
                reasons.append("invalid tool name")
            elif tn in seen:
                reasons.append("duplicate tool name: %s" % tn)
            else:
                seen.add(tn)
            if not isinstance(t.get("description"), str) or not t.get("description", "").strip():
                reasons.append("tool description required")
            if not isinstance(t.get("input_schema"), dict):
                reasons.append("tool input_schema must be an object")
    if "secrets" in manifest or "credentials" in manifest or "env" in manifest:
        reasons.append("manifest must not embed secrets/env")
    try:
        blob = _canonical(manifest)
    except Exception:
        reasons.append("manifest not JSON serialisable")
    else:
        if len(blob) > 200_000:
            reasons.append("manifest exceeds maximum size")
        if _SECRET_RE.search(blob.decode("utf-8", "replace")):
            reasons.append("credential-like material rejected")
    return {"ok": not reasons, "reasons": reasons, "manifest_digest": "sha256:" + hashlib.sha256(_canonical(manifest)).hexdigest() if isinstance(manifest, dict) else None}

class PluginRegistry:
    """Durable registry of validated manifests; registration never executes plugin code."""
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.store = JsonStore(root)
        self._d = self.store.read(DOC, {"schema": "plugins/v1", "items": {}, "keys": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != "plugins/v1":
            self._d = {"schema": "plugins/v1", "items": {}, "keys": {}}

    def _reload(self):
        d = self.store.read(DOC, {"schema": "plugins/v1", "items": {}, "keys": {}})
        self._d = d if isinstance(d, dict) and d.get("schema") == "plugins/v1" else {"schema": "plugins/v1", "items": {}, "keys": {}}

    def register(self, manifest, actor="owner"):
        v = validate_manifest(manifest)
        if not v["ok"]:
            raise PluginError("invalid plugin manifest: " + "; ".join(v["reasons"]))
        key = "%s@%s" % (manifest["name"], manifest["version"])
        lock = self.store.lock(DOC, timeout=10.0)
        try:
            self._reload()
            if key in self._d["items"]:
                return {"plugin": self._d["items"][key], "idempotent": True, "digest": v["manifest_digest"]}
            rec = dict(manifest)
            rec.update({"key": key, "manifest_digest": v["manifest_digest"], "state": "registered",
                        "registered_at": _now(), "registered_by": actor})
            self._d["items"][key] = rec
            self._d["keys"][key] = key
            self.store.write(DOC, self._d)
            return {"plugin": rec, "idempotent": False, "digest": v["manifest_digest"]}
        finally:
            self.store.unlock(lock)

    def get(self, key):
        self._reload()
        rec = self._d["items"].get(key)
        if not rec:
            raise PluginError("no such plugin: %s" % key)
        return rec

    def list(self, state=None):
        self._reload()
        rows = sorted(self._d["items"].values(), key=lambda x: x["key"])
        return [r for r in rows if state is None or r.get("state") == state]

    def disable(self, key, actor="owner", reason=""):
        lock = self.store.lock(DOC, timeout=10.0)
        try:
            self._reload()
            rec = self._d["items"].get(key)
            if not rec:
                raise PluginError("no such plugin: %s" % key)
            rec["state"] = "disabled"
            rec["disabled_at"] = _now()
            rec["disabled_by"] = actor
            rec["disabled_reason"] = str(reason)[:200]
            self.store.write(DOC, self._d)
            return rec
        finally:
            self.store.unlock(lock)

def capabilities():
    return {"plugin_registry": True, "plugin_execution": False, "mcp_client": False,
            "mcp_server": False, "note": "safe manifest registry only; execution requires separately sandboxed runtime"}
