"""Agent Bridge integration slice: MCP client + tool boundary + skill clearance + ledger + audit.

This module is the candidate unified offline execution pipeline. It reuses existing
MCPHttpClient (injected transport only), ToolRegistry/ToolBoundary (state in the single
JsonExecutionStore document), skills.scan_skill, BudgetService (optional) and AuditChain.
No live network transport, live provider or external MCP server is started.
"""
import copy
import hashlib
import json
import os
import time
import uuid

from . import mcp, skills
from .audit_chain import AuditChain
from .budgets import BudgetService
from .mcp_client import MCPClientError, MCPHttpClient
from .tool_boundary import (
    MCPSession, ToolBoundary, ToolBoundaryError, ToolPolicyDenied, ToolProtocolError,
    ToolRegistry, ToolIsolationError, digest_obj, manifest_from_mcp_tool, redact_text,
)

CONTRACT_VERSION = "agent-bridge-tool-execution/v1"
SKILL_POLICY_VERSION = "round26-skill-policy-1"
SCANNER_VERSION = "skill-security-static/2"
SKILL_MAX_FILES = getattr(skills, "MAX_SCAN_FILES", 200)
SKILL_MAX_FILE_BYTES = getattr(skills, "MAX_FILE_BYTES", 500_000)
SKILL_MAX_TOTAL_BYTES = getattr(skills, "MAX_TOTAL_BYTES", 2_000_000)
_SKILL_SKIP_DIRS = getattr(skills, "_SKIP_DIRS", {".git", "node_modules", "__pycache__", ".venv", "venv"})
_SKILL_SKIP_EXT = (".png", ".jpg", ".jpeg", ".gif", ".zip", ".pdf", ".woff", ".woff2", ".ttf", ".ico")


class IntegrationError(Exception):
    pass


class SkillClearanceError(IntegrationError):
    pass


class SkillClearance:
    """Immutable skill snapshot + static scan clearance (NOT proof of safety)."""
    @staticmethod
    def snapshot(folder):
        if os.path.islink(folder):
            raise SkillClearanceError("symlinked skill folder refused")
        if not os.path.isdir(folder):
            raise SkillClearanceError("skill folder not found")
        entries = []
        total = 0
        files = 0
        for root, dirs, names in os.walk(folder, followlinks=False):
            dirs.sort(); names.sort()
            keep = []
            for d in dirs:
                if d in _SKILL_SKIP_DIRS:
                    continue
                p = os.path.join(root, d)
                if os.path.islink(p):
                    raise SkillClearanceError("symlink inside skill refused")
                keep.append(d)
            dirs[:] = keep
            for name in names:
                p = os.path.join(root, name)
                rel = os.path.relpath(p, folder).replace(os.sep, "/")
                if os.path.islink(p):
                    raise SkillClearanceError("symlink inside skill refused: %s" % rel)
                if name.lower().endswith(_SKILL_SKIP_EXT):
                    continue
                files += 1
                if files > SKILL_MAX_FILES:
                    raise SkillClearanceError("skill scan incomplete: file cap exceeded")
                try:
                    st = os.lstat(p)
                    if not os.path.isfile(p):
                        continue
                    if st.st_size > SKILL_MAX_FILE_BYTES:
                        raise SkillClearanceError("skill scan incomplete: per-file size cap exceeded")
                    total += st.st_size
                    if total > SKILL_MAX_TOTAL_BYTES:
                        raise SkillClearanceError("skill scan incomplete: total size cap exceeded")
                    with open(p, "rb") as fh:
                        data = fh.read()
                except OSError as e:
                    raise SkillClearanceError("skill read failed: %s" % type(e).__name__)
                entries.append((rel, len(data), hashlib.sha256(data).hexdigest()))
        h = hashlib.sha256()
        for rel, size, digest in entries:
            h.update(rel.encode("utf-8")); h.update(b"\0")
            h.update(str(size).encode("ascii")); h.update(b"\0")
            h.update(digest.encode("ascii")); h.update(b"\n")
        return {"schema": "skill-content-snapshot/v1", "content_digest": "sha256:" + h.hexdigest(),
                "files": files, "bytes": total}

    @classmethod
    def scan(cls, folder, skill_id, version, policy_version=SKILL_POLICY_VERSION):
        snap = cls.snapshot(folder)
        result = skills.scan_skill(folder)
        if not isinstance(result, dict) or result.get("scanner") != SCANNER_VERSION:
            raise SkillClearanceError("unexpected skill scanner version")
        if result.get("truncated"):
            raise SkillClearanceError("skill scan incomplete: scanner truncated")
        if result.get("blocked"):
            raise SkillClearanceError("skill scan blocked: " + ",".join(sorted({f.get("kind", "unknown") for f in result.get("findings", []) if f.get("severity") in ("critical", "high")})))
        rec = {
            "schema": "skill-clearance/v1", "skill_id": skill_id, "version": version,
            "content_digest": snap["content_digest"], "scanner": SCANNER_VERSION,
            "policy_version": policy_version, "findings_count": len(result.get("findings") or []),
            "status": "scanned_not_safety_proof", "issued_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        rec["clearance_digest"] = digest_obj(rec)
        return rec

    @classmethod
    def verify(cls, clearance, folder):
        if not isinstance(clearance, dict) or clearance.get("schema") != "skill-clearance/v1":
            raise SkillClearanceError("invalid skill clearance object")
        body = {k: v for k, v in clearance.items() if k != "clearance_digest"}
        if digest_obj(body) != clearance.get("clearance_digest"):
            raise SkillClearanceError("skill clearance digest mismatch")
        if clearance.get("scanner") != SCANNER_VERSION or clearance.get("policy_version") != SKILL_POLICY_VERSION:
            raise SkillClearanceError("skill clearance scanner/policy version mismatch")
        snap = cls.snapshot(folder)
        if snap["content_digest"] != clearance.get("content_digest"):
            raise SkillClearanceError("skill content changed after scan")
        result = skills.scan_skill(folder)
        if result.get("truncated") or result.get("blocked") or result.get("scanner") != SCANNER_VERSION:
            raise SkillClearanceError("skill rescan failed/incomplete/blocked")
        return True


class AuthoritativeToolExecutor:
    """One offline integration pipeline for MCP discovery and authorised execution.

    Flow: MCP client discovery -> MCPSession validation -> ToolRegistry manifest binding ->
    optional SkillClearance -> optional BudgetService reservation -> ToolBoundary policy/
    approval/isolation -> injected MCP transport call -> result validation/redaction ->
    exactly-once local request state -> optional conservative budget settlement -> audit chain.
    """
    def __init__(self, root, server_id, provider, version="1.0.0", transport=None,
                 endpoint="https://mcp.example.invalid/mcp", project_ids=None,
                 registry=None, boundary=None, allow_simulated=False, budget=None,
                 audit=None, default_permissions=None, default_side_effect="read_only"):
        self.root = os.path.abspath(root)
        self.server_id = server_id
        self.provider = provider
        self.version = version
        self.project_ids = list(project_ids or ["PROJ-PI-AGENT"])
        self.registry = registry or ToolRegistry(self.root)
        self.boundary = boundary or ToolBoundary(self.root, registry=self.registry,
                                                 allow_simulated=allow_simulated)
        self.audit = audit or AuditChain(self.root)
        self.client = MCPHttpClient(endpoint, transport=transport)
        self.session = MCPSession(server_id)
        self.budget = budget
        self.default_permissions = list(default_permissions or ["read_file"])
        self.default_side_effect = default_side_effect
        self.tools = {}
        self.catalog_digest = None

    def discover(self, permissions=None, side_effect=None, extra_manifest=None):
        init = self.client.initialize()
        if not isinstance(init, dict):
            raise IntegrationError("MCP initialize returned malformed result")
        version = init.get("protocolVersion")
        self.session.negotiate(version, {"tools": {}})
        raw = self.client.tools_list_raw()
        try:
            catalog = self.session.accept_tool_list(raw)
        except ToolProtocolError as e:
            self.audit.append("mcp_discovery_rejected", server_id=self.server_id, error=str(e)[:200])
            raise IntegrationError(str(e))
        descs = self.client.tools_list()
        raws = {t.get("name"): t for t in raw if isinstance(t, dict)}
        tools = []
        for desc in descs:
            name = desc["name"]
            raw_tool = raws[name]
            manifest = manifest_from_mcp_tool(
                raw_tool, self.server_id, self.provider, self.version,
                permissions=list(permissions or self.default_permissions),
                side_effect=side_effect or self.default_side_effect,
                supported_environments=["simulated", "github-actions-container"],
                allowed_projects=self.project_ids,
                **(extra_manifest or {}),
            )
            reg = self.registry.register(manifest, actor="mcp-discovery")
            if reg["tool"].get("state") != "active":
                raise ToolPolicyDenied("MCP tool definition requires owner review: %s" % name)
            self.tools[name] = reg["tool"]["key"]
            tools.append({"name": name, "key": reg["tool"]["key"], "digest": reg["digest"]})
        self.catalog_digest = catalog["digest"]
        self.audit.append("mcp_tools_discovered", server_id=self.server_id,
                          catalog_digest=self.catalog_digest, tool_count=len(tools),
                          contract_version=CONTRACT_VERSION)
        return {"server_id": self.server_id, "catalog_digest": self.catalog_digest, "tools": tools}

    def _refresh(self):
        if not self.tools:
            raise ToolPolicyDenied("MCP tools have not been discovered")
        raw = self.client.tools_list_raw()
        try:
            catalog = self.session.accept_tool_list(raw)
        except ToolProtocolError as e:
            self._mark_changed_definitions(raw)
            self.audit.append("mcp_tool_list_changed", server_id=self.server_id, error=str(e)[:200])
            raise
        if catalog["digest"] != self.catalog_digest:
            raise ToolProtocolError("MCP tool catalog changed after discovery")
        for t in raw:
            name = t.get("name") if isinstance(t, dict) else None
            if name not in self.tools:
                raise ToolProtocolError("unregistered MCP tool appeared after discovery")
            rec = self.registry.get(self.tools[name])
            if rec["manifest"].get("provenance_digest") != digest_obj(t):
                # Register the changed definition so it becomes pending_review, never auto-active.
                try:
                    manifest = manifest_from_mcp_tool(
                        t, self.server_id, self.provider, self.version,
                        permissions=rec["manifest"].get("permissions", ["read_file"]),
                        side_effect=rec["manifest"].get("side_effect", "read_only"),
                        supported_environments=["simulated", "github-actions-container"],
                        allowed_projects=self.project_ids)
                    self.registry.register(manifest, actor="mcp-discovery")
                except Exception:
                    pass
                self.audit.append("mcp_tool_definition_changed", server_id=self.server_id,
                                  tool=name, failure_class="definition_changed")
                raise ToolProtocolError("MCP tool definition changed after registration: %s" % name)

    def _mark_changed_definitions(self, raw):
        for t in raw:
            if not isinstance(t, dict) or t.get("name") not in self.tools:
                continue
            try:
                rec = self.registry.get(self.tools[t["name"]], require_active=False)
                if rec["manifest"].get("provenance_digest") != digest_obj(t):
                    manifest = manifest_from_mcp_tool(
                        t, self.server_id, self.provider, self.version,
                        permissions=rec["manifest"].get("permissions", ["read_file"]),
                        side_effect=rec["manifest"].get("side_effect", "read_only"),
                        supported_environments=["simulated", "github-actions-container"],
                        allowed_projects=self.project_ids)
                    self.registry.register(manifest, actor="mcp-discovery")
            except Exception:
                continue

    def execute(self, name, arguments, context, request_id=None, approval_id=None, skill_folder=None):
        self._refresh()
        key = self.tools.get(name)
        if not key:
            raise ToolPolicyDenied("MCP tool not registered: %s" % name)
        reqid = request_id or ("bridge-" + uuid.uuid4().hex[:16])
        ctx = copy.deepcopy(context)
        ctx["contract_version"] = CONTRACT_VERSION
        clearance = None; canonical_folder = None
        if skill_folder:
            canonical_folder = os.path.realpath(skill_folder)
            clearance = SkillClearance.scan(canonical_folder, name, self.version)
            ctx["skill_clearance_digest"] = clearance["clearance_digest"]
        budget_rid = None
        if self.budget is not None:
            est = ctx.get("budget_estimate")
            if est is not None:
                if isinstance(est, bool) or not isinstance(est, int) or est <= 0:
                    raise ToolPolicyDenied("budget_estimate must be positive integer")
                try:
                    budget_rid = self.budget.reserve(ctx["agent_id"], ctx.get("task_id"),
                                                     ctx["project_id"], est, request_id=reqid)
                    ctx["budget_ref"] = budget_rid
                except Exception as e:
                    self.audit.append("tool_execution_budget_denied", request_id=reqid,
                                      tool=name, server_id=self.server_id,
                                      failure_class="budget_denied")
                    raise ToolBoundaryError("budget_denied", "budget reservation refused: %s" % redact_text(str(e))[:200])

        def transport_call(args, c):
            if clearance is not None:
                SkillClearance.verify(clearance, canonical_folder)
            self._refresh()
            result = self.client.call_tool_transport(name, args)
            if clearance is not None:
                SkillClearance.verify(clearance, canonical_folder)
            return result

        try:
            result = self.boundary.execute(key, arguments, ctx, transport_call,
                                           request_id=reqid, approval_id=approval_id)
        except ToolBoundaryError as e:
            if budget_rid:
                try:
                    if isinstance(e, (ToolPolicyDenied, ToolIsolationError)) or e.code in ("cancelled", "duplicate_request"):
                        self.budget.release_unused(budget_rid, "tool denied before external dispatch")
                    else:
                        self.budget.reconcile(budget_rid, actual_tokens=None, request_id=reqid)
                except Exception:
                    pass
            self.audit.append("tool_execution_denied", request_id=reqid, tool=name,
                              server_id=self.server_id, failure_class=e.code,
                              project_id=ctx.get("project_id"), task_id=ctx.get("task_id"))
            raise
        if budget_rid:
            # Conservative settlement: tool call token usage is not measured here.
            self.budget.reconcile(budget_rid, actual_tokens=None, request_id=reqid)
        out = dict(result)
        out["contract_version"] = CONTRACT_VERSION
        out["server_id"] = self.server_id
        out["skill_clearance_digest"] = clearance["clearance_digest"] if clearance else None
        out["budget_reservation"] = budget_rid
        self.audit.append("tool_execution_completed", request_id=reqid, tool=name,
                          server_id=self.server_id, manifest_digest=out.get("manifest_digest"),
                          request_digest=out.get("request_digest"),
                          result_digest=out.get("result_digest"),
                          project_id=ctx.get("project_id"), task_id=ctx.get("task_id"),
                          simulated=out.get("simulated_isolation"),
                          contract_version=CONTRACT_VERSION)
        return out

    def capabilities(self):
        return {"mcp_client_integrated_with_boundary": True,
                "live_mcp_transport": False, "live_provider": False,
                "execution_state_authority": "JsonExecutionStore",
                "audit_integrity": "local-hash-chain-only-not-signed-not-externally-anchored",
                "os_sandbox": False, "contract_version": CONTRACT_VERSION}
