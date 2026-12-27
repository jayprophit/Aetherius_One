"""SQLite persistence for the generated Inventory & Equipment Manager."""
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
