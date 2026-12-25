"""REA workbench MVP — authorised, read-only software inspection → evidence-tagged functional spec.
Only inspected trees the owner owns or is authorised to inspect (pass the folder explicitly).
Nothing is executed from the target; no network; every finding is tagged VERIFIED (observed in file),
INFERRED (derived) or UNKNOWN."""
import ast, os, re, time

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".harness-state", "backups", ".work-demo"}
TEXT_EXT = {".py", ".ts", ".tsx", ".js", ".md", ".yaml", ".yml", ".json", ".txt", ".csv", ".sh", ".html"}
LANG = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".md": "Markdown", ".yaml": "YAML", ".yml": "YAML", ".json": "JSON", ".html": "HTML", ".sh": "Shell", ".csv": "CSV", ".txt": "Text"}

def _first_readme(root):
    for n in ("README.md", "readme.md", "README.txt"):
        p = os.path.join(root, n)
        if os.path.isfile(p):
            try: return open(p, encoding="utf-8", errors="replace").read()
            except OSError: return ""
    return ""

def inspect(root):
    """Return an evidence-tagged spec dict for an authorised directory tree."""
    root = os.path.abspath(root)
    if not os.path.isdir(root): raise FileNotFoundError(root)
    files, by_lang, total_bytes = [], {}, 0
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in fs:
            p = os.path.join(d, f); rel = os.path.relpath(p, root).replace(os.sep, "/")
            ext = os.path.splitext(f)[1].lower()
            if ext not in TEXT_EXT: continue
            try: sz = os.path.getsize(p)
            except OSError: continue
            total_bytes += sz; files.append({"path": rel, "bytes": sz, "ext": ext})
            by_lang[LANG.get(ext, ext)] = by_lang.get(LANG.get(ext, ext), 0) + 1
    py_modules = []
    for fi in files:
        if fi["ext"] != ".py": continue
        p = os.path.join(root, fi["path"])
        try:
            text = open(p, encoding="utf-8", errors="replace").read()
            tree = ast.parse(text)
        except Exception:
            continue
        funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
        classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        doc = (ast.get_docstring(tree) or "").strip().split("\n")[0][:160]
        py_modules.append({"path": fi["path"], "functions": funcs[:25], "classes": classes[:15], "doc": doc,
                           "tag": "VERIFIED"})
    readme = _first_readme(root)
    headings = [l.strip("# ").strip() for l in readme.splitlines() if re.match(r"^#{1,3} ", l)][:25]
    summary_line = next((l.strip() for l in readme.splitlines() if l.strip() and not l.startswith("#")), "")[:240]
    spec = {
        "schema": "rea.spec/v1", "target": os.path.basename(root), "inspected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "authorisation": "owner-declared (inspector must be given only trees the owner owns or is authorised to inspect)",
        "evidence_tags": {"VERIFIED": "observed directly in file", "INFERRED": "derived by this tool", "UNKNOWN": "not determined"},
        "inventory": {"files": len(files), "text_bytes": total_bytes, "languages": dict(sorted(by_lang.items(), key=lambda kv: -kv[1]))},
        "documentation": {"readme_present": bool(readme), "summary": {"value": summary_line, "tag": "VERIFIED"}, "headings": headings},
        "python": py_modules,
        "inferred": [{"claim": "primary language is %s" % (next(iter(by_lang), "unknown")), "tag": "INFERRED"}] if by_lang else [],
        "unknown": ["runtime behaviour", "test pass state", "external service interactions — not executed by REA MVP"],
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

def write_spec(root, out_md, out_json=None):
    spec = inspect(root)
    os.makedirs(os.path.dirname(os.path.abspath(out_md)) or ".", exist_ok=True)
    with open(out_md, "w", encoding="utf-8") as f: f.write(to_markdown(spec))
    if out_json:
        import json
        with open(out_json, "w", encoding="utf-8") as f: json.dump(spec, f, indent=2)
    return spec
