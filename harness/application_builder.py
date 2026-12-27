"""Bounded full-stack application generator for the universal creation engine.

Stage 78 vertical slice: deterministic spec + Python standard-library backend
(SQLite persistence) + responsive vanilla JS frontend. No third-party runtime
packages are required. Generated source is inspectable, portable and recorded
with provenance hashes. This is a bounded local application architecture;
authentication/public deployment are explicitly out of scope.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from harness.idea_engine import interpret_idea
from harness.generated_auth_source import AUTH_SOURCE, AUTH_HTML, AUTH_JS

SPEC_SCHEMA = "aetherius.application-spec/v1"
GENERATOR_VERSION = "stage78-project-research-manager-v1"
SUPPORTED_APP_TYPES = ("project-research-manager",)


class ApplicationBuildError(ValueError):
    pass


def build_application_spec(idea: str, app_type: str = "project-research-manager", project_name: str | None = None):
    plan = interpret_idea(idea, mode="applications" if app_type else "auto", audience="project teams")
    if app_type not in SUPPORTED_APP_TYPES:
        raise ApplicationBuildError("unsupported bounded application type: " + str(app_type))
    name = (project_name or "Project Research Manager").strip()
    if not name:
        raise ApplicationBuildError("project name required")
    spec = {
        "schema": SPEC_SCHEMA,
        "generator_version": GENERATOR_VERSION,
        "app_type": app_type,
        "name": name,
        "idea": plan["original_idea"],
        "idea_plan_id": plan["plan_id"],
        "generation_mode": "deterministic_template_from_idea_plan",
        "ai_generated_source": False,
        "planning_source": plan,
        "authentication": {"included": True, "methods": ["password_pbkdf2", "session_cookie", "csrf"], "rbac": ["user", "admin"], "ownership_scoped": True, "public_deployment_allowed": False},
        "pages": ["dashboard", "project-detail"],
        "entities": {
            "projects": ["id", "name", "description", "created_at"],
            "tasks": ["id", "project_id", "title", "status", "created_at", "updated_at"],
            "research_notes": ["id", "project_id", "content", "created_at"],
        },
        "relationships": [
            {"from": "tasks.project_id", "to": "projects.id", "type": "many_to_one", "on_delete": "cascade"},
            {"from": "research_notes.project_id", "to": "projects.id", "type": "many_to_one", "on_delete": "cascade"},
        ],
        "routes": [
            {"method": "GET", "path": "/api/health"}, {"method": "GET", "path": "/api/projects"},
            {"method": "POST", "path": "/api/projects"}, {"method": "GET", "path": "/api/projects/{id}"},
            {"method": "POST", "path": "/api/projects/{id}/tasks"}, {"method": "PATCH", "path": "/api/tasks/{id}"},
            {"method": "POST", "path": "/api/projects/{id}/notes"}, {"method": "GET", "path": "/api/projects/{id}/notes"},
        ],
        "validation": {"project_name": "1..120 chars", "task_title": "1..160 chars", "status": "todo|in_progress|done", "note_content": "1..4000 chars"},
        "acceptance_criteria": [
            "Create/list projects and retrieve detail", "Create tasks and update status; progress percentage recalculated",
            "Create/list research notes", "Invalid inputs rejected with JSON 400 errors",
            "Data persists across backend restart", "Static frontend served and functions through browser",
        ],
    }
    return spec


DB_SOURCE = r'''"""SQLite persistence for the generated Project Research Manager."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

VALID_STATUSES = ("todo", "in_progress", "done")

class ValidationError(ValueError):
    pass

class NotFoundError(LookupError):
    pass

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

class Database:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys = ON")
            yield con
            con.commit()
        finally:
            con.close()

    def initialize(self):
        with self.connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript("""
            CREATE TABLE IF NOT EXISTS projects (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              description TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              title TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'todo' CHECK(status IN ('todo','in_progress','done')),
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS research_notes (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              content TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
            CREATE INDEX IF NOT EXISTS idx_notes_project ON research_notes(project_id);
            """)

    @staticmethod
    def _project_row(row):
        total = row["task_total"] if "task_total" in row.keys() else 0
        done = row["task_done"] if "task_done" in row.keys() else 0
        progress = round((100.0 * done / total), 1) if total else 0.0
        return {"id": row["id"], "name": row["name"], "description": row["description"],
                "created_at": row["created_at"], "task_count": total, "completed_tasks": done,
                "progress_percent": progress}

    def create_project(self, name, description=""):
        name = str(name or "").strip(); description = str(description or "").strip()
        if not name: raise ValidationError("project name is required")
        if len(name) > 120: raise ValidationError("project name must be at most 120 characters")
        if len(description) > 2000: raise ValidationError("description must be at most 2000 characters")
        with self.connect() as con:
            cur = con.execute("INSERT INTO projects(name, description, created_at) VALUES (?,?,?)", (name, description, now()))
            pid = cur.lastrowid
        return self.get_project(pid)

    def list_projects(self, allowed_ids=None):
        if allowed_ids is not None and not allowed_ids:
            return []
        with self.connect() as con:
            sql = """SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id) AS task_total,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND t.status='done') AS task_done
              FROM projects p"""
            params = []
            if allowed_ids is not None:
                ids = list(allowed_ids); sql += " WHERE p.id IN (" + ",".join("?" for _ in ids) + ")"; params = ids
            sql += " ORDER BY p.id DESC"
            rows = con.execute(sql, params).fetchall()
            return [self._project_row(r) for r in rows]

    def task_project_id(self, task_id):
        try: tid = int(task_id)
        except (TypeError, ValueError): raise NotFoundError("invalid task id")
        with self.connect() as con:
            row = con.execute("SELECT project_id FROM tasks WHERE id=?", (tid,)).fetchone()
            if not row: raise NotFoundError("task not found")
            return row["project_id"]

    def get_project(self, project_id):
        try: pid = int(project_id)
        except (TypeError, ValueError): raise NotFoundError("invalid project id")
        with self.connect() as con:
            row = con.execute("""SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id) AS task_total,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND t.status='done') AS task_done
              FROM projects p WHERE p.id=?""", (pid,)).fetchone()
            if not row: raise NotFoundError("project not found")
            out = self._project_row(row)
            out["tasks"] = [dict(r) for r in con.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY id", (pid,)).fetchall()]
            out["notes"] = [dict(r) for r in con.execute("SELECT * FROM research_notes WHERE project_id=? ORDER BY id DESC", (pid,)).fetchall()]
            return out

    def create_task(self, project_id, title, status="todo"):
        title = str(title or "").strip()
        if not title: raise ValidationError("task title is required")
        if len(title) > 160: raise ValidationError("task title must be at most 160 characters")
        status = str(status or "todo").strip()
        if status not in VALID_STATUSES: raise ValidationError("status must be todo, in_progress or done")
        self.get_project(project_id)
        pid = int(project_id)
        with self.connect() as con:
            cur = con.execute("INSERT INTO tasks(project_id,title,status,created_at,updated_at) VALUES (?,?,?,?,?)", (pid,title,status,now(),now()))
            return dict(con.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone())

    def update_task(self, task_id, status=None, title=None):
        try: tid = int(task_id)
        except (TypeError, ValueError): raise NotFoundError("invalid task id")
        with self.connect() as con:
            existing = con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            if not existing: raise NotFoundError("task not found")
            new_title = existing["title"] if title is None else str(title).strip()
            new_status = existing["status"] if status is None else str(status).strip()
            if not new_title: raise ValidationError("task title is required")
            if len(new_title) > 160: raise ValidationError("task title must be at most 160 characters")
            if new_status not in VALID_STATUSES: raise ValidationError("status must be todo, in_progress or done")
            con.execute("UPDATE tasks SET title=?, status=?, updated_at=? WHERE id=?", (new_title,new_status,now(),tid))
            return dict(con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())

    def add_note(self, project_id, content):
        content = str(content or "").strip()
        if not content: raise ValidationError("note content is required")
        if len(content) > 4000: raise ValidationError("note content must be at most 4000 characters")
        self.get_project(project_id)
        with self.connect() as con:
            cur = con.execute("INSERT INTO research_notes(project_id,content,created_at) VALUES (?,?,?)", (int(project_id),content,now()))
            return dict(con.execute("SELECT * FROM research_notes WHERE id=?", (cur.lastrowid,)).fetchone())

    def list_notes(self, project_id):
        self.get_project(project_id)
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM research_notes WHERE project_id=? ORDER BY id DESC", (int(project_id),)).fetchall()]
'''

SERVER_SOURCE = r'''#!/usr/bin/env python3
"""Generated Project Research Manager HTTP server (stdlib only)."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import db

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(raw)
    def _body(self):
        try: n = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError: n = -1
        if n < 0 or n > 200000: raise db.ValidationError("invalid request body size")
        try: data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError: raise db.ValidationError("invalid JSON body")
        if not isinstance(data, dict): raise db.ValidationError("JSON body must be an object")
        return data
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents and candidate != STATIC.resolve(): return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "application/octet-stream"
        if candidate.suffix == ".css": ctype = "text/css"
        if candidate.suffix == ".js": ctype = "application/javascript"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "project-research-manager"})
            if path == "/api/projects": return self._json(200, {"projects": DATABASE.list_projects()})
            m = re.fullmatch(r"/api/projects/(\d+)", path)
            if m: return self._json(200, {"project": DATABASE.get_project(int(m.group(1)))})
            m = re.fullmatch(r"/api/projects/(\d+)/notes", path)
            if m: return self._json(200, {"notes": DATABASE.list_notes(int(m.group(1)))})
            if path.startswith("/api/"): return self._json(404, {"error": "not found"})
            return self._static(path)
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/projects":
                p = DATABASE.create_project(body.get("name"), body.get("description", "")); return self._json(201, {"project": p})
            m = re.fullmatch(r"/api/projects/(\d+)/tasks", path)
            if m:
                t = DATABASE.create_task(int(m.group(1)), body.get("title"), body.get("status", "todo"))
                return self._json(201, {"task": t, "project": DATABASE.get_project(int(m.group(1)))})
            m = re.fullmatch(r"/api/projects/(\d+)/notes", path)
            if m:
                n = DATABASE.add_note(int(m.group(1)), body.get("content")); return self._json(201, {"note": n})
            return self._json(404, {"error": "not found"})
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_PATCH(self):
        path = urlparse(self.path).path
        try:
            body = self._body(); m = re.fullmatch(r"/api/tasks/(\d+)", path)
            if not m: return self._json(404, {"error": "not found"})
            t = DATABASE.update_task(int(m.group(1)), status=body.get("status"), title=body.get("title"))
            return self._json(200, {"task": t, "project": DATABASE.get_project(t["project_id"])})
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})

def make_server(host="127.0.0.1", port=8787):
    return ThreadingHTTPServer((host, port), Handler)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(); server = make_server(args.host, args.port)
    print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__ == "__main__":
    main()
'''

INDEX_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__APP_TITLE__</title>
<style>
:root{--bg:#f5f2ea;--card:#fffdf8;--ink:#1e2a32;--muted:#5c6b73;--accent:#0f6b63;--line:#d9d4c8;--danger:#a3322a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{background:#103b38;color:#f3f0e6;padding:18px 20px}header h1{margin:0;font-size:1.35rem}header p{margin:4px 0 0;opacity:.85;font-size:.9rem}
main{max-width:1100px;margin:0 auto;padding:18px;display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:0 4px 14px rgba(16,59,56,.06)}
h2{font-size:1.05rem;margin:0 0 10px}label{display:block;font-size:.85rem;color:var(--muted);margin:8px 0 3px}
input,textarea,select{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;font:inherit;background:#fff}
textarea{min-height:74px;resize:vertical}button{border:0;border-radius:9px;padding:10px 14px;background:var(--accent);color:#fff;font-weight:650;cursor:pointer;margin-top:10px}
button.secondary{background:#e7eee9;color:var(--ink)}button:focus-visible{outline:3px solid #f0b429;outline-offset:2px}
.row{display:flex;gap:8px;flex-wrap:wrap}.row>*{flex:1}.project,.task,.note{border:1px solid var(--line);border-radius:10px;padding:10px;margin:8px 0;background:#fff}
.meta{font-size:.82rem;color:var(--muted)}.progress{height:10px;background:#e4e7e1;border-radius:99px;overflow:hidden;margin:8px 0}.progress span{display:block;height:100%;background:var(--accent)}
.status{padding:2px 8px;border-radius:99px;font-size:.78rem;background:#e7eee9}.error{color:var(--danger);margin-top:8px}.ok{color:var(--accent)}
.hidden{display:none}
</style></head><body>
<header><h1>__APP_TITLE__</h1><p>Projects, research notes, tasks and progress — local-first qualification app.</p></header>
<main>
<section class="card" aria-labelledby="new-project-title"><h2 id="new-project-title">Create project</h2>
<form id="project-form"><label for="project-name">Project name</label><input id="project-name" maxlength="120" required placeholder="e.g. Battery materials review">
<label for="project-desc">Description</label><textarea id="project-desc" maxlength="2000" placeholder="Scope and goals"></textarea>
<button type="submit" id="create-project">Create project</button><div id="project-msg" class="meta" role="status"></div></form></section>
<section class="card" aria-labelledby="projects-title"><h2 id="projects-title">Projects</h2><div id="project-list"><p class="meta">Loading…</p></div></section>
<section class="card hidden" id="detail-card" aria-labelledby="detail-title"><h2 id="detail-title">Project detail</h2>
<div id="project-detail"></div>
<h3 style="font-size:.95rem;margin:14px 0 4px">Tasks</h3>
<form id="task-form"><div class="row"><input id="task-title" maxlength="160" placeholder="Add task" required><select id="task-status" aria-label="Task status"><option value="todo">todo</option><option value="in_progress">in progress</option><option value="done">done</option></select></div><button type="submit" id="add-task">Add task</button></form>
<div id="task-list"></div>
<h3 style="font-size:.95rem;margin:14px 0 4px">Research notes</h3>
<form id="note-form"><textarea id="note-content" maxlength="4000" placeholder="Record a research note" required></textarea><button type="submit" id="add-note">Add note</button></form>
<div id="note-list"></div></section>
</main>
<script>
const $ = (id) => document.getElementById(id);
let currentProject = null;
const STATUSES = ['todo','in_progress','done'];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path, options={}) {
  const res = await fetch(path, {headers:{'Content-Type':'application/json'}, ...options});
  const data = await res.json().catch(()=>({error:'invalid server response'}));
  if (!res.ok) throw new Error(data.error || ('HTTP '+res.status));
  return data;
}
function renderProjects(projects) {
  const el = $('project-list');
  if (!projects.length) { el.innerHTML = '<p class="meta">No projects yet. Create the first one.</p>'; return; }
  el.innerHTML = projects.map(p => `<article class="project" data-id="${p.id}">
    <strong>${esc(p.name)}</strong> <span class="status">${p.progress_percent}%</span>
    <div class="meta">${esc(p.description) || 'No description'}</div>
    <div class="progress" aria-label="Progress ${p.progress_percent}%"><span style="width:${p.progress_percent}%"></span></div>
    <div class="meta">${p.completed_tasks}/${p.task_count} tasks complete</div>
    <button class="secondary open-project" data-id="${p.id}">Open project</button></article>`).join('');
  document.querySelectorAll('.open-project').forEach(b => b.addEventListener('click', () => openProject(Number(b.dataset.id))));
}
function renderDetail(project) {
  currentProject = project; $('detail-card').classList.remove('hidden');
  $('detail-title').textContent = project.name;
  $('project-detail').innerHTML = `<div class="meta">${esc(project.description)}</div>
    <div class="progress" aria-label="Progress ${project.progress_percent}%"><span style="width:${project.progress_percent}%"></span></div>
    <div><strong>${project.progress_percent}%</strong> complete · ${project.completed_tasks}/${project.task_count} tasks</div>`;
  $('task-list').innerHTML = project.tasks.length ? project.tasks.map(t => `<div class="task" data-task-id="${t.id}">
    <div class="row"><strong>${esc(t.title)}</strong><select class="task-status" data-id="${t.id}" aria-label="Status for ${esc(t.title)}">${STATUSES.map(s => `<option value="${s}" ${s===t.status?'selected':''}>${s}</option>`).join('')}</select></div>
    <div class="meta">Updated ${esc(t.updated_at)}</div></div>`).join('') : '<p class="meta">No tasks yet.</p>';
  document.querySelectorAll('.task-status').forEach(s => s.addEventListener('change', async () => {
    try { const out = await api('/api/tasks/'+s.dataset.id, {method:'PATCH', body:JSON.stringify({status:s.value})}); renderDetail(out.project); await refreshProjects(); }
    catch(e) { alert(e.message); }
  }));
  $('note-list').innerHTML = project.notes.length ? project.notes.map(n => `<div class="note"><div>${esc(n.content)}</div><div class="meta">${esc(n.created_at)}</div></div>`).join('') : '<p class="meta">No research notes yet.</p>';
}
async function refreshProjects() { const d = await api('/api/projects'); renderProjects(d.projects); return d.projects; }
async function openProject(id) { const d = await api('/api/projects/'+id); renderDetail(d.project); }
$('project-form').addEventListener('submit', async (e) => {
  e.preventDefault(); $('project-msg').textContent = '';
  try { const d = await api('/api/projects', {method:'POST', body:JSON.stringify({name:$('project-name').value, description:$('project-desc').value})});
    $('project-form').reset(); $('project-msg').textContent = 'Project created.'; $('project-msg').className='ok';
    await refreshProjects(); renderDetail(await api('/api/projects/'+d.project.id).then(x=>x.project));
  } catch(err) { $('project-msg').textContent = err.message; $('project-msg').className='error'; }
});
$('task-form').addEventListener('submit', async (e) => {
  e.preventDefault(); if (!currentProject) return;
  try { const d = await api('/api/projects/'+currentProject.id+'/tasks', {method:'POST', body:JSON.stringify({title:$('task-title').value, status:$('task-status').value})});
    $('task-title').value=''; renderDetail(d.project); await refreshProjects(); } catch(err) { alert(err.message); }
});
$('note-form').addEventListener('submit', async (e) => {
  e.preventDefault(); if (!currentProject) return;
  try { await api('/api/projects/'+currentProject.id+'/notes', {method:'POST', body:JSON.stringify({content:$('note-content').value})});
    $('note-content').value=''; openProject(currentProject.id); } catch(err) { alert(err.message); }
});
refreshProjects().catch(e => { $('project-list').innerHTML = '<p class="error">'+esc(e.message)+'</p>'; });
</script></body></html>
'''

README_GENERATED = """# Generated Project Research Manager

This application was generated deterministically from an idea plan by
`harness/application_builder.py` (Stage 78 bounded vertical slice).

- Backend: Python 3 standard library HTTP server + SQLite (`backend/server.py`, `backend/db.py`)
- Frontend: responsive vanilla HTML/CSS/JS (`static/index.html`)
- Data: `data/app.db` (created on start; persists across restarts)

Run:
```
python3 backend/server.py --port 8787
# open http://127.0.0.1:8787
```

## Explicit limitations
- Authentication and public deployment are NOT included. Do not expose publicly.
- Intended for controlled local qualification and source editing.
- No third-party packages or copied proprietary interface/assets.
"""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_text(path: Path, content: str, manifest: dict, root: Path | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    rel = str(path.relative_to(root) if root is not None else path).replace("\\", "/")
    manifest["files"][rel] = {"sha256": _sha256(raw), "bytes": len(raw)}


def generate_application(spec: dict, out_dir, force: bool = False):
    if spec.get("schema") != SPEC_SCHEMA:
        raise ApplicationBuildError("unsupported application spec schema")
    out = Path(out_dir)
    manifest_path = out / "generation-manifest.json"
    if manifest_path.is_file() and not force:
        raise ApplicationBuildError("output already contains a generated application; use a new directory or explicit force")
    if out.exists() and any(out.iterdir()) and not force:
        raise ApplicationBuildError("output directory is not empty")
    if force and out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": "aetherius.generation-manifest/v1", "generator_version": GENERATOR_VERSION,
                "spec": spec, "files": {}, "generated_at": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
                "user_modification_policy": "refuses overwrite unless force=true; compare manifest hashes before regeneration"}
    write_text(out / "backend" / "auth.py", AUTH_SOURCE, manifest, out)
    write_text(out / "backend" / "db.py", DB_SOURCE, manifest, out)
    write_text(out / "backend" / "server.py", SERVER_SOURCE, manifest, out)
    html = INDEX_HTML.replace("__APP_TITLE__", spec["name"])
    html = html.replace("<body>", "<body>" + AUTH_HTML, 1)
    html = html.replace("refreshProjects().catch(e => { $('project-list').innerHTML = '<p class=\"error\">'+esc(e.message)+'</p>'; });", "window.__startApp = () => refreshProjects().catch(e => { $('project-list').innerHTML = '<p class=\"error\">'+esc(e.message)+'</p>'; });")
    html = html.replace("</script></body></html>", "\n" + AUTH_JS + "\n</script></body></html>", 1)
    write_text(out / "static" / "index.html", html, manifest, out)
    write_text(out / "README.md", README_GENERATED, manifest, out)
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def generate_from_idea(idea: str, out_dir, app_type: str = "project-research-manager", project_name: str | None = None, force: bool = False):
    spec = build_application_spec(idea, app_type=app_type, project_name=project_name)
    manifest = generate_application(spec, out_dir, force=force)
    return {"spec": spec, "manifest": manifest, "out_dir": str(out_dir)}


# ---- Stage 81 auth-integrated Project & Research Manager server ----
SERVER_SOURCE = r'''#!/usr/bin/env python3
"""Generated Project Research Manager HTTP server with authentication/RBAC/ownership."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import db, auth

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)
AUTH = auth.AuthService(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj, headers=None):
        raw = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(raw)
    def _body(self):
        try: n = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError: n = -1
        if n < 0 or n > 200000: raise db.ValidationError("invalid request body size")
        try: data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError: raise db.ValidationError("invalid JSON body")
        if not isinstance(data, dict): raise db.ValidationError("JSON body must be an object")
        return data
    def _token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid": return v
        return None
    def _auth(self): return AUTH.authenticate(self._token())
    def _require_csrf(self, session): AUTH.require_csrf(session, self.headers.get("X-CSRF-Token", ""))
    def _cookie(self, token, clear=False):
        if clear: return {"Set-Cookie": "sid=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"}
        return {"Set-Cookie": "sid=" + token + "; Path=/; HttpOnly; SameSite=Strict"}
    def _err(self, e):
        code = getattr(e, "code", "error")
        if isinstance(e, auth.AuthError):
            if code == "validation": status = 400
            elif code == "conflict": status = 409
            elif code == "rate_limit": status = 429
            elif code in ("unauthenticated", "invalid_credentials"): status = 401
            else: status = 403
            return self._json(status, {"error": str(e), "code": code})
        if isinstance(e, db.NotFoundError): return self._json(404, {"error": str(e)})
        if isinstance(e, db.ValidationError): return self._json(400, {"error": str(e)})
        return self._json(500, {"error": "internal server error"})
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain")
        self.send_header("Content-Length", str(len(raw))); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "project-research-manager"})
            if not path.startswith("/api/"): return self._static(path)
            session = self._auth()
            if path == "/api/auth/me": return self._json(200, {"user": {"id": session["id"], "email": session["email"], "role": session["role"]}, "csrf_token": session["csrf_token"]})
            if path == "/api/admin/users": return self._json(200, {"users": AUTH.list_users(session)})
            project_ids = AUTH.owned_ids("project", session)
            if path == "/api/projects": return self._json(200, {"projects": DATABASE.list_projects(project_ids)})
            m = re.fullmatch(r"/api/projects/(\\d+)", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session); return self._json(200, {"project": DATABASE.get_project(pid)})
            m = re.fullmatch(r"/api/projects/(\\d+)/notes", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session); return self._json(200, {"notes": DATABASE.list_notes(pid)})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/auth/register": return self._json(201, {"user": AUTH.register(body.get("email"), body.get("password"))})
            if path == "/api/auth/login":
                out = AUTH.login(body.get("email"), body.get("password"), client_key=self.client_address[0] if self.client_address else "local")
                return self._json(200, {"user": out["user"], "csrf_token": out["csrf_token"], "expires_at": out["expires_at"]}, self._cookie(out["token"]))
            session = self._auth(); self._require_csrf(session)
            if path == "/api/auth/logout": AUTH.logout(self._token()); return self._json(200, {"ok": True}, self._cookie("", clear=True))
            if path == "/api/projects":
                p = DATABASE.create_project(body.get("name"), body.get("description", "")); AUTH.claim("project", p["id"], session["id"]); AUTH.audit(session["id"], "project_created", p["id"]); return self._json(201, {"project": p})
            m = re.fullmatch(r"/api/projects/(\\d+)/tasks", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session)
                t = DATABASE.create_task(pid, body.get("title"), body.get("status", "todo")); AUTH.audit(session["id"], "task_created", t["id"]); return self._json(201, {"task": t, "project": DATABASE.get_project(pid)})
            m = re.fullmatch(r"/api/projects/(\\d+)/notes", path)
            if m:
                pid = int(m.group(1)); AUTH.require_access("project", pid, session)
                n = DATABASE.add_note(pid, body.get("content")); AUTH.audit(session["id"], "note_created", n["id"]); return self._json(201, {"note": n})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_PATCH(self):
        path = urlparse(self.path).path
        try:
            body = self._body(); session = self._auth(); self._require_csrf(session)
            m = re.fullmatch(r"/api/tasks/(\\d+)", path)
            if not m: return self._json(404, {"error": "not found"})
            tid = int(m.group(1)); pid = DATABASE.task_project_id(tid); AUTH.require_access("project", pid, session)
            t = DATABASE.update_task(tid, status=body.get("status"), title=body.get("title")); AUTH.audit(session["id"], "task_updated", tid); return self._json(200, {"task": t, "project": DATABASE.get_project(pid)})
        except Exception as e: return self._err(e)

def make_server(host="127.0.0.1", port=8787): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
'''
