"""SQLite persistence for the generated Project Research Manager."""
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
