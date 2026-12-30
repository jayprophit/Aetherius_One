"""Universal capability and tool registry (Stage 66).

Tools declare capabilities, input schema, permissions, supported environments,
execution backend, resource requirements, security classification, result format
and evidence requirements.  Workers can discover eligible tools dynamically
instead of relying on a fixed hard-coded list.

This registry is metadata + lookup + permission gating; execution remains in the
existing authoritative executors/backends (no duplicate orchestration authority).
"""
from __future__ import annotations

import copy
import json
import time

SCHEMA = "aetherius.capability-registry/v1"
SECURITY_CLASSES = {"trusted_local", "untrusted_generated", "remote_isolated", "read_only_external"}
STATUSES = {"available", "implemented", "experimental", "requires_remote", "pending"}
UNAVAILABLE_STATUSES = {"pending", "requires_remote"}


class CapabilityError(ValueError):
    pass


ALLOWED_PERMISSION_RE = __import__("re").compile(r"^[a-z][a-z0-9_.-]{0,63}$")
FORBIDDEN_PERMISSIONS = {"*", "all", "unrestricted", "root", "superuser", "admin", "sudo", "capability.admin"}


class CapabilityRegistry:
    """Tool registry with authority-gated dynamic registration.

    A registry created without a registration authority cannot register tools.
    Trusted callers create their own opaque authority token and pass it to the
    constructor; untrusted workers only call discover/request, so they cannot add
    tools or escalate permissions.
    """
    def __init__(self, registration_authority=None):
        self._tools = {}
        self._audit = []
        self._registration_authority = registration_authority

    def _require_registration_authority(self, registrar):
        if self._registration_authority is None or registrar is not self._registration_authority:
            raise CapabilityError("unauthorised registry mutation: valid registration authority required")

    def register(self, descriptor: dict, registrar=None) -> dict:
        self._require_registration_authority(registrar)
        audit_entry = {"at": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
                       "tool": descriptor.get("name") if isinstance(descriptor, dict) else None,
                       "authorised": True}
        if not isinstance(descriptor, dict):
            raise CapabilityError("descriptor must be an object")
        required = ("name", "capabilities", "input_schema", "required_permissions",
                    "environments", "backend", "security_classification",
                    "result_format", "evidence_requirements", "status")
        missing = [k for k in required if k not in descriptor]
        if missing:
            raise CapabilityError(f"descriptor missing fields: {missing}")
        name = descriptor["name"]
        if not isinstance(name, str) or not name or name in self._tools:
            raise CapabilityError(f"invalid or duplicate tool name: {name!r}")
        if (not isinstance(descriptor["capabilities"], list) or not descriptor["capabilities"]
                or not all(isinstance(x, str) and x.strip() for x in descriptor["capabilities"])):
            raise CapabilityError("capabilities must be a non-empty string list")
        if not isinstance(descriptor["security_classification"], str) or descriptor["security_classification"] not in SECURITY_CLASSES:
            raise CapabilityError("invalid security_classification")
        if not isinstance(descriptor["status"], str) or descriptor["status"] not in STATUSES:
            raise CapabilityError("invalid status")
        if (not isinstance(descriptor["environments"], list) or not descriptor["environments"]
                or not all(isinstance(x, str) and x.strip() for x in descriptor["environments"])):
            raise CapabilityError("environments must be a non-empty string list")
        if not isinstance(descriptor["input_schema"], dict):
            raise CapabilityError("input_schema must be an object")
        perms = descriptor["required_permissions"]
        if (not isinstance(perms, list) or not isinstance(descriptor["evidence_requirements"], list)
                or not all(isinstance(x, str) and x.strip() for x in descriptor["evidence_requirements"])):
            raise CapabilityError("permissions and evidence_requirements must be lists of strings")
        if not all(isinstance(descriptor[k], str) and descriptor[k].strip() for k in ("backend", "result_format")):
            raise CapabilityError("backend and result_format must be nonempty strings")
        for perm in perms:
            if not isinstance(perm, str) or perm.lower() in FORBIDDEN_PERMISSIONS or not ALLOWED_PERMISSION_RE.fullmatch(perm):
                raise CapabilityError(f"invalid or privileged permission refused: {perm!r}")
        if descriptor.get("security_classification") == "untrusted_generated" and any(
                p in ("repository.write", "github.authorised", "ai.provider.authorised") for p in perms):
            raise CapabilityError("untrusted tool may not request repository/provider authority permissions")
        try:
            desc = json.loads(json.dumps(descriptor, allow_nan=False, sort_keys=True))
        except (TypeError, ValueError, UnicodeError) as exc:
            raise CapabilityError("descriptor must be finite JSON metadata") from exc
        desc.setdefault("resource_requirements", {})
        desc.setdefault("description", "")
        desc["registered_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._tools[name] = desc
        self._audit.append(audit_entry)
        return copy.deepcopy(desc)

    def unregister(self, name: str, registrar=None) -> None:
        self._require_registration_authority(registrar)
        if not isinstance(name, str) or name not in self._tools:
            raise CapabilityError(f"unknown tool: {name}")
        del self._tools[name]
        self._audit.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "tool": name, "authorised": True, "event": "unregistered"})

    def get(self, name: str) -> dict:
        if name not in self._tools:
            raise CapabilityError(f"unknown tool: {name}")
        return copy.deepcopy(self._tools[name])

    def discover(self, capability: str | None = None, environment: str | None = None,
                 permission: str | None = None, include_unavailable: bool = False) -> list:
        out = []
        for d in self._tools.values():
            if capability and capability not in d["capabilities"]:
                continue
            if environment and environment not in d["environments"] and "any" not in d["environments"]:
                continue
            if permission and permission not in d["required_permissions"]:
                continue
            if not include_unavailable and d["status"] in UNAVAILABLE_STATUSES:
                continue
            out.append(copy.deepcopy(d))
        return sorted(out, key=lambda x: x["name"])

    def request(self, name: str, environment: str, granted_permissions: list,
                untrusted: bool = False) -> dict:
        if not isinstance(name, str) or name not in self._tools:
            raise CapabilityError("tool is not registered")
        if (not isinstance(environment, str) or not environment
                or not isinstance(granted_permissions, list)
                or not all(isinstance(x, str) and ALLOWED_PERMISSION_RE.fullmatch(x)
                           and x.lower() not in FORBIDDEN_PERMISSIONS for x in granted_permissions)
                or type(untrusted) is not bool):
            raise CapabilityError("invalid environment, permission list or trust classification")
        d = self._tools[name]
        if d["status"] in UNAVAILABLE_STATUSES:
            raise CapabilityError(f"tool {name} status {d['status']} is not available")
        if environment not in d["environments"] and "any" not in d["environments"]:
            raise CapabilityError(
                f"tool {name} is not supported in environment {environment}; supported={d['environments']}"
            )
        missing = [p for p in d["required_permissions"] if p not in set(granted_permissions)]
        if missing:
            raise CapabilityError(f"tool {name} requires missing permissions {missing}")
        if untrusted and d["security_classification"] not in ("untrusted_generated", "remote_isolated", "read_only_external"):
            raise CapabilityError(
                f"untrusted worker cannot request {d['security_classification']} tool {name} on host"
            )
        self._audit.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "tool": name, "environment": environment,
                            "granted_permissions": sorted(granted_permissions), "untrusted": bool(untrusted)})
        return copy.deepcopy(d)

    def inventory(self) -> dict:
        tools = [copy.deepcopy(self._tools[k]) for k in sorted(self._tools)]
        status_counts = {}
        for t in tools:
            status_counts[t["status"]] = status_counts.get(t["status"], 0) + 1
        capabilities = sorted({c for t in tools for c in t["capabilities"]})
        return {"schema": SCHEMA, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "tool_count": len(tools), "status_counts": status_counts,
                "capabilities": capabilities, "tools": tools,
                "dynamic_registration_requires_authority": True,
                "registration_audit_entries": len(self._audit)}


def default_registry() -> CapabilityRegistry:
    """Registry descriptor inventory for currently implemented and planned capabilities.

    Statuses are conservative and explicit; infrastructure is not claimed available
    on a platform where it is not qualified.
    """
    token = object()
    r = CapabilityRegistry(registration_authority=token)
    def add(**kw):
        kw.setdefault("description", "")
        kw.setdefault("resource_requirements", {})
        r.register(kw, registrar=token)
    # Existing validated implementation tools.
    for name, caps in [
        ("list_dir", ["filesystem.list", "filesystem.traverse"]),
        ("read_file", ["filesystem.read", "filesystem.inspect"]),
        ("search_text", ["filesystem.search", "filesystem.regex"]),
        ("propose_patch", ["filesystem.patch.preview"]),
        ("apply_patch", ["filesystem.write", "filesystem.patch"]),
        ("write_file", ["filesystem.write", "filesystem.create"]),
    ]:
        add(name=name, capabilities=caps, input_schema={"type": "object"}, required_permissions=["inspect_repository"],
            environments=["isolated_worktree"], backend="implementation_executor.WorkspaceTools",
            security_classification="untrusted_generated", result_format="json",
            evidence_requirements=["atomic_executor_journal", "output_digest"], status="available")
    add(name="run_tests", capabilities=["testing.unittest", "testing.execute", "evidence.collect"],
        input_schema={"type": "object", "required": ["target"]}, required_permissions=["run_tests"],
        environments=["isolated_worktree"], backend="tools/live_implementation_cli.py:run-test",
        security_classification="untrusted_generated", result_format="json",
        evidence_requirements=["test_result_bound_to_workroot", "credential_stripped_env"], status="available")
    add(name="request_review", capabilities=["review.request", "evidence.collect"],
        input_schema={"type": "object", "required": ["summary"]}, required_permissions=["request_review"],
        environments=["any"], backend="harness.implementation_executor", security_classification="trusted_local",
        result_format="json", evidence_requirements=["independent_review_required"], status="available")
    # Filesystem extended tools.
    add(name="copy_path", capabilities=["filesystem.copy"], input_schema={"type": "object", "required": ["source", "destination"]},
        required_permissions=["filesystem.write"], environments=["isolated_worktree"],
        backend="harness.universal_filesystem", security_classification="untrusted_generated",
        result_format="json", evidence_requirements=["scope_check", "output_digest"], status="available")
    add(name="move_path", capabilities=["filesystem.move", "filesystem.rename"],
        input_schema={"type": "object", "required": ["source", "destination"]},
        required_permissions=["filesystem.write"], environments=["isolated_worktree"],
        backend="harness.universal_filesystem", security_classification="untrusted_generated",
        result_format="json", evidence_requirements=["scope_check", "output_digest"], status="available")
    add(name="delete_path", capabilities=["filesystem.delete"], input_schema={"type": "object", "required": ["path"]},
        required_permissions=["filesystem.delete"], environments=["isolated_worktree"],
        backend="harness.universal_filesystem", security_classification="untrusted_generated",
        result_format="json", evidence_requirements=["scope_check", "audit_record"], status="available")
    add(name="hash_file", capabilities=["filesystem.hash", "filesystem.inspect"],
        input_schema={"type": "object", "required": ["path"]}, required_permissions=["inspect_repository"],
        environments=["isolated_worktree"], backend="harness.universal_filesystem",
        security_classification="read_only_external", result_format="json",
        evidence_requirements=["sha256"], status="available")
    add(name="glob_search", capabilities=["filesystem.glob", "filesystem.traverse", "filesystem.search"],
        input_schema={"type": "object", "required": ["pattern"]}, required_permissions=["inspect_repository"],
        environments=["isolated_worktree"], backend="harness.universal_filesystem",
        security_classification="read_only_external", result_format="json",
        evidence_requirements=["scope_check"], status="available")
    add(name="archive_create", capabilities=["filesystem.archive.create"], input_schema={"type": "object", "required": ["paths", "archive"]},
        required_permissions=["filesystem.write"], environments=["isolated_worktree"],
        backend="harness.universal_filesystem", security_classification="untrusted_generated",
        result_format="json", evidence_requirements=["scope_check", "output_digest"], status="available")
    add(name="archive_extract", capabilities=["filesystem.archive.extract"], input_schema={"type": "object", "required": ["archive", "destination"]},
        required_permissions=["filesystem.write"], environments=["isolated_worktree"],
        backend="harness.universal_filesystem", security_classification="untrusted_generated",
        result_format="json", evidence_requirements=["zip_slip_checks", "scope_check"], status="available")
    add(name="run_terminal_command", capabilities=["terminal.exec", "process.execute", "shell"],
        input_schema={"type": "object", "required": ["command"]}, required_permissions=["terminal.execute"],
        environments=["isolated_remote_or_posix_host"], backend="harness.command_executor",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["stdout_stderr_digest", "exit_code", "timeout_policy"],
        resource_requirements={"timeout_seconds": 60, "max_output_bytes": 200000},
        status="available")
    add(name="start_background_process", capabilities=["terminal.background", "process.manage"],
        input_schema={"type": "object", "required": ["command"]}, required_permissions=["terminal.execute"],
        environments=["isolated_remote_or_posix_host"], backend="harness.command_executor",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["process_id", "signal_policy"], status="available")
    add(name="remote_terminal_isolated", capabilities=["terminal.remote", "process.execute", "filesystem.remote", "artifact.retrieval"],
        input_schema={"type": "object", "required": ["command"]}, required_permissions=["terminal.execute"],
        environments=["github_actions_isolated_container"], backend="extensions/remote_terminal.ts + .github/workflows/remote-terminal.yml",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["run_id", "artifact_id", "container_network_none", "credentials_absent"],
        resource_requirements={"timeout_seconds_max": 120, "cpus": 1, "memory_mb": 512, "pids_limit": 128},
        status="available")
    add(name="browser_webkit_control", capabilities=["browser.navigate", "browser.dom", "browser.accessibility", "browser.click", "browser.type", "browser.forms", "browser.screenshot", "browser.pagination"],
        input_schema={"type": "object"}, required_permissions=["browser.control"],
        environments=["pi_app_browser"], backend="Pi app WebKit browser tools (controlled fixture qualified)",
        security_classification="read_only_external", result_format="json",
        evidence_requirements=["action_log", "snapshot_evidence", "screenshot_capture"],
        status="available")
    add(name="browser_http_paginate", capabilities=["browser.fetch", "pagination.http", "web.research"],
        input_schema={"type": "object", "required": ["source"]}, required_permissions=["network.read"],
        environments=["any"], backend="harness.http_pagination", security_classification="read_only_external",
        result_format="json", evidence_requirements=["completion_condition", "record_ids", "provenance"],
        resource_requirements={"max_pages": 100, "max_records": 5000}, status="available")
    add(name="browser_automation", capabilities=["browser.automation", "computer.browser"],
        input_schema={"type": "object"}, required_permissions=["browser.control"],
        environments=["isolated_remote_browser"], backend="remote Playwright/browser-use adapter (not configured on iOS)",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["screenshot", "dom_or_accessibility_snapshot", "action_log"], status="requires_remote")
    add(name="computer_use", capabilities=["computer.use", "input.mouse", "input.keyboard", "screen.capture"],
        input_schema={"type": "object"}, required_permissions=["computer.control"],
        environments=["authorised_remote_desktop_or_mobile"], backend="native/remote computer-use adapter (pending qualification)",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["screen_capture", "action_log"], status="requires_remote")
    add(name="git_operations", capabilities=["git.clone", "git.commit", "git.branch", "git.merge", "git.worktree"],
        input_schema={"type": "object"}, required_permissions=["repository.write"],
        environments=["any"], backend="git smart HTTP / GitHub API adapters",
        security_classification="trusted_local", result_format="json",
        evidence_requirements=["commit_sha", "remote_verification"], status="available")
    add(name="github_operations", capabilities=["github.repos", "github.issues", "github.pull_requests", "github.actions", "github.releases"],
        input_schema={"type": "object"}, required_permissions=["github.authorised"],
        environments=["any"], backend="GitHub REST API adapters", security_classification="trusted_local",
        result_format="json", evidence_requirements=["api_operation_receipt"], status="available")
    add(name="provider_inference", capabilities=["ai.chat", "ai.discovery", "ai.usage", "ai.concurrent"],
        input_schema={"type": "object"}, required_permissions=["ai.provider.authorised"],
        environments=["any"], backend="OpenCode Go (primary), OpenRouter free (optional)",
        security_classification="trusted_local", result_format="json",
        evidence_requirements=["provider_receipt", "usage_meter"], status="available")
    add(name="delegation", capabilities=["orchestration.delegate", "orchestration.integrate"],
        input_schema={"type": "object"}, required_permissions=["orchestration.lead"],
        environments=["any"], backend="harness.delegation", security_classification="trusted_local",
        result_format="json", evidence_requirements=["child_digests", "parent_integration", "depth_limit"],
        status="available")
    add(name="mcp_tools", capabilities=["mcp.discover", "mcp.invoke"], input_schema={"type": "object"},
        required_permissions=["mcp.authorised"], environments=["any"], backend="harness.mcp / app MCP bridge",
        security_classification="read_only_external", result_format="json",
        evidence_requirements=["server_permission", "tool_result"], status="available")
    add(name="distributed_lease", capabilities=["distributed.lease", "distributed.heartbeat", "distributed.fencing"],
        input_schema={"type": "object"}, required_permissions=["distributed.coordinate"],
        environments=["multi_host_authoritative_store"], backend="AgentBridge/ProgrammeControlStore extension (pending multi-host qualification)",
        security_classification="remote_isolated", result_format="json",
        evidence_requirements=["multi_host_test"], status="pending")
    # Built-in catalogue is frozen after registration; dynamic registries
    # require a separate trusted caller-owned authority. This is a local
    # object boundary, not protection against arbitrary in-process Python.
    r._registration_authority = None
    return r
