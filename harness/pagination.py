"""Pagination contract v5 — durable, conservative crash semantics.
Key rules (Round 5):
 - A fetched page is PERSISTED as `pending` (full page queue) with the successor cursor and a
   `pending_terminal` flag BEFORE the first callback runs, so a crash mid-page never loses the rest.
 - Per-item: pending -> in_flight (saved before callback) -> processed (seen+items) and removed.
 - Callback raises: by default the outcome is treated as UNCERTAIN (it may have performed a side
   effect) and is NOT auto-retried; caller reconciles with resolve_uncertain(key, succeeded=...).
   Pass retry_failed_callbacks=True only for declared-idempotent callbacks.
 - A crash (process death) leaves in_flight on disk -> uncertain on restart, never silent replay.
 - Cursor marked visited only after a valid page; repeated non-None cursor -> error.cycle.
"""
import json, os, time

class PaginationError(Exception):
    pass

def _default_key(item):
    if isinstance(item, dict):
        for k in ("id", "stable_id", "url", "key"):
            if k in item:
                return str(item[k])
    return repr(item)

class Paginator:
    def __init__(self, state_path=None, item_key=_default_key):
        self.state_path = state_path
        self.item_key = item_key
        self.cursor = None; self.pages = 0; self.seen = []; self.items = []
        self.pending = []; self.in_flight = []; self.uncertain = []; self.uncertain_items = {}
        self.visited_cursors = []; self.pending_terminal = False; self.done = False; self.error = None
        if state_path and os.path.exists(state_path):
            st = json.load(open(state_path, encoding="utf-8"))
            for a in ("cursor", "pages", "seen", "items", "pending", "in_flight", "uncertain", "uncertain_items", "visited_cursors", "pending_terminal", "done", "error"):
                if a in st:
                    setattr(self, a, st[a])

    def _save(self):
        if not self.state_path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.state_path)) or ".", exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"cursor": self.cursor, "pages": self.pages, "seen": self.seen, "items": self.items,
                       "pending": self.pending, "in_flight": self.in_flight, "uncertain": self.uncertain,
                       "uncertain_items": self.uncertain_items, "visited_cursors": self.visited_cursors,
                       "pending_terminal": self.pending_terminal, "done": self.done, "error": self.error,
                       "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, f)
        os.replace(tmp, self.state_path)

    def _now(self):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def resolve_uncertain(self, key, succeeded):
        """Reconciles an uncertain item under the same persisted transaction protocol as run().
        State is reloaded under the exclusive lock, so a stale instance cannot overwrite a
        completed run or re-process a key that was already reconciled (PaginationError raised)."""
        lockdir = (self.state_path + ".lock") if self.state_path else None
        if lockdir:
            try:
                os.mkdir(lockdir)
            except OSError:
                raise PaginationError("pagination state is locked by another worker: %s" % self.state_path)
        try:
            if self.state_path:
                self._reload_from_disk()
            if key not in self.uncertain:
                raise PaginationError("not uncertain or stale reconciliation record: %s" % key)
            self.uncertain.remove(key)
            it = self.uncertain_items.pop(key, None)
            if succeeded:
                if key not in self.seen:
                    self.seen.append(key)
                if it is not None:
                    self.items.append(it)
                self.pending = [p for p in self.pending if self.item_key(p) != key]
            else:
                # downstream did not act: put item at the FRONT of pending for a later attempt
                self.pending = [p for p in self.pending if self.item_key(p) != key]
                if it is not None:
                    self.pending.insert(0, it)
            self._save()
            return "processed" if succeeded else "pending"
        finally:
            if lockdir:
                try: os.rmdir(lockdir)
                except OSError: pass

    def clear_stale_lock(self, older_than_seconds=600):
        """Documented safe stale-lock recovery: removes the sidecar lock ONLY if it is older than
        the threshold. It never repeats uncertain operations — those still require explicit
        resolve_uncertain() after downstream reconciliation."""
        lockdir = self.state_path + ".lock"
        if not os.path.isdir(lockdir):
            return {"cleared": False, "reason": "no lock present"}
        age = time.time() - os.path.getmtime(lockdir)
        if age < older_than_seconds:
            raise PaginationError("lock is only %.0fs old (< %ss); not stale" % (age, older_than_seconds))
        os.rmdir(lockdir)
        return {"cleared": True, "age_seconds": int(age)}

    def _reconcile(self, retry_uncertain):
        if self.in_flight:
            for rec in self.in_flight:
                k = rec["key"]
                if k not in self.uncertain:
                    self.uncertain.append(k)
                self.uncertain_items[k] = rec["item"]
            self.in_flight = []
            self._save()
        if self.uncertain and retry_uncertain:
            keys = list(self.uncertain)
            self.uncertain = []
            for k in keys:
                it = self.uncertain_items.pop(k, None)
                if it is not None:
                    self.pending = [x for x in self.pending if self.item_key(x) != k]
                    self.pending.insert(0, it)
            self._save()

    def _process_pending(self, on_item, retry_failed_callbacks, max_items):
        """Drains pending items. Returns None on success/normal cap, or a summary dict if stopped."""
        while self.pending and len(self.items) < max_items:
            it = self.pending[0]
            k = self.item_key(it)
            if k in self.seen:
                self.pending.pop(0); continue
            self.in_flight = [{"key": k, "item": it}]
            self._save()
            try:
                if on_item:
                    on_item(it)
            except (Exception, KeyboardInterrupt) as e:
                self.in_flight = []
                if retry_failed_callbacks:
                    # declared-idempotent callback ('retry_failed_callbacks=True'): item stays pending
                    self.error = {"at": self._now(), "cursor": self.cursor, "message": "processing failed (idempotent retry permitted): %s" % str(e)[:200], "pending": len(self.pending)}
                else:
                    # conservative default: outcome is uncertain, do not auto-retry
                    self.pending.pop(0)
                    if k not in self.uncertain:
                        self.uncertain.append(k)
                    self.uncertain_items[k] = it
                    self.error = {"at": self._now(), "cursor": self.cursor, "message": "callback raised; outcome uncertain: %s" % str(e)[:200], "uncertain": list(self.uncertain)}
                self._save()
                return self.summary()
            self.seen.append(k); self.items.append(it)
            self.in_flight = []
            self.pending.pop(0)
            self._save()
        return None

    def _reload_from_disk(self):
        if self.state_path and os.path.exists(self.state_path):
            st = json.load(open(self.state_path, encoding="utf-8"))
            for a in ("cursor", "pages", "seen", "items", "pending", "in_flight", "uncertain", "uncertain_items", "visited_cursors", "pending_terminal", "done", "error"):
                if a in st:
                    setattr(self, a, st[a])

    def run(self, fetch_page, max_pages=10, max_items=1000, save_every_page=True, on_item=None, retry_uncertain=False, retry_failed_callbacks=False):
        """Serialised entry point (Round 6): a lock beside the state file prevents two paginator
        workers (including stale instances) from processing the same items; state is reloaded under
        the lock before any mutation."""
        if not self.state_path:
            return self._run_locked(fetch_page, max_pages, max_items, save_every_page, on_item, retry_uncertain, retry_failed_callbacks)
        lockdir = self.state_path + ".lock"
        try:
            os.mkdir(lockdir)
        except OSError:
            raise PaginationError("pagination state is locked by another worker: %s" % self.state_path)
        try:
            self._reload_from_disk()
            return self._run_locked(fetch_page, max_pages, max_items, save_every_page, on_item, retry_uncertain, retry_failed_callbacks)
        finally:
            try:
                os.rmdir(lockdir)
            except OSError:
                pass

    def _run_locked(self, fetch_page, max_pages=10, max_items=1000, save_every_page=True, on_item=None, retry_uncertain=False, retry_failed_callbacks=False):
        if self.done:
            return self.summary()
        self._reconcile(retry_uncertain)
        if self.uncertain:
            self.error = {"at": self._now(), "message": "uncertain items from a previous run need reconciliation: %s" % ",".join(self.uncertain[:5]), "uncertain": list(self.uncertain)}
            self._save()
            return self.summary()
        stopped = self._process_pending(on_item, retry_failed_callbacks, max_items)
        if stopped: return stopped
        if not self.pending and self.pending_terminal:
            self.done = True; self.pending_terminal = False; self._save()
        while (not self.done) and self.pages < max_pages and len(self.items) < max_items:
            cur = self.cursor
            if cur is not None and cur in self.visited_cursors:
                self.error = {"at": self._now(), "cursor": cur, "message": "cursor cycle detected: %s" % str(cur)[:120], "cycle": True}
                self._save(); break
            try:
                page = fetch_page(cur)
            except (Exception, KeyboardInterrupt) as e:
                self.error = {"at": self._now(), "cursor": cur, "message": str(e)[:300]}
                self._save(); break
            if not isinstance(page, dict) or "items" not in page:
                self.error = {"at": self._now(), "cursor": cur, "message": "bad page shape"}
                self._save(); break
            self.visited_cursors.append(cur)
            self.error = None
            nxt = page.get("next")
            # PERSIST the whole discovered page + successor cursor BEFORE any callback runs
            self.pending = list(page.get("items") or [])
            self.pending_terminal = (nxt is None)
            self.cursor = nxt
            self.pages += 1
            self._save()
            stopped = self._process_pending(on_item, retry_failed_callbacks, max_items)
            if stopped: return stopped
            if not self.pending and self.pending_terminal:
                self.done = True; self.pending_terminal = False
            if save_every_page:
                self._save()
            if len(self.items) >= max_items:
                break
        self._save()
        return self.summary()

    def summary(self):
        has_uncertain_err = bool(self.error and self.error.get("uncertain"))
        stopped = ("uncertain" if has_uncertain_err or (self.uncertain and not self.error) else
                   ("error" if self.error else ("pending" if self.pending else ("complete" if self.done else "cap"))))
        return {"pages": self.pages, "items": len(self.items), "unique_seen": len(self.seen), "pending": len(self.pending),
                "uncertain": list(self.uncertain), "uncertain_count": len(self.uncertain), "done": self.done,
                "cursor": self.cursor, "stopped_on": stopped, "error": self.error}
