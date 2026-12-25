#!/usr/bin/env python3
"""Restore and verify a retained native Git bundle in a clean environment without source repo access (MIG-023)."""
import argparse, hashlib, json, os, subprocess, sys, tempfile

def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if p.returncode != 0: raise RuntimeError("command failed rc=%d: %s" % (p.returncode, " ".join(cmd[:5])))
    return p

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""): h.update(chunk)
    return h.hexdigest()

def refs(repo):
    p = run(["git", "-C", repo, "for-each-ref", "--format=%(refname) %(objectname) %(objecttype)"])
    out = {}
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) < 3: raise RuntimeError("malformed ref line")
        out[parts[0]] = {"sha": parts[1], "type": parts[2]}
    return out

def objset(repo):
    p = run(["git", "-C", repo, "rev-list", "--all", "--objects"])
    lines = sorted(x for x in p.stdout.splitlines() if x)
    objs = sorted({x.split()[0] for x in lines})
    types = {}
    if objs:
        bp = subprocess.run(["git", "-C", repo, "cat-file", "--batch-check=%(objectname) %(objecttype)"], input="\n".join(objs)+"\n", text=True, capture_output=True)
        if bp.returncode != 0: raise RuntimeError("cat-file failed")
        for line in bp.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2: types[parts[0]] = parts[1]
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    return lines, types, digest

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--bundle", required=True); ap.add_argument("--report", required=True); ap.add_argument("--out", required=True)
    args = ap.parse_args(); errors = []
    with open(args.report, encoding="utf-8") as fh: rep = json.load(fh)
    result = {"schema": "native-git-restore-from-retained/v1", "bundle": args.bundle, "repository": rep.get("repository")}
    try:
        if not os.path.isfile(args.bundle): raise RuntimeError("retained bundle missing")
        digest = sha256_file(args.bundle)
        result["bundle_sha256"] = digest; result["bundle_bytes"] = os.path.getsize(args.bundle)
        if digest != rep.get("bundle_sha256"): errors.append("bundle sha256 differs from retained report")
        with tempfile.TemporaryDirectory() as td:
            check_repo = os.path.join(td, "check.git")
            run(["git", "init", "-q", "--bare", check_repo])
            run(["git", "-C", check_repo, "bundle", "verify", os.path.abspath(args.bundle)])
            result["bundle_verify_ok"] = True
            restored = os.path.join(td, "restored.git")
            run(["git", "clone", "--mirror", os.path.abspath(args.bundle), restored])
            run(["git", "-C", restored, "fsck", "--full"])
            result["restored_fsck_ok"] = True
            rr = refs(restored)
            lines, types, odig = objset(restored)
            result["refs_match"] = rr == rep.get("source_refs")
            result["object_sets_match"] = odig == rep.get("source_object_identity_sha256")
            result["restored_object_identity_sha256"] = odig
            if not result["refs_match"]: errors.append("restored refs mismatch")
            if not result["object_sets_match"]: errors.append("restored exact object set mismatch")
            # expected approved revision must still be present
            cat = subprocess.run(["git", "-C", restored, "cat-file", "-e", str(rep.get("expected_revision", "")) + "^{commit}"], capture_output=True)
            result["expected_revision_present"] = cat.returncode == 0
            if cat.returncode != 0: errors.append("approved revision missing from restored bundle")
            dref = run(["git", "-C", restored, "symbolic-ref", "HEAD"]).stdout.strip()
            dsha = run(["git", "-C", restored, "rev-parse", "HEAD"]).stdout.strip()
            result["restored_default_ref"] = dref; result["restored_default_head"] = dsha
            if dref != rep.get("expected_default_ref") or dsha != rep.get("source_default_head"):
                errors.append("default HEAD binding mismatch after restore")
    except Exception as exc:
        errors.append(str(exc))
    result["ok"] = not errors; result["errors"] = errors
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh: json.dump(result, fh, indent=2)
    print(json.dumps(result))
    return 0 if not errors else 1
if __name__ == "__main__": sys.exit(main())
