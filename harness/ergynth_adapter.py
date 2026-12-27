"""Versioned Aetherius ONE <- Ergynth AI engineering adapter (Stage 88).

Reuses Ergynth's existing `server/fullstack_ai.py` through a path/import boundary;
does not copy or depend on a running Ergynth service for standalone Aetherius operation.
Live generation requires an explicitly supplied Ergynth-compatible SQLite connection,
tenant and authorised provider credentials. Contract tests use a fake backend fixture
and must never be presented as genuine AI inference.
"""
from __future__ import annotations
import hashlib, json, os, sys, time
from pathlib import Path

SCHEMA = "aetherius.ai-engineering/v1"
ERGINTH_COMMIT = "ab5cfacba53d47f1a6a0576e5f2c5004a1d6c6c3987b8aa176601ff45eb342c8"


class EngineeringError(Exception):
    def __init__(self, message, code="engineering_error", details=None):
        super().__init__(message); self.code = code; self.details = details or {}


def _validate_files(files):
    if not isinstance(files, dict) or not files:
        raise EngineeringError("generation returned no files", "invalid_output")
    clean = {}
    for path, content in files.items():
        if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/") or "\\" in path:
            raise EngineeringError("unsafe generated path", "invalid_output", {"path": path})
        if not isinstance(content, str) or len(content) > 250000:
            raise EngineeringError("invalid generated file content", "invalid_output", {"path": path})
        clean[path] = content
    return clean


class ErgynthBackend:
    """Path-based adapter to the actual Ergynth server.fullstack_ai runtime."""
    def __init__(self, root=None, conn=None, tenant_id=None):
        self.root = Path(root or os.environ.get("ERGINTH_ROOT", "")).resolve() if (root or os.environ.get("ERGINTH_ROOT")) else None
        self.conn = conn; self.tenant_id = tenant_id

    def discover_capabilities(self):
        fs = self.root / "server" / "fullstack_ai.py" if self.root else None
        available = bool(fs and fs.is_file())
        digest = hashlib.sha256(fs.read_bytes()).hexdigest() if available else None
        return {"schema": SCHEMA, "backend": "ergynth.server.fullstack_ai",
                "reference_commit": ERGINTH_COMMIT, "ergynth_root": str(self.root) if self.root else None,
                "available": available, "module_sha256": digest,
                "operations": ["generate_project", "discover_capabilities"],
                "live_generation_requires": ["Ergynth-compatible SQLite connection", "tenant_id", "authorised provider credentials in Ergynth runtime"],
                "live_inference_qualified_here": False}

    def _load(self):
        info = self.discover_capabilities()
        if not info["available"]:
            raise EngineeringError("Ergynth source not available at configured root", "backend_unavailable", info)
        root = str(self.root)
        if root not in sys.path: sys.path.insert(0, root)
        try:
            import server.fullstack_ai as fullstack_ai  # type: ignore
        except Exception as exc:
            raise EngineeringError("Ergynth runtime import failed", "backend_unavailable", {"error": str(exc)[:300]}) from exc
        return fullstack_ai, info

    def generate_project(self, name, idea, *, model=None, max_repair_attempts=3, max_tokens=6000):
        fs, info = self._load()
        if self.conn is None or not self.tenant_id:
            raise EngineeringError("live generation requires Ergynth connection and tenant_id", "live_dependency_unavailable", info)
        try:
            result = fs.generate_fullstack_ai(self.conn, self.tenant_id, name, idea, model=model,
                                              max_repair_attempts=max_repair_attempts, max_tokens=max_tokens)
        except Exception as exc:
            raise EngineeringError("Ergynth generation failed", "generation_failed", {"error": str(exc)[:400]}) from exc
        return result


class CandidateStore:
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists(): self._save({"schema": "aetherius.ai-candidates/v1", "versions": [], "active": None, "provenance": []})
    def _save(self, data):
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
        os.chmod(tmp, 0o600); os.replace(tmp, self.path); os.chmod(self.path, 0o600)
    def _load(self): return json.loads(self.path.read_text())
    def add(self, files, provenance):
        d = self._load(); vid = "cand-" + hashlib.sha256((json.dumps(files, sort_keys=True) + str(time.time())).encode()).hexdigest()[:12]
        d["versions"].append({"id": vid, "files": files, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        d["provenance"].append({"version": vid, "provenance": provenance})
        self._save(d); return vid
    def promote(self, vid):
        d = self._load()
        if not any(v["id"] == vid for v in d["versions"]): raise EngineeringError("candidate not found", "not_found")
        d["active"] = vid; self._save(d); return vid
    def restore(self, vid):
        return self.promote(vid)
    def get(self, vid=None):
        d = self._load(); vid = vid or d.get("active")
        if not vid: raise EngineeringError("no active candidate", "not_found")
        v = next((x for x in d["versions"] if x["id"] == vid), None)
        if not v: raise EngineeringError("candidate not found", "not_found")
        return v
    def provenance(self, vid=None):
        d = self._load(); vid = vid or d.get("active")
        p = next((x for x in reversed(d["provenance"]) if x["version"] == vid), None)
        if p is None: raise EngineeringError("provenance not found", "not_found")
        return p["provenance"]


class EngineeringService:
    """Typed, authz-gated, budget-bounded engineering operations independent of provider."""
    MUTATING = {"generate_project", "modify_project", "generate_patch", "repair_candidate", "promote_candidate", "restore_version"}
    def __init__(self, backend, store_path, *, max_tokens_budget=6000, allow_additional_spend_gbp=0):
        self.backend = backend; self.store = CandidateStore(store_path)
        self.max_tokens_budget = int(max_tokens_budget); self.allow_additional_spend_gbp = allow_additional_spend_gbp
        self._tokens = {}; self._usage = 0

    def grant(self, token, capabilities):
        if not token or not capabilities: raise ValueError("token and capabilities required")
        self._tokens[token] = set(capabilities)

    def _auth(self, token, op):
        caps = self._tokens.get(token)
        if not caps: raise EngineeringError("unauthenticated", "unauthenticated")
        needed = op if op in self.MUTATING else "read"
        if needed not in caps and "admin" not in caps:
            raise EngineeringError("operation not permitted", "forbidden", {"operation": op})
        return caps

    def _budget(self, requested):
        if requested <= 0 or requested > self.max_tokens_budget or self._usage + requested > self.max_tokens_budget:
            raise EngineeringError("token budget refused", "budget_exceeded", {"requested": requested, "used": self._usage, "limit": self.max_tokens_budget})
        if self.allow_additional_spend_gbp != 0: raise EngineeringError("non-zero additional spend prohibited", "budget_exceeded")

    def dispatch(self, operation, token, params=None):
        params = params or {}
        if not isinstance(params, dict): raise EngineeringError("params must be object", "validation")
        caps = self._auth(token, operation)
        if operation == "discover_capabilities":
            return {"schema": SCHEMA, "backend": self.backend.discover_capabilities() if hasattr(self.backend, "discover_capabilities") else {"backend": type(self.backend).__name__}}
        if operation == "list_providers":
            if hasattr(self.backend, "list_providers"): return {"schema": SCHEMA, "providers": self.backend.list_providers()}
            raise EngineeringError("backend does not expose provider listing", "unsupported")
        if operation == "list_models": raise EngineeringError("model listing requires provider runtime binding", "live_dependency_unavailable")
        if operation == "select_model": raise EngineeringError("model selection requires provider runtime binding", "live_dependency_unavailable")
        if operation == "generate_project":
            self._budget(int(params.get("max_tokens", 0) or 0))
            if not params.get("name") or not params.get("idea"): raise EngineeringError("name and idea required", "validation")
            if not hasattr(self.backend, "generate_project"): raise EngineeringError("backend cannot generate", "unsupported")
            out = self.backend.generate_project(params["name"], params["idea"], model=params.get("model"),
                                                max_repair_attempts=min(int(params.get("max_repair_attempts", 3)), 3),
                                                max_tokens=int(params.get("max_tokens", 0)))
            files = _validate_files(out.get("files")); prov = out.get("provenance") or {}
            usage = (prov.get("usage_total") or {}).get("total_tokens", 0)
            if isinstance(usage, (int, float)): self._usage += int(usage)
            vid = self.store.add(files, prov)
            return {"schema": SCHEMA, "candidate_id": vid, "files": sorted(files), "execution": out.get("execution"), "provenance": prov}
        if operation == "inspect_project":
            v = self.store.get(params.get("version")); return {"schema": SCHEMA, "version": v["id"], "files": v["files"]}
        if operation in ("modify_project", "generate_patch", "repair_candidate", "validate_candidate", "execute_tests"):
            if operation in ("modify_project", "generate_patch", "repair_candidate"):
                raise EngineeringError("operation requires a live Ergynth modification runtime", "live_dependency_unavailable")
            v = self.store.get(params.get("version"))
            if operation == "validate_candidate":
                return {"schema": SCHEMA, "version": v["id"], "valid": True, "files": len(v["files"]), "note": "structural validation only; no live execution claimed"}
            raise EngineeringError("isolated execution backend unavailable", "live_dependency_unavailable")
        if operation == "promote_candidate":
            return {"schema": SCHEMA, "active": self.store.promote(params.get("candidate_id"))}
        if operation == "restore_version":
            return {"schema": SCHEMA, "active": self.store.restore(params.get("candidate_id"))}
        if operation == "retrieve_provenance":
            return {"schema": SCHEMA, "provenance": self.store.provenance(params.get("candidate_id"))}
        raise EngineeringError("unsupported operation", "unsupported", {"operation": operation})
