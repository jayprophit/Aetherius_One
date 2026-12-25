"""Second-brain knowledge index — SQLite + FTS5 (pattern reused from hive-mind-rea-template's
data/knowledge.db + build_index.py/query.py; we do NOT build a second search engine).
Indexes plain text/markdown/yaml files; no network, stdlib only."""
import os, sqlite3, time

SKIP_DIRS = {".git", "__pycache__", ".work-demo", ".harness-state", "backups", "node_modules"}
EXTS = {".md", ".txt", ".yaml", ".yml", ".json", ".csv", ".py", ".ts"}
MAX_BYTES = 400_000
EXCLUDE_RELS = {"docs/COMMIT_MANIFEST.md"}  # generated manifest: noise in search results

class KBError(Exception): pass

def _connect(db_path):
    os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(path, title, body)")
    return conn

def _title(text, fallback):
    for line in text.splitlines()[:40]:
        s = line.strip()
        if s.startswith("#"):
            return s.lstrip("# ").strip()[:200]
        if s and ":" in s and not s.startswith((" ", "-", "|")):
            return s.split(":", 1)[0][:200]
    return fallback

def build(root, db_path=None):
    root = os.path.abspath(root)
    db_path = db_path or os.path.join(root, ".harness-state", "knowledge", "knowledge.db")
    conn = _connect(db_path)
    conn.execute("DELETE FROM docs")
    n = skipped = 0
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in fs:
            ext = os.path.splitext(f)[1].lower()
            if ext not in EXTS: skipped += 1; continue
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if rel in EXCLUDE_RELS or rel.startswith(".harness-state/"): skipped += 1; continue
            try:
                if os.path.getsize(p) > MAX_BYTES: skipped += 1; continue
                raw = open(p, "rb").read()
                if b"\x00" in raw[:1024]: skipped += 1; continue
                text = raw.decode("utf-8", "replace")
            except OSError:
                skipped += 1; continue
            conn.execute("INSERT INTO docs(path, title, body) VALUES (?,?,?)", (rel, _title(text, f), text))
            n += 1
    conn.commit(); conn.close()
    return {"db": db_path, "indexed": n, "skipped": skipped, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

def search(db_path, query, limit=5):
    if not query or not query.strip(): raise KBError("empty query")
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT path, title, snippet(docs, 2, '[', ']', '…', 12) FROM docs WHERE docs MATCH ? ORDER BY bm25(docs) LIMIT ?",
            (query, int(limit)),
        ).fetchall()
    except sqlite3.OperationalError as e:
        raise KBError("bad query: %s" % e)
    finally:
        conn.close()
    return [{"path": p, "title": t, "snippet": s} for p, t, s in rows]

def stats(db_path):
    conn = _connect(db_path)
    try:
        n = conn.execute("SELECT count(*) FROM docs").fetchone()[0]
        paths = [r[0] for r in conn.execute("SELECT path FROM docs ORDER BY path").fetchall()]
    finally:
        conn.close()
    return {"documents": n, "paths": paths[:50]}
