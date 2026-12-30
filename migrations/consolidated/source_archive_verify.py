"""Shared strict local source archive verification; no filesystem extraction."""
import hashlib
import io
import json
import os
import re
import stat
import tarfile

HEX = re.compile(r"[0-9a-f]{64}")
MAX_JSON = 4 * 1024 * 1024
MAX_FILE = 64 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def _json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON constant")))


def _path(rel):
    if (not isinstance(rel, str) or not rel or len(rel) > 1024 or
            any(p in ("", ".", "..") or ":" in p or "\\" in p or any(ord(c) < 32 for c in p)
                for p in rel.split("/"))):
        raise ValueError("noncanonical manifest path")
    return rel.split("/")


def _read_regular(path, limit):
    # Cooperating local repo only; never follow a symlink/hardlink or open a
    # special file. Pin bytes before parsing; no temporary archive extraction.
    if path.resolve() != path:
        raise ValueError("symlinked verification path")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
        raise ValueError("nonregular or oversized verification file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                 getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(f.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
            raise ValueError("verification file identity changed")
        raw = f.read(limit + 1)
        after = os.fstat(f.fileno())
        if (len(raw) > limit or len(raw) != opened.st_size or
                (after.st_size, after.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns)):
            raise ValueError("verification file changed")
    return raw


def _verify_archive(raw, manifest, archive_root):
    """Validate exact tar member inventory and bytes without extracting."""
    if len(_path(archive_root)) != 1:
        raise ValueError("archive root invalid")
    if len(raw) != manifest["archive_bytes"] or sha(raw) != manifest["archive_sha256"]:
        raise ValueError("archive size or sha256 mismatch")
    expected = manifest["files"]
    allowed_dirs = {archive_root}
    for rel in expected:
        parts = rel.split("/")
        allowed_dirs.update(archive_root + "/" + "/".join(parts[:i]) for i in range(1, len(parts)))
    seen = set()
    files = set()
    prefix = archive_root + "/"
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|gz") as stream:
        for item in stream:
            name = item.name
            _path(name)
            if name in seen:
                raise ValueError("duplicate archive member")
            seen.add(name)
            if len(seen) > len(expected) + len(allowed_dirs):
                raise ValueError("archive member count exceeds manifest inventory")
            if item.isdir():
                if name not in allowed_dirs or item.size != 0:
                    raise ValueError("unlisted archive directory")
                continue
            if not item.isfile() or not name.startswith(prefix):
                raise ValueError("nonregular or wrong-root archive member")
            rel = name[len(prefix):]
            meta = expected.get(rel)
            if meta is None or item.size != meta["bytes"]:
                raise ValueError("unlisted or incorrectly sized archive file")
            body = stream.extractfile(item)
            if body is None:
                raise ValueError("unreadable archive member")
            with body:
                data = body.read(meta["bytes"] + 1)
            if len(data) != meta["bytes"] or sha(data) != meta["sha256"]:
                raise ValueError("archive member sha256 mismatch")
            files.add(rel)
    if files != set(expected):
        raise ValueError("archive file inventory differs from source manifest")
    return len(files)


def _validated_manifest(raw, expected_manifest_digest, max_archive):
    if not isinstance(expected_manifest_digest, str) or not HEX.fullmatch(expected_manifest_digest):
        raise ValueError("invalid trusted source manifest digest")
    if sha(raw) != expected_manifest_digest:
        raise ValueError("immutable source manifest sha256 mismatch")
    m = _json(raw)
    if (not isinstance(m, dict) or m.get("schema") != "repository-consolidation-source-manifest/v1"
            or not isinstance(m.get("files"), dict) or type(m.get("file_count")) is not int
            or m["file_count"] != len(m["files"]) or not 1 <= m["file_count"] <= 10000
            or not isinstance(m.get("archive_sha256"), str) or not HEX.fullmatch(m["archive_sha256"])
            or type(m.get("archive_bytes")) is not int or not 0 < m["archive_bytes"] <= max_archive):
        raise ValueError("source manifest schema invalid")
    for rel, meta in m["files"].items():
        _path(rel)
        if (not isinstance(meta, dict) or set(meta) != {"sha256", "bytes"} or
                not isinstance(meta["sha256"], str) or not HEX.fullmatch(meta["sha256"]) or
                type(meta["bytes"]) is not int or not 0 <= meta["bytes"] <= MAX_FILE):
            raise ValueError("source member metadata invalid")
    return m
