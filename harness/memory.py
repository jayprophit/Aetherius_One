"""Local memory: deterministic hash embeddings, SQLite vector search, graph edges, citations."""
import hashlib, json, math, os, re, sqlite3, time

class MemoryError(Exception): pass

def embed_text(text, dims=64):
    """Deterministic bag-of-token hashed embedding (pure Python; no model/network)."""
    if not isinstance(text, str): raise MemoryError("text required")
    vec = [0.0] * int(dims)
    for tok in re.findall(r"[a-z0-9_]+", text.lower()):
        h = int(hashlib.sha256(tok.encode()).hexdigest(), 16)
        idx = h % dims; sign = 1.0 if (h >> 8) & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v*v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]

def cosine(a, b):
    if len(a) != len(b): raise MemoryError("dimension mismatch")
    return sum(x*y for x, y in zip(a, b))

class MemoryStore:
    def __init__(self, path, dims=64):
        self.path = path; self.dims = int(dims)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, text TEXT, meta TEXT, embedding TEXT, created_at REAL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS edges(src TEXT, dst TEXT, kind TEXT, PRIMARY KEY(src,dst,kind))")
        self.db.commit()
    def add(self, doc_id, text, meta=None):
        if not doc_id or not isinstance(text, str): raise MemoryError("doc_id and text required")
        emb = embed_text(text, self.dims)
        self.db.execute("INSERT OR REPLACE INTO docs(id,text,meta,embedding,created_at) VALUES(?,?,?,?,?)",
                        (doc_id, text, json.dumps(meta or {}, sort_keys=True), json.dumps(emb), time.time()))
        self.db.commit(); return {"id": doc_id, "dims": self.dims}
    def add_edge(self, src, dst, kind="cites"):
        if not src or not dst: raise MemoryError("src and dst required")
        self.db.execute("INSERT OR IGNORE INTO edges(src,dst,kind) VALUES(?,?,?)", (src, dst, kind)); self.db.commit()
    def search(self, query, limit=5):
        if not query: raise MemoryError("query required")
        q = embed_text(query, self.dims)
        rows = self.db.execute("SELECT id,text,meta,embedding FROM docs").fetchall()
        scored = []
        for did, text, meta, emb in rows:
            scored.append((cosine(q, json.loads(emb)), did, text, json.loads(meta)))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [{"id": d, "score": round(s, 4), "text": t, "meta": m} for s, d, t, m in scored[:int(limit)]]
    def neighbors(self, doc_id, depth=1):
        seen = {doc_id}; frontier = [doc_id]
        for _ in range(int(depth)):
            nxt = []
            for cur in frontier:
                for (dst,) in self.db.execute("SELECT dst FROM edges WHERE src=?", (cur,)):
                    if dst not in seen: seen.add(dst); nxt.append(dst)
                for (src,) in self.db.execute("SELECT src FROM edges WHERE dst=?", (cur,)):
                    if src not in seen: seen.add(src); nxt.append(src)
            frontier = nxt
        return sorted(seen - {doc_id})
    def citations(self, doc_id):
        return [{"to": dst, "kind": kind} for dst, kind in self.db.execute("SELECT dst,kind FROM edges WHERE src=?", (doc_id,))]
    def stats(self):
        return {"documents": self.db.execute("SELECT COUNT(*) FROM docs").fetchone()[0],
                "edges": self.db.execute("SELECT COUNT(*) FROM edges").fetchone()[0], "dims": self.dims}
