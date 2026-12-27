"""Shared generation primitives reused by all application generators."""
from __future__ import annotations
import hashlib, json, time
from pathlib import Path

def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_text(path: Path, content: str, manifest: dict, root: Path | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    rel = str(path.relative_to(root) if root is not None else path).replace("\\", "/")
    manifest["files"][rel] = {"sha256": sha256_bytes(raw), "bytes": len(raw)}

def new_manifest(generator_version: str, spec: dict) -> dict:
    return {"schema": "aetherius.generation-manifest/v1", "generator_version": generator_version,
            "spec": spec, "files": {},
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "user_modification_policy": "refuses silent overwrite; regeneration uses three-way conflict detection"}

def html_document(title: str, css: str, body: str, script: str) -> str:
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{css}</style></head><body>{body}<script>{script}</script></body></html>'''

SHARED_UI_CSS = r'''
:root{--bg:#f5f2ea;--card:#fffdf8;--ink:#1e2a32;--muted:#5c6b73;--accent:#0f6b63;--line:#d9d4c8;--danger:#a3322a;--warn:#a05a00}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{background:#103b38;color:#f3f0e6;padding:18px 20px}header h1{margin:0;font-size:1.35rem}header p{margin:4px 0 0;opacity:.85;font-size:.9rem}
main{max-width:1180px;margin:0 auto;padding:18px;display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:0 4px 14px rgba(16,59,56,.06)}
h2{font-size:1.05rem;margin:0 0 10px}label{display:block;font-size:.85rem;color:var(--muted);margin:8px 0 3px}
input,textarea,select{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;font:inherit;background:#fff}
textarea{min-height:74px;resize:vertical}button{border:0;border-radius:9px;padding:10px 14px;background:var(--accent);color:#fff;font-weight:650;cursor:pointer;margin-top:10px}
button.secondary{background:#e7eee9;color:var(--ink)}button:focus-visible{outline:3px solid #f0b429;outline-offset:2px}
.row{display:flex;gap:8px;flex-wrap:wrap}.row>*{flex:1}.meta{font-size:.82rem;color:var(--muted)}.error{color:var(--danger);margin-top:8px}.ok{color:var(--accent)}
.badge{display:inline-block;padding:2px 8px;border-radius:99px;font-size:.78rem;background:#e7eee9}.low{background:#f6d7b0;color:#6a3300}.hidden{display:none}
table{width:100%;border-collapse:collapse}th,td{text-align:left;border-bottom:1px solid var(--line);padding:7px 4px;font-size:.9rem}
'''
