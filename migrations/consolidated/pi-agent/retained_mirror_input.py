#!/usr/bin/env python3
"""Materialize a verified retained native mirror from the canonical OS archive.

Only verified regular files/directories are extracted into an empty output
directory. No source repository or credential is needed; the archived mirror
is the input to the existing native bundle and independent restore verifier.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require_file(path, length, sha):
    if (not path.is_file() or type(length) is not int or length < 0
            or path.stat().st_size != length or not re.fullmatch(r"[a-f0-9]{64}", sha)
            or digest(path) != sha):
        raise ValueError("retained asset size/digest mismatch: " + path.name)


def _git(mirror, *args):
    return subprocess.run(["git","-C",str(mirror),*args],capture_output=True,text=True,check=True).stdout.strip()


def _default_binding(root, repository):
    with (root/"retirement-register.v1.json").open(encoding="utf-8") as f:
        registry=json.load(f)
    entry=registry.get("live_repository_state",{}).get(repository)
    if entry:
        return entry["default_branch"], entry["head"], "retirement-register.v1.json:live_repository_state"
    # Football's capture is in the preserved API history archive; its default
    # branch and registered head are independent of a restored mirror's HEAD.
    if repository == "football-card-game":
        with tarfile.open(root/"provenance"/"football-card-game-history.tar.gz","r:gz") as tar:
            history=json.load(tar.extractfile("./repository-metadata.json"))
        meta=history["repository"]
        records=[r for r in registry["repositories"] if r.get("source")=="jayprophit/"+repository]
        refs=[r for r in history["refs"] if r.get("ref")=="refs/heads/"+meta["default_branch"]]
        if (len(records)!=1 or meta.get("full_name")!="jayprophit/"+repository or len(refs)!=1
                or refs[0].get("object",{}).get("sha")!=records[0]["head"]):
            raise ValueError("retained football metadata identity mismatch")
        return meta["default_branch"], records[0]["head"], "retirement register + preserved repository metadata"
    raise ValueError("no captured default ref/head metadata")


def materialize(retirement_root, repository, output):
    root = Path(retirement_root)
    out = Path(output)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", repository):
        raise ValueError("invalid repository name")
    archive_name = repository + "-git-mirror.tar.gz"
    with (root/"native-git-mirror-digests.json").open(encoding="utf-8") as f:
        entry = json.load(f).get(repository)
    if not isinstance(entry, dict) or entry.get("file") != archive_name:
        raise ValueError("retained native mirror not registered")
    if out.exists():
        raise ValueError("output must not already exist")
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        archive = root/"backups"/archive_name
        if not archive.exists():
            with (root/"backups"/"large"/"MANIFEST.json").open(encoding="utf-8") as f:
                entries = [i for i in json.load(f)["items"] if i["name"] == repository]
            if len(entries) != 1:
                raise ValueError("missing or ambiguous split archive manifest")
            item = entries[0]
            if (item["archive_name"] != archive_name or item["bytes"] != entry["bytes"]
                    or item["sha256"] != entry["sha256"]):
                raise ValueError("split archive manifest does not match retained digest")
            archive = Path(td)/archive_name
            with archive.open("wb") as combined:
                for idx, part in enumerate(item["parts"]):
                    if part["part"] != idx or part["file"] != f"{archive_name}.part-{idx:02d}":
                        raise ValueError("invalid retained archive part order/name")
                    inp = root/"backups"/"large"/part["file"]
                    require_file(inp, part["bytes"], part["sha256"])
                    with inp.open("rb") as src:
                        shutil.copyfileobj(src, combined)
        require_file(archive, entry["bytes"], entry["sha256"])
        with tarfile.open(archive, "r:gz") as tar:
            members = tar.getmembers()
            total = 0
            seen = set()
            for member in members:
                p = PurePosixPath(member.name)
                if (p.is_absolute() or not p.parts or p.parts[0] != repository + ".git"
                        or ".." in p.parts or "\\" in member.name
                        or not (member.isfile() or member.isdir()) or p.as_posix() in seen):
                    raise ValueError("unsafe or duplicate retained archive member")
                seen.add(p.as_posix())
                total += member.size
                if len(seen) > 200000 or total > 2_000_000_000:
                    raise ValueError("retained mirror extraction exceeds bounds")
            tar.extractall(out, members=members, filter="data")
    mirror = out/(repository+".git")
    if not (mirror/"HEAD").is_file() or not (mirror/"objects").is_dir():
        raise ValueError("retained archive not a native Git mirror")
    branch, captured_head, binding = _default_binding(root, repository)
    expected_ref = "refs/heads/" + branch
    if _git(mirror,"rev-parse","--verify",expected_ref) != captured_head:
        raise ValueError("restored default branch hash differs from captured repository metadata")
    archived_ref = _git(mirror,"symbolic-ref","HEAD")
    normalized = archived_ref != expected_ref
    if normalized:
        probe=subprocess.run(["git","-C",str(mirror),"rev-parse","--verify","HEAD"],
                             capture_output=True,text=True)
        if probe.returncode == 0:
            raise ValueError("archived HEAD is valid but contradicts retained default branch metadata")
        # Some native mirrors were initialized bare before refs were fetched,
        # leaving HEAD pointing at an unborn master. Rebind ONLY the temporary
        # extracted copy, using the independently captured exact ref/head.
        _git(mirror,"symbolic-ref","HEAD",expected_ref)
    if _git(mirror,"rev-parse","--verify","HEAD") != captured_head:
        raise ValueError("restored HEAD binding mismatch")
    return {"repo": repository, "archive": archive_name, "archive_sha256": entry["sha256"],
            "archive_bytes": entry["bytes"], "mirror": str(mirror.resolve()),
            "archived_head_ref": archived_ref, "restored_head_ref": expected_ref,
            "restored_head": captured_head, "head_normalized_from_unborn_ref": normalized,
            "default_binding_evidence": binding}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--retirement-root",required=True)
    p.add_argument("--repository",required=True)
    p.add_argument("--out",required=True)
    p.add_argument("--report",required=True)
    a = p.parse_args()
    result = materialize(a.retirement_root, a.repository, a.out)
    Path(a.report).write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
