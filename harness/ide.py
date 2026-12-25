"""Integrated IDE read surface consuming canonical WorkspaceTools boundaries.

This is a functional, read-only slice of the harness IDE. It never writes source, starts a
terminal, changes approvals, or duplicates task/budget authority. Write/edit and terminal
capabilities remain explicitly unavailable here until routed through ToolBoundary approvals.
"""
import hashlib
import os
import re

from .engineering_tools import ToolError, WorkspaceTools

PRIVATE_DIRS = {".git", "node_modules", "__pycache__", "requirements-state", "qual-state",
                "live-test-state", "model-eng-v4-state", "opencode-live-state",
                "requirements-evidence"}
PRIVATE_TOKENS = (".env", "secret", "credential", "private-key", "private_key",
                  "id_rsa", "id_ed25519", ".pem", "provider-requests", "execution.json")


def _is_private(rel):
    low = str(rel).replace("\\", "/").lower().strip("/")
    parts = [p for p in low.split("/") if p]
    if any(p in PRIVATE_DIRS for p in parts):
        return True
    return any(tok in low for tok in PRIVATE_TOKENS)

SENSITIVE_CONTENT = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|"
    r"(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,}|"
    r"(?:sk-|ghp_|gho_|github_pat_|xox[baprs]-)[A-Za-z0-9_\-]{12,}",
    re.IGNORECASE)


def _contains_sensitive(text):
    return bool(SENSITIVE_CONTENT.search(text or ""))


class IDEView:
    def __init__(self, workspace_root, max_read_bytes=200000, max_results=100):
        self.root = os.path.realpath(os.path.abspath(workspace_root))
        self.tools = WorkspaceTools(self.root, max_read_bytes=max_read_bytes,
                                    max_results=max_results)

    def capabilities(self):
        return {"surface": "aetherius-one-ide/web", "workspace_basename": os.path.basename(self.root),
                "explorer": {"status": "available", "read_only": True},
                "editor": {"status": "read-only-viewer",
                           "note": "source mutation requires ToolBoundary approval route"},
                "search": {"status": "available", "read_only": True},
                "terminal": {"status": "unavailable",
                             "note": "no local terminal authority in this runtime"},
                "tests": {"status": "via-harness-test-tools"},
                "approvals": {"status": "canonical-approvals-inbox"}}

    def _safe_rel(self, rel):
        rel = "" if rel in (None, "", ".") else str(rel)
        rel = rel.replace("\\", "/").strip("/")
        if ".." in rel.split("/") or _is_private(rel):
            raise ToolError("path denied by IDE view policy")
        return rel

    def tree(self, path="."):
        rel = self._safe_rel("" if path == "." else path)
        if rel:
            real = self._safe_components(rel)
            if not os.path.isdir(real):
                raise ToolError("not a directory: %s" % rel)
        rows = self.tools.list_dir({"path": rel or "."})
        out = []
        for row in rows:
            child = (rel + "/" + row["name"]).strip("/") if rel else row["name"]
            if _is_private(child):
                continue
            out.append(row)
        return {"path": rel or ".", "entries": out, "read_only": True}

    def _safe_components(self, rel):
        # Reject symlinks at every path component, not only the final file.
        cur = self.root
        for part in [p for p in rel.split("/") if p]:
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                raise ToolError("symlink path component refused")
        real = os.path.realpath(os.path.join(self.root, rel))
        if not (real == self.root or real.startswith(self.root + os.sep)):
            raise ToolError("path escapes workspace")
        return real

    def read_file(self, path):
        rel = self._safe_rel(path)
        if not rel:
            raise ToolError("file path required")
        real = self._safe_components(rel)
        if not os.path.isfile(real):
            raise ToolError("file not found: %s" % rel)
        # One binary snapshot drives content, byte length and digest.
        with open(real, "rb") as fh:
            raw = fh.read(self.tools.max_read_bytes + 1)
        if len(raw) > self.tools.max_read_bytes:
            raise ToolError("file exceeds max_read_bytes")
        content = raw.decode("utf-8", errors="replace")
        if _contains_sensitive(content):
            raise ToolError("file content appears to contain credentials; access denied")
        return {"path": rel, "content": content, "bytes": len(raw),
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "editable": False,
                "note": "read-only viewer; edits must use approved ToolBoundary path"}

    def search(self, query):
        rows = self.tools.search_text({"query": query})
        safe = []
        for r in rows:
            if _is_private(r["path"]) or _contains_sensitive(r.get("text", "")):
                continue
            safe.append(r)
        return {"query": query, "results": safe, "read_only": True}
