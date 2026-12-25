#!/usr/bin/env python3
"""Hardened API object-store backup verifier/restorer - MIG-013..016, MIG-020..022.

This verifies a Git API object-store backup and reconstructs branch files into a
fresh isolated directory. It is NOT claimed to be a native Git repository
restoration with original signed commit objects; use native_git_backup_verify.py
with native Git transport for exact repository/bundle preservation.
"""
import argparse, base64, hashlib, json, os, stat, sys

def sha1_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

def safe_join(root, rel):
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        raise ValueError("unsafe path: %r" % rel)
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError("unsafe path: %r" % rel)
    p = os.path.realpath(os.path.join(root, *parts))
    r = os.path.realpath(root)
    if os.path.commonpath([p, r]) != r:
        raise ValueError("path escapes restore root: %r" % rel)
    return p

def safe_ref(ref):
    return isinstance(ref, str) and ref.startswith("refs/") and ".." not in ref and "\\" not in ref and " " not in ref

def load(d, name, errors):
    try:
        with open(os.path.join(d, name), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        errors.append("cannot load %s: %s" % (name, exc))
        return None

def branch_dir_name(branch):
    # Collision-free reversible-safe mapping (MIG-015): never use bare slash replacement.
    digest = hashlib.sha1(branch.encode("utf-8")).hexdigest()[:16]
    safe = "".join(c if (c.isalnum() or c in "-._") else "_" for c in branch)[:80]
    return "b_" + digest + "_" + safe

def validate_refs(refs, branches, commits, errors):
    if not isinstance(refs, list) or not refs:
        errors.append("refs inventory empty or invalid"); return {}
    seen = set(); mapping = {}
    for idx, r in enumerate(refs):
        if not isinstance(r, dict):
            errors.append("ref[%d] is not an object" % idx); continue
        ref = r.get("ref"); obj = r.get("object")
        if not safe_ref(ref):
            errors.append("invalid ref name at index %d: %r" % (idx, ref)); continue
        if ref in seen:
            errors.append("duplicate ref: " + ref); continue
        seen.add(ref)
        if not isinstance(obj, dict) or not isinstance(obj.get("sha"), str) or not obj.get("sha"):
            errors.append("missing ref target for " + ref); mapping[ref] = None; continue
        mapping[ref] = obj.get("sha")
        if ref.startswith("refs/heads/"):
            if obj.get("sha") not in commits:
                errors.append("branch ref target missing commit: " + ref)
    if not isinstance(branches, list) or not branches:
        errors.append("branches inventory empty or invalid")
    else:
        for b in branches:
            if not isinstance(b, dict) or not isinstance(b.get("name"), str) or not b.get("name"):
                errors.append("invalid branch record"); continue
            ref = "refs/heads/" + b["name"]
            head = (b.get("commit") or {}).get("sha") if isinstance(b.get("commit"), dict) else None
            if ref not in mapping:
                errors.append("branch not present in refs.json: " + ref)
            elif head and mapping[ref] != head:
                errors.append("branch head mismatch between refs and branches: " + ref)
    return mapping

def validate_integrity(integrity, meta, refs, branches, commits, trees, blobs, errors):
    if not isinstance(integrity, dict):
        errors.append("integrity manifest must be an object"); return
    if integrity.get("schema") != "git-object-backup-integrity/v1":
        errors.append("invalid integrity schema")
    repo = ((meta or {}).get("repository") or {}).get("full_name") if isinstance(meta, dict) else None
    if integrity.get("repository") != repo:
        errors.append("integrity repository mismatch")
    expected = {
        "refs": len(refs) if isinstance(refs, list) else 0,
        "branches": len(branches) if isinstance(branches, list) else 0,
        "commits": len(commits) if isinstance(commits, dict) else 0,
        "trees": len(trees) if isinstance(trees, dict) else 0,
        "blobs": len(blobs) if isinstance(blobs, dict) else 0,
    }
    for key, val in expected.items():
        if integrity.get(key) != val:
            errors.append("integrity %s count mismatch: %r != %r" % (key, integrity.get(key), val))
    for key in ("commit_errors", "tree_errors", "blob_errors", "blob_hash_failures"):
        val = integrity.get(key)
        if not isinstance(val, list) or val:
            errors.append("integrity %s must be an empty list" % key)
    if integrity.get("blob_hash_verified") != expected["blobs"]:
        errors.append("integrity blob_hash_verified mismatch")

def main(backup, restore):
    errors = []
    for req in ("repository-metadata.json", "refs.json", "branches.json", "commits.json", "trees.json", "blobs.json", "integrity.json"):
        if not os.path.isfile(os.path.join(backup, req)):
            errors.append("missing backup file " + req)
    if errors:
        print(json.dumps({"ok": False, "errors": errors})); return 1
    meta = load(backup, "repository-metadata.json", errors)
    refs = load(backup, "refs.json", errors)
    branches = load(backup, "branches.json", errors)
    commits = load(backup, "commits.json", errors)
    trees = load(backup, "trees.json", errors)
    blobs = load(backup, "blobs.json", errors)
    integrity = load(backup, "integrity.json", errors)
    if not all(isinstance(x, (dict, list)) for x in (meta, refs, branches, commits, trees, blobs, integrity)):
        print(json.dumps({"ok": False, "errors": errors})); return 1
    if not isinstance(commits, dict) or not isinstance(trees, dict) or not isinstance(blobs, dict):
        errors.append("commit/tree/blob inventories must be objects")
        print(json.dumps({"ok": False, "errors": errors})); return 1
    validate_refs(refs, branches, commits, errors)
    validate_integrity(integrity, meta, refs, branches, commits, trees, blobs, errors)
    blob_bytes = {}
    for sha, rec in blobs.items():
        if not isinstance(rec, dict) or "content" not in rec:
            errors.append("blob missing content: " + str(sha)); continue
        try:
            raw = base64.b64decode(rec["content"], validate=True)
        except Exception as exc:
            errors.append("blob invalid base64 %s: %s" % (sha, exc)); continue
        if sha1_blob(raw) != sha:
            errors.append("blob digest mismatch " + sha)
        blob_bytes[sha] = raw
    for sha, c in commits.items():
        if not isinstance(c, dict) or "error" in c or not isinstance(c.get("tree"), dict) or not c["tree"].get("sha"):
            errors.append("invalid commit " + str(sha)); continue
        if c["tree"]["sha"] not in trees:
            errors.append("missing tree for commit " + str(sha))
        for p in c.get("parents", []) if isinstance(c.get("parents"), list) else []:
            if not isinstance(p, dict) or p.get("sha") not in commits:
                errors.append("missing parent for commit %s" % sha)
    # tree reconstruction and validation, including unsupported modes/LFS/annotated tag refs
    for tsha, t in trees.items():
        if not isinstance(t, dict) or "error" in t or not isinstance(t.get("tree"), list):
            errors.append("invalid tree " + str(tsha)); continue
        for ent in t["tree"]:
            if not isinstance(ent, dict):
                errors.append("invalid tree entry in " + str(tsha)); continue
            mode = ent.get("mode", "100644"); typ = ent.get("type"); sha = ent.get("sha"); path = ent.get("path")
            if typ == "blob":
                if mode == "120000":
                    errors.append("symlink entry rejected in API restore: %s" % path)
                if sha not in blobs:
                    errors.append("missing blob %s in tree %s" % (sha, tsha))
                if isinstance(path, str) and path.endswith(".gitattributes") and sha in blob_bytes:
                    if b"filter=lfs" in blob_bytes[sha]:
                        errors.append("Git LFS pointer detected without LFS object preservation: " + path)
            elif typ == "tree":
                pass
            elif typ == "commit" or mode == "160000":
                errors.append("submodule/gitlink unsupported in API restore: %s" % path)
            else:
                errors.append("unsupported tree entry type %r in %s" % (typ, tsha))
    # annotated tags: validate metadata only if present
    tag_path = os.path.join(backup, "annotated-tags.json")
    if os.path.isfile(tag_path):
        try:
            tags = json.load(open(tag_path, encoding="utf-8"))
            if not isinstance(tags, dict):
                errors.append("annotated-tags must be object")
        except Exception as exc:
            errors.append("annotated-tags parse error: %s" % exc)
    else:
        tags = {}
    for sha, t in tags.items():
        if not isinstance(t, dict) or not t.get("object"):
            errors.append("invalid annotated tag object " + str(sha))
    # MIG-021: restoration target must be fresh/empty
    if os.path.exists(restore):
        if os.path.islink(restore) or (os.path.isdir(restore) and os.listdir(restore)):
            errors.append("restore target exists and is not empty: " + restore)
    if errors:
        print(json.dumps({"ok": False, "errors": errors[:50], "error_count": len(errors)})); return 1
    os.makedirs(restore, exist_ok=False)
    layout = {}; restored_files = 0; restored_branches = 0; branch_heads = {}
    # build mode lookup for each root tree (executable bits)
    for b in branches:
        name = b.get("name"); head = (b.get("commit") or {}).get("sha") if isinstance(b.get("commit"), dict) else None
        if not isinstance(name, str) or not head or head not in commits:
            errors.append("invalid branch record %r" % name); continue
        dname = branch_dir_name(name)
        if dname in layout.values():
            errors.append("branch directory collision: " + name); continue
        layout[name] = dname
        branch_heads[name] = head
        outroot = os.path.join(restore, dname); os.makedirs(outroot, exist_ok=False)
        tree = trees.get(commits[head]["tree"]["sha"])
        if not tree:
            errors.append("branch %s tree missing" % name); continue
        for ent in tree.get("tree", []):
            if ent.get("type") != "blob":
                continue
            rel = ent.get("path")
            try:
                target = safe_join(outroot, rel)
            except ValueError as exc:
                errors.append(str(exc)); continue
            data = blob_bytes.get(ent.get("sha"))
            if data is None:
                errors.append("missing restored blob %s" % rel); continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)
            mode = ent.get("mode", "100644")
            os.chmod(target, 0o755 if mode == "100755" else 0o644)
            restored_files += 1
        restored_branches += 1
    with open(os.path.join(restore, "restore-layout.json"), "w", encoding="utf-8") as fh:
        json.dump({"layout": layout, "branch_heads": branch_heads}, fh, indent=2)
    report = {"schema": "git-object-backup-restore-report/v2", "ok": not errors,
              "native_git_repository": False,
              "native_git_note": "API object-store branch file restoration; use native_git_backup_verify.py for exact Git bundle/commit-object preservation",
              "verified_blobs": len(blob_bytes), "commits": len(commits), "trees": len(trees),
              "branches_restored": restored_branches, "files_restored": restored_files,
              "branch_heads": branch_heads, "branch_layout": layout, "errors": errors}
    with open(os.path.join(restore, "restore-report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report))
    return 0 if not errors else 1

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("backup"); ap.add_argument("restore")
    args = ap.parse_args(); sys.exit(main(args.backup, args.restore))
