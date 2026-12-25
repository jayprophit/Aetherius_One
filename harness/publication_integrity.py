"""Publication integrity checks for staged/committed/remote artifact verification (WPK-D).

Pure standard library and fail-closed. Performs pre-resolution symlink rejection,
non-empty/required manifest checks, local staging-index verification and committed
loose-object tree verification, reproducing the original PUB-039-001 ignored-log
publication failure without trusting uncommitted worktree files.
"""
import hashlib
import os
import struct
import zlib

SCHEMA = "publication-integrity/v1"
GIT_DIR_MODE = "40000"


def _root_real(root):
    if not isinstance(root, str) or not root:
        return None
    try:
        return os.path.realpath(os.path.abspath(root))
    except (OSError, TypeError, ValueError):
        return None


def _contained_no_symlink(root, rel):
    """Resolve a relative path only after rejecting any symlink component."""
    base = _root_real(root)
    if base is None or not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    if os.path.isabs(rel) or "\\" in rel:
        return None
    cur = base
    for part in rel.split("/"):
        if part in ("", ".", ".."):
            return None
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            return None
    real = os.path.realpath(cur)
    if real != base and not real.startswith(base + os.sep):
        return None
    return cur


def verify_runtime_outside_source(source_root, runtime_root):
    src = _root_real(source_root)
    if src is None or not isinstance(runtime_root, str) or not runtime_root:
        return {"schema": SCHEMA, "ok": False, "errors": ["invalid source/runtime path"]}
    rt = os.path.realpath(os.path.abspath(runtime_root))
    if rt == src or rt.startswith(src + os.sep):
        return {"schema": SCHEMA, "ok": False, "errors": ["runtime directory is inside assessed source tree"],
                "source": src, "runtime": rt}
    return {"schema": SCHEMA, "ok": True, "errors": [], "source": src, "runtime": rt}


def parse_manifest(text):
    errors = []
    entries = {}
    if not isinstance(text, str):
        return {}, ["manifest text must be a string"]
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            errors.append("malformed manifest line")
            continue
        digest, rel = parts[0], parts[1].strip()
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            errors.append("malformed manifest digest for %s" % rel)
            continue
        if rel in entries:
            errors.append("duplicate manifest artifact: %s" % rel)
            continue
        entries[rel] = digest
    if not entries:
        errors.append("manifest contains no artifacts")
    return entries, errors


def _read_manifest(root, manifest_rel, errors):
    full = _contained_no_symlink(root, manifest_rel)
    if full is None:
        errors.append("unsafe manifest path: %r" % manifest_rel)
        return None
    if not os.path.isfile(full):
        errors.append("manifest missing: %s" % manifest_rel)
        return None
    try:
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        errors.append("manifest unreadable: %s" % exc.__class__.__name__)
        return None
    entries, parse_errors = parse_manifest(text)
    errors.extend(parse_errors)
    return entries


def _check_required(entries, required_artifacts, root, errors):
    required = [] if required_artifacts is None else list(required_artifacts)
    for rel in required:
        if _contained_no_symlink(root, rel) is None:
            errors.append("unsafe required artifact path: %r" % rel)
        elif rel not in entries:
            errors.append("manifest omits required artifact: %s" % rel)


def verify_local_manifest(root, manifest_rel, required_artifacts=None):
    errors = []
    entries = _read_manifest(root, manifest_rel, errors)
    if entries is None:
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": 0}
    _check_required(entries, required_artifacts, root, errors)
    verified = 0
    for rel in sorted(entries):
        fp = _contained_no_symlink(root, rel)
        if fp is None:
            errors.append("unsafe manifest artifact path or symlink: %s" % rel)
            continue
        if not os.path.isfile(fp):
            errors.append("manifest artifact missing: %s" % rel)
            continue
        try:
            with open(fp, "rb") as fh:
                got = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            errors.append("manifest artifact unreadable: %s" % rel)
            continue
        if got != entries[rel]:
            errors.append("manifest digest mismatch for %s" % rel)
            continue
        verified += 1
    return {"schema": SCHEMA, "ok": not errors, "errors": sorted(set(errors)),
            "verified": verified, "total": len(entries)}


def _git_dir(root):
    base = _root_real(root)
    if base is None:
        return None
    gp = os.path.join(base, ".git")
    if os.path.isdir(gp) and not os.path.islink(gp):
        return gp
    if os.path.isfile(gp) and not os.path.islink(gp):
        try:
            with open(gp, encoding="utf-8") as fh:
                line = fh.read().strip()
        except OSError:
            return None
        if line.startswith("gitdir:"):
            cand = os.path.realpath(os.path.join(base, line[7:].strip()))
            if cand == base or cand.startswith(base + os.sep):
                return cand if os.path.isdir(cand) else None
    return None


def parse_git_index(data):
    if not isinstance(data, (bytes, bytearray)) or len(data) < 12 or data[:4] != b"DIRC":
        return None, "invalid git index header"
    version, count = struct.unpack(">II", data[4:12])
    if version not in (2, 3):
        return None, "unsupported git index version %s" % version
    pos = 12
    entries = {}
    for _ in range(count):
        start = pos
        if pos + 62 > len(data):
            return None, "truncated git index entry"
        sha = data[pos + 40:pos + 60]
        flags = struct.unpack(">H", data[pos + 60:pos + 62])[0]
        pos += 62
        if version == 3 and (flags & 0x4000):
            pos += 2
        end = data.find(b"\x00", pos)
        if end < 0:
            return None, "unterminated git index path"
        name_len = flags & 0x0FFF
        if name_len and start + 62 + name_len <= end:
            raw = data[pos:pos + name_len]
        else:
            raw = data[pos:end]
        try:
            path = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, "non-utf8 git index path"
        entries[path] = sha.hex()
        entry_len = (end - start) + 1
        pos = start + ((entry_len + 7) // 8) * 8
    return entries, None


def _read_index(root):
    gd = _git_dir(root)
    if gd is None:
        return None, "git directory unavailable"
    ip = os.path.join(gd, "index")
    if not os.path.isfile(ip) or os.path.islink(ip):
        return None, "git index missing or symlink"
    try:
        with open(ip, "rb") as fh:
            data = fh.read()
    except OSError:
        return None, "git index unreadable"
    return parse_git_index(data)


def _git_blob_sha(data):
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def verify_git_index(root, manifest_rel, required_artifacts=None):
    errors = []
    entries = _read_manifest(root, manifest_rel, errors)
    if entries is None:
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": 0}
    _check_required(entries, required_artifacts, root, errors)
    index, err = _read_index(root)
    if err:
        errors.append(err)
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": len(entries)}
    verified = 0
    for rel in sorted(entries):
        if rel not in index:
            errors.append("manifest artifact not staged in git index: %s" % rel)
            continue
        fp = _contained_no_symlink(root, rel)
        if fp is None or not os.path.isfile(fp):
            errors.append("staged artifact missing or unsafe in worktree: %s" % rel)
            continue
        try:
            with open(fp, "rb") as fh:
                data = fh.read()
        except OSError:
            errors.append("staged artifact unreadable: %s" % rel)
            continue
        if hashlib.sha256(data).hexdigest() != entries[rel]:
            errors.append("manifest digest mismatch for %s" % rel)
            continue
        if _git_blob_sha(data) != index[rel]:
            errors.append("git index blob differs from manifest artifact: %s" % rel)
            continue
        verified += 1
    return {"schema": SCHEMA, "ok": not errors, "errors": sorted(set(errors)),
            "verified": verified, "total": len(entries), "staged_index": True}


def _read_loose_object(gitdir, sha):
    if not isinstance(sha, str) or len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("invalid object id")
    path = os.path.join(gitdir, "objects", sha[:2], sha[2:])
    if not os.path.isfile(path) or os.path.islink(path):
        raise ValueError("object missing or packed/unsupported: %s" % sha)
    with open(path, "rb") as fh:
        raw = zlib.decompress(fh.read())
    header, sep, body = raw.partition(b"\x00")
    if not sep:
        raise ValueError("malformed git object")
    parts = header.split()
    if len(parts) != 2:
        raise ValueError("malformed git object header")
    return parts[0].decode("ascii"), int(parts[1]), body


def _resolve_commit(gitdir, ref):
    if isinstance(ref, str) and len(ref) == 40 and all(c in "0123456789abcdef" for c in ref):
        return ref
    if not isinstance(ref, str) or not ref:
        return None
    if ref.startswith("refs/"):
        rp = os.path.join(gitdir, *ref.split("/"))
        if os.path.isfile(rp):
            with open(rp, encoding="utf-8") as fh:
                val = fh.read().strip()
            if len(val) == 40:
                return val
    head_path = os.path.join(gitdir, "HEAD")
    if ref == "HEAD" and os.path.isfile(head_path):
        with open(head_path, encoding="utf-8") as fh:
            head = fh.read().strip()
        if head.startswith("ref: "):
            return _resolve_commit(gitdir, head[5:].strip())
        if len(head) == 40:
            return head
    packed = os.path.join(gitdir, "packed-refs")
    if os.path.isfile(packed):
        with open(packed, encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref and len(parts[0]) == 40:
                    return parts[0]
    return None


def _tree_lookup(gitdir, tree_sha, rel):
    parts = rel.split("/")
    cur_sha = tree_sha
    for i, want in enumerate(parts):
        typ, _size, body = _read_loose_object(gitdir, cur_sha)
        if typ != "tree":
            return None
        pos = 0
        found = None
        while pos < len(body):
            space = body.find(b" ", pos)
            if space < 0:
                return None
            mode = body[pos:space].decode("ascii")
            nul = body.find(b"\x00", space + 1)
            if nul < 0 or nul + 21 > len(body):
                return None
            name = body[space + 1:nul].decode("utf-8")
            sha = body[nul + 1:nul + 21].hex()
            pos = nul + 21
            if name == want:
                found = (mode, sha)
                break
        if not found:
            return None
        mode, cur_sha = found
        if i == len(parts) - 1:
            if not mode.startswith("100"):
                return None
            return cur_sha
        if mode != GIT_DIR_MODE:
            return None
    return None


def verify_git_commit(root, commit, manifest_rel, required_artifacts=None):
    errors = []
    entries = _read_manifest(root, manifest_rel, errors)
    if entries is None:
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": 0}
    _check_required(entries, required_artifacts, root, errors)
    gd = _git_dir(root)
    if gd is None:
        errors.append("git directory unavailable")
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": len(entries)}
    commit_sha = _resolve_commit(gd, commit)
    if not commit_sha:
        errors.append("commit ref unresolved: %r" % commit)
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": len(entries)}
    try:
        typ, _size, body = _read_loose_object(gd, commit_sha)
        if typ != "commit":
            raise ValueError("not a commit")
        tree_sha = None
        for line in body.decode("utf-8", "replace").splitlines():
            if line.startswith("tree "):
                tree_sha = line.split()[1]
                break
        if not tree_sha:
            raise ValueError("commit missing tree")
    except Exception as exc:
        errors.append("commit object unreadable: %s" % exc.__class__.__name__)
        return {"schema": SCHEMA, "ok": False, "errors": sorted(set(errors)), "verified": 0, "total": len(entries)}
    verified = 0
    for rel in sorted(entries):
        try:
            blob_sha = _tree_lookup(gd, tree_sha, rel)
            if not blob_sha:
                errors.append("manifest artifact absent from committed tree: %s" % rel)
                continue
            btyp, _bsize, blob = _read_loose_object(gd, blob_sha)
            if btyp != "blob":
                errors.append("committed artifact is not a blob: %s" % rel)
                continue
            if hashlib.sha256(blob).hexdigest() != entries[rel]:
                errors.append("manifest digest mismatch for committed artifact: %s" % rel)
                continue
            verified += 1
        except Exception as exc:
            errors.append("committed artifact unreadable for %s: %s" % (rel, exc.__class__.__name__))
    return {"schema": SCHEMA, "ok": not errors, "errors": sorted(set(errors)),
            "verified": verified, "total": len(entries), "commit": commit_sha}


def verify_staged_and_committed(root, commit, manifest_rel, required_artifacts=None):
    idx = verify_git_index(root, manifest_rel, required_artifacts)
    tree = verify_git_commit(root, commit, manifest_rel, required_artifacts)
    errors = sorted(set(idx["errors"] + tree["errors"]))
    return {"schema": SCHEMA, "ok": not errors, "errors": errors,
            "index": idx, "committed_tree": tree}
