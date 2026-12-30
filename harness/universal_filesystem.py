"""Scoped universal filesystem operations for isolated implementation worktrees.

All paths are confined to an explicit root and authorised path prefixes; symlink
paths are refused; archive extraction rejects traversal and absolute names.
Pure standard library (no subprocess/network).
"""
from __future__ import annotations

import fnmatch
import hashlib
import os
import shutil
import zipfile
from pathlib import Path


class FilesystemToolError(ValueError):
    pass


class SafeWorkspace:
    def __init__(self, root, authorised_paths=None, protected_paths=None,
                 recovery_dir=None, max_archive_members=1000,
                 max_archive_bytes=100_000_000, max_single_member_bytes=50_000_000,
                 reject_nested_archives=True):
        self.root = Path(os.path.realpath(os.path.abspath(str(root))))
        self.authorised_paths = list(authorised_paths or [])
        self.protected_paths = [str(p).strip("/") for p in (protected_paths if protected_paths is not None else [".git", ".github", ".gitmodules"])]
        self.recovery_dir = recovery_dir or ".harness-trash"
        self.max_archive_members = int(max_archive_members)
        self.max_archive_bytes = int(max_archive_bytes)
        self.max_single_member_bytes = int(max_single_member_bytes)
        self.reject_nested_archives = bool(reject_nested_archives)

    def _in_scope(self, rel: str) -> bool:
        if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
            return False
        parts = rel.split("/")
        if any(p in ("", ".", "..") for p in parts):
            return False
        if not self.authorised_paths:
            return True
        return any(rel == base or rel.startswith(base + "/") for base in self.authorised_paths)

    def resolve(self, rel: str, allow_missing_leaf=False) -> Path:
        if not self._in_scope(rel):
            raise FilesystemToolError(f"path outside authorised scope: {rel!r}")
        full = Path(os.path.realpath(str(self.root / rel)))
        try:
            full.relative_to(self.root)
        except ValueError:
            raise FilesystemToolError(f"path escapes workspace: {rel!r}")
        if not allow_missing_leaf and not full.exists():
            raise FilesystemToolError(f"path does not exist: {rel!r}")
        # Reject symlink anywhere in the relative path components.
        cur = self.root
        for part in Path(rel).parts:
            cur = cur / part
            if cur.is_symlink():
                raise FilesystemToolError(f"symlink path refused: {rel!r}")
        if full.is_symlink():
            raise FilesystemToolError(f"symlink path refused: {rel!r}")
        return full

    def copy_path(self, source, destination, *, overwrite=False) -> dict:
        src = self.resolve(source)
        dst = self.resolve(destination, allow_missing_leaf=True)
        if not self._in_scope(destination):
            raise FilesystemToolError("destination outside authorised scope")
        if dst.exists() and not overwrite:
            raise FilesystemToolError("destination exists (overwrite not authorised)")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            if dst.exists():
                raise FilesystemToolError("directory destination exists")
            shutil.copytree(src, dst, symlinks=False)
        else:
            shutil.copy2(src, dst)
        return {"ok": True, "source": source, "destination": destination,
                "copied_digest": self.hash_file(destination)["sha256"]}

    def move_path(self, source, destination, *, overwrite=False) -> dict:
        src = self.resolve(source)
        dst = self.resolve(destination, allow_missing_leaf=True)
        if dst.exists() and not overwrite:
            raise FilesystemToolError("destination exists (overwrite not authorised)")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"ok": True, "source": source, "destination": destination}

    def _is_protected(self, rel: str) -> bool:
        for protected in self.protected_paths:
            if rel == protected or rel.startswith(protected + "/"):
                return True
        return False

    def delete_path(self, path, *, recursive=False, permanent=False) -> dict:
        if self._is_protected(path):
            raise FilesystemToolError(f"protected path refuses deletion: {path!r}")
        target = self.resolve(path)
        if target.is_dir() and not recursive:
            raise FilesystemToolError("directory deletion requires recursive authorisation")
        recovery_rel = None
        if not permanent:
            import time as _time
            trash_root = self.root / self.recovery_dir
            if not trash_root.exists():
                trash_root.mkdir(parents=True, exist_ok=True)
            stamp = _time.strftime("%Y%m%dT%H%M%SZ", _time.gmtime())
            dest = trash_root / (stamp + "-" + str(_time.time_ns() % 1_000_000_000) + "-" + target.name)
            shutil.move(str(target), str(dest))
            recovery_rel = str(dest.relative_to(self.root)).replace(os.sep, "/")
        else:
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        return {"ok": True, "deleted": path, "recursive": bool(recursive),
                "permanent": bool(permanent), "recovery_path": recovery_rel,
                "audit": "delete_within_authorised_scope"}

    def hash_file(self, path, algorithm="sha256") -> dict:
        target = self.resolve(path)
        if not target.is_file():
            raise FilesystemToolError("hash_file requires a regular file")
        if algorithm not in ("sha256", "sha1", "md5"):
            raise FilesystemToolError("unsupported hash algorithm")
        h = hashlib.new(algorithm)
        with open(target, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return {"ok": True, "path": path, "algorithm": algorithm, h.name: h.hexdigest(),
                "size": target.stat().st_size}

    def glob_search(self, pattern, *, max_results=200) -> dict:
        if not isinstance(pattern, str) or not pattern or pattern.startswith("/") or ".." in pattern.split("/"):
            raise FilesystemToolError("invalid glob pattern")
        hits = []
        bases = self.authorised_paths or ["."]
        for base in bases:
            if base == ".":
                root = self.root
            else:
                try:
                    root = self.resolve(base)
                except FilesystemToolError as e:
                    if "does not exist" in str(e):
                        continue
                    raise
            paths = [root] if root.is_file() else sorted(root.rglob("*"))
            for p in paths:
                if p.is_symlink():
                    continue
                rel = os.path.relpath(str(p), str(self.root)).replace(os.sep, "/")
                if not self._in_scope(rel):
                    continue
                if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(p.name, pattern):
                    hits.append(rel)
                    if len(hits) >= max_results:
                        return {"ok": True, "pattern": pattern, "matches": hits, "truncated": True}
        return {"ok": True, "pattern": pattern, "matches": hits, "truncated": False}

    def archive_create(self, paths, archive, *, overwrite=False) -> dict:
        arch = self.resolve(archive, allow_missing_leaf=True)
        if arch.exists() and not overwrite:
            raise FilesystemToolError("archive exists (overwrite not authorised)")
        arch.parent.mkdir(parents=True, exist_ok=True)
        added = []
        with zipfile.ZipFile(arch, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in paths:
                src = self.resolve(rel)
                if src.is_dir():
                    for dp, dns, fns in os.walk(src):
                        for fn in sorted(fns):
                            fp = Path(dp) / fn
                            if fp.is_symlink():
                                raise FilesystemToolError("refusing to archive symlink")
                            arc = str(fp.relative_to(self.root))
                            zf.write(fp, arc)
                            added.append(arc)
                else:
                    arc = str(src.relative_to(self.root))
                    zf.write(src, arc)
                    added.append(arc)
        return {"ok": True, "archive": archive, "entries": len(added),
                "sha256": self.hash_file(archive)["sha256"]}

    def archive_extract(self, archive, destination, *, allow_nested_archives=False) -> dict:
        arch = self.resolve(archive)
        dest = self.resolve(destination, allow_missing_leaf=True)
        dest.mkdir(parents=True, exist_ok=True)
        extracted = []
        nested_exts = (".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".jar")
        with zipfile.ZipFile(arch) as zf:
            infos = zf.infolist()
            if len(infos) > self.max_archive_members:
                raise FilesystemToolError("archive exceeds maximum member count")
            declared_total = 0
            for info in infos:
                if info.file_size > self.max_single_member_bytes:
                    raise FilesystemToolError("archive member exceeds maximum single-file size")
                declared_total += max(0, int(info.file_size))
                if declared_total > self.max_archive_bytes:
                    raise FilesystemToolError("archive exceeds maximum total decompressed size")
                if self.reject_nested_archives and not allow_nested_archives and info.filename.lower().endswith(nested_exts):
                    raise FilesystemToolError(f"nested archive member refused: {info.filename!r}")
            for info in infos:
                name = info.filename
                if name.startswith("/") or "\\" in name or ".." in name.split("/"):
                    raise FilesystemToolError(f"unsafe archive member path: {name!r}")
                # reject symlink entries (unix mode S_IFLNK)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise FilesystemToolError(f"symlink archive member refused: {name!r}")
                target_rel = str((Path(destination) / name).as_posix())
                if not self._in_scope(target_rel):
                    raise FilesystemToolError(f"archive member outside authorised scope: {name!r}")
                target = self.resolve(target_rel, allow_missing_leaf=True)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
                    extracted.append(target_rel)
        return {"ok": True, "archive": archive, "destination": destination,
                "extracted": extracted, "count": len(extracted)}
