#!/usr/bin/env python3
"""Automatic requirement-to-evidence dependency analysis.

Reads acceptance decisions (append-only read) and detects which accepted
requirements are affected by changed or missing implementation/test files or
missing/changed clean-runner report files. It never auto-accepts; renewing a
binding still requires fresh clean-runner evidence and a reviewed decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

SCHEMA = "aetherius.evidence-dependencies/v1"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _role(path: str) -> str:
    p = path.lower()
    if "/tests/" in "/" + p or p.startswith("tests/") or p.startswith("tests-ts/") or "test_" in Path(p).name:
        return "test"
    return "implementation"


def build_graph(root: Path):
    root = Path(root)
    dec_dir = root / "programme/verification/decisions"
    graph = {}
    for p in sorted(dec_dir.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("decision") not in ("accepted", "accepted_with_conditions"):
            continue
        rid = d.get("requirement_id")
        ev = d.get("evidence") or {}
        files = ev.get("implementation_files") or {}
        graph[rid] = {
            "decision_path": str(p.relative_to(root)),
            "files": {f: {"bound_sha256": sha, "role": _role(f)} for f, sha in sorted(files.items())},
            "clean_runner_report": ev.get("clean_runner_report"),
            "clean_runner_report_sha256": ev.get("clean_runner_report_sha256"),
            "test_run_id": ev.get("test_run_id"),
            "commit": ev.get("commit"),
            "criteria_binding": ev.get("criteria_binding"),
            "assurance_level": ev.get("assurance_level"),
        }
    return graph


def analyze(root: Path):
    root = Path(root)
    graph = build_graph(root)
    affected = {}
    current = []
    for rid in sorted(graph):
        g = graph[rid]
        reasons = []
        changed, missing = [], []
        for f, meta in g["files"].items():
            target = root / f
            if not target.is_file():
                missing.append({"path": f, "role": meta["role"], "reason": "bound_file_missing"})
                continue
            if _sha(target) != meta["bound_sha256"]:
                changed.append({"path": f, "role": meta["role"], "reason": "bound_file_changed"})
        report = g.get("clean_runner_report")
        report_status = "not_bound"
        if report:
            rp = root / report
            if not rp.is_file():
                report_status = "missing"
            elif g.get("clean_runner_report_sha256") and _sha(rp) != g["clean_runner_report_sha256"]:
                report_status = "changed"
            else:
                report_status = "current"
        if changed or missing or report_status in ("missing", "changed"):
            affected[rid] = {
                "changed_files": changed, "missing_files": missing,
                "clean_runner_report": report, "report_status": report_status,
                "reaccept_required": True, "auto_accepted": False,
                "recommended_action": "rerun cited tests in clean runner and perform reviewed rebind",
            }
            reasons.extend([x["path"] for x in changed + missing])
            if report_status in ("missing", "changed"):
                reasons.append(report or "report")
        else:
            current.append(rid)
    return {
        "schema": SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "requirements_accepted": len(graph),
        "current": current,
        "affected": affected,
        "summary": {"current": len(current), "affected": len(affected),
                    "changed_files": sum(len(v["changed_files"]) for v in affected.values()),
                    "missing_files": sum(len(v["missing_files"]) for v in affected.values())},
        "policy": "Analysis only. Never auto-accepts; preserves historical decisions and requires fresh clean-runner evidence + review for rebinding.",
    }


def impact_of_changes(root: Path, changed_paths):
    """Return affected requirements for a supplied changed path set only."""
    root = Path(root)
    graph = build_graph(root)
    changed_paths = set(changed_paths)
    out = {}
    for rid in sorted(graph):
        g = graph[rid]
        hits = []
        for f, meta in g["files"].items():
            if f in changed_paths:
                hits.append({"path": f, "role": meta["role"], "reason": "changed_path_matches_binding"})
            elif not (root / f).is_file():
                hits.append({"path": f, "role": meta["role"], "reason": "bound_file_missing"})
        report = g.get("clean_runner_report")
        if report and (report in changed_paths or not (root / report).is_file()):
            hits.append({"path": report, "role": "clean_runner_report",
                         "reason": "report_missing" if not (root / report).is_file() else "report_changed"})
        if hits:
            out[rid] = {"reasons": hits, "reaccept_required": True, "auto_accepted": False}
    return out


def renew_binding(decision_path: Path, report_path: Path, report_sha256: str, commit: str,
                  test_run_id: int, root: Path):
    """Return a reviewed-binding update object; caller must persist via review process.

    Verifies the replacement report exists and its digest matches; updates
    implementation file digests to current bytes. Does not change criteria or
    reviewer verdicts, and does not accept a requirement by itself.
    """
    root = Path(root)
    report_path = Path(report_path)
    if not report_path.is_file():
        raise ValueError("replacement clean-runner report missing")
    if _sha(report_path) != report_sha256:
        raise ValueError("replacement report digest mismatch")
    d = json.loads(Path(decision_path).read_text(encoding="utf-8"))
    ev = d.setdefault("evidence", {})
    ev["clean_runner_report"] = str(report_path.relative_to(root)) if report_path.is_absolute() else str(report_path)
    ev["clean_runner_report_sha256"] = report_sha256
    ev["commit"] = commit
    ev["test_run_id"] = int(test_run_id)
    ev["implementation_files"] = {f: _sha(root / f) for f in sorted(ev.get("implementation_files") or {}) if (root / f).is_file()}
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="")
    ap.add_argument("--changed", nargs="*", default=None)
    args = ap.parse_args()
    root = Path(args.root)
    rep = analyze(root) if args.changed is None else {
        "schema": SCHEMA, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "changed_paths": args.changed, "affected": impact_of_changes(root, args.changed),
        "policy": "Analysis only; never auto-accepts.",
    }
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
    print(json.dumps(rep.get("summary", {"affected": len(rep.get("affected", {}))}), sort_keys=True))


if __name__ == "__main__":
    main()
