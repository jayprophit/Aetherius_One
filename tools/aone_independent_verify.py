#!/usr/bin/env python3
"""Independent verifier for an authorised Aetherius ONE verification request.

Adapted from the Ergynth Stage 161/162 workflow-isolated verification pattern:
- trusted verifier source is materialized from the default branch workflow ref;
- the request record is read from that trusted source and validated;
- the exact candidate commit/tree, parent/base relation, allowed file set,
  promising CI run and all CI jobs are checked via the GitHub API;
- the exact candidate tarball is tested in a network-none, read-only Docker
  container with resource limits and no credentials;
- changed files are independently scanned for common secret patterns;
- a bound evidence-digest result is emitted for later controller review and
  optional keyless attestation.

This script does not grant independent acceptance; ordinary CI success is not
treated as independent acceptance.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import independent_verification as IV  # noqa: E402

TOKEN = os.environ.get("GITHUB_TOKEN", "")
SECRET_PATTERNS = [
    r"ghp_[A-Za-z0-9]{20,}",
    r"github_pat_[A-Za-z0-9_]{20,}",
    r"sk-[A-Za-z0-9]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"AKIA[0-9A-Z]{16}",
    r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"AIza[0-9A-Za-z_-]{35}",
]


def api(repo: str, path: str, raw: bool = False):
    url = "https://api.github.com/repos/" + repo + path
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json",
        "User-Agent": "aetherius-one-independent-verifier",
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
        return data if raw else json.loads(data.decode("utf-8"))


def _relation(repo: str, candidate: str, branch: str):
    """Return (contains_candidate, evidence) for branch relative to candidate."""
    quoted = urllib.parse.quote(branch, safe="")
    try:
        data = api(repo, "/compare/" + candidate + "..." + quoted)
        status = data.get("status")
        return (status in ("identical", "ahead"),
                {"method": "compare", "status": status,
                 "ahead_by": data.get("ahead_by"), "behind_by": data.get("behind_by")})
    except Exception as exc:
        # Fallback for API limitations: recent commit list on the target branch.
        try:
            data = api(repo, "/commits?sha=" + quoted + "&per_page=100")
            shas = [c.get("sha") for c in data if isinstance(c, dict)]
            return (candidate in shas, {"method": "recent-commits", "found": candidate in shas,
                                        "error": type(exc).__name__})
        except Exception as exc2:
            return (False, {"method": "unavailable", "error": type(exc).__name__ + "/" + type(exc2).__name__})


def verify(request: dict, *, repo_expected: str | None = None) -> dict:
    IV.validate_request(request)
    if repo_expected and request["repository"] != repo_expected:
        raise IV.VerificationError("request repository does not match verifier repository")
    repo = request["repository"]
    base = request["base_commit"]
    branch = request["branch"]
    commit = request["candidate_commit"]
    tree = request["tree_sha"]
    ci_run_id = request["ci_run_id"]

    main_sha = api(repo, "/git/ref/heads/main")["object"]["sha"]
    branch_sha = api(repo, "/git/ref/heads/" + urllib.parse.quote(branch, safe=""))["object"]["sha"]
    commit_obj = api(repo, "/git/commits/" + commit)
    commit_detail = api(repo, "/commits/" + commit)
    files = sorted(f["filename"] for f in commit_detail.get("files", []))
    parents = [p["sha"] for p in commit_obj.get("parents", [])]
    run_obj = api(repo, "/actions/runs/" + str(ci_run_id))
    jobs_obj = api(repo, "/actions/runs/" + str(ci_run_id) + "/jobs?filter=latest&per_page=100")
    jobs = [{"name": j.get("name"), "conclusion": j.get("conclusion")}
            for j in jobs_obj.get("jobs", [])]

    checks = {
        "request_authorized": True,
        "commit_tree_equals_expected": (commit_obj.get("tree") or {}).get("sha") == tree,
        "base_is_parent": base in parents,
        "only_allowed_files_changed": set(files) == set(request["allowed_files"]),
        "ci_run_success_for_commit": (
            run_obj.get("status") == "completed" and run_obj.get("conclusion") == "success"
            and run_obj.get("head_sha") == commit),
        "all_ci_jobs_success": bool(jobs) and all(j.get("conclusion") == "success" for j in jobs),
    }
    relation_details = {}
    if request["verification_mode"] == "pre_merge_candidate":
        checks["main_relation_valid"] = main_sha == base
        checks["branch_head_equals_commit"] = branch_sha == commit
    else:
        main_contains, relation_details["main"] = _relation(repo, commit, "main")
        branch_contains, relation_details["branch"] = _relation(repo, commit, branch)
        checks["main_relation_valid"] = main_contains
        checks["branch_head_equals_commit"] = branch_contains

    security = {"patterns": len(SECRET_PATTERNS), "scanned_bytes": {}, "hits": []}
    docker_tests = {"exit_code": 1, "passed": False, "log_excerpt": ""}
    with tempfile.TemporaryDirectory() as td:
        blob = api(repo, "/tarball/" + commit, raw=True)
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
            tf.extractall(td)
        entries = [p for p in Path(td).iterdir() if p.is_dir()]
        if not entries:
            raise IV.VerificationError("candidate tarball empty")
        src = entries[0]
        out = Path(td) / "verifier-output"
        out.mkdir(exist_ok=True)
        try:
            proc = subprocess.run([
                "docker", "run", "--rm", "--network", "none", "--read-only",
                "--memory", "2g", "--pids-limit", "256",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
                "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
                "-v", str(src) + ":/work:ro", "-v", str(out) + ":/out:rw",
                "-w", "/work", "python:3.12-slim",
                "sh", "-c",
                "python3 -m unittest -v " + " ".join(request["test_modules"])
                + " > /out/tests.log 2>&1; echo $? > /out/exit.txt",
            ], capture_output=True, text=True, timeout=300)
            log = (out / "tests.log").read_text(errors="replace") if (out / "tests.log").exists() else proc.stderr
            exit_code = int((out / "exit.txt").read_text().strip()) if (out / "exit.txt").exists() else 1
        except Exception as exc:
            log = "isolated verifier execution failed: " + type(exc).__name__
            exit_code = 1
        docker_tests = {
            "exit_code": exit_code,
            "passed": bool(exit_code == 0 and "Ran " in log and log.rstrip().endswith("OK")),
            "log_excerpt": log[-2000:],
        }
        checks["docker_tests_passed"] = docker_tests["passed"]

        for rel in sorted(request["allowed_files"]):
            p = src / rel
            if not p.is_file() or p.is_symlink():
                security["hits"].append({"file": rel, "pattern": "missing_or_unsafe_changed_file"})
                continue
            data = p.read_bytes()
            text = data.decode("utf-8", errors="replace")
            security["scanned_bytes"][rel] = len(data)
            for pat in SECRET_PATTERNS:
                if re.search(pat, text):
                    security["hits"].append({"file": rel, "pattern": pat})
        checks["security_scan_clean"] = not security["hits"]

    # All checks in the request contract must be present and boolean.
    if set(checks) != set(IV.REQUIRED_CHECKS):
        raise IV.VerificationError("verifier did not produce the complete check set")
    verified = all(bool(v) for v in checks.values())
    result = {
        "schema": IV.RESULT_SCHEMA,
        "request_id": request["request_id"],
        "repository": repo,
        "base_commit": base,
        "branch": branch,
        "candidate_commit": commit,
        "tree_sha": tree,
        "ci_run_id": ci_run_id,
        "verification_mode": request["verification_mode"],
        "verifier_id": request["verifier_id"],
        "verifier_workflow": request["verifier_workflow"],
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "changed_files": files,
        "checks": checks,
        "docker_tests": docker_tests,
        "security_scan": security,
        "criteria_digest": request["criteria_digest"],
        "evidence_digest": "",
        "verified": verified,
        "outcome": "verified" if verified else "rejected",
    }
    result["evidence_digest"] = IV.compute_evidence_digest(result)
    IV.validate_result(result)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--request", required=True, help="trusted request JSON path")
    ap.add_argument("--out", required=True, help="result JSON output path")
    args = ap.parse_args(argv)
    raw = Path(args.request).read_bytes()
    request = IV.load_json_strict(raw)
    result = verify(request, repo_expected=os.environ.get("GITHUB_REPOSITORY"))
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
