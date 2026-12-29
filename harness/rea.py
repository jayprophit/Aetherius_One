"""REA workbench MVP — authorised, read-only software inspection → evidence-tagged functional spec.
Only inspected trees the owner owns or is authorised to inspect (pass the folder explicitly).
Nothing is executed from the target; no network; every finding is tagged VERIFIED (observed in file),
INFERRED (derived) or UNKNOWN."""
import ast, hashlib, json, os, re, stat, tempfile, time
from .assess import SENSITIVE_NAME, redact
from .workspace import is_protected

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".harness-state", "backups", ".work-demo"}
TEXT_EXT = {".py", ".ts", ".tsx", ".js", ".md", ".yaml", ".yml", ".json", ".txt", ".csv", ".sh", ".html"}
LANG = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".md": "Markdown", ".yaml": "YAML", ".yml": "YAML", ".json": "JSON", ".html": "HTML", ".sh": "Shell", ".csv": "CSV", ".txt": "Text"}

MAX_FILES = 2000
MAX_FILE_BYTES = 400_000
MAX_TOTAL_BYTES = 20_000_000


def _protected(root, path):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    return (is_protected(rel) or any(SENSITIVE_NAME.search(part) for part in rel.split("/"))
            or os.path.islink(path) or os.path.realpath(path) != path)


def _read_bounded(root, path, budget):
    """Read only a stable regular file inside the canonical authorized tree.

    This is logical filesystem confinement, not isolation against a privileged
    adversary that can race or replace the filesystem. O_NOFOLLOW is used when
    supported, with inode/size/path checks before and after reading.
    """
    if _protected(root, path):
        return None
    try:
        initial = os.stat(path, follow_symlinks=False)
        cap = min(MAX_FILE_BYTES, budget)
        if (not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1
                or initial.st_size > cap):
            return None
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags)
        try:
            current = os.fstat(fd)
            signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
            if (_protected(root, path) or not stat.S_ISREG(current.st_mode)
                    or current.st_nlink != 1 or signature(initial) != signature(current)):
                return None
            with os.fdopen(fd, "rb") as f:
                fd = None
                raw = f.read(cap + 1)
                final = os.fstat(f.fileno())
                if (len(raw) > cap or len(raw) != current.st_size or _protected(root, path)
                        or signature(final) != signature(current)
                        or signature(os.stat(path, follow_symlinks=False)) != signature(current)):
                    return None
                return raw
        finally:
            if fd is not None:
                os.close(fd)
    except (OSError, ValueError):
        return None


def inspect(root):
    """Return a bounded evidence-tagged spec for an explicitly authorized tree."""
    supplied = os.path.abspath(root)
    if not os.path.isdir(supplied):
        raise FileNotFoundError(supplied)
    if os.path.islink(supplied):
        raise ValueError("REA root must not be a symlink; pass the canonical directory")
    root = os.path.realpath(supplied)
    files, by_lang, total_bytes = [], {}, 0
    excluded, excluded_dirs, truncated = 0, 0, False
    py_modules, readmes = [], {}
    for d, dirs, fs in os.walk(root, followlinks=False):
        keep = [x for x in sorted(dirs) if x not in SKIP_DIRS and not _protected(root, os.path.join(d, x))]
        excluded_dirs += len(dirs) - len(keep)
        dirs[:] = keep
        for name in sorted(fs):
            p = os.path.join(d, name)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXT:
                continue
            if len(files) >= MAX_FILES or total_bytes >= MAX_TOTAL_BYTES:
                truncated = True
                break
            raw = _read_bounded(root, p, MAX_TOTAL_BYTES - total_bytes)
            if raw is None:
                excluded += 1
                continue
            total_bytes += len(raw)
            files.append({"path": rel, "bytes": len(raw), "ext": ext,
                          "sha256": hashlib.sha256(raw).hexdigest()})
            by_lang[LANG.get(ext, ext)] = by_lang.get(LANG.get(ext, ext), 0) + 1
            if rel in ("README.md", "readme.md", "README.txt"):
                readmes[rel] = raw.decode("utf-8", errors="replace")
            if ext != ".py":
                continue
            try:
                tree = ast.parse(raw.decode("utf-8", errors="replace"))
            except (ValueError, SyntaxError):
                continue
            funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            doc = redact((ast.get_docstring(tree) or "").strip().split("\n")[0])[:160]
            py_modules.append({"path": rel, "functions": funcs[:25], "classes": classes[:15], "doc": doc,
                               "tag": "VERIFIED"})
        if truncated:
            break
    files.sort(key=lambda f: f["path"])
    py_modules.sort(key=lambda f: f["path"])
    readme = next((readmes[n] for n in ("README.md", "readme.md", "README.txt") if n in readmes), "")
    headings = [redact(l.strip("# ").strip()) for l in readme.splitlines() if re.match(r"^#{1,3} ", l)][:25]
    summary_line = redact(next((l.strip() for l in readme.splitlines() if l.strip() and not l.startswith("#")), ""))[:240]
    material = [[f["path"], f["bytes"], f["sha256"]] for f in files]
    source_digest = "sha256:" + hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    spec = {
        "schema": "rea.spec/v1", "target": os.path.basename(root), "inspected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "authorisation": "owner-declared (inspector must be given only trees the owner owns or is authorised to inspect)",
        "evidence_tags": {"VERIFIED": "observed directly in selected file", "INFERRED": "derived by this tool", "UNKNOWN": "not determined"},
        "inventory": {"files": len(files), "text_bytes": total_bytes, "excluded_files": excluded,
                      "excluded_directories": excluded_dirs, "truncated": truncated,
                      "file_list_truncated": len(files) > 200, "source_digest": source_digest,
                      "languages": dict(sorted(by_lang.items(), key=lambda kv: (-kv[1], kv[0])))},
        "documentation": {"readme_present": bool(readme), "summary": {"value": summary_line, "tag": "VERIFIED"}, "headings": headings},
        "python": py_modules,
        "inferred": [{"claim": "primary language is %s" % max(by_lang, key=by_lang.get), "tag": "INFERRED"}] if by_lang else [],
        "unknown": ["runtime behaviour", "test pass state", "external service interactions — not executed by REA MVP",
                    "excluded or uninspected content; source digest covers selected bounded inventory only"],
        "files": files[:200],
    }
    return spec

def to_markdown(spec):
    lines = ["# REA spec — %s" % spec["target"], "", "Inspected %s · read-only · nothing executed." % spec["inspected_at"], ""]
    inv = spec["inventory"]
    lines += ["## Inventory (VERIFIED)", "- Files (text): %d · bytes: %d" % (inv["files"], inv["text_bytes"]),
              "- Languages: " + ", ".join("%s %d" % kv for kv in inv["languages"].items()), ""]
    lines += ["## Documentation (VERIFIED)", "- README present: %s" % spec["documentation"]["readme_present"],
              "- Summary: %s" % (spec["documentation"]["summary"]["value"] or "(none)"), ""]
    if spec["python"]:
        lines += ["## Python modules (VERIFIED) — functions/classes", ""]
        for m in spec["python"]:
            lines.append("- `%s` — funcs: %s%s%s" % (m["path"], ", ".join(m["functions"][:12]) or "none",
                         ("; classes: " + ", ".join(m["classes"])) if m["classes"] else "", (" — " + m["doc"]) if m["doc"] else ""))
        lines.append("")
    lines += ["## Inferred (INFERRED)"] + (["- " + x["claim"] for x in spec["inferred"]] or ["- none"]) + [""]
    lines += ["## Unknown (not executed)"] + ["- " + u for u in spec["unknown"]] + [""]
    lines += ["## Next step (Craft Anything)", "Feed this spec to `harness.craft.plan_from_spec` to generate a harness task tree with acceptance criteria."]
    return "\n".join(lines)

def _output_path(path):
    target = os.path.abspath(path)
    if os.path.islink(target) or (os.path.exists(target) and not os.path.isfile(target)):
        raise ValueError("non-regular or symlink output refused")
    return target


def _write_atomic(target, content):
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rea-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        _output_path(target)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_spec(root, out_md, out_json=None):
    md = _output_path(out_md)
    js = _output_path(out_json) if out_json is not None else None
    if js is not None and os.path.realpath(md) == os.path.realpath(js):
        raise ValueError("Markdown and JSON outputs must be different files")
    spec = inspect(root)
    _write_atomic(md, to_markdown(spec))
    if js is not None:
        _write_atomic(js, json.dumps(spec, indent=2))
    return spec
