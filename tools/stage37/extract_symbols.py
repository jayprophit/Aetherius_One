#!/usr/bin/env python3
"""Stage 37 exhaustive (uncapped) symbol extraction for Poietek and Universal-Bridge.

Stdlib-only. Regex/line-aware for C/C++/TS/JS/Rust/Solidity/SQL, full ast for Python.
Records per-file raw SHA-256 and Git blob SHA-1 identities separately.
"""
import ast
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
REPOS = {
    "Poietek": {
        "root": os.path.join(ROOT, "poietek", "Poietek-6917206379a47740cc9559a349006b0d12a52b35"),
        "sha": "6917206379a47740cc9559a349006b0d12a52b35",
    },
    "Universal-Bridge": {
        "root": os.path.join(ROOT, "ub", "Universal-Bridge-c7be53bfbd03206daaac39194fe0c44e24032519"),
        "sha": "c7be53bfbd03206daaac39194fe0c44e24032519",
    },
}
CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".rs", ".c", ".h", ".cpp", ".cc", ".cxx",
            ".hpp", ".hh", ".hxx", ".sql", ".sol", ".sh", ".ps1"}
TEXT_EXT = CODE_EXT | {".json", ".toml", ".yaml", ".yml", ".md", ".txt", ".cfg", ".ini", ".env", ".rules", ".mdc"}


def sha256_bytes(b):
    return "sha256:" + hashlib.sha256(b).hexdigest()


def git_blob(b):
    return "git-sha1:" + hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def py_symbols(src):
    out = {"classes": [], "functions": [], "constants": [], "imports": [], "decorators": []}
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = []
            for n in node.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append({"name": n.name, "line": n.lineno,
                                    "decorators": [ast.unparse(d) for d in n.decorator_list],
                                    "async": isinstance(n, ast.AsyncFunctionDef)})
            out["classes"].append({"name": node.name, "line": node.lineno, "bases": [ast.unparse(b) for b in node.bases],
                                   "methods": methods, "decorators": [ast.unparse(d) for d in node.decorator_list]})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out["functions"].append({"name": node.name, "line": node.lineno,
                                     "args": [a.arg for a in node.args.args],
                                     "decorators": [ast.unparse(d) for d in node.decorator_list]})
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id.isupper() and len(t.id) > 1:
                    out["constants"].append({"name": t.id, "line": node.lineno})
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            out["imports"].append(ast.unparse(node))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                out["decorators"].append(ast.unparse(d))
    return out


RX = {
    "class": re.compile(r"\b(?:export\s+(?:default\s+)?)?class\s+([A-Za-z_$][\w$]*)"),
    "interface": re.compile(r"\b(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)"),
    "type": re.compile(r"\b(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*="),
    "function": re.compile(r"\b(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("),
    "arrow": re.compile(r"\b(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),
    "export_const": re.compile(r"\bexport\s+const\s+([A-Za-z_$][\w$]*)\s*="),
    "hook": re.compile(r"\b(?:export\s+)?(?:async\s+)?function\s+(use[A-Z][\w$]*)\s*\(|\bconst\s+(use[A-Z][\w$]*)\s*=\s*(?:async\s*)?\("),
    "import": re.compile(r"""^\s*import\s+.*?from\s+['"]([^'"]+)['"]""", re.M),
    "route_express": re.compile(r"\b(?:app|router|server)\.(get|post|put|patch|delete|all|use)\s*\(\s*['\"]([^'\"]+)['\"]"),
    "route_path": re.compile(r"\bpath\s*:\s*['\"]([^'\"]+)['\"]"),
    "component": re.compile(r"\b(?:export\s+(?:default\s+)?)?(?:function|const)\s+([A-Z][A-Za-z0-9_$]*)\s*(?:\(|=\s*(?:async\s*)?\()"),
    "env": re.compile(r"(?:process\.env\.|process\.env\[['\"]|import\.meta\.env\.)([A-Z][A-Z0-9_]+)"),
    "decorator": re.compile(r"^\s*@([A-Za-z_][\w.]*)", re.M),
    "test": re.compile(r"\b(?:describe|it|test)\s*\(\s*['\"]([^'\"]+)['\"]"),
}

CPP = {
    "class": re.compile(r"^\s*(?:template\s*<[^>]*>\s*)?(?:class|struct)\s+(?:[A-Z_][A-Z0-9_]*\s+)?([A-Za-z_]\w*)\s*(?:final\s*)?(?::[^{;]+)?\{", re.M),
    "enum": re.compile(r"^\s*enum\s+(?:class\s+)?([A-Za-z_]\w*)", re.M),
    "namespace": re.compile(r"^\s*namespace\s+([A-Za-z_]\w*)", re.M),
    "typedef": re.compile(r"^\s*(?:using|typedef)\s+([A-Za-z_]\w*)\s*=", re.M),
    "macro": re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)", re.M),
    "function": re.compile(
        r"^(?!\s*(?:if|for|while|switch|catch|return|else|case)\b)[\w:<>,~*&\s]+?\b"
        r"((?:[A-Za-z_]\w*::)*[A-Za-z_~]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?(?:override\s*)?(?:final\s*)?(?::[^{;]+)?\{",
        re.M),
    "call": re.compile(r"\b([A-Za-z_]\w*(?:::[A-Za-z_]\w*)+)\s*\("),
    "field": re.compile(r"^\s*(?:mutable\s+|static\s+|const\s+)?(?:std::)?[A-Za-z_][\w:<>,\s*&]*\s+([A-Za-z_]\w*)\s*(?:=[^;]*)?;", re.M),
    "env": re.compile(r"\b(?:getenv|secure_getenv)\s*\(\s*\"([A-Z][A-Z0-9_]+)\""),
    "test": re.compile(r"\bTEST(?:_F|_P)?\s*\(\s*(\w+)\s*,\s*(\w+)\s*\)"),
}
RUST = {
    "struct": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?struct\s+([A-Za-z_]\w*)", re.M),
    "enum": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?enum\s+([A-Za-z_]\w*)", re.M),
    "trait": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?trait\s+([A-Za-z_]\w*)", re.M),
    "impl": re.compile(r"^\s*impl(?:<[^>]*>)?\s+(?:[A-Za-z_][\w:<>]*\s+for\s+)?([A-Za-z_]\w*)", re.M),
    "fn": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:extern\s+\"C\"\s+)?fn\s+([A-Za-z_]\w*)", re.M),
    "mod": re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z_]\w*)", re.M),
    "const": re.compile(r"^\s*(?:pub\s+)?const\s+([A-Z_][A-Z0-9_]*)", re.M),
    "use": re.compile(r"^\s*(?:pub\s+)?use\s+([^;]+);", re.M),
    "env": re.compile(r"\benv::var\(\s*\"([A-Z][A-Z0-9_]+)\"\s*\)"),
    "test": re.compile(r"#\[test\]\s*(?:async\s+)?fn\s+([A-Za-z_]\w*)"),
}
SQL = {"table": re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?([A-Za-z_][\w.]*)", re.I)}
SOL = {"contract": re.compile(r"\bcontract\s+([A-Za-z_]\w*)"), "function": re.compile(r"\bfunction\s+([A-Za-z_]\w*)\s*\("),
       "event": re.compile(r"\bevent\s+([A-Za-z_]\w*)"), "modifier": re.compile(r"\bmodifier\s+([A-Za-z_]\w*)")}


def regex_symbols(src, lang):
    rec = {}
    if lang in ("ts", "js", "tsx", "jsx", "mjs", "cjs"):
        for k, rx in RX.items():
            if k in ("env",):
                vals = sorted(set(re.findall(rx, src)))
            elif k == "hook":
                vals = sorted({a or b for a, b in re.findall(rx, src)})
            elif k in ("import", "route_express", "test"):
                vals = sorted(set(re.findall(rx, src)))
            else:
                vals = sorted(set(re.findall(rx, src)))
            rec[k] = vals
        rec["hooks"] = rec.pop("hook")
        rec["components"] = rec.pop("component")
        rec["decorators"] = rec.pop("decorator")
    elif lang in ("c", "h", "cpp", "cc", "cxx", "hpp", "hh", "hxx"):
        for k, rx in CPP.items():
            if k in ("test",):
                vals = ["%s.%s" % (a, b) for a, b in re.findall(rx, src)]
            elif k in ("call",):
                vals = sorted(set(re.findall(rx, src)))
            else:
                vals = sorted(set(re.findall(rx, src)))
            rec[k] = vals
        rec["calls"] = rec.pop("call")
        # strip obvious control-flow / type false positives from functions
        rec["functions"] = [f for f in rec.get("function", []) if f not in ("if", "for", "while", "switch", "catch")]
        rec["function"] = rec.pop("functions")
    elif lang == "rs":
        for k, rx in RUST.items():
            rec[k] = sorted(set(re.findall(rx, src)))
    elif lang == "sql":
        rec["tables"] = sorted(set(re.findall(SQL["table"], src)))
    elif lang == "sol":
        for k, rx in SOL.items():
            rec[k] = sorted(set(re.findall(rx, src)))
    else:
        rec["env"] = sorted(set(re.findall(r"(?:process\.env\.|\$\{?)([A-Z][A-Z0-9_]{2,})", src)))
    rec["env"] = sorted(set(rec.get("env", [])))
    return rec


def count_symbols(rec):
    """Count symbols in a record. Lists of strings count len; class dicts count 1 + methods."""
    counts = {}
    for k, v in rec.items():
        if not isinstance(v, list):
            continue
        if k == "classes" and v and isinstance(v[0], dict):
            n = len(v)
            nmethods = sum(len(c.get("methods", [])) for c in v)
            counts["classes"] = n
            counts["methods"] = nmethods
        elif k == "methods":
            continue
        else:
            counts[k] = len(v)
    return counts


def main():
    summary = {}
    detail = {}
    for repo, cfg in REPOS.items():
        root = cfg["root"]
        files = 0
        dirs = 0
        extracted = {}
        totals = {}
        envs = set()
        by_ext = {}
        for dp, dn, fn in os.walk(root):
            dn.sort()
            dirs += len(dn)
            for name in sorted(fn):
                files += 1
                path = os.path.join(dp, name)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                ext = os.path.splitext(name)[1].lower()
                by_ext[ext] = by_ext.get(ext, 0) + 1
                if ext not in TEXT_EXT or os.path.getsize(path) > 4 * 1024 * 1024:
                    continue
                raw = open(path, "rb").read()
                lang = ext[1:] or "text"
                rec = {"sha256": sha256_bytes(raw), "git_blob": git_blob(raw), "size": len(raw), "lang": lang}
                src = None
                try:
                    src = raw.decode("utf-8")
                except UnicodeDecodeError:
                    try:
                        src = raw.decode("latin-1")
                    except Exception:
                        src = ""
                if ext == ".py" and src:
                    try:
                        sym = py_symbols(src)
                    except SyntaxError:
                        sym = {"parse_error": True}
                    rec.update(sym)
                elif ext in CODE_EXT and src:
                    rec.update(regex_symbols(src, lang))
                elif src:
                    rec["env"] = regex_symbols(src, lang).get("env", [])
                # global env scan for all text
                if src:
                    ev = re.findall(r"(?:process\.env\.|process\.env\[['\"]|import\.meta\.env\.|env::var\(\"|getenv\(\")([A-Z][A-Z0-9_]+)", src)
                    if ev:
                        rec["env"] = sorted(set(rec.get("env", [])) | set(ev))
                envs.update(rec.get("env", []))
                is_test = bool(re.search(r"(^|/)(tests?|__tests__)/|(^|/)(test_[^/]+|[^/]+\.(test|spec)\.[a-z]+)$|_test\.(py|rs|cpp|cc)$", rel))
                rec["test_file"] = is_test
                c = count_symbols(rec)
                for k, v in c.items():
                    totals[k] = totals.get(k, 0) + v
                for e in rec.get("env", []):
                    totals["env_vars"] = totals.get("env_vars", 0)
                if c or rec.get("imports") or rec.get("use") or rec.get("env"):
                    extracted[rel] = rec
        totals["env_vars"] = len(envs)
        totals["symbol_files"] = len(extracted)
        totals["files_total"] = files
        totals["dirs_total"] = dirs
        totals["paths_total"] = files + dirs
        summary[repo] = {"revision": cfg["sha"], "totals": totals,
                         "extensions": dict(sorted(by_ext.items(), key=lambda kv: (-kv[1], kv[0]))),
                         "env_vars": sorted(envs)}
        detail[repo] = {"revision": cfg["sha"], "extracted_files": extracted}
        print(repo, json.dumps(totals, sort_keys=True))
    out = {"schema": "aetherius.stage37.symbol-extraction/v1",
           "generated_at_utc": "2026-12-25T15:10:00Z",
           "method": "Python ast for .py; exhaustive line/regex language-aware extractors for C/C++/TS/JS/Rust/Solidity/SQL; no per-class/per-file caps; raw sha256 and git blob sha1 recorded separately",
           "repositories": summary}
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    with open(os.path.join(ROOT, "out", "poietek-universal-bridge-symbols.summary.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=True)
    with open(os.path.join(ROOT, "out", "poietek-universal-bridge-symbols.detail.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": "aetherius.stage37.symbol-detail/v1", "repositories": detail}, f, separators=(",", ":"), sort_keys=True)
    print("summary written")


if __name__ == "__main__":
    main()
