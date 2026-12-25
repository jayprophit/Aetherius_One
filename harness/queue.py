"""Durable local work queue with leases, retries and idempotent enqueue (no distributed broker).

Backend abstraction is intentionally simple; horizontal/distributed workers require a remote
queue backend and are not claimed here.
"""
import json, os, time, uuid

class QueueError(Exception): pass

class DurableQueue:
    def __init__(self, path):
        self.path = path; self.data = {"items": {}, "order": [], "keys": {}}
        if os.path.isfile(path):
            try: self.data = json.load(open(path, encoding="utf-8"))
            except Exception: pass
        for k in ("items", "order", "keys"):
            self.data.setdefault(k, {} if k != "order" else [])
    def _save(self):
        tmp = self.path + ".tmp"; os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        json.dump(self.data, open(tmp, "w", encoding="utf-8"), indent=2, sort_keys=True); os.replace(tmp, self.path)
    def enqueue(self, payload, client_key=None, max_retries=3):
        if client_key and client_key in self.data["keys"]:
            return self.data["items"][self.data["keys"][client_key]]
        qid = "q-" + uuid.uuid4().hex[:12]
        item = {"id": qid, "payload": payload, "state": "queued", "attempts": 0,
                "max_retries": int(max_retries), "client_key": client_key, "created_at": time.time()}
        self.data["items"][qid] = item; self.data["order"].append(qid)
        if client_key: self.data["keys"][client_key] = qid
        self._save(); return item
    def reserve(self, worker_id, lease_seconds=30):
        now = time.time()
        for qid in self.data["order"]:
            it = self.data["items"][qid]
            if it["state"] == "queued" or (it["state"] == "leased" and it.get("lease_expires", 0) < now):
                it.update({"state": "leased", "worker_id": worker_id, "attempts": it["attempts"] + 1,
                           "lease_expires": now + float(lease_seconds), "leased_at": now})
                self._save(); return it
        return None
    def ack(self, qid):
        it = self.data["items"].get(qid)
        if not it: raise QueueError("unknown item")
        it["state"] = "done"; it["done_at"] = time.time(); self._save(); return it
    def nack(self, qid, error=None):
        it = self.data["items"].get(qid)
        if not it: raise QueueError("unknown item")
        if it["attempts"] >= it["max_retries"]:
            it["state"] = "failed"
        else:
            it["state"] = "queued"; it["lease_expires"] = 0
        it["last_error"] = str(error)[:200] if error else None
        self._save(); return it
    def stats(self):
        counts = {}
        for it in self.data["items"].values(): counts[it["state"]] = counts.get(it["state"], 0) + 1
        return {"counts": counts, "total": len(self.data["items"]), "backend": "local-json"}
