"""Round 22 logical workspace confinement for trusted in-process operations.

This is *logical path confinement* (canonical realpath containment, traversal/absolute-path
rejection, symlink-escape checks, protected-file exclusions and per-project workspace roots).
It is NOT an operating-system sandbox: Python executes in-process and the iPad runtime has no
process isolation or container. Genuine isolated execution remains a Round 23 worker requirement;
unsupported isolation requests fail closed via ``require_isolated_worker``.
"""
import json
import os
import re
import shutil
import time

class WorkspaceError(Exception):
    pass

class WorkspaceDenied(WorkspaceError):
    pass

class IsolationUnavailable(WorkspaceError):
    pass

# Protected / excluded names (credentials, VCS, caches, local harness state).
PROTECTED_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".harness-state",
                  ".work", ".work-demo", "dist", "attachments", ".mypy_cache"}
SENSITIVE_NAME = re.compile(
    r"(^\.env|\.env\.|\.key$|\.pem$|\.p12$|\.pfx$|\.a1bk$|\.sqlite$|\.db$|^credentials|^secrets?$|^id_rsa|^token|\.log$|\.jsonl$)",
    re.I)

def is_protected(rel):
    """True if any path component is a protected directory or sensitive filename."""
    if not isinstance(rel, str) or not rel:
        return True
    parts = rel.replace("\\", "/").split("/")
    for part in parts:
        if not part or part == ".":
            continue
        if part in PROTECTED_DIRS:
            return True
        if SENSITIVE_NAME.search(part):
            return True
    return False

def ignore_protected(dirname, names):
    """shutil.copytree ignore callback: never copy credentials, VCS or caches into staging."""
    out = []
    for n in names:
        if n in PROTECTED_DIRS or SENSITIVE_NAME.search(n):
            out.append(n)
    return out

def _clean_rel(rel, allow_protected=False):
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        raise WorkspaceDenied("invalid relative path")
    if os.path.isabs(rel) or rel.startswith("~"):
        raise WorkspaceDenied("absolute paths are not permitted: %s" % rel)
    if "\\" in rel:
        raise WorkspaceDenied("backslash path separators are not permitted: %s" % rel)
    parts = rel.replace("\\", "/").split("/")
    norm = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise WorkspaceDenied("path traversal rejected: %s" % rel)
        norm.append(part)
    if not norm:
        return "."
    clean = "/".join(norm)
    if not allow_protected and is_protected(clean):
        raise WorkspaceDenied("protected/credential path rejected: %s" % rel)
    return clean

class Workspace:
    """A single canonical workspace root with containment checks for all operations."""
    def __init__(self, root, project_id=None, revision=None, create=False):
        if not isinstance(root, (str, bytes, os.PathLike)) or not str(root):
            raise WorkspaceDenied("workspace root required")
        raw = os.path.abspath(os.fspath(root))
        if os.path.islink(raw):
            raise WorkspaceDenied("workspace root must not be a symlink")
        if create:
            os.makedirs(raw, exist_ok=True)
        if not os.path.isdir(raw):
            raise WorkspaceDenied("workspace root is not a directory: %s" % root)
        self.root = os.path.realpath(raw)
        if os.path.islink(self.root):
            raise WorkspaceDenied("workspace root resolves through a symlink")
        self.project_id = project_id
        self.revision = revision
        self.created_at = time.time()

    def _within(self, real):
        return real == self.root or real.startswith(self.root + os.sep)

    def assert_contained(self, path):
        real = os.path.realpath(os.fspath(path))
        if not self._within(real):
            raise WorkspaceDenied("path escapes the authorised workspace: %s" % path)
        return real

    def resolve(self, rel, write=False, must_exist=False, allow_protected=False):
        clean = _clean_rel(rel, allow_protected=allow_protected)
        candidate = os.path.abspath(os.path.join(self.root, clean))
        if not self._within(candidate) and not self._within(os.path.realpath(candidate)):
            raise WorkspaceDenied("path escapes the authorised workspace: %s" % rel)
        real = os.path.realpath(candidate)
        if not self._within(real):
            raise WorkspaceDenied("path escapes the authorised workspace (symlink or traversal): %s" % rel)
        if must_exist and not os.path.exists(real):
            raise WorkspaceDenied("path does not exist in workspace: %s" % rel)
        return real

    def relative(self, path):
        real = self.assert_contained(path)
        rel = os.path.relpath(real, self.root).replace(os.sep, "/")
        if rel.startswith("..") or os.path.isabs(rel):
            raise WorkspaceDenied("path escapes the authorised workspace: %s" % path)
        return rel

    def bind_revision(self, revision):
        self.revision = revision
        return self

    def check_revision(self, current_revision):
        if self.revision is not None and current_revision != self.revision:
            raise WorkspaceDenied("workspace revision mismatch: bound %s, current %s" % (self.revision, current_revision))
        return True

    def ensure_subdir(self, rel):
        real = self.resolve(rel, write=True, allow_protected=True)
        os.makedirs(real, exist_ok=True)
        return real

    def cleanup(self, rel="staging"):
        clean = _clean_rel(rel, allow_protected=True)
        if clean == ".":
            raise WorkspaceDenied("refusing to remove the workspace root")
        real = self.resolve(rel, write=True, allow_protected=True)
        if real == self.root:
            raise WorkspaceDenied("refusing to remove the workspace root")
        if os.path.isdir(real) and not os.path.islink(real):
            shutil.rmtree(real)
        elif os.path.isfile(real) or os.path.islink(real):
            os.unlink(real)
        return real

    def prepare_staging(self, source_dir, rel="staging", clean=True):
        """Copy an authorised source snapshot into an isolated staging directory.
        Protected/credential files are excluded. Existing staging is cleaned only inside the
        workspace (interrupted-staging recovery) and the original source is never modified."""
        src_raw = os.path.abspath(os.fspath(source_dir))
        if os.path.islink(src_raw):
            raise WorkspaceDenied("source directory must not be a symlink")
        src = os.path.realpath(src_raw)
        if not os.path.isdir(src):
            raise WorkspaceDenied("source directory not found: %s" % source_dir)
        dst = self.resolve(rel, write=True, allow_protected=True)
        if os.path.islink(dst):
            raise WorkspaceDenied("staging target must not be a symlink")
        if os.path.exists(dst):
            if not clean:
                raise WorkspaceDenied("staging target already exists: %s" % rel)
            if os.path.realpath(dst) == self.root:
                raise WorkspaceDenied("staging target is the workspace root")
            shutil.rmtree(dst)
        os.makedirs(dst, exist_ok=True)
        shutil.copytree(src, dst, dirs_exist_ok=True, ignore=ignore_protected)
        # Never allow a copied symlink to escape the staging directory.
        for d, dirs, fs in os.walk(dst, followlinks=False):
            for name in list(dirs) + list(fs):
                p = os.path.join(d, name)
                if os.path.islink(p) and not self._within(os.path.realpath(p)):
                    os.unlink(p)
        return Workspace(dst, project_id=self.project_id, revision=self.revision)

class WorkspacePolicy:
    """Compatibility policy wrapper around a Workspace (path assertions)."""
    def __init__(self, root, project_id=None, revision=None, create=False):
        self.workspace = Workspace(root, project_id=project_id, revision=revision, create=create)
        self.root = self.workspace.root

    def resolve(self, rel, write=False, must_exist=False, allow_protected=False):
        return self.workspace.resolve(rel, write=write, must_exist=must_exist, allow_protected=allow_protected)

    def assert_allowed(self, path):
        return self.workspace.assert_contained(path)

    def assert_within(self, path):
        return self.workspace.assert_contained(path)

class WorkspaceRegistry:
    """Durable per-project workspace bindings (logical isolation between projects)."""
    DOC = "workspaces"

    def __init__(self, state_root, base_subdir="workspaces"):
        from .store import JsonStore
        self.state_root = os.path.realpath(os.path.abspath(state_root))
        self.base = os.path.join(self.state_root, base_subdir)
        self.store = JsonStore(state_root)
        self._d = self.store.read(self.DOC, {"schema": "workspaces/v1", "workspaces": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != "workspaces/v1":
            self._d = {"schema": "workspaces/v1", "workspaces": {}}

    def _lock(self):
        return self.store.lock(self.DOC, timeout=10.0)

    def _reload(self):
        self._d = self.store.read(self.DOC, {"schema": "workspaces/v1", "workspaces": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != "workspaces/v1":
            self._d = {"schema": "workspaces/v1", "workspaces": {}}

    def _project_dir(self, project_id):
        if not isinstance(project_id, str) or not re.fullmatch(r"PROJ-[A-Z0-9][A-Z0-9-]{0,63}", project_id):
            raise WorkspaceDenied("invalid project id for workspace: %r" % (project_id,))
        d = os.path.abspath(os.path.join(self.base, project_id))
        real_base = os.path.realpath(self.base)
        real_d = os.path.realpath(d)
        if not (real_d == real_base or real_d.startswith(real_base + os.sep)):
            raise WorkspaceDenied("workspace path escapes the state root")
        return real_d

    def allocate(self, project_id, revision=None, actor="workflow"):
        root = self._project_dir(project_id)
        if os.path.islink(root):
            raise WorkspaceDenied("project workspace root must not be a symlink")
        os.makedirs(root, exist_ok=True)
        lock = self._lock()
        try:
            self._reload()
            rec = self._d["workspaces"].get(project_id) or {}
            rec.update({"project_id": project_id, "root": root, "revision": revision,
                        "allocated_at": rec.get("allocated_at") or time.time(), "updated_at": time.time()})
            self._d["workspaces"][project_id] = rec
            self.store.write(self.DOC, self._d)
        finally:
            self.store.unlock(lock)
        return Workspace(root, project_id=project_id, revision=revision, create=True)

    def bind(self, project_id, revision):
        root = self._project_dir(project_id)
        lock = self._lock()
        try:
            self._reload()
            rec = self._d["workspaces"].get(project_id)
            if not rec:
                raise WorkspaceDenied("no workspace allocated for %s" % project_id)
            rec["revision"] = revision
            rec["updated_at"] = time.time()
            self.store.write(self.DOC, self._d)
            return rec
        finally:
            self.store.unlock(lock)

    def get(self, project_id):
        self._reload()
        rec = self._d["workspaces"].get(project_id)
        if not rec:
            raise WorkspaceDenied("no workspace allocated for %s" % project_id)
        return Workspace(rec["root"], project_id=project_id, revision=rec.get("revision"))

    def record(self, project_id):
        self._reload()
        return self._d["workspaces"].get(project_id)

    def assert_project_path(self, project_id, path):
        """Reject paths belonging to a different project workspace (cross-project access)."""
        rec = self.record(project_id)
        if not rec:
            raise WorkspaceDenied("no workspace allocated for %s" % project_id)
        own = Workspace(rec["root"], project_id=project_id)
        real = os.path.realpath(os.fspath(path))
        if own._within(real):
            return real
        for other_id, other in self._d["workspaces"].items():
            if other_id == project_id:
                continue
            other_root = os.path.realpath(other.get("root") or "")
            if other_root and (real == other_root or real.startswith(other_root + os.sep)):
                raise WorkspaceDenied("cross-project workspace access rejected: %s belongs to %s" % (path, other_id))
        raise WorkspaceDenied("path is outside the authorised project workspace: %s" % path)

def capabilities():
    return {
        "logical_path_confinement": True,
        "symlink_escape_protection": True,
        "cross_project_workspace_isolation": True,
        "protected_file_exclusions": True,
        "os_sandbox": False,
        "process_isolation": False,
        "container_isolation": False,
        "isolated_worker": False,
        "supported_execution": ["trusted-synthetic-in-process"],
        "limitations": "In-process Python path checks are logical confinement only, not an OS sandbox; "
                       "arbitrary/untrusted project code is refused until an isolated worker exists (Round 23).",
    }

def require_isolated_worker(operation="untrusted execution"):
    raise IsolationUnavailable(
        "%s requires an isolated worker/OS sandbox, which is unavailable on this runtime (fail closed; Round 23)" % operation)

# Convenient aliases for callers/tests.
IsolationError = WorkspaceError
