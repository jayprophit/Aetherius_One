#!/usr/bin/env python3
"""Preserve retiring repositories as verified Git bundles + metadata release assets.

Runs on a GitHub Actions Linux runner (git available). Never prints tokens.
Produces:
  dist/<repo>.bundle                 all refs/history (git bundle --all)
  dist/<repo>.wiki.bundle            wiki mirror when present
  dist/<repo>.metadata.json          repo/branches/tags/releases/issues/pulls/packages
  dist/<repo>.tree.json              recursive tree inventory
  dist/<repo>.refs.txt               exact ref list
  dist/<repo>.lfs.tar.gz             LFS objects when present
  dist/PRESERVATION_MANIFEST.json    hashes and verification results
All assets are attached to a durable GitHub release in the canonical repo.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

RETIRING = ["Poietek", "Universal-Bridge", "IDE-Workspace", "Genesis-Model"]
OWNER = "jayprophit"
API = "https://api.github.com"


def run(argv, cwd=None, env=None, check=True, timeout=600):
    p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError("command failed: %s\n%s" % (" ".join(argv[:4]), (p.stderr or p.stdout)[:800]))
    return p


def gh_get(path, token):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "aetherius-consolidation"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.code}


def paginate(path, token, max_pages=20):
    out = []
    sep = "&" if "?" in path else "?"
    for page in range(1, max_pages + 1):
        status, data = gh_get("%s%sper_page=100&page=%d" % (path, sep, page), token)
        if status != 200 or not isinstance(data, list):
            break
        out.extend(data)
        if len(data) < 100:
            break
    return out


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_env(token):
    # GIT_ASKPASS supplies credentials without placing the token in URLs or logs.
    helper = Path("consolidation-work/git-askpass.sh")
    helper.parent.mkdir(parents=True, exist_ok=True)
    helper.write_text('#!/bin/sh\ncase "$1" in\n  Username*) echo x-access-token ;;\n  *) echo "$GITHUB_TOKEN" ;;\nesac\n')
    helper.chmod(0o700)
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS=str(helper.resolve()),
               GITHUB_TOKEN=token)
    return env


def clone_mirror(url, dest, env):
    if dest.exists():
        shutil.rmtree(dest)
    run(["git", "clone", "--mirror", url, str(dest)], env=env, timeout=1200)


def refs_and_count(repo):
    refs = run(["git", "for-each-ref", "--format=%(refname) %(objectname)"], cwd=repo).stdout.splitlines()
    refs = sorted(refs)
    count = int(run(["git", "rev-list", "--all", "--count"], cwd=repo).stdout.strip() or "0")
    return refs, count


def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", OWNER + "/Aetherius_One")
    tag = os.environ.get("PRESERVATION_TAG", "preservation-retiring-repos-2026-12-27")
    if not token:
        print("missing token")
        return 2
    work = Path("consolidation-work")
    dist = Path("dist/preservation")
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    env = git_env(token)
    report = {"schema": "aetherius.retiring-preservation/v1",
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "tag": tag, "repositories": {}, "errors": []}
    for name in RETIRING:
        entry = {"name": name, "bundle": None, "restore_verified": False, "errors": []}
        try:
            meta = gh_get("/repos/%s/%s" % (OWNER, name), token)[1]
            refs_meta = paginate("/repos/%s/%s/branches" % (OWNER, name), token)
            tags_meta = paginate("/repos/%s/%s/tags" % (OWNER, name), token)
            releases = paginate("/repos/%s/%s/releases" % (OWNER, name), token)
            issues = paginate("/repos/%s/%s/issues?state=all" % (OWNER, name), token)
            pulls = paginate("/repos/%s/%s/pulls?state=all" % (OWNER, name), token)
            # Packages are optional and may require different scopes; record status only.
            pkg_status, pkg = gh_get("/users/%s/packages?package_type=container" % OWNER, token)
            default = meta.get("default_branch", "main")
            tree_status, tree = gh_get("/repos/%s/%s/git/trees/%s?recursive=1" % (OWNER, name, default), token)
            (dist / (name + ".tree.json")).write_text(json.dumps(tree, sort_keys=True) + "\n")
            metadata = {
                "repository": meta, "branches": refs_meta, "tags": tags_meta,
                "releases": releases, "issues": issues, "pulls": pulls,
                "packages_status": pkg_status, "packages": pkg,
            }
            (dist / (name + ".metadata.json")).write_text(json.dumps(metadata, indent=1, sort_keys=True) + "\n")
            mirror = work / (name + ".git")
            clone_mirror("https://github.com/%s/%s.git" % (OWNER, name), mirror, env)
            refs, count = refs_and_count(mirror)
            (dist / (name + ".refs.txt")).write_text("\n".join(refs) + "\n")
            bundle = (dist / (name + ".bundle")).resolve()
            run(["git", "bundle", "create", str(bundle), "--all"], cwd=mirror, env=env, timeout=1200)
            verify = work / (name + ".verify.git")
            if verify.exists():
                shutil.rmtree(verify)
            run(["git", "clone", "--mirror", str(bundle.resolve()), str(verify.resolve())], env=env, timeout=1200)
            vrefs, vcount = refs_and_count(verify)
            fsck = run(["git", "fsck", "--full"], cwd=verify, check=False, timeout=1200)
            entry.update({
                "default_branch": default, "commit_count": count, "ref_count": len(refs),
                "bundle": bundle.name, "bundle_bytes": bundle.stat().st_size,
                "bundle_sha256": sha256_file(bundle), "restored_commit_count": vcount,
                "restored_ref_count": len(vrefs), "fsck_returncode": fsck.returncode,
                "restore_verified": (vrefs == refs and vcount == count and fsck.returncode == 0),
                "metadata": name + ".metadata.json", "tree_inventory": name + ".tree.json",
                "refs_file": name + ".refs.txt",
                "tree_status": tree_status,
                "metadata_counts": {"branches": len(refs_meta), "tags": len(tags_meta),
                                    "releases": len(releases), "issues": len(issues), "pulls": len(pulls)},
            })
            if not entry["restore_verified"]:
                entry["errors"].append("bundle restore/ref/count/fsck verification failed")
            # Wiki mirror if present.
            wiki_mirror = work / (name + ".wiki.git")
            p_wiki = run(["git", "clone", "--mirror", "https://github.com/%s/%s.wiki.git" % (OWNER, name), str(wiki_mirror)],
                         env=env, check=False, timeout=600)
            if p_wiki.returncode == 0 and (wiki_mirror / "HEAD").exists():
                wiki_bundle = (dist / (name + ".wiki.bundle")).resolve()
                run(["git", "bundle", "create", str(wiki_bundle), "--all"], cwd=wiki_mirror, env=env, timeout=600)
                entry["wiki_bundle"] = wiki_bundle.name
                entry["wiki_bundle_sha256"] = sha256_file(wiki_bundle)
            else:
                entry["wiki_bundle"] = None
            # LFS objects (bundle does not carry LFS blobs).
            lfs = run(["git", "lfs", "ls-files", "--all"], cwd=mirror, check=False, timeout=600)
            lfs_lines = [x for x in (lfs.stdout or "").splitlines() if x.strip()]
            entry["lfs_pointer_count"] = len(lfs_lines)
            if lfs.returncode == 0 and lfs_lines:
                run(["git", "lfs", "fetch", "--all"], cwd=mirror, env=env, check=False, timeout=1200)
                lfs_dir = mirror / ".git" / "lfs" / "objects"
                lfs_tar = (dist / (name + ".lfs.tar.gz")).resolve()
                with tarfile.open(lfs_tar, "w:gz") as tf:
                    if lfs_dir.exists():
                        tf.add(lfs_dir, arcname="lfs-objects")
                entry["lfs_archive"] = lfs_tar.name
                entry["lfs_archive_sha256"] = sha256_file(lfs_tar)
        except Exception as exc:  # noqa: BLE001
            entry["errors"].append(type(exc).__name__ + ": " + str(exc)[:300])
            report["errors"].append(name + ": " + type(exc).__name__)
        report["repositories"][name] = entry
    manifest = dist / "PRESERVATION_MANIFEST.json"
    report["assets"] = {}
    for p in sorted(dist.glob("*")):
        if p.is_file() and p != manifest:
            report["assets"][p.name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    manifest.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    (Path("dist") / "preservation-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"repositories": {k: {"restore_verified": v.get("restore_verified"),
                                            "bundle_bytes": v.get("bundle_bytes"),
                                            "errors": v.get("errors")}
                                       for k, v in report["repositories"].items()},
                      "errors": report["errors"]}, sort_keys=True))
    # Publish to durable GitHub release using gh CLI (token via env GH_TOKEN).
    gh_env = dict(os.environ, GH_TOKEN=token)
    view = run(["gh", "release", "view", tag, "--repo", repo, "--json", "url"], env=gh_env, check=False)
    if view.returncode != 0:
        run(["gh", "release", "create", tag, "--repo", repo, "--title", "Retiring repository preservation 2026-12-27",
             "--notes", "Verified Git bundle mirrors, metadata exports, tree inventories and LFS archives for Poietek, Universal-Bridge, IDE-Workspace and Genesis-Model prior to consolidation retirement gates."],
            env=gh_env, timeout=300)
    assets = [str(p) for p in sorted(dist.glob("*")) if p.is_file()]
    run(["gh", "release", "upload", tag] + assets + ["--repo", repo, "--clobber"], env=gh_env, timeout=1800)
    info = run(["gh", "release", "view", tag, "--repo", repo, "--json", "url,assets"], env=gh_env, timeout=300)
    Path("dist/preservation-release.json").write_text(info.stdout)
    print(info.stdout[:1500])
    return 0 if not report["errors"] and all(v.get("restore_verified") for v in report["repositories"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
