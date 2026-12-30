#!/usr/bin/env python3
"""Create the dedicated lease-state branch for a multi-host qualification run."""
from __future__ import annotations
import json, os, urllib.error, urllib.request
API = "https://api.github.com"

def req(method, path, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
        "User-Agent": "aetherius-inf149-prepare"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {}

def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    branch = os.environ.get("INF149_BRANCH", "")
    if not token or not repo or not branch:
        print("missing GITHUB_TOKEN/GITHUB_REPOSITORY/INF149_BRANCH"); return 2
    status, info = req("GET", f"/repos/{repo}", token)
    if status != 200:
        print("repo lookup failed", status); return 1
    status, ref = req("GET", f"/repos/{repo}/git/ref/heads/{info.get('default_branch','main')}", token)
    if status != 200:
        print("default ref lookup failed", status); return 1
    status, _ = req("POST", f"/repos/{repo}/git/refs", token,
                    {"ref": f"refs/heads/{branch}", "sha": ref["object"]["sha"]})
    if status == 422:
        print("lease branch already exists:", branch); return 0
    if status != 201:
        print("branch create failed", status); return 1
    print("created lease branch", branch, "at", ref["object"]["sha"])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
