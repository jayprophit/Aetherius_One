"""Authorised local engineering tools behind ToolSandbox (no shell/subprocess/network).

All paths are confined to an authorised workspace root. Repository content and tool arguments
are treated as untrusted input. File edits are bounded and diffs are generated with difflib.
"""
import difflib, hashlib, os, re, sys, unittest, io
from .sandbox import ToolSandbox

TRUSTED_LOCAL = "trusted-reviewed-local"
UNTRUSTED_REPOSITORY = "untrusted-repository-test"
AI_GENERATED = "ai-generated-executable"
ISOLATED_WORKER_REQUIRED = "isolated-worker-required"
TRUST_CLASSES = {TRUSTED_LOCAL, UNTRUSTED_REPOSITORY, AI_GENERATED, ISOLATED_WORKER_REQUIRED}
CREDENTIAL_ENV_NAMES = ("OPENROUTER_API_KEY", "OPENCODE_GO_API_KEY", "GITHUB_TOKEN", "GH_TOKEN",
                        "OPENAI_API_KEY", "AWS_SECRET_ACCESS_KEY", "AETHERIUS_OWNER_KEY", "HARNESS_BACKUP_KEY")

class TrustedTestPolicy:
    """Owner-configured allowlist of reviewed test files by workspace-relative path + sha256."""
    def __init__(self, approved=None):
        self.approved = dict(approved or {})
    def authorise(self, workspace_root, target, sha256):
        root = os.path.realpath(os.path.abspath(workspace_root))
        t = os.path.realpath(os.path.join(root, str(target)))
        if not (t == root or t.startswith(root + os.sep)): return False
        rel = os.path.relpath(t, root).replace(os.sep, "/")
        return rel in self.approved and self.approved[rel] == sha256

def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""): h.update(chunk)
    return h.hexdigest()

def run_unittest_inprocess(workspace_root, target=".", trust_policy=None, trust_classification=None, authorised_by=None, authenticator=None):
    """Run ONLY owner-reviewed trusted local tests in-process (NOT a Python/OS sandbox).

    Untrusted repository tests, AI-generated code and unknown classifications are refused.
    Caller-supplied classifications cannot self-authorise: an explicit TrustedTestPolicy must
    match the test file path+digest, and authorised_by must be provided by the host boundary.
    Credential-like env vars are temporarily removed during execution, best-effort only.
    """
    root = os.path.realpath(os.path.abspath(workspace_root))
    t = os.path.realpath(os.path.join(root, str(target)))
    if not (t == root or t.startswith(root + os.sep)):
        raise ToolError("test target escapes workspace")
    if trust_classification != TRUSTED_LOCAL:
        raise ToolError("in-process test execution refused: classification %r is not trusted-reviewed-local" % (trust_classification,))
    if authorised_by in (None, "", AI_GENERATED):
        raise ToolError("in-process test execution requires independent host authorisation")
    if not callable(authenticator) or authenticator(authorised_by) is not True:
        raise ToolError("in-process test execution refused: authenticated host authorisation required")
    if os.path.isfile(t):
        if not t.endswith(".py"): raise ToolError("test target must be .py")
        files = [t]
    elif os.path.isdir(t):
        files = [os.path.join(t, f) for f in sorted(os.listdir(t)) if f.startswith("test_") and f.endswith(".py")]
    else:
        raise ToolError("test target not found")
    if not files: raise ToolError("no test files selected")
    if not isinstance(trust_policy, TrustedTestPolicy):
        raise ToolError("in-process test execution refused: TrustedTestPolicy required (untrusted code must use isolated worker)")
    for f in files:
        if not trust_policy.authorise(root, os.path.relpath(f, root), _sha256_file(f)):
            raise ToolError("test file not in owner-reviewed trusted allowlist: %s" % os.path.relpath(f, root))
    # Re-verify integrity immediately before execution to reduce TOCTOU window.
    for f in files:
        if not trust_policy.authorise(root, os.path.relpath(f, root), _sha256_file(f)):
            raise ToolError("test file changed immediately before execution: %s" % os.path.relpath(f, root))
    saved_env = {k: os.environ.pop(k) for k in list(os.environ) if k in CREDENTIAL_ENV_NAMES or k.endswith(("_API_KEY", "_TOKEN", "_SECRET"))}
    try:
        if os.path.isfile(t):
            start_dir = os.path.dirname(t); pattern = os.path.basename(t)
        else:
            start_dir = t; pattern = "test_*.py"
        suite = unittest.TestLoader().discover(start_dir, pattern=pattern)
        buf = io.StringIO()
        res = unittest.TextTestRunner(stream=buf, verbosity=0).run(suite)
        return {"ok": res.wasSuccessful(), "total": res.testsRun, "failed": len(res.failures),
                "errors": len(res.errors), "skipped": len(res.skipped),
                "output": buf.getvalue()[-4000:], "execution_mode": "trusted-inprocess-not-sandbox"}
    finally:
        for k, v in saved_env.items(): os.environ[k] = v

class ToolError(Exception): pass

class WorkspaceTools:
    def __init__(self, workspace_root, max_read_bytes=200000, max_results=100, test_runner=None,
                 trust_policy=None, authorised_by=None, authenticator=None):
        self.root = os.path.realpath(os.path.abspath(workspace_root))
        self.max_read_bytes = int(max_read_bytes); self.max_results = int(max_results)
        self.trust_policy = trust_policy; self.authorised_by = authorised_by; self.authenticator = authenticator
        self.test_runner = test_runner or (lambda target=".": run_unittest_inprocess(
            self.root, target, trust_policy=self.trust_policy, trust_classification=TRUSTED_LOCAL,
            authorised_by=self.authorised_by, authenticator=self.authenticator))
    def _path(self, rel, write=False):
        if not isinstance(rel, str) or not rel or os.path.isabs(rel) or ".." in rel.split("/") or "\\" in rel:
            raise ToolError("unsafe path: %r" % (rel,))
        p = os.path.realpath(os.path.join(self.root, rel))
        if not (p == self.root or p.startswith(self.root + os.sep)):
            raise ToolError("path escapes authorised workspace: %s" % rel)
        if os.path.islink(os.path.join(self.root, rel)):
            raise ToolError("symlink path refused: %s" % rel)
        if write and os.path.isdir(p):
            raise ToolError("cannot write to directory: %s" % rel)
        return p
    def list_dir(self, args):
        rel = args.get("path", ".")
        p = self._path(rel)
        if not os.path.isdir(p): raise ToolError("not a directory: %s" % rel)
        out = []
        for name in sorted(os.listdir(p)):
            fp = os.path.join(p, name)
            out.append({"name": name, "type": "dir" if os.path.isdir(fp) and not os.path.islink(fp) else "file",
                        "size": os.path.getsize(fp) if os.path.isfile(fp) else None})
            if len(out) >= self.max_results: break
        return out
    def read_file(self, args):
        p = self._path(args.get("path", ""))
        if not os.path.isfile(p): raise ToolError("file not found: %s" % args.get("path"))
        if os.path.getsize(p) > self.max_read_bytes: raise ToolError("file exceeds max_read_bytes")
        return open(p, encoding="utf-8", errors="replace").read()
    def search_text(self, args):
        q = args.get("query")
        if not isinstance(q, str) or not q: raise ToolError("query required")
        try: rx = re.compile(q, re.I)
        except re.error as e: raise ToolError("invalid regex: %s" % e)
        hits = []
        for dirpath, dirs, files in os.walk(self.root):
            dirs[:] = sorted([d for d in dirs if d not in (".git", "__pycache__", "node_modules")])
            for fn in sorted(files):
                p = os.path.join(dirpath, fn)
                if os.path.islink(p) or os.path.getsize(p) > self.max_read_bytes: continue
                try: text = open(p, encoding="utf-8", errors="replace").read()
                except OSError: continue
                for i, line in enumerate(text.splitlines(), 1):
                    if rx.search(line):
                        hits.append({"path": os.path.relpath(p, self.root).replace(os.sep, "/"), "line": i, "text": line[:200]})
                        if len(hits) >= self.max_results: return hits
        return hits
    def write_file(self, args):
        p = self._path(args.get("path", ""), write=True)
        content = args.get("content")
        if not isinstance(content, str): raise ToolError("content must be string")
        if len(content.encode("utf-8")) > self.max_read_bytes: raise ToolError("content exceeds max_read_bytes")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        old = open(p, encoding="utf-8", errors="replace").read() if os.path.isfile(p) else ""
        open(p, "w", encoding="utf-8").write(content)
        return {"path": args.get("path"), "bytes": len(content.encode("utf-8")), "changed": old != content}
    def apply_patch(self, args):
        rel = args.get("path", ""); find = args.get("find"); replace = args.get("replace")
        if not isinstance(find, str) or not find: raise ToolError("find string required")
        if not isinstance(replace, str): raise ToolError("replace string required")
        p = self._path(rel, write=True)
        if not os.path.isfile(p): raise ToolError("file not found: %s" % rel)
        old = open(p, encoding="utf-8", errors="replace").read()
        if find not in old: raise ToolError("patch anchor not found")
        new = old.replace(find, replace, 1)
        open(p, "w", encoding="utf-8").write(new)
        d = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                         fromfile="a/" + rel, tofile="b/" + rel))
        return {"path": rel, "changed": old != new, "diff": d}
    def diff(self, args):
        rel = args.get("path", ""); old_text = args.get("old_text", ""); new_text = args.get("new_text")
        p = self._path(rel)
        if new_text is None:
            if not os.path.isfile(p): raise ToolError("file not found: %s" % rel)
            new_text = open(p, encoding="utf-8", errors="replace").read()
        return "".join(difflib.unified_diff(str(old_text).splitlines(True), str(new_text).splitlines(True),
                                            fromfile="a/" + rel, tofile="b/" + rel))
    def run_tests(self, args):
        if not callable(self.test_runner): raise ToolError("test runner unavailable on this host")
        if args.get("classification") in (UNTRUSTED_REPOSITORY, AI_GENERATED, ISOLATED_WORKER_REQUIRED):
            raise ToolError("untrusted test execution requires a qualified isolated worker")
        if "classification" in args and args.get("classification") != TRUSTED_LOCAL:
            raise ToolError("unknown test classification")
        target = args.get("target", ".")
        return self.test_runner(target)
    def sandbox(self):
        sb = ToolSandbox(allowed_permissions=["read_file", "write_file", "run_tests"], max_output_bytes=200000)
        sb.register("list_dir", self.list_dir, ["read_file"], {"type": "object"}, "list directory")
        sb.register("read_file", self.read_file, ["read_file"], {"type": "object", "required": ["path"]}, "read file")
        sb.register("search_text", self.search_text, ["read_file"], {"type": "object", "required": ["query"]}, "regex search")
        sb.register("write_file", self.write_file, ["write_file"], {"type": "object", "required": ["path", "content"]}, "write file")
        sb.register("apply_patch", self.apply_patch, ["write_file"], {"type": "object", "required": ["path", "find", "replace"]}, "apply bounded patch")
        sb.register("diff", self.diff, ["read_file"], {"type": "object", "required": ["path"]}, "unified diff")
        sb.register("run_tests", self.run_tests, ["run_tests"], {"type": "object"}, "run injected test runner")
        return sb
