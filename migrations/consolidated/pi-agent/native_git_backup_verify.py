#!/usr/bin/env python3
"""Native Git mirror/bundle preservation with durable bundle output.

MIG-023..031 hardening:
- bundle persisted outside temporary directory at --bundle-out
- no credentials in URLs/args/logs; optional auth via GIT_ASKPASS environment
- exact reachable object identity sets, types and refs compared
- all reachable blobs/attributes inspected for LFS; all commits inspected for gitlinks
- LFS/submodule requirements fail closed unless explicitly verified/documented
- mandatory Git inspection commands fail closed
- default HEAD and exact approved revision bound into report
- managed file handles for all reads/digests
"""
import argparse, hashlib, json, os, re, stat, subprocess, sys, tempfile

LFS_MAGIC = b"version https://git-lfs.github.com/spec/v1"

def run(cmd, cwd=None, env=None):
    p = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("command failed rc=%d: %s" % (p.returncode, " ".join(cmd[:6])))
    return p

def run_bytes(cmd, cwd=None, env=None):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("command failed rc=%d: %s" % (p.returncode, " ".join(cmd[:6])))
    return p.stdout

def sanitize(text, secrets=()):
    out = str(text)
    for s in secrets:
        if s: out = out.replace(s, "[REDACTED]")
    out = re.sub(r"https?://[^/@\s]+@", "https://[REDACTED]@", out)
    out = re.sub(r"(?i)(authorization:\s*)(basic|bearer)\s+\S+", r"\1\2 [REDACTED]", out)
    out = re.sub(r"(?i)(token|password|secret)=([^&\s]+)", r"\1=[REDACTED]", out)
    return out

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def make_auth_env(token, td):
    """Create temporary GIT_ASKPASS script so token never enters argv or URLs."""
    env = dict(os.environ)
    env.pop("GITHUB_TOKEN", None); env.pop("GH_TOKEN", None)
    if not token:
        return env
    script = os.path.join(td, "askpass.sh")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\ncase \"$1\" in *Username*) printf '%s' 'x-access-token';; *) printf '%s' \"$PI_GIT_TOKEN\";; esac\n")
    os.chmod(script, stat.S_IRWXU)
    env["GIT_ASKPASS"] = script
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["PI_GIT_TOKEN"] = token
    return env

def git_refs(repo, env):
    p = run(["git", "-C", repo, "for-each-ref", "--format=%(refname) %(objectname) %(objecttype)"], env=env)
    out = {}
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) < 3: raise RuntimeError("malformed for-each-ref line")
        out[parts[0]] = {"sha": parts[1], "type": parts[2]}
    return out

def object_identity_set(repo, env):
    p = run(["git", "-C", repo, "rev-list", "--all", "--objects"], env=env)
    lines = sorted(x for x in p.stdout.splitlines() if x)
    # exact object IDs and optional path identity
    objects = sorted({line.split()[0] for line in lines})
    types = {}
    if objects:
        bp = subprocess.run(["git", "-C", repo, "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                            input="\n".join(objects) + "\n", text=True, capture_output=True, env=env)
        if bp.returncode != 0: raise RuntimeError("cat-file batch-check failed")
        for line in bp.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2: types[parts[0]] = parts[1]
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return lines, objects, types, digest

def inspect_lfs_and_submodules(repo, env):
    # MIG-026: inspect every reachable blob for LFS pointers and every .gitattributes/.lfsconfig blob.
    lines, objects, types, _ = object_identity_set(repo, env)
    blob_ids = [o for o in objects if types.get(o) == "blob"]
    path_by_sha = {}
    for line in lines:
        parts = line.split(maxsplit=1)
        if len(parts) == 2: path_by_sha.setdefault(parts[0], parts[1])
    lfs_pointers = []; lfs_attributes = []
    if blob_ids:
        proc = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        assert proc.stdin is not None and proc.stdout is not None
        for sha in blob_ids:
            proc.stdin.write((sha + "\n").encode()); proc.stdin.flush()
            header = proc.stdout.readline().decode("utf-8", "replace").strip().split()
            if len(header) < 3 or header[1] != "blob": raise RuntimeError("unexpected cat-file header")
            size = int(header[2]); data = proc.stdout.read(size); proc.stdout.read(1)
            path = path_by_sha.get(sha, "")
            if data.startswith(LFS_MAGIC):
                lfs_pointers.append({"sha": sha, "path": path})
            if path.endswith(".gitattributes") or path.endswith(".lfsconfig"):
                if b"filter=lfs" in data:
                    lfs_attributes.append({"sha": sha, "path": path})
        proc.stdin.close(); proc.wait()
        if proc.returncode != 0: raise RuntimeError("cat-file batch failed")
    # MIG-028: submodule gitlinks across all commits via git log --all --raw
    lp = run(["git", "-C", repo, "log", "--all", "--raw", "--no-renames", "--format=commit:%H"], env=env)
    gitlinks = []; current = None
    for line in lp.stdout.splitlines():
        if line.startswith("commit:"):
            current = line.split(":", 1)[1]
        elif re.match(r"^:[0-7]{6} 160000 ", line) or " 160000 " in line:
            parts = line.split()
            if len(parts) >= 5:
                gitlinks.append({"commit": current, "old_mode": parts[0].lstrip(":"), "new_mode": parts[1], "new_sha": parts[3], "path": parts[4]})
    return {"lfs_pointers": lfs_pointers, "lfs_attributes": lfs_attributes, "submodule_gitlinks": gitlinks}

def default_head(repo, env):
    p = run(["git", "-C", repo, "symbolic-ref", "HEAD"], env=env)
    ref = p.stdout.strip()
    sha = run(["git", "-C", repo, "rev-parse", "HEAD"], env=env).stdout.strip()
    return ref, sha

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bundle-out", required=True, help="durable path outside temporary directory")
    ap.add_argument("--expected-revision", required=True)
    ap.add_argument("--expected-default-ref", required=True)
    args = ap.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    repo_arg = args.repo
    if re.match(r"^[^/]+/[^/]+$", repo_arg):
        url = "https://github.com/" + repo_arg + ".git"
    else:
        url = repo_arg
    result = {"schema": "native-git-backup-verification/v2", "repository": repo_arg.replace(".git", ""),
              "expected_revision": args.expected_revision, "expected_default_ref": args.expected_default_ref,
              "bundle_retained": False, "bundle_sha256": None, "bundle_bytes": 0}
    errors = []
    try:
        bundle_out = os.path.abspath(args.bundle_out)
        os.makedirs(os.path.dirname(bundle_out), exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            env = make_auth_env(token, td)
            src = os.path.join(td, "source.git")
            run(["git", "clone", "--mirror", url, src], env=env)
            fs = run(["git", "-C", src, "fsck", "--full"], env=env)
            result["source_fsck_ok"] = True
            dref, dsha = default_head(src, env)
            result["source_default_ref"] = dref; result["source_default_head"] = dsha
            if dref != args.expected_default_ref:
                errors.append("default HEAD ref mismatch: %s != %s" % (dref, args.expected_default_ref))
            # approved revision binding
            cat = subprocess.run(["git", "-C", src, "cat-file", "-e", args.expected_revision + "^{commit}"], env=env, capture_output=True)
            result["expected_revision_present"] = cat.returncode == 0
            if cat.returncode != 0:
                errors.append("expected approved revision not present in mirror")
            else:
                cont = run(["git", "-C", src, "branch", "-a", "--contains", args.expected_revision], env=env)
                result["expected_revision_reachable_from_refs"] = bool(cont.stdout.strip())
                if not cont.stdout.strip(): errors.append("expected revision not reachable from refs")
            sr = git_refs(src, env)
            result["source_refs"] = sr
            slines, sobjs, stypes, sdig = object_identity_set(src, env)
            result["source_object_count"] = len(sobjs)
            result["source_object_identity_sha256"] = sdig
            result["source_object_types"] = {k: sum(1 for v in stypes.values() if v == k) for k in sorted(set(stypes.values()))}
            # bundle persist before verification
            run(["git", "-C", src, "bundle", "create", bundle_out, "--all"], env=env)
            result["bundle_retained"] = os.path.isfile(bundle_out)
            if not result["bundle_retained"]: raise RuntimeError("bundle was not persisted")
            result["bundle_bytes"] = os.path.getsize(bundle_out)
            result["bundle_sha256"] = sha256_file(bundle_out)
            run(["git", "-C", src, "bundle", "verify", bundle_out], env=env)
            result["bundle_verify_ok"] = True
            inspections = inspect_lfs_and_submodules(src, env)
            result.update(inspections)
            if inspections["lfs_pointers"] or inspections["lfs_attributes"]:
                result["lfs_verified"] = False
                errors.append("LFS required but LFS object preservation is not verified in native bundle")
            else:
                result["lfs_verified"] = True
            if inspections["submodule_gitlinks"]:
                result["submodule_preservation_verified"] = False
                errors.append("submodule gitlinks detected; external repositories/commits not independently documented")
            else:
                result["submodule_preservation_verified"] = True
            # restore from retained bundle (not source mirror)
            restored = os.path.join(td, "restored.git")
            run(["git", "clone", "--mirror", bundle_out, restored], env=env)
            run(["git", "-C", restored, "fsck", "--full"], env=env)
            result["restored_fsck_ok"] = True
            rr = git_refs(restored, env)
            rlines, robjs, rtypes, rdig = object_identity_set(restored, env)
            result["restored_refs"] = rr
            result["restored_object_count"] = len(robjs)
            result["restored_object_identity_sha256"] = rdig
            result["refs_match"] = sr == rr
            result["object_sets_match"] = slines == rlines
            result["object_types_match"] = stypes == rtypes
            if sr != rr: errors.append("restored refs differ from source refs")
            if slines != rlines: errors.append("exact reachable object identity/path set differs after restore")
            if stypes != rtypes: errors.append("exact object type map differs after restore")
            # confirm retained bundle still exists and digest unchanged after restore
            result["bundle_digest_reverified"] = sha256_file(bundle_out) == result["bundle_sha256"]
            if not result["bundle_digest_reverified"]: errors.append("bundle digest changed during verification")
    except Exception as exc:
        errors.append(sanitize(str(exc), [token]))
    result["ok"] = not errors
    result["errors"] = errors
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(json.dumps(result))
    return 0 if not errors else 1

if __name__ == "__main__":
    sys.exit(main())
