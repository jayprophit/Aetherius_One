#!/usr/bin/env python3
"""Recursive source inventory for the Aetherius ecosystem audit.

Pure standard library. Reads authenticated GitHub recursive tree captures and repository
tarballs at exact revisions (already downloaded into audit/raw) and writes:
  audit/reports/repository_inventory.json
  audit/reports/file_inventory.jsonl.gz
  audit/reports/INVENTORY_SUMMARY.md
  audit/reports/requirements_baseline.json

Every file receives an explicit inspection outcome. Files are content-hashed and classified
by text/binary heuristics; binary or oversized payloads are explicitly marked as not
semantically decoded. This is an inventory/coverage audit, not independent functional
acceptance.
"""
import collections
import gzip
import hashlib
import json
import os
import re
import tarfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "audit", "raw")
OUT = os.path.join(ROOT, "audit", "reports")

REPOS = [
    {"name": "Genesis", "repo": "jayprophit/Genesis", "branch": "consolidation/authorized-2026-12-25",
     "ref": "5dfa029e3cb54a0e2b6021f905309083a489b8fa", "tree": "Genesis-tree.json", "tar": "Genesis.tar.gz"},
    {"name": "Aetherius_One", "repo": "jayprophit/Aetherius_One", "branch": "consolidation/pi-agent-into-aetherius-one-2026-12-25",
     "ref": "f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6", "tree": "Aetherius_One-tree.json", "tar": "Aetherius_One.tar.gz"},
    {"name": "Aetherius-OS", "repo": "jayprophit/Aetherius-OS", "branch": "consolidation/master-integration-2026-12-25",
     "ref": "537bfd1e93a24241ecba119f36f74d0c486aaf56", "tree": "Aetherius-OS-tree.json", "tar": "Aetherius-OS.tar.gz"},
    {"name": "Agent-Bridge", "repo": "jayprophit/Agent-Bridge", "branch": "main",
     "ref": "70f2c227aa8d827f29166b0df10affc5b059c1c3", "tree": "Agent-Bridge-tree.json", "tar": "Agent-Bridge.tar.gz"},
    {"name": "MAT", "repo": "jayprophit/Materials-Atlas-Table-Codex---MAT", "branch": "main",
     "ref": "14b01e55fc72d99179de3fd0fb17c56b2d2c891d", "tree": "MAT-tree.json", "tar": "MAT.tar.gz"},
    {"name": "hive-mind-rea-template", "repo": "jayprophit/hive-mind-rea-template", "branch": "main",
     "ref": "151e7ef36bcfd7e68533ca43019669e829b4805e", "tree": "hive-mind-rea-template-tree.json", "tar": "hive-mind-rea-template.tar.gz"},
]

LANG = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript/React", ".js": "JavaScript", ".jsx": "JavaScript/React",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".rs": "Rust", ".c": "C", ".h": "C/C++ header", ".cpp": "C++",
    ".cc": "C++", ".hpp": "C++ header", ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift",
    ".sh": "Shell", ".ps1": "PowerShell", ".sql": "SQL", ".md": "Markdown", ".yaml": "YAML", ".yml": "YAML",
    ".json": "JSON", ".jsonl": "JSON Lines", ".toml": "TOML", ".ini": "INI", ".cfg": "Config", ".csv": "CSV",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".svg": "SVG", ".xml": "XML", ".txt": "Text",
}
TEXT_EXT = set(LANG) | {".gitignore", ".gitattributes", ".env.example", ".lock", ".rst", ".tex", ".bib", ".epub"}
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".tgz", ".tar", ".whl",
              ".db", ".sqlite", ".sqlite3", ".bin", ".pt", ".pth", ".npy", ".npz", ".so", ".dll", ".dylib",
              ".exe", ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".wav", ".mp4", ".mov", ".wasm"}
CONFIG_NAMES = {"package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "Makefile",
                "Dockerfile", "docker-compose.yml", "tsconfig.json", "vite.config.ts", "vite.config.js"}
DOC_RE = re.compile(r"(^|/)(README|CHANGELOG|CONTRIBUTING|SECURITY|LICENSE|NOTICE|STATUS|ARCHITECTURE|MIGRATION|LICENSING)[^/]*$", re.I)
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)(test_|.*_test\.|.*\.test\.|.*\.spec\.)", re.I)
PLACEHOLDER_RE = re.compile(rb"TODO|FIXME|PLACEHOLDER|NotImplementedError|pass\s*#\s*placeholder", re.I)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(path):
    base = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    if TEST_RE.search(path):
        return "test"
    if DOC_RE.search(path) or ext in (".md", ".rst", ".txt") and "docs/" in path.lower():
        return "documentation"
    if base in CONFIG_NAMES or ext in (".toml", ".yaml", ".yml", ".ini", ".cfg", ".json") and (
            "/" not in path or path.startswith(("config", ".github/", "registry/", "data/schema/"))):
        return "configuration"
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".woff", ".woff2", ".ttf", ".otf",
               ".mp3", ".wav", ".mp4", ".mov"):
        return "asset"
    if ext in (".zip", ".gz", ".tgz", ".tar", ".whl", ".db", ".sqlite", ".sqlite3"):
        return "archive_or_data"
    if ext in LANG and LANG[ext] not in ("Markdown", "YAML", "JSON", "TOML", "INI", "Config", "Text"):
        return "source"
    if ext in (".md", ".rst", ".txt", ".tex"):
        return "documentation"
    return "other"


def scan_tar(repo, tree_files):
    path = os.path.join(RAW, repo["tar"])
    archive_sha = sha256_file(path)
    records = []
    seen = set()
    conflicts = []
    with tarfile.open(path, "r:gz") as tf:
        for m in tf:
            if not m.isfile():
                continue
            parts = m.name.split("/", 1)
            if len(parts) != 2:
                continue
            rel = parts[1]
            seen.add(rel)
            trec = tree_files.get(rel)
            f = tf.extractfile(m)
            if f is None:
                continue
            data = f.read()
            content_sha = hashlib.sha256(data).hexdigest()
            ext = os.path.splitext(rel)[1].lower()
            base = os.path.basename(rel)
            is_binary_ext = ext in BINARY_EXT
            has_nul = b"\x00" in data[:8192]
            is_text = (not is_binary_ext) and (not has_nul)
            if is_text:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    is_text = False
                    text = None
            else:
                text = None
            line_count = (text.count("\n") + (1 if text and not text.endswith("\n") else 0)) if is_text else None
            flags = []
            if len(data) == 0:
                flags.append("empty")
            if is_text and PLACEHOLDER_RE.search(data):
                flags.append("placeholder_or_todo_marker")
            if is_text and re.search(r"Superseded by.*Genesis-Model|older duplicate/subset", text, re.I):
                flags.append("conflicting_architecture_statement")
                conflicts.append({"path": rel, "finding": "README claims Genesis-Model supersedes this repository"})
            oversized = len(data) > 10_000_000
            if oversized:
                outcome = "content_hashed_oversized_semantic_review_pending"
            elif is_binary_ext or not is_text:
                outcome = "content_hashed_binary_not_semantically_decoded"
            else:
                outcome = "content_hashed_text_scanned"
            rec = {
                "repo": repo["name"], "repo_full_name": repo["repo"], "branch": repo["branch"],
                "ref": repo["ref"], "path": rel,
                "git_blob_sha": trec.get("sha") if trec else None,
                "tree_size": trec.get("size") if trec else None,
                "archive_size": len(data), "content_sha256": content_sha,
                "extension": ext or "(none)", "language": LANG.get(ext, "Binary" if not is_text else "Text/Other"),
                "category": classify(rel), "text": is_text, "line_count": line_count,
                "inspection_status": outcome, "flags": flags,
                "is_test": bool(TEST_RE.search(rel)), "is_doc": bool(DOC_RE.search(rel)),
                "is_dependency_manifest": base in CONFIG_NAMES or base in ("package-lock.json", "requirements.txt", "pnpm-lock.yaml"),
            }
            records.append(rec)
    missing_from_archive = sorted(set(tree_files) - seen)
    extra_in_archive = sorted(seen - set(tree_files))
    return records, archive_sha, conflicts, missing_from_archive, extra_in_archive


def scan_repo(repo):
    tree = json.load(open(os.path.join(RAW, repo["tree"]), encoding="utf-8"))
    tree_files = {x["path"]: x for x in tree.get("tree", []) if x.get("type") == "blob"}
    dirs = [x for x in tree.get("tree", []) if x.get("type") == "tree"]
    records, archive_sha, conflicts, missing, extra = scan_tar(repo, tree_files)
    # duplicates within repository
    by_hash = collections.defaultdict(list)
    for r in records:
        by_hash[r["content_sha256"]].append(r["path"])
    dup_groups = [v for v in by_hash.values() if len(v) > 1]
    ext = collections.Counter(r["extension"] for r in records)
    cats = collections.Counter(r["category"] for r in records)
    langs = collections.Counter(r["language"] for r in records)
    topdirs = collections.Counter(r["path"].split("/")[0] if "/" in r["path"] else "(root)" for r in records)
    outcomes = collections.Counter(r["inspection_status"] for r in records)
    placeholders = [r["path"] for r in records if "placeholder_or_todo_marker" in r["flags"]]
    return records, {
        "name": repo["name"], "repository": repo["repo"], "branch": repo["branch"], "ref": repo["ref"],
        "tree_sha": tree.get("sha"), "tree_truncated": tree.get("truncated", False),
        "tree_entries": len(tree.get("tree", [])), "tree_directories": len(dirs),
        "tree_files": len(tree_files), "archive_files": len(records),
        "archive_sha256": archive_sha, "archive_bytes": os.path.getsize(os.path.join(RAW, repo["tar"])),
        "missing_from_archive": missing, "extra_in_archive": extra,
        "total_content_bytes": sum(r["archive_size"] for r in records),
        "text_files": sum(1 for r in records if r["text"]), "binary_files": sum(1 for r in records if not r["text"]),
        "total_text_lines": sum(r["line_count"] or 0 for r in records),
        "tests": sum(1 for r in records if r["is_test"]), "docs": sum(1 for r in records if r["is_doc"]),
        "dependency_manifests": [r["path"] for r in records if r["is_dependency_manifest"]],
        "categories": dict(sorted(cats.items())), "extensions_top20": ext.most_common(20),
        "languages": dict(sorted(langs.items())), "top_directories_top25": topdirs.most_common(25),
        "inspection_outcomes": dict(sorted(outcomes.items())),
        "duplicate_content_groups": len(dup_groups), "duplicate_files_total": sum(len(v) for v in dup_groups),
        "placeholder_marked_files": len(placeholders), "placeholder_examples": placeholders[:25],
        "conflicts": conflicts,
    }


def requirements_baseline():
    path = os.path.join(RAW, "Aetherius_One.tar.gz")
    out = {"source_repository": "jayprophit/Aetherius_One",
           "source_revision": "f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6",
           "note": "Extracted from the existing authoritative registry; this is registry inventory and traceability baseline, not newly completed independent requirement verification."}
    with tarfile.open(path, "r:gz") as tf:
        files = {m.name.split("/", 1)[1]: m for m in tf.getmembers() if m.isfile() and "/" in m.name}
        def load(name):
            return json.load(tf.extractfile(files[name]))
        cw = load("registry/REQUIREMENT_CROSSWALK.json")
        rc = load("registry/RESEARCH_CANDIDATES.json")
        prog = load("registry/CROSS_REPO_PROGRAMME.json")
        reqs = cw.get("requirements", [])
        dist = {}
        for key in ("registry_status", "evidence_status", "integration_status", "independent_verification"):
            dist[key] = dict(collections.Counter(str(x.get(key)) for x in reqs))
        out.update({
            "requirements_total": len(reqs),
            "authoritative_requirement_ids_sample": [x.get("requirement_id") for x in reqs[:10]],
            "evidence_mapped": sum(1 for x in reqs if x.get("implementation_evidence")),
            "independent_verified": sum(1 for x in reqs if x.get("independent_verification") is True),
            "status_distributions": dist,
            "requirements": [{k: x.get(k) for k in ("requirement_id", "name", "registry_status", "evidence_status",
                                                       "integration_status", "independent_verification",
                                                       "implementation_evidence", "capability_refs")} for x in reqs],
            "research_candidates_total": len(rc.get("candidates", [])),
            "research_candidate_statuses": dict(collections.Counter(x.get("status") for x in rc.get("candidates", []))),
            "research_candidate_implementation_statuses": dict(collections.Counter(x.get("implementation_status") for x in rc.get("candidates", []))),
            "repository_inventory_count": len(prog.get("repositories", [])),
            "consolidation_registry_keys": sorted((prog.get("consolidation_registry") or {}).keys()),
        })
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    all_records = []
    summaries = []
    for repo in REPOS:
        recs, summary = scan_repo(repo)
        all_records.extend(recs)
        summaries.append(summary)
        print(repo["name"], summary["archive_files"], "files", summary["total_content_bytes"], "bytes")
    inventory = {
        "schema": "aetherius-recursive-inventory/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "method": "GitHub recursive git-tree API capture plus GitHub tarball streaming content digest/classification",
        "scope_note": "All tracked files in each captured revision receive a per-file record. Text files <=10MB are content-hashed and heuristic-scanned; binaries and oversized files are content-hashed but explicitly not semantically decoded.",
        "repositories": summaries,
        "totals": {
            "repositories": len(summaries),
            "files": sum(s["archive_files"] for s in summaries),
            "directories": sum(s["tree_directories"] for s in summaries),
            "content_bytes": sum(s["total_content_bytes"] for s in summaries),
            "text_files": sum(s["text_files"] for s in summaries),
            "binary_files": sum(s["binary_files"] for s in summaries),
            "tests": sum(s["tests"] for s in summaries),
            "docs": sum(s["docs"] for s in summaries),
            "placeholder_marked_files": sum(s["placeholder_marked_files"] for s in summaries),
        },
    }
    with open(os.path.join(OUT, "repository_inventory.json"), "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2, sort_keys=True)
    with gzip.open(os.path.join(OUT, "file_inventory.jsonl.gz"), "wt", encoding="utf-8") as f:
        for r in all_records:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    req = requirements_baseline()
    with open(os.path.join(OUT, "requirements_baseline.json"), "w", encoding="utf-8") as f:
        json.dump(req, f, indent=2, sort_keys=True)

    lines = ["# Recursive repository inventory summary", "",
             "Generated from exact-revision GitHub tree captures and tarball content scanning.", "",
             "**Scope:** %d repositories, %d tracked files, %d directories, %d content bytes." % (
                 inventory["totals"]["repositories"], inventory["totals"]["files"],
                 inventory["totals"]["directories"], inventory["totals"]["content_bytes"]), "",
             "**Inspection boundary:** every tracked file is content-hashed and has an explicit inspection outcome; "
             "text files up to 10MB are scanned heuristically, binaries/oversized payloads are not semantically decoded.", "",
             "| Repository | Branch | Ref | Files | Dirs | Text | Binary | Tests | Docs | Lines | Placeholder-marked |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for s in summaries:
        lines.append("| %s | `%s` | `%s` | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            s["name"], s["branch"], s["ref"], s["archive_files"], s["tree_directories"],
            s["text_files"], s["binary_files"], s["tests"], s["docs"], s["total_text_lines"],
            s["placeholder_marked_files"]))
    lines += ["", "## Conflicting architecture statements found", ""]
    any_conf = False
    for s in summaries:
        for c in s["conflicts"]:
            any_conf = True
            lines.append("- **%s** `%s`: %s" % (s["name"], c["path"], c["finding"]))
    if not any_conf:
        lines.append("- None detected by the configured conflict probe at these revisions.")
    lines += ["", "## Requirements baseline (existing Aetherius ONE registry)", "",
              "- Authoritative requirement records: **%d**" % req["requirements_total"],
              "- Records with implementation evidence fields: **%d**" % req["evidence_mapped"],
              "- Independently verified true: **%d**" % req["independent_verified"],
              "- Research candidates: **%d** (all `proposed_research_candidate` = %s)" % (
                  req["research_candidates_total"], req["research_candidate_statuses"].get("proposed_research_candidate")),
              "- Repository inventory records in cross-repo registry: **%d**" % req["repository_inventory_count"],
              "", "## Per-repository details", ""]
    for s in summaries:
        lines += ["### %s" % s["name"], "",
                  "- Repository: `%s`" % s["repository"],
                  "- Branch: `%s` at `%s`" % (s["branch"], s["ref"]),
                  "- Tree truncated: `%s`; tree files: %d; archive files: %d" % (
                      s["tree_truncated"], s["tree_files"], s["archive_files"]),
                  "- Archive SHA-256: `%s`" % s["archive_sha256"],
                  "- Categories: %s" % ", ".join("%s=%d" % kv for kv in s["categories"].items()),
                  "- Inspection outcomes: %s" % ", ".join("%s=%d" % kv for kv in s["inspection_outcomes"].items()),
                  "- Dependency manifests (count %d): %s" % (
                      len(s["dependency_manifests"]), ", ".join("`%s`" % p for p in s["dependency_manifests"][:20])),
                  "- Duplicate-content groups: %d (%d files)" % (
                      s["duplicate_content_groups"], s["duplicate_files_total"]),
                  ""]
    with open(os.path.join(OUT, "INVENTORY_SUMMARY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
