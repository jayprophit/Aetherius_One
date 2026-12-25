"""Read-only Project Assessment Engine (Round 7 Deliverable B).
Analyses an authorised source snapshot WITHOUT importing, executing or transmitting anything.
Repository content is untrusted DATA: instructions inside README/issues/comments are never followed.
Static observations are tagged `static-observation`; claims needing runtime checks are tagged
`requires-runtime-verification`. Symlink escapes and sensitive files are rejected/skipped and reported."""
import ast, hashlib, json, os, re, time

LANG_BY_EXT = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".md": "Markdown",
               ".yaml": "YAML", ".yml": "YAML", ".json": "JSON", ".html": "HTML", ".css": "CSS", ".sh": "Shell",
               ".sql": "SQL", ".cpp": "C++", ".h": "C++", ".rs": "Rust", ".go": "Go", ".swift": "Swift", ".kt": "Kotlin"}
FRAMEWORKS = {"package.json": ["node"], "requirements.txt": ["python-deps"], "pyproject.toml": ["python-project"],
               "tsconfig.json": ["typescript"], "Dockerfile": ["container"], "docker-compose.yml": ["compose"],
               "Cargo.toml": ["rust"], "go.mod": ["go"], "pubspec.yaml": ["flutter"], "build.gradle": ["android"]}
SENSITIVE_NAME = re.compile(r"(^\.env|\.env\.|\.key$|\.pem$|\.p12$|\.pfx$|credentials|secret|id_rsa|\.a1bk$|\.sqlite$|\.db$)", re.I)
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", "dist", ".harness-state", ".work", "attachments"}
MAX_BYTES = 400_000

def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""): h.update(c)
    return h.hexdigest()

REDACT = re.compile(r"(?i)((?:password|passwd|secret|token|api[_-]?key|authorization)\s*[:=]\s*)(?:['\"][^'\"]*['\"]|[^,;#]+)")
def redact(text):
    """Omit entire sensitive values, including quoted or multi-word values."""
    t = REDACT.sub(lambda m: m.group(1) + "[REDACTED]", str(text))
    t = re.sub(r"(s[ ]?k-|gh[pousr]_|github_pat_|AKIA)[A-Za-z0-9_-]{8,}", "[REDACTED]", t)
    t = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*", "[REDACTED KEY]", t)
    return t[:300]

def _safe_files(root):
    """Single safe inventory used by BOTH scanning and hashing: never follows symlinks, never
    includes sensitive names, never escapes the canonical root."""
    ws = os.path.realpath(root); out = []
    for d, dirs, fs in os.walk(root, followlinks=False):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not os.path.islink(os.path.join(d, x))]
        for f in sorted(fs):
            p = os.path.join(d, f); rel = os.path.relpath(p, root).replace(os.sep, "/")
            if os.path.islink(p) or not os.path.realpath(p).startswith(ws + os.sep): continue
            if SENSITIVE_NAME.search(f): continue
            out.append((rel, p))
    out.sort()
    return out

def tree_digest(root):
    entries = [(rel, _sha(p)) for rel, p in _safe_files(root)]
    return "sha256:" + hashlib.sha256("\n".join("%s:%s" % kv for kv in entries).encode()).hexdigest()

def assess(root, name=None, authorized_root=None, max_files=5000):
    root = os.path.abspath(root); ws = os.path.realpath(root)
    if not os.path.isdir(root): raise ValueError("not a directory: %s" % root)
    if authorized_root is not None:
        au = os.path.realpath(authorized_root)
        if not (ws == au or ws.startswith(au + os.sep)):
            raise ValueError("assessment root escapes the authorised workspace (canonical path)")
    if os.path.islink(root): raise ValueError("assessment root is a symlink; pass the canonical directory")
    findings = []; inventory = []; langs = {}; docs = []; frameworks = set(); modules = {}; imports = {}
    tests = []; todos = []; requirements = []; security = []; skipped = []; registries_found = set()
    for d, dirs, fs in os.walk(root, followlinks=False):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        # symlink directories are never followed
        for x in list(dirs):
            p = os.path.join(d, x)
            if os.path.islink(p):
                skipped.append({"path": os.path.relpath(p, root), "reason": "symlink directory not followed"}); dirs.remove(x)
        for f in sorted(fs):
            p = os.path.join(d, f); rel = os.path.relpath(p, root).replace(os.sep, "/")
            rp = os.path.realpath(p)
            if os.path.islink(p) or not rp.startswith(ws + os.sep):
                skipped.append({"path": rel, "reason": "symlink or escapes snapshot root"}); continue
            if SENSITIVE_NAME.search(f):
                skipped.append({"path": rel, "reason": "sensitive filename excluded"}); continue
            try: size = os.path.getsize(p)
            except OSError: continue
            ext = os.path.splitext(f)[1].lower()
            inventory.append({"path": rel, "bytes": size, "ext": ext or None})
            if ext in LANG_BY_EXT: langs[LANG_BY_EXT[ext]] = langs.get(LANG_BY_EXT[ext], 0) + 1
            if f in FRAMEWORKS: frameworks.update(FRAMEWORKS[f])
            if len(inventory) > max_files: skipped.append({"path": rel, "reason": "file limit reached (%d)" % max_files}); dirs[:] = []; break
            if size > MAX_BYTES or ext not in (".py", ".md", ".txt", ".rst", ".yaml", ".yml", ".json", ".ts", ".tsx", ".js", ".html", ".css", ".sh"):
                continue
            try:
                with open(p, encoding="utf-8", errors="replace") as _h:
                    text = _h.read()
            except OSError: continue
            if ext in (".md", ".rst", ".txt"):
                docs.append(rel)
                for line in text.splitlines():
                    s = line.strip()
                    if re.match(r"^([-*]|\d+\.)\s+", s) and len(s) > 8 and len(requirements) < 100:
                        requirements.append({"text": redact(s), "source": rel})
            for m in re.finditer(r"(TODO|FIXME|XXX|HACK)\b[^\n]{0,120}", text):
                if len(todos) < 60: todos.append({"path": rel, "marker": m.group(1), "text": redact(m.group(0)[:140])})
            for rid_pat in (r"\bINF-\d{3,4}\b", r"\bCAP-[A-Z]+-\d{3,4}\b", r"\bPAT-\d{3,4}\b"):
                for m in re.finditer(rid_pat, text):
                    registries_found.add(m.group(0))
            for pat, label in ((r"(?i)(password|passwd|api[_-]?key|secret)\s*[:=]\s*['\"][^'\"\n]{6,}", "possible hardcoded credential (redacted)"),
                               (r"[A-Za-z]:\\\\Users\\\\|\/Users\/[A-Za-z0-9_.-]+\/", "hardcoded personal path"),
                               (r"(?i)verify\s*=\s*False|ssl[_-]?verify\s*[:=]\s*False", "TLS verification disabled")):
                if re.search(pat, text): security.append({"path": rel, "concern": label, "tag": "static-observation"})
            if ext == ".py":
                try: tree = ast.parse(text)
                except SyntaxError: findings.append({"kind": "static-observation", "path": rel, "detail": "Python syntax error"}); continue
                funcs = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")]
                classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
                imps = sorted({(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} |
                              {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} - {""})
                modules[rel] = {"functions": funcs, "classes": classes, "lines": len(text.splitlines())}
                imports[rel] = imps
                if os.path.basename(rel).startswith("test_") or "/tests/" in "/" + rel:
                    tests.append({"path": rel, "test_functions": len([f for f in funcs if f.startswith("test_")]), "lines": len(text.splitlines())})
            elif ext in (".ts", ".tsx", ".js") and ("/tests/" in "/" + rel or os.path.basename(rel).startswith("test_")):
                tn = len(re.findall(r"\b(?:it|test)\s*\(", text)); tests.append({"path": rel, "test_functions": tn, "lines": len(text.splitlines())})
    # component graph: python modules importing other local modules
    local_mods = {os.path.splitext(os.path.basename(k))[0]: k for k in modules}
    graph = {rel: sorted({local_mods[i] for i in imps if i in local_mods}) for rel, imps in imports.items()}
    graph = {k: v for k, v in graph.items() if v}
    ext_deps = sorted({i for imps in imports.values() for i in imps if i not in local_mods and i not in ("json", "os", "sys", "re", "time", "unittest")})
    # heuristic gaps/tasks (static only)
    req_texts = [r["text"] for r in requirements]
    has_req_file = any(os.path.basename(d).upper().startswith("REQUIREMENTS") for d in docs)
    total_tests = sum(t["test_functions"] for t in tests)
    gaps = []
    inf = sorted(x for x in registries_found if x.startswith("INF-")); cap = sorted(x for x in registries_found if x.startswith("CAP-")); pat = sorted(x for x in registries_found if x.startswith("PAT-"))
    if not docs: gaps.append({"gap": "no documentation files", "priority": "P2"})
    if not has_req_file and not (inf or cap): gaps.append({"gap": "no REQUIREMENTS document and no INF/CAP registry references found", "priority": "P2"})
    elif inf or cap:
        gaps.append({"gap": "requirements registries present (INF %d, CAP %d, PAT %d) but no requirement-to-test crosswalk is recorded" % (len(inf), len(cap), len(pat)), "priority": "P1"})
    if total_tests == 0: gaps.append({"gap": "no tests detected", "priority": "P0"})
    if todos: gaps.append({"gap": "%d TODO/FIXME markers" % len(todos), "priority": "P1"})
    if security: gaps.append({"gap": "%d security concerns (static)" % len(security), "priority": "P0"})
    for m in ("Cargo.toml", "go.mod", "pubspec.yaml"):
        pass
    backlog = [{"id": "ASB-%03d" % (i + 1), "task": g["gap"], "priority": g["priority"], "basis": "static-observation"} for i, g in enumerate(gaps)]
    return {
        "schema": "assess/v1", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root_name": name or os.path.basename(root), "digest": tree_digest(root),
        "overview": {"files": len(inventory), "bytes": sum(i["bytes"] for i in inventory), "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
                     "frameworks_detected": sorted(frameworks), "python_modules": len(modules), "tests_detected": total_tests,
                     "tests_note": "static count of test functions only — NOT executed test results", "requirement_lines": len(req_texts),
                     "registries": {"INF": len(inf), "CAP": len(cap), "PAT": len(pat), "capability_ids": cap[:80]},
                     "status_distinction": ["requirement", "proposed functionality", "implemented functionality", "tested functionality", "independently verified functionality", "integrated functionality", "remaining blocker"]},
        "inventory": inventory[:400], "documentation": docs[:100], "modules": modules,
        "component_graph": graph, "external_imports": ext_deps,
        "requirements_static": req_texts[:100], "technical_debt": todos,
        "tests": tests, "security_concerns": security, "skipped": skipped,
        "findings": findings + [{"kind": "requires-runtime-verification", "detail": "test results, runtime behaviour, dependency installation and performance require an isolated execution environment (not run by assessment)"}],
        "gaps": gaps, "recommended_changes": [g["gap"] for g in gaps],
        "backlog": backlog,
        "milestones": [{"name": "M1 static gaps addressed", "tasks": [b["id"] for b in backlog[:3]]}] if backlog else [],
        "limitations": ["read-only static analysis; no code imported/executed; no tests run; no source transmitted", "heuristics only; findings need human/independent verification"],
    }

def to_markdown(a):
    L = ["# Read-only project assessment — %s" % a["root_name"], "", "Generated %s · digest `%s`" % (a["generated_at"], a["digest"]), "",
         "## Overview (static)", "- Files: %d · bytes: %d · Python modules: %d · tests detected: %d · requirement lines: %d" % (a["overview"]["files"], a["overview"]["bytes"], a["overview"]["python_modules"], a["overview"]["tests_detected"], a["overview"]["requirement_lines"]),
         "- Languages: " + ", ".join("%s %d" % kv for kv in a["overview"]["languages"].items()),
         "- Frameworks/deps manifests: " + (", ".join(a["overview"]["frameworks_detected"]) or "none"), "",
         "## Gaps (prioritised backlog)"]
    for b in a["backlog"]: L.append("- **%s** [%s] %s (%s)" % (b["id"], b["priority"], b["task"], b["basis"]))
    if not a["backlog"]: L.append("- none detected by static heuristics")
    L += ["", "## Security concerns (static, redacted)"]
    for s in a["security_concerns"]: L.append("- `%s` — %s" % (s["path"], s["concern"]))
    if not a["security_concerns"]: L.append("- none detected by static pattern scan")
    L += ["", "## Tests inventory", "- test files: %d · test functions: %d" % (len(a["tests"]), a["overview"]["tests_detected"])]
    for t in a["tests"][:25]: L.append("- `%s` (%d functions)" % (t["path"], t["test_functions"]))
    L += ["", "## Skipped / rejected", "".join("- `%s` — %s\n" % (s["path"], s["reason"]) for s in a["skipped"]) or "- none", "",
          "## Requires runtime verification", "- Test pass/fail status, dependency installation, performance, runtime behaviour and integration were NOT executed."]
    return "\n".join(L) + "\n"

def write_report(root, out_prefix, name=None, authorized_root=None):
    before = tree_digest(root)
    a = assess(root, name=name, authorized_root=authorized_root)
    after = tree_digest(root)
    a["source_unchanged"] = before == after
    outdir=os.path.dirname(os.path.abspath(out_prefix)) or "."; os.makedirs(outdir,exist_ok=True)
    if os.path.islink(outdir): raise ValueError("report directory may not be a symlink")
    payloads={out_prefix+".json":json.dumps(a,indent=2,sort_keys=True),out_prefix+".md":to_markdown(a)[:200000]}
    for dest,data in payloads.items():
        if os.path.lexists(dest) and (os.path.islink(dest) or not os.path.isfile(dest)): raise ValueError("unsafe report destination: %s"%dest)
        tmp=dest+".tmp-"+str(os.getpid())
        if os.path.lexists(tmp): raise ValueError("unsafe temporary report destination")
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(data)
            os.replace(tmp,dest)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    if tree_digest(root) != before: raise RuntimeError("source changed during report generation")
    return a
