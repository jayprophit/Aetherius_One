#!/usr/bin/env python3
"""Deterministic requirements discovery and evidence indexing engine (B009-A).

Remediation of AONE-DISC-F001..F012: configurable multi-root/multi-repository
indexing, Python AST + heuristic multi-language adapters, exact symbol and
test-node digests, nested/standalone test discovery, recursive docs, import-based
source-to-test candidates, failure/exclusion reporting, dependency discovery,
permanent-ID validation, revision binding, and deterministic semantic synonym
suggestions. Candidates are never automatically promoted to mappings or acceptance.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re

TOOL_VERSION = "requirements-discovery/2"
STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "into", "that", "this", "are", "was", "will", "shall",
    "must", "able", "using", "use", "based", "all", "any", "system", "systems", "support",
    "supports", "capability", "capabilities", "requirement", "requirements", "service",
    "services", "data", "user", "users", "application", "applications", "management",
    "engine", "layer",
})
SYNONYMS = {
    "backup": {"archive", "restore", "recovery", "vault"},
    "credential": {"secret", "password", "token", "vault"},
    "verification": {"verify", "validate", "attestation", "evidence"},
    "identity": {"signature", "key", "enrollment", "authentication"},
    "budget": {"cost", "reservation", "billing", "spend"},
    "queue": {"task", "lease", "worker", "durable"},
    "federation": {"peer", "remote", "bridge", "hive"},
    "requirements": {"crosswalk", "traceability", "overlay"},
    "security": {"permission", "policy", "rbac", "audit"},
    "publisher": {"publication", "release", "manifest", "integrity"},
}
DEFAULT_ROOTS = ["harness", "tools", "ide", "web", "extensions", "agents", "departments", "research", "second-brain"]
EXCLUDE_NAMES = frozenset({".git", "node_modules", "__pycache__", "references", "dist", "build", ".venv"})
PY_EXT = {".py"}
HEURISTIC_EXT = {".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
                 ".jsx": "javascript", ".rs": "rust", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp",
                 ".swift": "swift", ".kt": "kotlin", ".java": "java", ".go": "go", ".s": "assembly",
                 ".sql": "sql", ".sh": "shell", ".html": "html", ".css": "css", ".yaml": "yaml", ".yml": "yaml"}
DOC_EXT = {".md": "markdown", ".txt": "text", ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".rst": "rst"}
TOKEN_RE = re.compile(r"[a-z0-9]+")
TEST_NODE_RE = re.compile(r"test_[A-Za-z0-9_]+")
HEUR_SYMBOL_RE = re.compile(r"(?:class|interface|function|def|fn|struct|enum|type|const)\s+([A-Za-z_][A-Za-z0-9_]*)")
REQ_ID_RE = re.compile(r"[A-Z]{2,6}-[0-9]{3,6}")


def tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall((text or "").lower()) if len(t) >= 3 and t not in STOPWORDS}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sym_tokens(path: str, symbol: str, doc: str = "", parser: str = "python_ast") -> set[str]:
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return tokens(stem) | tokens(symbol.replace(".", " ")) | tokens(doc)


def _imports_python(tree):
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                mods.add(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return sorted(mods)


def _module_path(rel: str) -> str:
    p = rel[:-3] if rel.endswith(".py") else rel
    return p.replace("/", ".")


def _excluded(path: Path, root: Path, exclusions: list) -> str | None:
    rel = path.relative_to(root).as_posix()
    for part in path.relative_to(root).parts:
        if part in EXCLUDE_NAMES:
            return "excluded_directory:" + part
    for rule in exclusions:
        if rel == rule or rel.startswith(rule.rstrip("/") + "/"):
            return "excluded_config:" + rule
    return None


def index_repository(root, *, include_roots=None, exclude_roots=None, repository=None) -> dict:
    root = Path(root)
    include_roots = list(include_roots or DEFAULT_ROOTS)
    exclude_roots = list(exclude_roots or [])
    sources, tests, workflows, docs, errors, excluded, dependencies = [], [], [], [], [], [], {}
    parser_counts = {}

    def add_source(rel, symbol, kind, data, doc_tokens, parser, deps):
        parser_counts[parser] = parser_counts.get(parser, 0) + 1
        sources.append({"path": rel, "symbol": symbol, "kind": kind, "parser": parser,
                        "file_digest": _sha(data),
                        "symbol_digest": "sha256:" + _sha((rel + "|" + symbol).encode() + data),
                        "tokens": sorted(_sym_tokens(rel, symbol, doc_tokens, parser))})

    for base_name in include_roots:
        base = root / base_name
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dpath = Path(dirpath)
            keep = []
            for d in sorted(dirnames):
                if d in EXCLUDE_NAMES:
                    excluded.append({"path": (dpath / d).relative_to(root).as_posix(), "reason": "excluded_directory:" + d})
                else:
                    keep.append(d)
            dirnames[:] = keep
            for fn in sorted(filenames):
                path = dpath / fn
                ext = path.suffix.lower()
                if ext not in PY_EXT and ext not in HEURISTIC_EXT and ext not in DOC_EXT:
                    continue
                rel = path.relative_to(root).as_posix()
                ex = _excluded(path, root, exclude_roots)
                if ex:
                    excluded.append({"path": rel, "reason": ex})
                    continue
                try:
                    data = path.read_bytes()
                except OSError as exc:
                    errors.append({"path": rel, "error": type(exc).__name__})
                    continue
                if ext in DOC_EXT and not rel.startswith(("docs/", "programme/")):
                    continue
                if ext in DOC_EXT:
                    docs.append({"path": rel, "digest": "sha256:" + _sha(data), "parser": "file_text",
                                 "tokens": sorted(tokens(path.stem.replace("_", " ").replace("-", " "))),
                                 "format": DOC_EXT[ext]})
                    continue
                if rel.startswith("harness/tests/") or "/tests/" in "/" + rel:
                    continue
                if base_name == "harness" and "tests" in Path(rel).parts:
                    pass
                if ext in PY_EXT:
                    try:
                        tree = ast.parse(data.decode("utf-8", errors="replace"))
                    except (SyntaxError, ValueError) as exc:
                        errors.append({"path": rel, "error": type(exc).__name__})
                        continue
                    deps = _imports_python(tree)
                    dependencies[rel] = deps
                    for node in tree.body:
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            add_source(rel, node.name, "function", data, ast.get_docstring(node) or "", "python_ast", deps)
                        elif isinstance(node, ast.ClassDef):
                            doc = ast.get_docstring(node) or ""
                            add_source(rel, node.name, "class", data, doc, "python_ast", deps)
                            for item in node.body:
                                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                                    sym = node.name + "." + item.name
                                    add_source(rel, sym, "method", data, ast.get_docstring(item) or doc, "python_ast", deps)
                else:
                    # Heuristic adapter for non-Python languages; explicitly labelled heuristic.
                    try:
                        text = data.decode("utf-8", errors="replace")
                    except Exception:
                        errors.append({"path": rel, "error": "decode"})
                        continue
                    lang = HEURISTIC_EXT[ext]
                    deps = sorted(set(re.findall(r"(?:import|from|require|use|include)\s+[^\n;]+", text)))[:20]
                    dependencies[rel] = deps
                    found = False
                    for m in HEUR_SYMBOL_RE.finditer(text):
                        found = True
                        add_source(rel, m.group(1), "declaration_" + lang, data, "", "heuristic_regex:" + lang, deps)
                    if not found:
                        add_source(rel, path.stem, "file_" + lang, data, "", "heuristic_regex:" + lang, deps)

    tdir = root / "harness" / "tests"
    if tdir.is_dir():
        for path in sorted(tdir.rglob("test_*.py")):
            rel = path.relative_to(root).as_posix()
            try:
                data = path.read_bytes()
                tree = ast.parse(data.decode("utf-8", errors="replace"))
            except (OSError, SyntaxError, ValueError) as exc:
                errors.append({"path": rel, "error": type(exc).__name__})
                continue
            imports = _imports_python(tree)
            file_digest = "sha256:" + _sha(data)

            def walk_tests(node, prefix):
                for item in getattr(node, "body", []):
                    if isinstance(item, ast.ClassDef):
                        walk_tests(item, prefix + [item.name])
                    elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and TEST_NODE_RE.match(item.name):
                        test_node = ".".join(prefix + [item.name])
                        segment = ast.get_source_segment(data.decode("utf-8", errors="replace"), item) or item.name
                        seg_digest = "sha256:" + _sha(segment.encode("utf-8"))
                        parser_counts["python_ast_test"] = parser_counts.get("python_ast_test", 0) + 1
                        tests.append({"path": rel, "test": test_node, "file_digest": file_digest,
                                      "node_digest": seg_digest, "line": getattr(item, "lineno", None),
                                      "imports": imports,
                                      "tokens": sorted(tokens(test_node.replace("_", " ")))})
            walk_tests(tree, [])
    wdir = root / ".github" / "workflows"
    if wdir.is_dir():
        for path in sorted(wdir.glob("*.y*ml")):
            try:
                data = path.read_bytes()
            except OSError as exc:
                errors.append({"path": path.relative_to(root).as_posix(), "error": type(exc).__name__})
                continue
            workflows.append({"path": path.relative_to(root).as_posix(), "digest": "sha256:" + _sha(data),
                              "tokens": sorted(tokens(path.stem.replace("-", " ")))})
    ddir = root / "docs"
    if ddir.is_dir():
        for path in sorted(ddir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in DOC_EXT:
                continue
            rel = path.relative_to(root).as_posix()
            ex = _excluded(path, root, exclude_roots)
            if ex:
                excluded.append({"path": rel, "reason": ex})
                continue
            try:
                data = path.read_bytes()
            except OSError as exc:
                errors.append({"path": rel, "error": type(exc).__name__})
                continue
            docs.append({"path": rel, "digest": "sha256:" + _sha(data), "parser": "file_text",
                         "tokens": sorted(tokens(path.stem.replace("_", " ").replace("-", " "))),
                         "format": DOC_EXT[path.suffix.lower()]})
    # Dependencies: detect simple cycles and duplicate symbol declarations.
    duplicate_symbols = {}
    for s in sources:
        duplicate_symbols.setdefault(s["symbol"], set()).add(s["path"])
    duplicates = {k: sorted(v) for k, v in duplicate_symbols.items() if len(v) > 1}
    cycles = []
    dep_map = {rel: [d for d in deps] for rel, deps in dependencies.items()}
    for rel in sorted(dep_map):
        for dep in dep_map[rel]:
            if any(x["path"] == dep for x in sources) and rel in dependencies.get(dep, []):
                cycles.append(sorted([rel, dep]))
    return {"sources": sources, "tests": tests, "workflows": workflows, "docs": docs,
            "errors": errors, "excluded": excluded, "dependencies": dependencies,
            "duplicate_symbols": duplicates, "circular_dependencies": cycles[:50],
            "parser_counts": parser_counts, "include_roots": include_roots,
            "exclude_roots": exclude_roots, "repository": repository}


def _score(req_tokens: set[str], candidate_tokens, *, semantic=False):
    expanded = set(req_tokens)
    if semantic:
        for t in list(req_tokens):
            expanded |= SYNONYMS.get(t, set())
    shared = sorted(req_tokens & set(candidate_tokens))
    semantic_shared = sorted((expanded - req_tokens) & set(candidate_tokens))
    return sum(len(t) for t in shared) * 2 + sum(len(t) for t in semantic_shared), shared, semantic_shared


def candidates_for(requirement_id: str, name: str, index: dict, *, max_candidates: int = 5) -> list[dict]:
    rt = tokens(name)
    if not rt:
        return []
    scored = []
    for src in index["sources"]:
        score, shared, sem = _score(rt, src["tokens"], semantic=True)
        if score <= 0:
            continue
        scored.append((score, src, shared, sem))
    scored.sort(key=lambda x: (-x[0], x[1]["path"], x[1]["symbol"]))
    out = []
    for score, src, shared, sem in scored[:max_candidates]:
        mod = _module_path(src["path"])
        best_test = None
        for t in index["tests"]:
            imported = any(imp == mod or imp.startswith(mod + ".") or mod.startswith(imp + ".") or imp.endswith("." + mod) for imp in t.get("imports", []))
            tscore, tshared, _ = _score(set(shared) | rt, t["tokens"], semantic=False)
            prior = 1000 if imported else tscore
            if (imported or tshared) and (best_test is None or prior > best_test[0]):
                basis = "import_path_match" if imported else "lexical_candidate_only"
                best_test = (prior, t, tshared, basis)
        test_choice = None
        if best_test:
            _, t, tshared, basis = best_test
            test_choice = {"path": t["path"], "test": t["test"], "file_digest": t["file_digest"],
                           "node_digest": t["node_digest"], "line": t.get("line"),
                           "relationship_basis": basis, "verified_relationship": False,
                           "shared_tokens": tshared}
        out.append({
            "repository": index.get("repository") or "unknown",
            "source_path": src["path"], "symbol": src["symbol"], "kind": src["kind"],
            "parser": src["parser"],
            "source_file_digest": src["file_digest"],
            "source_symbol_digest": src["symbol_digest"],
            "source_digest": src["symbol_digest"],
            "dependencies": index.get("dependencies", {}).get(src["path"], []),
            "candidate_test": test_choice,
            "mapping_rationale": ("semantic synonym overlap: " + ", ".join(sem) + "; " if sem else "") + "lexical token overlap: " + ", ".join(shared),
            "confidence": "semantic_synonym_candidate" if sem and not shared else "lexical_candidate_only",
            "missing_evidence": ["semantic review required", "candidate not automatically mapped or verified"],
            "duplicate_candidate_for": [], "review_status": "unreviewed_candidate",
        })
    return out


def validate_requirements(rows: list) -> list[dict]:
    issues = []
    seen = set()
    for i, row in enumerate(rows):
        rid = row.get("requirement_id") if isinstance(row, dict) else None
        if not isinstance(rid, str) or not REQ_ID_RE.fullmatch(rid):
            issues.append({"index": i, "error": "invalid_requirement_id", "value": str(rid)})
            continue
        if rid in seen:
            issues.append({"index": i, "error": "duplicate_requirement_id", "value": rid})
        seen.add(rid)
        if not isinstance(row.get("name"), str) or not row["name"].strip():
            issues.append({"index": i, "error": "missing_name", "value": rid})
    return issues


def discover(root, *, max_candidates: int = 5, repository: str | None = None, include_roots=None,
             exclude_roots=None, commit: str | None = None, tree: str | None = None) -> dict:
    root = Path(root)
    registry_path = root / "registry/REQUIREMENT_CROSSWALK.json"
    registry_raw = registry_path.read_bytes()
    crosswalk = json.loads(registry_raw.decode("utf-8"))
    rows = crosswalk.get("requirements")
    if not isinstance(rows, list):
        raise ValueError("invalid requirement registry")
    issues = validate_requirements(rows)
    if issues:
        raise ValueError("requirement ID integrity failure: " + json.dumps(issues[:5]))
    repository = repository or (os.environ.get("GITHUB_REPOSITORY") or ("local:" + root.resolve().name))
    index = index_repository(root, include_roots=include_roots, exclude_roots=exclude_roots, repository=repository)
    reqs = []
    usage = {}
    for row in rows:
        rid = row["requirement_id"]
        has_impl = bool(row.get("implementation_evidence"))
        state = "evidence_mapped_partial" if has_impl else "unmapped"
        entry = {"requirement_id": rid, "name": row.get("name", ""), "current_state": state,
                 "existing_evidence": {"implementation_evidence": row.get("implementation_evidence", []),
                                       "test_evidence": row.get("test_evidence", []),
                                       "integration_status": row.get("integration_status", "unmapped"),
                                       "independent_verification": bool(row.get("independent_verification"))},
                 "candidates": [], "review_status": "unmapped_no_candidate" if not has_impl else "existing_partial_mapping"}
        if not has_impl:
            cands = candidates_for(rid, row.get("name", ""), index, max_candidates=max_candidates)
            entry["candidates"] = cands
            if cands:
                entry["review_status"] = "unreviewed_candidates"
            for c in cands:
                usage.setdefault((c["source_path"], c["symbol"]), []).append(rid)
        reqs.append(entry)
    for e in reqs:
        for c in e["candidates"]:
            c["duplicate_candidate_for"] = [r for r in usage.get((c["source_path"], c["symbol"]), []) if r != e["requirement_id"]]
    unmapped = [e for e in reqs if e["current_state"] == "unmapped"]
    config = {"include_roots": list(include_roots or DEFAULT_ROOTS), "exclude_roots": list(exclude_roots or []),
              "max_candidates": max_candidates, "parser_versions": {"python": "ast3.14", "heuristic": "regex-v1"}}
    return {
        "schema": "aetherius.requirements-discovery-report/v2", "tool_version": TOOL_VERSION,
        "repository": repository, "commit": commit or os.environ.get("GITHUB_SHA"),
        "tree": tree or os.environ.get("GITHUB_TREE"),
        "requirement_registry_digest": "sha256:" + _sha(registry_raw),
        "config": config, "config_digest": "sha256:" + _sha(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()),
        "summary": {
            "requirements_total": len(reqs), "existing_evidence_mapped": len(reqs) - len(unmapped),
            "unmapped_analysed": len(unmapped),
            "unmapped_with_candidates": sum(1 for e in unmapped if e["candidates"]),
            "unmapped_without_candidates": sum(1 for e in unmapped if not e["candidates"]),
            "source_symbols_indexed": len(index["sources"]), "tests_indexed": len(index["tests"]),
            "workflows_indexed": len(index["workflows"]), "docs_indexed": len(index["docs"]),
            "parse_errors": len(index["errors"]), "excluded_paths": len(index["excluded"]),
            "duplicate_symbols": len(index["duplicate_symbols"]),
            "circular_dependency_pairs": len(index["circular_dependencies"]),
            "promotion_policy": "candidates are never automatically promoted to evidence mappings or acceptance",
        },
        "index_counts": {k: len(v) for k, v in index.items() if isinstance(v, (list, dict))},
        "parser_counts": index["parser_counts"],
        "completeness": {"errors": index["errors"], "excluded": index["excluded"],
                         "unsupported_scope": "binary archives, media and unknown extensions are not parsed"},
        "dependencies": {"files_indexed": len(index["dependencies"]),
                         "duplicate_symbols": index["duplicate_symbols"],
                         "circular_dependencies": index["circular_dependencies"]},
        "requirements": reqs,
    }


def is_stale_report(report: dict, root, *, commit: str | None = None) -> bool:
    root = Path(root)
    if report.get("requirement_registry_digest") != "sha256:" + _sha((root / "registry/REQUIREMENT_CROSSWALK.json").read_bytes()):
        return True
    if commit is not None and report.get("commit") != commit:
        return True
    return report.get("tool_version") != TOOL_VERSION


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-candidates", type=int, default=5)
    ap.add_argument("--repository", default=None)
    ap.add_argument("--include-root", action="append", default=None)
    ap.add_argument("--exclude-root", action="append", default=None)
    ap.add_argument("--commit", default=None)
    ap.add_argument("--tree", default=None)
    args = ap.parse_args(argv)
    report = discover(args.root, max_candidates=args.max_candidates, repository=args.repository,
                      include_roots=args.include_root, exclude_roots=args.exclude_root,
                      commit=args.commit, tree=args.tree)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
