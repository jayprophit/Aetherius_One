#!/usr/bin/env python3
"""Deterministic requirements discovery and evidence indexing engine (Batch A).

Indexes repository source symbols, tests, workflows, docs and digests, then
produces lexical/structural candidate mappings for every requirement. Candidates
are explicitly unreviewed lexical candidates only; this tool never promotes a
mapping to verified implementation evidence or independent acceptance.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re

STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "into", "that", "this", "are", "was",
    "will", "shall", "must", "able", "using", "use", "based", "all", "any",
    "system", "systems", "support", "supports", "capability", "capabilities",
    "requirement", "requirements", "service", "services", "data", "user",
    "users", "application", "applications", "management", "engine", "layer",
})
TOKEN_RE = re.compile(r"[a-z0-9]+")
TEST_NODE_RE = re.compile(r"test_[A-Za-z0-9_]+")


def tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall((text or "").lower()) if len(t) >= 3 and t not in STOPWORDS}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _symbol_tokens(path: str, symbol: str, doc: str = "") -> set[str]:
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return tokens(stem) | tokens(symbol.replace(".", " ")) | tokens(doc)


def index_repository(root) -> dict:
    root = Path(root)
    sources, tests, workflows, docs = [], [], [], []
    for base in ("harness", "tools"):
        b = root / base
        if not b.is_dir():
            continue
        for path in sorted(b.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if "/tests/" in "/" + rel or rel.startswith("harness/tests/"):
                continue
            try:
                raw = path.read_bytes()
                tree = ast.parse(raw.decode("utf-8", errors="replace"))
            except (OSError, SyntaxError, ValueError):
                continue
            digest = _sha(raw)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    sources.append({"path": rel, "symbol": node.name, "kind": "function",
                                    "digest": digest, "tokens": sorted(_symbol_tokens(rel, node.name, ast.get_docstring(node) or ""))})
                elif isinstance(node, ast.ClassDef):
                    doc = ast.get_docstring(node) or ""
                    sources.append({"path": rel, "symbol": node.name, "kind": "class",
                                    "digest": digest, "tokens": sorted(_symbol_tokens(rel, node.name, doc))})
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                            sym = node.name + "." + item.name
                            sources.append({"path": rel, "symbol": sym, "kind": "method",
                                            "digest": digest, "tokens": sorted(_symbol_tokens(rel, sym, ast.get_docstring(item) or doc))})
    tdir = root / "harness" / "tests"
    if tdir.is_dir():
        for path in sorted(tdir.glob("test_*.py")):
            rel = path.relative_to(root).as_posix()
            try:
                raw = path.read_bytes()
                tree = ast.parse(raw.decode("utf-8", errors="replace"))
            except (OSError, SyntaxError, ValueError):
                continue
            digest = _sha(raw)
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and TEST_NODE_RE.match(item.name):
                            test_node = node.name + "." + item.name
                            tests.append({"path": rel, "test": test_node, "digest": digest,
                                          "tokens": sorted(tokens(node.name.replace("_", " ")) | tokens(item.name.replace("_", " ")))})
    wdir = root / ".github" / "workflows"
    if wdir.is_dir():
        for path in sorted(wdir.glob("*.y*ml")):
            raw = path.read_bytes()
            workflows.append({"path": path.relative_to(root).as_posix(), "digest": _sha(raw),
                              "tokens": sorted(tokens(path.stem.replace("-", " ")))})
    ddir = root / "docs"
    if ddir.is_dir():
        for path in sorted(ddir.glob("*.md")):
            raw = path.read_bytes()
            docs.append({"path": path.relative_to(root).as_posix(), "digest": _sha(raw),
                         "tokens": sorted(tokens(path.stem.replace("_", " ")))})
    return {"sources": sources, "tests": tests, "workflows": workflows, "docs": docs}


def _score(req_tokens: set[str], candidate_tokens) -> tuple[int, list[str]]:
    shared = sorted(req_tokens & set(candidate_tokens))
    # Weight longer, more specific tokens slightly higher; deterministic tie-breaker by path/symbol.
    score = sum(len(t) for t in shared)
    return score, shared


def candidates_for(requirement_id: str, name: str, index: dict, *, max_candidates: int = 5) -> list[dict]:
    rt = tokens(name)
    if not rt:
        return []
    scored = []
    for src in index["sources"]:
        score, shared = _score(rt, src["tokens"])
        if score <= 0:
            continue
        scored.append((score, src, shared))
    scored.sort(key=lambda x: (-x[0], x[1]["path"], x[1]["symbol"]))
    out = []
    for score, src, shared in scored[:max_candidates]:
        test_choice = None
        best_test = None
        for t in index["tests"]:
            ts, tshared = _score(set(shared) | rt, t["tokens"])
            if tshared and (best_test is None or ts > best_test[0]):
                best_test = (ts, t, tshared)
        if best_test:
            _, t, tshared = best_test
            test_choice = {"path": t["path"], "test": t["test"], "digest": "sha256:" + t["digest"],
                           "shared_tokens": tshared}
        out.append({
            "repository": "jayprophit/Aetherius_One",
            "source_path": src["path"],
            "symbol": src["symbol"],
            "kind": src["kind"],
            "source_digest": "sha256:" + src["digest"],
            "candidate_test": test_choice,
            "mapping_rationale": "lexical token overlap: " + ", ".join(shared),
            "confidence": "lexical_candidate_only",
            "missing_evidence": ["semantic review required", "candidate not automatically mapped or verified"],
            "dependencies": [],
            "duplicate_candidate_for": [],
            "review_status": "unreviewed_candidate",
        })
    return out


def discover(root, *, max_candidates: int = 5) -> dict:
    root = Path(root)
    crosswalk = json.loads((root / "registry/REQUIREMENT_CROSSWALK.json").read_text(encoding="utf-8"))
    index = index_repository(root)
    reqs = []
    candidate_symbol_usage = {}
    for row in crosswalk["requirements"]:
        rid = row["requirement_id"]
        has_impl = bool(row.get("implementation_evidence"))
        has_tests = bool(row.get("test_evidence"))
        state = "evidence_mapped_partial" if has_impl else "unmapped"
        entry = {
            "requirement_id": rid,
            "name": row.get("name", ""),
            "current_state": state,
            "existing_evidence": {
                "implementation_evidence": row.get("implementation_evidence", []),
                "test_evidence": row.get("test_evidence", []),
                "integration_status": row.get("integration_status", "unmapped"),
                "independent_verification": bool(row.get("independent_verification")),
            },
            "candidates": [],
            "review_status": "unmapped_no_candidate" if not has_impl else "existing_partial_mapping",
        }
        if not has_impl:
            cands = candidates_for(rid, row.get("name", ""), index, max_candidates=max_candidates)
            entry["candidates"] = cands
            if cands:
                entry["review_status"] = "unreviewed_candidates"
            for c in cands:
                candidate_symbol_usage.setdefault((c["source_path"], c["symbol"]), []).append(rid)
        reqs.append(entry)
    for e in reqs:
        for c in e["candidates"]:
            others = [rid for rid in candidate_symbol_usage.get((c["source_path"], c["symbol"]), []) if rid != e["requirement_id"]]
            c["duplicate_candidate_for"] = others
    unmapped = [e for e in reqs if e["current_state"] == "unmapped"]
    return {
        "schema": "aetherius.requirements-discovery-report/v1",
        "root": ".",
        "summary": {
            "requirements_total": len(reqs),
            "existing_evidence_mapped": len(reqs) - len(unmapped),
            "unmapped_analysed": len(unmapped),
            "unmapped_with_candidates": sum(1 for e in unmapped if e["candidates"]),
            "unmapped_without_candidates": sum(1 for e in unmapped if not e["candidates"]),
            "source_symbols_indexed": len(index["sources"]),
            "tests_indexed": len(index["tests"]),
            "workflows_indexed": len(index["workflows"]),
            "docs_indexed": len(index["docs"]),
            "promotion_policy": "candidates are never automatically promoted to evidence mappings or acceptance",
        },
        "index_counts": {k: len(v) for k, v in index.items()},
        "requirements": reqs,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-candidates", type=int, default=5)
    args = ap.parse_args(argv)
    report = discover(args.root, max_candidates=args.max_candidates)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
