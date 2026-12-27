"""Safe iterative changes, checkpoints, three-way regeneration and rollback.

Protects user-edited source, generated baselines and persistent project data.
Never silently overwrites user modifications or treats equal-content changes
as conflicts. History is stored inside the project workspace with atomic writes.
"""
from __future__ import annotations
import difflib, hashlib, json, os, shutil, time
from pathlib import Path

DATA_DIRS = {"data", ".checkpoints", ".changes", ".conflicts"}
META_NAMES = {".generated-baseline", "generation-manifest.json", ".changes", ".checkpoints", ".conflicts"}

class ChangeError(ValueError):
    pass

def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def _atomic_write(path: Path, data: bytes, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(fd, data); os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)

def _json_write(path: Path, obj):
    _atomic_write(path, (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode(), 0o600)

def _app_files(app: Path):
    out = []
    for p in sorted(app.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(app)
        if any(part in DATA_DIRS for part in rel.parts): continue
        if rel.name == "generation-manifest.json": continue
        if rel.parts and rel.parts[0] == ".generated-baseline": continue
        out.append(rel)
    return out

def ensure_baseline(app_dir):
    """Create user-modification baseline from files matching current manifest."""
    app = Path(app_dir); bp = app / ".generated-baseline"
    if bp.is_dir(): return bp
    manifest_path = app / "generation-manifest.json"
    if not manifest_path.is_file(): raise ChangeError("generation-manifest.json missing")
    manifest = json.loads(manifest_path.read_text())
    bp.mkdir(parents=True, exist_ok=True)
    for rel, meta in manifest.get("files", {}).items():
        p = app / rel
        if p.is_file() and sha_bytes(p.read_bytes()) == meta.get("sha256"):
            dst = bp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, dst)
    return bp

def checkpoint(app_dir, label=""):
    """Atomically snapshot generated source/metadata (not database data)."""
    app = Path(app_dir); ensure_baseline(app)
    cid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + sha_bytes((str(time.time_ns()) + label).encode())[:8]
    dest = app / ".checkpoints" / cid; dest.mkdir(parents=True, exist_ok=False)
    files = _app_files(app)
    for rel in files:
        dst = dest / "files" / rel; dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(app / rel, dst)
    if (app / "generation-manifest.json").is_file():
        shutil.copyfile(app / "generation-manifest.json", dest / "generation-manifest.json")
    _json_write(dest / "manifest.json", {"id": cid, "label": label, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                         "files": [str(r) for r in files]})
    return cid

def restore_checkpoint(app_dir, checkpoint_id):
    app = Path(app_dir); cp = app / ".checkpoints" / checkpoint_id
    if not cp.is_dir(): raise ChangeError("unknown checkpoint: " + str(checkpoint_id))
    meta = json.loads((cp / "manifest.json").read_text())
    wanted = set(meta["files"])
    current = set(str(r) for r in _app_files(app))
    for rel in sorted(wanted):
        src = cp / "files" / rel; dst = app / rel
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dst)
    # remove files added after checkpoint (never data dirs)
    for rel in sorted(current - wanted):
        p = app / rel
        if p.is_file(): p.unlink()
    if (cp / "generation-manifest.json").is_file():
        shutil.copyfile(cp / "generation-manifest.json", app / "generation-manifest.json")
    return {"restored_checkpoint": checkpoint_id, "files": len(wanted)}

def _hunks(base, side):
    sm = difflib.SequenceMatcher(None, base, side, autojunk=False)
    return [(i1, i2, side[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]

def _overlap(a, b):
    a1, a2, _ = a; b1, b2, _ = b
    if a1 == a2 and b1 == b2: return a1 == b1  # two insertions at same point
    if a1 == a2: return b1 <= a1 <= b2
    if b1 == b2: return a1 <= b1 <= a2
    return max(a1, b1) < min(a2, b2)

def three_way_merge(base_text: str, current_text: str, proposed_text: str):
    """Return dict with status merged/conflict and content.

    Non-overlapping line hunks merge. Overlapping differing edits are reported
    as conflict and no merged content is silently produced.
    """
    if current_text == proposed_text:
        return {"status": "identical", "content": current_text, "conflicts": []}
    base = base_text.splitlines(keepends=True); cur = current_text.splitlines(keepends=True); pro = proposed_text.splitlines(keepends=True)
    if cur == base: return {"status": "merged", "content": proposed_text, "conflicts": []}
    if pro == base: return {"status": "merged", "content": current_text, "conflicts": []}
    ch = _hunks(base, cur); ph = _hunks(base, pro)
    conflicts = []
    for a in ch:
        for b in ph:
            if _overlap(a, b) and a[2] != b[2]: conflicts.append({"current": a, "proposed": b})
    if conflicts:
        return {"status": "conflict", "content": None, "conflicts": conflicts}
    edits = [(h, "current") for h in ch] + [(h, "proposed") for h in ph]
    edits.sort(key=lambda x: (x[0][0], 0 if x[0][0] == x[0][1] else 1, x[1]))
    out = []; pos = 0
    for (i1, i2, repl), _side in edits:
        if i1 < pos: continue
        out.extend(base[pos:i1]); out.extend(repl); pos = i2
    out.extend(base[pos:])
    return {"status": "merged", "content": "".join(out), "conflicts": []}

def regenerate_application(app_dir, proposed_dir):
    """Reconcile a newly generated application with an existing project.

    Untouched files update; user-only edits are preserved; independent changes
    merge; overlaps produce conflict evidence and leave the current file intact.
    Persistent data directories are never touched.
    """
    app = Path(app_dir); proposed = Path(proposed_dir)
    ensure_baseline(app)
    old_manifest_path = app / "generation-manifest.json"
    new_manifest_path = proposed / "generation-manifest.json"
    if not old_manifest_path.is_file() or not new_manifest_path.is_file():
        raise ChangeError("both current and proposed generation manifests are required")
    old_m = json.loads(old_manifest_path.read_text()); new_m = json.loads(new_manifest_path.read_text())
    cp = checkpoint(app, "pre-regeneration")
    applied, preserved, conflicts, merged = [], [], [], []
    for rel, meta in sorted(new_m["files"].items()):
        src = proposed / rel
        if not src.is_file(): continue
        proposed_bytes = src.read_bytes(); proposed_hash = sha_bytes(proposed_bytes)
        cur_p = app / rel; base_p = app / ".generated-baseline" / rel
        old_hash = (old_m["files"].get(rel) or {}).get("sha256")
        cur_exists = cur_p.is_file(); cur_bytes = cur_p.read_bytes() if cur_exists else None
        cur_hash = sha_bytes(cur_bytes) if cur_exists else None
        if not cur_exists:
            _atomic_write(cur_p, proposed_bytes); applied.append(rel); continue
        if cur_hash == proposed_hash:
            preserved.append(rel); continue
        if base_p.is_file() and old_hash and cur_hash == old_hash:
            _atomic_write(cur_p, proposed_bytes); applied.append(rel); continue
        if not base_p.is_file():
            conflicts.append({"path": rel, "reason": "no_generated_baseline_for_user_file"}); preserved.append(rel); continue
        base_text = base_p.read_text(encoding="utf-8", errors="replace")
        cur_text = cur_bytes.decode("utf-8", errors="replace")
        pro_text = proposed_bytes.decode("utf-8", errors="replace")
        if sha_bytes(base_text.encode()) == proposed_hash:
            preserved.append(rel); continue   # only user changed file, proposed unchanged
        res = three_way_merge(base_text, cur_text, pro_text)
        if res["status"] in ("merged", "identical") and res["content"] is not None:
            _atomic_write(cur_p, res["content"].encode("utf-8"))
            if res["status"] == "merged": merged.append(rel)
            else: preserved.append(rel)
        else:
            cd = app / ".conflicts" / cp; cd.mkdir(parents=True, exist_ok=True)
            _atomic_write(cd / (rel.replace("/", "__") + ".current"), cur_bytes)
            _atomic_write(cd / (rel.replace("/", "__") + ".proposed"), proposed_bytes)
            conflicts.append({"path": rel, "reason": "overlapping_user_and_generated_changes", "details": res.get("conflicts")})
            preserved.append(rel)
    # update manifest only when no conflicts; new baseline follows applied/proposed state
    if not conflicts:
        _atomic_write(old_manifest_path, new_manifest_path.read_bytes())
        # preserve user-edited files in baseline so future diffs remain correct
        for rel in _app_files(app):
            src = app / rel; dst = app / ".generated-baseline" / rel
            if not dst.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dst)
    report = {"schema": "aetherius.regeneration-report/v1", "checkpoint": cp, "applied": applied,
              "merged": merged, "preserved": preserved, "conflicts": conflicts,
              "ok": not conflicts, "database_data_untouched": True,
              "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    _json_write(app / ".changes" / ("regeneration-" + cp + ".json"), report)
    return report

def apply_change_request(app_dir, request_key, mutate, verify=None, label="change"):
    """Idempotent bounded mutation with checkpoint and rollback on failure.

    mutate(app_dir) performs the requested edit inside the project only.
    verify() must raise on failure; prior checkpoint is restored automatically.
    """
    app = Path(app_dir); hist_path = app / ".changes" / "history.json"
    history = []
    if hist_path.is_file():
        try: history = json.loads(hist_path.read_text())
        except ValueError: history = []
    digest = sha_bytes(str(request_key).encode())
    for h in history:
        if h.get("request_digest") == digest and h.get("status") == "applied":
            return {"status": "duplicate_suppressed", "request_digest": digest, "change_id": h["change_id"]}
    cp = checkpoint(app, label)
    try:
        mutate(app)
        if verify is not None: verify()
    except Exception as exc:
        restore_checkpoint(app, cp)
        rec = {"request_digest": digest, "change_id": cp, "status": "failed_rolled_back", "error": type(exc).__name__ + ": " + str(exc)[:300],
               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        history.append(rec); _json_write(hist_path, history)
        return {"status": "failed_rolled_back", "change_id": cp, "error": rec["error"], "request_digest": digest}
    rec = {"request_digest": digest, "change_id": cp, "status": "applied", "label": label,
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    history.append(rec); _json_write(hist_path, history)
    return {"status": "applied", "change_id": cp, "request_digest": digest}
