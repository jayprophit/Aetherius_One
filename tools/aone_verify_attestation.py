#!/usr/bin/env python3
"""Validate official hosted `gh attestation verify` output against a trusted request.

Must run in an authorised hosted environment where the official GitHub CLI has
performed signature, certificate-chain and transparency-log verification. This
script verifies policy bindings (issuer, signer workflow, revision, run,
runner, predicate and subject digest) and writes a bound result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import attestation_policy as AP  # noqa: E402


def artifact_metadata(repo: str, artifact_id: int):
    req = urllib.request.Request(
        "https://api.github.com/repos/" + repo + "/actions/artifacts/" + str(artifact_id),
        headers={
            "Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", ""),
            "Accept": "application/vnd.github+json",
            "User-Agent": "aetherius-one-attestation-policy",
        })
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--request", required=True)
    ap.add_argument("--artifact-json", required=True)
    ap.add_argument("--gh-verify", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    request = AP.load_json_strict(Path(args.request).read_bytes())
    AP.validate_request(request)
    subject_bytes = Path(args.artifact_json).read_bytes()
    subject_sha = "sha256:" + hashlib.sha256(subject_bytes).hexdigest()
    gh_verify = AP.load_json_strict(Path(args.gh_verify).read_bytes())
    meta = artifact_metadata(request["repository"], request["attested_artifact_id"])
    zip_digest = meta.get("digest")
    result = AP.verify_attestation_policy(
        gh_verify, request,
        generated_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        artifact_zip_digest=zip_digest,
        subject_file_sha256=subject_sha,
    )
    AP.validate_result(result)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
