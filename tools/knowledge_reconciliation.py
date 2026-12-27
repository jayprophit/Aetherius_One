#!/usr/bin/env python3
"""Deterministic knowledge ingestion/reconciliation with provenance preservation.

Scans accessible repository knowledge (Markdown, text, JSON, YAML), computes
provenance hashes, groups exact and near duplicates without discarding source
references, extracts requirement/capability references and reconciles them
against the authoritative registry. It never fabricates missing source content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

SCHEMA = "aetherius.knowledge-reconciliation/v1"
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml"}
SKIP_DIRS = {".git", ".harness-state", ".work", "node_modules", "__pycache__", ".pi", "dist", "build"}
REQ_RE = re.compile(r"(?<!CAP-)\bINF-\d{3,4}\b")
CAP_RE = re.compile(r"\bCAP-[A-Z]+-\d{4}\b")
MAX_BYTES = 2_000_000


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _norm(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


def _tokens(text: str):
    return frozenset(_norm(text).split())


def _jaccard(a, b):
    if not a and not b:
        return 1.0
    return len(a & b) / max(1, len(a | b))


def scan_files(root: Path, dirs):
    out = []
    for d in dirs:
        base = root / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if "knowledge-reconciliation" in p.name:
                continue
            raw = p.read_bytes()
            if len(raw) > MAX_BYTES:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            out.append({"path": str(p.relative_to(root)), "bytes": len(raw),
                        "sha256": _sha(raw), "text": text})
    return out


def reconcile(root: Path, dirs=("docs", "registry", "reports", "programme"), near_threshold=0.9):
    root = Path(root)
    docs = scan_files(root, dirs)
    cross_path = root / "registry/REQUIREMENT_CROSSWALK.json"
    known_ids = set()
    if cross_path.is_file():
        cross = json.loads(cross_path.read_text(encoding="utf-8"))
        known_ids = {r.get("requirement_id") for r in cross.get("requirements", [])}
    by_hash = defaultdict(list)
    contents = {}
    for d in docs:
        by_hash[d["sha256"]].append(d["path"])
        contents[d["sha256"]] = d
    unique_docs = []
    for digest, paths in sorted(by_hash.items(), key=lambda kv: kv[1][0]):
        d = contents[digest]
        unique_docs.append({"sha256": digest, "paths": sorted(paths), "bytes": d["bytes"],
                            "representative": sorted(paths)[0]})
    # Near duplicates: compare normalized token sets only within similar byte-size buckets.
    near_groups = []
    seen = set()
    buckets = defaultdict(list)
    for d in unique_docs:
        if d["bytes"] < 40:
            continue
        buckets[d["bytes"] // max(1, d["bytes"] // 20 + 1) if d["bytes"] else 0].append(d)
    # Use a stable size-ratio bucketing (20 buckets by byte size) to bound comparisons.
    by_bucket = defaultdict(list)
    for d in unique_docs:
        if d["bytes"] >= 40:
            by_bucket[min(19, int(d["bytes"] ** 0.5) // 2)].append(d)
    for bucket in sorted(by_bucket):
        items = by_bucket[bucket]
        tok = {d["sha256"]: _tokens(contents[d["sha256"]]["text"]) for d in items}
        for i in range(len(items)):
            a = items[i]
            if a["sha256"] in seen:
                continue
            group = [a["paths"]]
            for j in range(i + 1, len(items)):
                b = items[j]
                if b["sha256"] in seen:
                    continue
                if _jaccard(tok[a["sha256"]], tok[b["sha256"]]) >= near_threshold:
                    group.append(b["paths"])
                    seen.add(b["sha256"])
            if len(group) > 1:
                near_groups.append(sorted(group))
                seen.add(a["sha256"])
    # Extract references with all provenance paths.
    refs = defaultdict(lambda: {"paths": set(), "count": 0})
    docs_with_refs = 0
    for d in docs:
        rids = set(REQ_RE.findall(d["text"]))
        cids = set(CAP_RE.findall(d["text"]))
        if rids or cids:
            docs_with_refs += 1
        for rid in rids:
            refs[rid]["paths"].add(d["path"])
            refs[rid]["count"] += 1
        for cid in cids:
            refs[cid]["paths"].add(d["path"])
            refs[cid]["count"] += 1
    reference_records = []
    unregistered = []
    for rid in sorted(refs):
        entry = {"id": rid, "kind": "requirement" if rid.startswith("INF-") else "capability",
                 "occurrences": refs[rid]["count"], "source_paths": sorted(refs[rid]["paths"]),
                 "registered_in_crosswalk": rid in known_ids if rid.startswith("INF-") else None}
        reference_records.append(entry)
        if rid.startswith("INF-") and rid not in known_ids:
            unregistered.append(rid)
    myco = None
    myco_path = root / "registry/MYCO_AND_COMPETITOR_CAPABILITY_INTEGRATION.json"
    if myco_path.is_file():
        m = json.loads(myco_path.read_text(encoding="utf-8"))
        cands = (m.get("candidates") or m.get("candidate_work_packages") or
                 m.get("work_packages") or [])
        if isinstance(cands, dict):
            cands = list(cands.values())
        myco = {"source": "registry/MYCO_AND_COMPETITOR_CAPABILITY_INTEGRATION.json",
                "sha256": _sha(myco_path.read_bytes()),
                "candidate_count": len(cands),
                "allocated_permanent_ids": sum(1 for c in cands if isinstance(c, dict) and c.get("permanent_requirement_id")),
                "dedupe_status_counts": {str(s): sum(1 for c in cands if isinstance(c, dict) and c.get("dedupe_status") == s)
                                         for s in sorted({c.get("dedupe_status") for c in cands if isinstance(c, dict)})},
                "missing_original_attachment_preserved": True}
    report = {
        "schema": SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root": str(root),
        "scope_directories": list(dirs),
        "documents_scanned": len(docs),
        "documents_with_references": docs_with_refs,
        "bytes_scanned": sum(d["bytes"] for d in docs),
        "unique_content_hashes": len(unique_docs),
        "exact_duplicate_groups": [sorted(v) for v in by_hash.values() if len(v) > 1],
        "near_duplicate_groups": sorted(near_groups),
        "reference_count": len(reference_records),
        "reference_records": reference_records,
        "unregistered_requirement_references": unregistered,
        "myco_supplementary": myco,
        "policy": "No source discarded; exact and near duplicate groups keep all provenance paths. Missing original MyCo attachment is not fabricated or replaced.",
    }
    report["counts"] = {
        "exact_duplicate_groups": len(report["exact_duplicate_groups"]),
        "near_duplicate_groups": len(report["near_duplicate_groups"]),
        "references": len(reference_records),
        "unregistered_requirement_references": len(unregistered),
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="reports/stage73-knowledge-reconciliation.json")
    ap.add_argument("--dirs", default="docs,registry,reports,programme")
    args = ap.parse_args()
    report = reconcile(Path(args.root), tuple(x for x in args.dirs.split(",") if x))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"documents_scanned": report["documents_scanned"],
                      "unique_content_hashes": report["unique_content_hashes"],
                      "counts": report["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
