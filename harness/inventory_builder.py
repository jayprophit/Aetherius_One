"""Inventory & equipment full-stack generator sharing Stage 78 primitives.

Second application type for the universal creation engine. Reuses shared
manifest/file writer, HTML document shell, design tokens and SQLite/HTTP/server
conventions; application-specific schema/routes/domain logic are isolated here.
"""
from __future__ import annotations
import json, time
from pathlib import Path
from harness.generation_primitives import (sha256_bytes, write_text, new_manifest,
    html_document, SHARED_UI_CSS)
from harness.idea_engine import interpret_idea
from harness.generated_auth_source import AUTH_SOURCE, AUTH_HTML, AUTH_JS

SPEC_SCHEMA = "aetherius.application-spec/v1"
GENERATOR_VERSION = "stage79-inventory-equipment-manager-v1"

def build_inventory_spec(idea: str, project_name: str | None = None):
    plan = interpret_idea(idea, mode="applications", audience="inventory teams")
    name = (project_name or "Inventory Equipment Manager").strip()
    if not name: raise ValueError("project name required")
    return {
        "schema": SPEC_SCHEMA, "generator_version": GENERATOR_VERSION,
        "app_type": "inventory-equipment-manager", "name": name,
        "idea": plan["original_idea"], "idea_plan_id": plan["plan_id"],
        "generation_mode": "deterministic_template_from_idea_plan", "ai_generated_source": False,
        "planning_source": plan,
        "authentication": {"included": True, "methods": ["password_pbkdf2", "session_cookie", "csrf"], "rbac": ["user", "admin"], "ownership_scoped": True, "public_deployment_allowed": False},
        "pages": ["inventory-dashboard", "items-and-movements"],
        "entities": {
            "categories": ["id", "name", "created_at"],
            "items": ["id", "name", "sku", "category_id", "quantity", "low_stock_threshold", "unit", "created_at", "updated_at"],
            "stock_movements": ["id", "item_id", "delta", "reason", "created_at"],
        },
        "relationships": [
            {"from": "items.category_id", "to": "categories.id", "type": "many_to_one", "on_delete": "restrict"},
            {"from": "stock_movements.item_id", "to": "items.id", "type": "many_to_one", "on_delete": "cascade"},
        ],
        "routes": [
            {"method": "GET", "path": "/api/health"}, {"method": "GET", "path": "/api/dashboard"},
            {"method": "GET", "path": "/api/categories"}, {"method": "POST", "path": "/api/categories"},
            {"method": "GET", "path": "/api/items"}, {"method": "POST", "path": "/api/items"},
            {"method": "GET", "path": "/api/items/{id}"}, {"method": "POST", "path": "/api/items/{id}/movements"},
        ],
        "business_rules": [
            "stock movement delta must be a non-zero integer",
            "stock removal cannot make quantity negative (transactional refusal)",
            "item is low-stock when quantity <= low_stock_threshold",
            "SKU and category names are unique",
            "category deletion is restricted while referenced",
        ],
        "validation": {"category_name": "1..80 unique", "item_name": "1..160", "sku": "1..64 unique",
                       "quantity": "integer >= 0", "low_stock_threshold": "integer >= 0", "delta": "non-zero integer", "reason": "1..200"},
        "acceptance_criteria": [
            "Create/list categories and items with category assignment and unique constraints",
            "Record stock additions/removals transactionally; refuse negative stock",
            "Compute low-stock flags and dashboard summaries from persisted data",
            "Search/filter items by text, category and low-stock status",
            "Persist state across backend restart", "Responsive browser UI performs real operations",
        ],
    }

INV_DB_SOURCE = r'''"""SQLite persistence for the generated Inventory & Equipment Manager."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

class ValidationError(ValueError): pass
class NotFoundError(LookupError): pass
class ConflictError(ValueError): pass

def now(): return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

class Database:
    def __init__(self, path):
        self.path = str(path); Path(self.path).parent.mkdir(parents=True, exist_ok=True); self.initialize()
    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10); con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys = ON"); yield con; con.commit()
        finally: con.close()
    def initialize(self):
        with self.connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript("""
            CREATE TABLE IF NOT EXISTS categories (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL UNIQUE COLLATE NOCASE,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              sku TEXT NOT NULL UNIQUE COLLATE NOCASE,
              category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
              quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
              low_stock_threshold INTEGER NOT NULL DEFAULT 0 CHECK(low_stock_threshold >= 0),
              unit TEXT NOT NULL DEFAULT 'units',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS stock_movements (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
              delta INTEGER NOT NULL CHECK(delta <> 0),
              reason TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_items_category ON items(category_id);
            CREATE INDEX IF NOT EXISTS idx_movements_item ON stock_movements(item_id);
            """)
    @staticmethod
    def _item(row):
        d = dict(row)
        d["low_stock"] = d["quantity"] <= d["low_stock_threshold"]
        return d
    def create_category(self, name):
        name = str(name or "").strip()
        if not name: raise ValidationError("category name is required")
        if len(name) > 80: raise ValidationError("category name must be at most 80 characters")
        with self.connect() as con:
            try:
                cur = con.execute("INSERT INTO categories(name,created_at) VALUES (?,?)", (name, now()))
            except sqlite3.IntegrityError: raise ConflictError("category already exists")
            return dict(con.execute("SELECT * FROM categories WHERE id=?", (cur.lastrowid,)).fetchone())
    def list_categories(self, allowed_ids=None):
        with self.connect() as con:
            if allowed_ids is None:
                rows = con.execute("SELECT * FROM categories ORDER BY name").fetchall()
            elif not allowed_ids:
                rows = []
            else:
                ids = list(allowed_ids); ph = ",".join("?" for _ in ids)
                rows = con.execute("SELECT * FROM categories WHERE id IN (" + ph + ") ORDER BY name", ids).fetchall()
            return [dict(r) for r in rows]
    def create_item(self, name, sku, category_id, quantity=0, low_stock_threshold=0, unit="units"):
        name = str(name or "").strip(); sku = str(sku or "").strip(); unit = str(unit or "units").strip()
        if not name: raise ValidationError("item name is required")
        if len(name) > 160: raise ValidationError("item name must be at most 160 characters")
        if not sku: raise ValidationError("sku is required")
        if len(sku) > 64: raise ValidationError("sku must be at most 64 characters")
        if not unit: raise ValidationError("unit is required")
        for label, value in (("quantity", quantity), ("low_stock_threshold", low_stock_threshold)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValidationError(label + " must be an integer >= 0")
        try: cid = int(category_id)
        except (TypeError, ValueError): raise ValidationError("category_id must be an integer")
        with self.connect() as con:
            if not con.execute("SELECT 1 FROM categories WHERE id=?", (cid,)).fetchone(): raise ValidationError("category does not exist")
            try:
                cur = con.execute("""INSERT INTO items(name,sku,category_id,quantity,low_stock_threshold,unit,created_at,updated_at)
                                     VALUES (?,?,?,?,?,?,?,?)""", (name, sku, cid, quantity, low_stock_threshold, unit, now(), now()))
            except sqlite3.IntegrityError: raise ConflictError("item SKU already exists")
            iid = cur.lastrowid
        return self.get_item(iid)
    def get_item(self, item_id):
        try: iid = int(item_id)
        except (TypeError, ValueError): raise NotFoundError("invalid item id")
        with self.connect() as con:
            row = con.execute("""SELECT i.*, c.name AS category_name FROM items i JOIN categories c ON c.id=i.category_id WHERE i.id=?""", (iid,)).fetchone()
            if not row: raise NotFoundError("item not found")
            out = self._item(row)
            out["movements"] = [dict(r) for r in con.execute("SELECT * FROM stock_movements WHERE item_id=? ORDER BY id DESC", (iid,)).fetchall()]
            return out
    def list_items(self, q="", category_id=None, low_stock=False, allowed_ids=None):
        if allowed_ids is not None and not allowed_ids:
            return []
        sql = "SELECT i.*, c.name AS category_name FROM items i JOIN categories c ON c.id=i.category_id WHERE 1=1"
        params = []
        if allowed_ids is not None:
            ids = list(allowed_ids); sql += " AND i.id IN (" + ",".join("?" for _ in ids) + ")"; params += ids
        if q:
            sql += " AND (i.name LIKE ? OR i.sku LIKE ? OR i.unit LIKE ?)"; like = "%" + str(q)[:100] + "%"; params += [like, like, like]
        if category_id not in (None, ""):
            try: cid = int(category_id)
            except (TypeError, ValueError): raise ValidationError("category_id must be an integer")
            sql += " AND i.category_id=?"; params.append(cid)
        if low_stock: sql += " AND i.quantity <= i.low_stock_threshold"
        sql += " ORDER BY i.name COLLATE NOCASE, i.id"
        with self.connect() as con:
            return [self._item(r) for r in con.execute(sql, params).fetchall()]
    def record_movement(self, item_id, delta, reason):
        try: iid = int(item_id)
        except (TypeError, ValueError): raise NotFoundError("invalid item id")
        if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
            raise ValidationError("delta must be a non-zero integer")
        reason = str(reason or "").strip()
        if not reason: raise ValidationError("reason is required")
        if len(reason) > 200: raise ValidationError("reason must be at most 200 characters")
        with self.connect() as con:
            row = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
            if not row: raise NotFoundError("item not found")
            new_qty = int(row["quantity"]) + delta
            if new_qty < 0: raise ValidationError("stock movement would make quantity negative")
            con.execute("UPDATE items SET quantity=?, updated_at=? WHERE id=?", (new_qty, now(), iid))
            cur = con.execute("INSERT INTO stock_movements(item_id,delta,reason,created_at) VALUES (?,?,?,?)", (iid, delta, reason, now()))
            movement = dict(con.execute("SELECT * FROM stock_movements WHERE id=?", (cur.lastrowid,)).fetchone())
        return {"movement": movement, "item": self.get_item(iid)}
    def dashboard(self, allowed_item_ids=None, allowed_category_ids=None):
        with self.connect() as con:
            if allowed_item_ids is None:
                totals = con.execute("SELECT COUNT(*) AS item_count, COALESCE(SUM(quantity),0) AS total_units FROM items").fetchone()
                low = [self._item(r) for r in con.execute("""SELECT i.*, c.name AS category_name FROM items i JOIN categories c ON c.id=i.category_id
                                                           WHERE i.quantity <= i.low_stock_threshold ORDER BY i.quantity, i.name""").fetchall()]
            elif not allowed_item_ids:
                totals = {"item_count": 0, "total_units": 0}; low = []
            else:
                ids = list(allowed_item_ids); ph = ",".join("?" for _ in ids)
                totals = con.execute("SELECT COUNT(*) AS item_count, COALESCE(SUM(quantity),0) AS total_units FROM items WHERE id IN (" + ph + ")", ids).fetchone()
                low = [self._item(r) for r in con.execute("""SELECT i.*, c.name AS category_name FROM items i JOIN categories c ON c.id=i.category_id
                                                           WHERE i.id IN (""" + ph + """) AND i.quantity <= i.low_stock_threshold ORDER BY i.quantity, i.name""", ids).fetchall()]
            if allowed_category_ids is None:
                cats = con.execute("SELECT COUNT(*) AS category_count FROM categories").fetchone()["category_count"]
            elif not allowed_category_ids: cats = 0
            else:
                cids = list(allowed_category_ids); cph = ",".join("?" for _ in cids)
                cats = con.execute("SELECT COUNT(*) AS category_count FROM categories WHERE id IN (" + cph + ")", cids).fetchone()["category_count"]
            return {"summary": {"item_count": totals["item_count"], "total_units": totals["total_units"],
                                "low_stock_count": len(low), "category_count": cats}, "low_stock_items": low}
'''

INV_SERVER_SOURCE = r'''#!/usr/bin/env python3
"""Generated Inventory & Equipment Manager HTTP server (stdlib only)."""
from __future__ import annotations
import argparse, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import db

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
DB_PATH = os.environ.get("APP_DB", str(ROOT / "data" / "app.db"))
DATABASE = db.Database(DB_PATH)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _json(self, code, obj):
        raw = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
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
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def _handle(self, fn):
        try: return fn()
        except db.NotFoundError as e: return self._json(404, {"error": str(e)})
        except db.ConflictError as e: return self._json(409, {"error": str(e)})
        except db.ValidationError as e: return self._json(400, {"error": str(e)})
        except Exception: return self._json(500, {"error": "internal server error"})
    def do_GET(self):
        u = urlparse(self.path); path = u.path; q = parse_qs(u.query)
        def go():
            if path == "/api/health": return self._json(200, {"ok": True, "service": "inventory-equipment-manager"})
            if path == "/api/categories": return self._json(200, {"categories": DATABASE.list_categories()})
            if path == "/api/dashboard": return self._json(200, DATABASE.dashboard())
            if path == "/api/items":
                low = (q.get("low_stock", ["false"])[0].lower() == "true")
                return self._json(200, {"items": DATABASE.list_items(q.get("q", [""])[0], q.get("category_id", [None])[0], low)})
            m = re.fullmatch(r"/api/items/(\d+)", path)
            if m: return self._json(200, {"item": DATABASE.get_item(int(m.group(1)))})
            if path.startswith("/api/"): return self._json(404, {"error": "not found"})
            return self._static(path)
        return self._handle(go)
    def do_POST(self):
        path = urlparse(self.path).path
        def go():
            body = self._body()
            if path == "/api/categories":
                return self._json(201, {"category": DATABASE.create_category(body.get("name"))})
            if path == "/api/items":
                item = DATABASE.create_item(body.get("name"), body.get("sku"), body.get("category_id"), body.get("quantity", 0), body.get("low_stock_threshold", 0), body.get("unit", "units"))
                return self._json(201, {"item": item})
            m = re.fullmatch(r"/api/items/(\d+)/movements", path)
            if m:
                out = DATABASE.record_movement(int(m.group(1)), body.get("delta"), body.get("reason")); return self._json(201, out)
            return self._json(404, {"error": "not found"})
        return self._handle(go)

def make_server(host="127.0.0.1", port=8788): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8788)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
'''

def _inventory_body(title):
    return f'''<header><h1>{title}</h1><p>Inventory dashboard, equipment register, stock movements and low-stock alerts.</p></header>
<main>
<section class="card" aria-labelledby="dash-title"><h2 id="dash-title">Inventory dashboard</h2><div id="dashboard"><p class="meta">Loading…</p></div>
<h2 style="margin-top:14px">Low-stock items</h2><div id="low-list"></div></section>
<section class="card" aria-labelledby="cat-title"><h2 id="cat-title">Categories</h2>
<form id="category-form"><label for="category-name">Category name</label><input id="category-name" maxlength="80" required placeholder="e.g. Sensors"><button type="submit" id="create-category">Add category</button><div id="category-msg" class="meta" role="status"></div></form>
<div id="category-list"></div></section>
<section class="card" aria-labelledby="item-title"><h2 id="item-title">Register equipment / item</h2>
<form id="item-form"><label for="item-name">Item name</label><input id="item-name" maxlength="160" required>
<div class="row"><div><label for="item-sku">SKU</label><input id="item-sku" maxlength="64" required></div><div><label for="item-category">Category</label><select id="item-category" required></select></div></div>
<div class="row"><div><label for="item-qty">Quantity</label><input id="item-qty" type="number" min="0" value="0" required></div><div><label for="item-low">Low-stock threshold</label><input id="item-low" type="number" min="0" value="2" required></div><div><label for="item-unit">Unit</label><input id="item-unit" value="units" maxlength="20"></div></div>
<button type="submit" id="create-item">Register item</button><div id="item-msg" class="meta" role="status"></div></form></section>
<section class="card" aria-labelledby="items-title"><h2 id="items-title">Items, search and stock movements</h2>
<form id="filter-form" class="row"><input id="search-q" placeholder="Search name, SKU or unit" aria-label="Search items"><select id="filter-category" aria-label="Filter category"><option value="">All categories</option></select><label style="display:flex;align-items:center;gap:6px;margin:0"><input id="filter-low" type="checkbox" style="width:auto"> Low stock only</label><button type="submit" class="secondary" id="apply-filter">Apply filters</button></form>
<div id="item-list"></div>
<div id="movement-panel" class="hidden"><h2 style="margin-top:14px" id="movement-title">Record stock movement</h2>
<form id="movement-form"><input type="hidden" id="movement-item-id"><label for="movement-delta">Delta (positive add / negative remove)</label><input id="movement-delta" type="number" value="1" required>
<label for="movement-reason">Reason</label><input id="movement-reason" maxlength="200" required placeholder="Purchase, issue, calibration..." ><div class="row"><button type="submit" id="record-movement">Record movement</button><button type="button" class="secondary" id="cancel-movement">Close</button></div><div id="movement-msg" class="meta" role="status"></div></form></div>
</section>
</main>'''

def _inventory_script():
    return r'''
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path, options={}) { const res = await fetch(path,{headers:{'Content-Type':'application/json'},...options}); const data = await res.json().catch(()=>({error:'invalid response'})); if(!res.ok) throw new Error(data.error||('HTTP '+res.status)); return data; }
let categories = [];
async function loadCategories() {
  const d = await api('/api/categories'); categories = d.categories;
  $('category-list').innerHTML = categories.length ? categories.map(c=>`<div class="project"><strong>${esc(c.name)}</strong> <span class="meta">${esc(c.created_at)}</span></div>`).join('') : '<p class="meta">No categories yet.</p>';
  const opts = categories.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
  $('item-category').innerHTML = opts;
  const cur = $('filter-category').value; $('filter-category').innerHTML = '<option value="">All categories</option>' + opts; $('filter-category').value = cur;
}
async function loadDashboard() {
  const d = await api('/api/dashboard'); const s = d.summary;
  $('low-list').innerHTML = d.low_stock_items.length ? d.low_stock_items.map(i=>`<div class="project"><strong>${esc(i.name)}</strong> <span class="badge low">LOW ${i.quantity}/${i.low_stock_threshold} ${esc(i.unit)}</span> <span class="meta">${esc(i.category_name)} · ${esc(i.sku)}</span></div>`).join('') : '<p class="meta">No low-stock items.</p>';
  $('dashboard').innerHTML = `<div class="project"><div><strong>${s.item_count}</strong> items · <strong>${s.total_units}</strong> total units · <strong>${s.category_count}</strong> categories</div><div class="meta">Low stock alerts: ${s.low_stock_count}</div></div>`;
}
async function loadItems() {
  const params = new URLSearchParams(); const q=$('search-q').value.trim(); if(q) params.set('q',q);
  if($('filter-category').value) params.set('category_id',$('filter-category').value); if($('filter-low').checked) params.set('low_stock','true');
  const d = await api('/api/items?'+params.toString());
  $('item-list').innerHTML = d.items.length ? d.items.map(i=>`<article class="project" data-item-id="${i.id}"><strong>${esc(i.name)}</strong> <span class="badge ${i.low_stock?'low':''}">${i.low_stock?'LOW STOCK':'IN STOCK'}</span>
    <div class="meta">SKU ${esc(i.sku)} · ${esc(i.category_name)} · quantity ${i.quantity} ${esc(i.unit)} · threshold ${i.low_stock_threshold}</div>
    <button class="secondary open-movement" data-id="${i.id}" data-name="${esc(i.name)}">Stock movement</button></article>`).join('') : '<p class="meta">No matching items.</p>';
  document.querySelectorAll('.open-movement').forEach(b=>b.addEventListener('click',()=>{ $('movement-panel').classList.remove('hidden'); $('movement-item-id').value=b.dataset.id; $('movement-title').textContent='Record stock movement — '+b.dataset.name; $('movement-reason').focus(); }));
}
async function refresh(){ await loadCategories(); await loadDashboard(); await loadItems(); }
$('category-form').addEventListener('submit', async (e)=>{e.preventDefault(); try{ await api('/api/categories',{method:'POST',body:JSON.stringify({name:$('category-name').value})}); $('category-form').reset(); $('category-msg').textContent='Category added.'; $('category-msg').className='ok'; await refresh(); }catch(err){$('category-msg').textContent=err.message;$('category-msg').className='error';}});
$('item-form').addEventListener('submit', async (e)=>{e.preventDefault(); try{ const d=await api('/api/items',{method:'POST',body:JSON.stringify({name:$('item-name').value,sku:$('item-sku').value,category_id:Number($('item-category').value),quantity:Number($('item-qty').value),low_stock_threshold:Number($('item-low').value),unit:$('item-unit').value})}); $('item-msg').textContent='Item registered: '+d.item.name; $('item-msg').className='ok'; $('item-name').value=''; $('item-sku').value=''; await refresh(); }catch(err){$('item-msg').textContent=err.message;$('item-msg').className='error';}});
$('filter-form').addEventListener('submit', async (e)=>{e.preventDefault(); try{await loadItems();}catch(err){alert(err.message);}});
$('movement-form').addEventListener('submit', async (e)=>{e.preventDefault(); const id=$('movement-item-id').value; try{ const d=await api('/api/items/'+id+'/movements',{method:'POST',body:JSON.stringify({delta:Number($('movement-delta').value),reason:$('movement-reason').value})}); $('movement-msg').textContent='Movement recorded; new quantity '+d.item.quantity; $('movement-msg').className='ok'; $('movement-delta').value='1'; $('movement-reason').value=''; await refresh(); }catch(err){$('movement-msg').textContent=err.message;$('movement-msg').className='error';}});
$('cancel-movement').addEventListener('click',()=>$('movement-panel').classList.add('hidden'));
refresh().catch(e=>{ $('dashboard').innerHTML='<p class="error">'+esc(e.message)+'</p>'; });
'''

README = """# Generated Inventory & Equipment Manager

Generated from an idea plan by `harness/inventory_builder.py` (Stage 79),
reusing shared generation primitives from `harness/generation_primitives.py`.

- Backend: Python stdlib HTTP + SQLite (`backend/server.py`, `backend/db.py`)
- Frontend: responsive vanilla HTML/CSS/JS (`static/index.html`)
- Data: `data/app.db`; stock movements are transactional and negative stock is refused.

Run:
```
python3 backend/server.py --port 8788
# open http://127.0.0.1:8788
```

Authentication/RBAC/session cookie/CSRF/ownership scoping are included. Public
deployment remains refused until security review/staging/approval/cost gates pass.
Bounded local/controlled qualification; not a production inventory ERP.
"""

def generate_inventory_application(spec: dict, out_dir, force: bool = False):
    if spec.get("schema") != SPEC_SCHEMA or spec.get("app_type") != "inventory-equipment-manager":
        raise ValueError("unsupported inventory application spec")
    out = Path(out_dir); manifest_path = out / "generation-manifest.json"
    if manifest_path.is_file() and not force: raise ValueError("output already contains a generated application; use force")
    if out.exists() and any(out.iterdir()) and not force: raise ValueError("output directory is not empty")
    if force and out.exists():
        import shutil; shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = new_manifest(GENERATOR_VERSION, spec)
    write_text(out / "backend" / "auth.py", AUTH_SOURCE, manifest, out)
    write_text(out / "backend" / "db.py", INV_DB_SOURCE, manifest, out)
    write_text(out / "backend" / "server.py", INV_SERVER_SOURCE, manifest, out)
    app_script = _inventory_script().replace("refresh().catch(e=>{ $('dashboard').innerHTML='<p class=\"error\">'+esc(e.message)+'</p>'; });", "window.__startApp = () => refresh().catch(e=>{ $('dashboard').innerHTML='<p class=\"error\">'+esc(e.message)+'</p>'; });")
    html = html_document(spec["name"], SHARED_UI_CSS, AUTH_HTML + _inventory_body(spec["name"]), app_script + "\n" + AUTH_JS)
    write_text(out / "static" / "index.html", html, manifest, out)
    write_text(out / "README.md", README, manifest, out)
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


# ---- Stage 80 auth-integrated inventory server ----
INV_SERVER_SOURCE = r'''#!/usr/bin/env python3
"""Generated Inventory & Equipment Manager with authentication/RBAC/ownership."""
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
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid": return v
        return None
    def _auth(self):
        return AUTH.authenticate(self._token())
    def _require_csrf(self, session):
        AUTH.require_csrf(session, self.headers.get("X-CSRF-Token", ""))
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
        if isinstance(e, db.ConflictError): return self._json(409, {"error": str(e)})
        if isinstance(e, db.ValidationError): return self._json(400, {"error": str(e)})
        return self._json(500, {"error": "internal server error"})
    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel or rel.startswith("/") or "\\" in rel: return self._json(404, {"error": "not found"})
        candidate = (STATIC / rel).resolve()
        if STATIC.resolve() not in candidate.parents: return self._json(404, {"error": "not found"})
        if not candidate.is_file(): return self._json(404, {"error": "not found"})
        raw = candidate.read_bytes(); ctype = "text/html; charset=utf-8" if candidate.suffix == ".html" else "text/plain"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        u = urlparse(self.path); path = u.path; q = parse_qs(u.query)
        try:
            if path == "/api/health": return self._json(200, {"ok": True, "service": "inventory-equipment-manager"})
            if not path.startswith("/api/"): return self._static(path)
            session = self._auth()
            if path == "/api/auth/me": return self._json(200, {"user": {"id": session["id"], "email": session["email"], "role": session["role"]}, "csrf_token": session["csrf_token"]})
            if path == "/api/admin/users": return self._json(200, {"users": AUTH.list_users(session)})
            cat_ids = AUTH.owned_ids("category", session); item_ids = AUTH.owned_ids("item", session)
            if path == "/api/categories": return self._json(200, {"categories": DATABASE.list_categories(cat_ids)})
            if path == "/api/dashboard": return self._json(200, DATABASE.dashboard(item_ids, cat_ids))
            if path == "/api/items":
                low = q.get("low_stock", ["false"])[0].lower() == "true"
                return self._json(200, {"items": DATABASE.list_items(q.get("q", [""])[0], q.get("category_id", [None])[0], low, item_ids)})
            m = re.fullmatch(r"/api/items/(\d+)", path)
            if m:
                iid = int(m.group(1)); AUTH.require_access("item", iid, session); return self._json(200, {"item": DATABASE.get_item(iid)})
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/auth/register":
                user = AUTH.register(body.get("email"), body.get("password")); return self._json(201, {"user": user})
            if path == "/api/auth/login":
                out = AUTH.login(body.get("email"), body.get("password"), client_key=self.client_address[0] if self.client_address else "local")
                return self._json(200, {"user": out["user"], "csrf_token": out["csrf_token"], "expires_at": out["expires_at"]}, self._cookie(out["token"]))
            session = self._auth(); self._require_csrf(session)
            if path == "/api/auth/logout":
                AUTH.logout(self._token()); return self._json(200, {"ok": True}, self._cookie("", clear=True))
            if path == "/api/categories":
                c = DATABASE.create_category(body.get("name")); AUTH.claim("category", c["id"], session["id"]); AUTH.audit(session["id"], "category_created", c["id"]); return self._json(201, {"category": c})
            if path == "/api/items":
                cid = body.get("category_id")
                try: cid_int = int(cid)
                except (TypeError, ValueError): raise db.ValidationError("category_id must be an integer")
                AUTH.require_access("category", cid_int, session)
                item = DATABASE.create_item(body.get("name"), body.get("sku"), cid_int, body.get("quantity", 0), body.get("low_stock_threshold", 0), body.get("unit", "units"))
                AUTH.claim("item", item["id"], session["id"]); AUTH.audit(session["id"], "item_created", item["id"]); return self._json(201, {"item": item})
            m = re.fullmatch(r"/api/items/(\d+)/movements", path)
            if m:
                iid = int(m.group(1)); AUTH.require_access("item", iid, session)
                out = DATABASE.record_movement(iid, body.get("delta"), body.get("reason")); AUTH.audit(session["id"], "stock_movement", iid); return self._json(201, out)
            return self._json(404, {"error": "not found"})
        except Exception as e: return self._err(e)
    def do_PATCH(self):
        return self._json(405, {"error": "method not allowed"})

def make_server(host="127.0.0.1", port=8788): return ThreadingHTTPServer((host, port), Handler)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8788)
    args = ap.parse_args(); server = make_server(args.host, args.port); print(f"READY http://{args.host}:{server.server_address[1]}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__ == "__main__": main()
'''
