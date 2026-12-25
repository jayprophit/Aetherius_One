#!/usr/bin/env python3
"""Native Git mirror + bundle preservation and restoration verification (MIG-013/022).

Requires a real git binary on Linux/macOS. Clones a public or authenticated repo
mirror, runs fsck, creates and verifies a full bundle, restores from bundle,
fsck-checks the restored repo, and compares all references and reachable object
counts. Handles LFS/submodule/annotated-tag visibility in the report.
"""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, urllib.parse

def run(cmd, cwd=None, env=None, allow_fail=False):
    p = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if p.returncode != 0 and not allow_fail:
        raise RuntimeError("command failed rc=%d: %s\n%s" % (p.returncode, " ".join(cmd), p.stderr[-1000:]))
    return p

def refs(repo):
    p = run(["git", "-C", repo, "for-each-ref", "--format=%(refname) %(objectname) %(objecttype)"])
    out = {}
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            out[parts[0]] = {"sha": parts[1], "type": parts[2]}
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name or https URL")
    ap.add_argument("--out", required=True)
    ap.add_argument("--token-env", default="")
    args = ap.parse_args()
    repo_arg = args.repo
    if re.match(r"^[^/]+/[^/]+$", repo_arg):
        url = "https://github.com/" + repo_arg + ".git"
        if args.token_env and os.environ.get(args.token_env):
            url = "https://x-access-token:%s@github.com/%s.git" % (urllib.parse.quote(os.environ[args.token_env], safe=""), repo_arg)
    else:
        url = repo_arg
    result = {"schema": "native-git-backup-verification/v1", "repository": repo_arg.replace(".git", "")}
    errors = []
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "source.git"); bundle = os.path.join(td, "source.bundle"); restored = os.path.join(td, "restored.git")
        try:
            run(["git", "clone", "--mirror", url, src])
            fs = run(["git", "-C", src, "fsck", "--full"], allow_fail=True)
            result["source_fsck_ok"] = fs.returncode == 0
            if fs.returncode != 0: errors.append("source fsck failed: " + fs.stderr[-500:])
            run(["git", "-C", src, "bundle", "create", bundle, "--all"])
            bv = run(["git", "-C", src, "bundle", "verify", bundle], allow_fail=True)
            result["bundle_verify_ok"] = bv.returncode == 0
            if bv.returncode != 0: errors.append("bundle verify failed")
            result["bundle_sha256"] = hashlib.sha256(open(bundle, "rb").read()).hexdigest()
            result["bundle_bytes"] = os.path.getsize(bundle)
            run(["git", "clone", "--mirror", bundle, restored])
            fs2 = run(["git", "-C", restored, "fsck", "--full"], allow_fail=True)
            result["restored_fsck_ok"] = fs2.returncode == 0
            if fs2.returncode != 0: errors.append("restored fsck failed")
            sr, rr = refs(src), refs(restored)
            result["source_refs"] = sr; result["restored_refs"] = rr
            result["refs_match"] = sr == rr
            if sr != rr: errors.append("restored refs differ from source refs")
            def reachable(repo):
                p = run(["git", "-C", repo, "rev-list", "--all", "--objects"])
                return len(p.stdout.splitlines())
            result["source_reachable_objects"] = reachable(src)
            result["restored_reachable_objects"] = reachable(restored)
            result["objects_match"] = result["source_reachable_objects"] == result["restored_reachable_objects"]
            if not result["objects_match"]: errors.append("reachable object count mismatch")
            # Annotated tags, submodules, LFS detection
            result["annotated_tags"] = [k for k, v in sr.items() if k.startswith("refs/tags/") and v.get("type") == "tag"]
            gitlinks = []
            for ref in sr:
                if not ref.startswith("refs/heads/") and not ref.startswith("refs/tags/"): continue
                p = run(["git", "-C", src, "ls-tree", "-r", ref], allow_fail=True)
                if p.returncode == 0:
                    for line in p.stdout.splitlines():
                        if line.startswith("160000 "):
                            gitlinks.append({"ref": ref, "entry": line})
            result["submodule_gitlinks"] = gitlinks
            lfs_files = []
            for ref in [r for r in sr if r.startswith("refs/heads/")]:
                p = run(["git", "-C", src, "ls-tree", "-r", "--name-only", ref], allow_fail=True)
                if p.returncode != 0: continue
                for path in p.stdout.splitlines():
                    if path.endswith(".gitattributes"):
                        show = run(["git", "-C", src, "show", ref + ":" + path], allow_fail=True)
                        if show.returncode == 0 and "filter=lfs" in show.stdout:
                            lfs_files.append({"ref": ref, "path": path})
            result["lfs_declared"] = lfs_files
            lfs_hint = run(["git", "lfs", "version"], allow_fail=True)
            result["git_lfs_available"] = lfs_hint.returncode == 0
            if lfs_files and lfs_hint.returncode != 0:
                result["lfs_objects_verified"] = False
                result["lfs_note"] = "repository declares LFS filters; git-lfs not installed in this runner"
            elif lfs_files:
                result["lfs_objects_verified"] = "not_inspected_without_remote_lfs_endpoint"
            else:
                result["lfs_objects_verified"] = True
        except Exception as exc:
            errors.append(str(exc))
    result["ok"] = not errors
    result["errors"] = errors
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(json.dumps(result))
    return 0 if not errors else 1

if __name__ == "__main__":
    sys.exit(main())
