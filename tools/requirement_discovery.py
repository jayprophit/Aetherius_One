#!/usr/bin/env python3
"""Stage 87 requirement discovery pipeline for the 576 unmapped original requirements.

Produces candidate evidence only; never mutates the crosswalk and never promotes a
semantic match to implementation or acceptance.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STOP = {"the", "and", "for", "with", "from", "into", "that", "this", "system", "management", "support", "based", "using", "multi", "global", "public", "universal", "intelligent", "intelligence", "platform", "engine", "service", "services", "tool", "tools", "application", "applications"}
SCAN_EXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".md", ".json", ".yml", ".yaml", ".sh", ".c", ".h"}
SKIP_DIRS = {".git", "node_modules", ".harness-state", "__pycache__", "data", "assets"}


def tokens_for(name):
    toks = [t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9]+", name or "")]
    return sorted({t for t in toks if len(t) >= 4 and t not in STOP})[:6]


def build_index(root):
    files = []; tests = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for n in names:
            p = Path(base) / n; rel = str(p.relative_to(root))
            if p.suffix.lower() not in SCAN_EXT: continue
            if rel.startswith(("reports/", "programme/verification/", "assessments/", "creation/generated/")) and p.suffix.lower() == ".json":
                continue
            try:
                if p.stat().st_size > 400000: continue
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            low_path = rel.lower(); low_text = text.lower()
            files.append({"path": rel, "path_low": low_path, "text_low": low_text, "size": len(text)})
            if "tests" in rel.lower() or Path(rel).name.startswith("test_"):
                for m in re.finditer(r"def\s+(test_[A-Za-z0-9_]+)", text):
                    tests.append({"path": rel, "name": m.group(1)})
    return files, tests


def discover(root=ROOT, crosswalk_path=None, output=None):
    root = Path(root)
    cw = json.loads(Path(crosswalk_path or root / "registry/REQUIREMENT_CROSSWALK.json").read_text())
    unmapped = [r for r in cw["requirements"] if not r.get("implementation_evidence")]
    files, tests = build_index(root)
    test_index = []
    for t in tests:
        name_low = t["name"].lower()
        test_index.append({**t, "path_low": t["path"].lower(), "name_low": name_low})
    records = []
    for r in unmapped:
        rid = r["requirement_id"]; name = r.get("name", ""); toks = tokens_for(name)
        candidates = []
        if toks:
            for f in files:
                matched = [t for t in toks if t in f["path_low"] or t in f["text_low"]]
                if not matched: continue
                path_matches = [t for t in toks if t in f["path_low"]]
                score = len(path_matches) * 3 + len(matched)
                if score < 2: continue
                candidates.append({"path": f["path"], "score": score, "matched_tokens": matched,
                                   "path_token_matches": path_matches,
                                   "test_file": "tests" in f["path_low"] or Path(f["path"]).name.startswith("test_")})
        test_candidates = []
        for t in test_index:
            matched = [tok for tok in toks if tok in t["name_low"]]
            if matched:
                test_candidates.append({"path": t["path"], "test": t["name"], "matched_tokens": matched})
        candidates.sort(key=lambda x: (-x["score"], x["path"])); test_candidates.sort(key=lambda x: (-len(x["matched_tokens"]), x["path"], x["test"]))
        candidates = candidates[:10]; test_candidates = test_candidates[:10]
        if test_candidates and candidates:
            classification = "candidate_evidence_requires_validation"
        elif candidates or test_candidates:
            classification = "candidate_evidence_incomplete_requires_validation"
        else:
            classification = "investigated_absent_in_current_evidence_index"
        records.append({"requirement_id": rid, "name": name, "tokens": toks,
                        "classification": classification,
                        "candidate_files": candidates, "candidate_tests": test_candidates,
                        "automatic_mapping": False, "automatic_acceptance": False,
                        "next_action": "manually validate candidate evidence and implement/qualify missing functionality"})
    summary = {"requirements_total": len(cw["requirements"]), "unmapped_investigated": len(unmapped),
               "candidate_evidence_requires_validation": sum(1 for x in records if x["classification"] == "candidate_evidence_requires_validation"),
               "candidate_evidence_incomplete_requires_validation": sum(1 for x in records if x["classification"] == "candidate_evidence_incomplete_requires_validation"),
               "investigated_absent_in_current_evidence_index": sum(1 for x in records if x["classification"] == "investigated_absent_in_current_evidence_index"),
               "crosswalk_mutated": False, "auto_acceptances": 0}
    report = {"schema": "aetherius.requirement-discovery/v1", "stage": 87,
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "method": "deterministic token/path/test-name candidate discovery; semantic candidates are not implementation proof and require validation",
              "summary": summary, "records": records}
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True); Path(output).write_text(json.dumps(report, indent=1) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default=str(ROOT)); ap.add_argument("--out", required=True)
    args = ap.parse_args(); rep = discover(root=args.root, output=args.out)
    print(json.dumps(rep["summary"], indent=1)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
