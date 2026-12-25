"""Multi-project registry (Round 7 Deliverable A) — durable, versioned, optimistic concurrency.
Unconfirmed project metadata is explicitly marked pending_verification; no URLs or permissions are
invented. Safe import/export with revision and duplicate-ID protection."""
import json, os, time

SCHEMA = "projects/v1"
class RegistryError(Exception): pass
class DuplicateProject(RegistryError): pass
class StaleStateError(RegistryError): pass

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

# Descriptions follow the owner's established names; anything unconfirmed is pending_verification.
DEFAULT_PROJECTS = [
    {"id": "PROJ-PI-AGENT", "name": "Pi-Agent / Aetherius ONE", "aliases": ["Pi-Agent", "Aetherius ONE"],
     "description": "Mobile-first multi-agent environment: harness, gateway, PCE, registries (this repository).",
     "repo": "jayprophit/Pi-Agent", "access_mode": "read-only-local-snapshot", "pending_verification": False},
    {"id": "PROJ-AETHERIUS-OS", "name": "Aetherius OS", "aliases": ["Aetherius-OS"],
     "description": "Owner project (per prior conversation: unified AI-integrated environment).",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True,
     "note": "Repository reference not confirmed in this round; populated from API metadata only after owner confirms snapshot access."},
    {"id": "PROJ-GENESIS", "name": "Genesis", "aliases": ["Genesis"],
     "description": "Owner project (per prior conversation: from-scratch intelligence / agent runtime).",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True},
    {"id": "PROJ-GENESIS-MODEL", "name": "Genesis Model", "aliases": [],
     "description": "Owner project (model development) — relationship to Genesis repository unconfirmed.",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True},
    {"id": "PROJ-GENESIS-WORLD", "name": "Genesis World", "aliases": [],
     "description": "Owner project (per prior conversation) — repository unconfirmed.",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True},
    {"id": "PROJ-AGENT-BRIDGE", "name": "Agent Bridge / Universal Bridge", "aliases": ["Agent-Bridge", "Universal-Bridge"],
     "description": "Owner projects (agent interoperability / bridges).",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True},
    {"id": "PROJ-IDE-WORKSPACE", "name": "IDE Workspace", "aliases": ["IDE-Workspace"],
     "description": "Owner project (AI-assisted development workspace).",
     "repo": None, "access_mode": "pending-verification", "pending_verification": True},
]

class ProjectRegistry:
    DOC = "projects"
    def __init__(self, root):
        from .store import JsonStore
        self.store = JsonStore(root)
        self._d = self.store.read(self.DOC, {"schema": SCHEMA, "rev": 0, "projects": {}})
        if not isinstance(self._d, dict) or self._d.get("schema") != SCHEMA:
            self._d = {"schema": SCHEMA, "rev": 0, "projects": {}}
    def _locked(self):
        return self.store.lock("projects", timeout=10.0)
    def _reload(self):
        self._d = self.store.read(self.DOC, {"schema": SCHEMA, "rev": 0, "projects": {}})
    def _save(self, bump=True):
        if bump: self._d["rev"] = int(self._d.get("rev", 0)) + 1
        self._d["updated_at"] = _now()
        self.store.write(self.DOC, self._d)
    def _norm(self, p):
        pid = p.get("id")
        if not pid or not isinstance(pid, str) or not pid.startswith("PROJ-"): raise RegistryError("project id must look like PROJ-…")
        rec = {"id": pid, "name": p.get("name") or pid, "aliases": list(p.get("aliases") or []), "description": p.get("description", ""),
               "repo": p.get("repo"), "access_mode": p.get("access_mode", "pending-verification"),
               "pending_verification": bool(p.get("pending_verification", True)),
               "current_revision": p.get("current_revision"), "tech": list(p.get("tech") or []),
               "requirements": list(p.get("requirements") or []), "capability_refs": list(p.get("capability_refs") or []),
               "dependencies": list(p.get("dependencies") or []), "tasks": dict(p.get("tasks") or {}), "milestones": list(p.get("milestones") or []),
               "tests": dict(p.get("tests") or {}), "issues": list(p.get("issues") or []),
               "budget": dict(p.get("budget") or {}), "evidence": list(p.get("evidence") or []), "history": list(p.get("history") or []),
               "last_checkpoint": p.get("last_checkpoint"), "next_action": p.get("next_action"),
               "status": p.get("status", "registered"), "verification_level": p.get("verification_level", "L0"),
               "updated_at": _now()}
        return rec
    def register(self, project, actor="genesis"):
        lock = self._locked()
        try:
            self._reload()
            pid = project.get("id")
            if pid in self._d["projects"]: raise DuplicateProject("project id already registered: %s" % pid)
            rec = self._norm(project); rec["created_at"] = _now()
            rec["history"] = [{"at": _now(), "event": "registered", "by": actor}]
            self._d["projects"][pid] = rec; self._save()
            return {"project": rec, "rev": self._d["rev"]}
        finally:
            self.store.unlock(lock)
    def seed_defaults(self, actor="bootstrap"):
        out = []
        for p in DEFAULT_PROJECTS:
            try:
                out.append(self.register(dict(p), actor=actor)["project"]["id"])
            except DuplicateProject:
                out.append(p["id"])
        return out
    def get(self, pid):
        self._reload()
        p = self._d["projects"].get(pid)
        if not p: raise RegistryError("no such project: %s" % pid)
        return p
    def list(self):
        self._reload()
        return sorted(self._d["projects"].values(), key=lambda p: p["id"])
    def search(self, query):
        q = (query or "").lower()
        return [p for p in self.list() if q in json.dumps(p).lower()]
    def update(self, pid, fields, expected_rev=None, actor="genesis"):
        lock = self._locked()
        try:
            self._reload()
            if expected_rev is not None and int(expected_rev) != int(self._d["rev"]):
                raise StaleStateError("stale state: registry rev is %s, caller expected %s" % (self._d.get("rev"), expected_rev))
            p = self._d["projects"].get(pid)
            if not p: raise RegistryError("no such project: %s" % pid)
            for k, v in (fields or {}).items():
                if k in ("id", "history", "created_at"): continue
                p[k] = v
            p["updated_at"] = _now(); p["history"].append({"at": _now(), "event": "updated", "by": actor, "fields": sorted((fields or {}).keys())})
            self._save()
            return {"project": p, "rev": self._d["rev"]}
        finally:
            self.store.unlock(lock)
    def record_history(self, pid, event, actor="genesis"):
        lock = self._locked()
        try:
            self._reload(); p = self._d["projects"].get(pid)
            if not p: raise RegistryError("no such project: %s" % pid)
            p["history"].append({"at": _now(), "event": event, "by": actor}); self._save()
            return p
        finally: self.store.unlock(lock)
    def export_state(self, path):
        self._reload()
        tmp = path + ".tmp"
        json.dump(self._d, open(tmp, "w", encoding="utf-8"), indent=2, sort_keys=True); os.replace(tmp, path)
        return {"path": path, "rev": self._d.get("rev"), "projects": len(self._d["projects"])}
    def import_state(self, path, allow_stale=False):
        data = json.load(open(path, encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("projects"), dict):
            raise RegistryError("invalid project registry export")
        lock = self._locked()
        try:
            self._reload()
            if not allow_stale and int(data.get("rev", 0)) < int(self._d.get("rev", 0)):
                raise StaleStateError("refusing stale registry import (incoming rev %s < current %s)" % (data.get("rev"), self._d.get("rev")))
            for pid, p in data["projects"].items():
                if not isinstance(p, dict) or p.get("id") != pid or not str(pid).startswith("PROJ-"):
                    raise RegistryError("invalid project record: %s" % pid)
            self._d = {"schema": SCHEMA, "rev": max(int(data.get("rev", 0)), int(self._d.get("rev", 0))) + 1,
                       "projects": data["projects"], "updated_at": _now()}
            self.store.write(self.DOC, self._d)
            return {"imported": len(self._d["projects"]), "rev": self._d["rev"]}
        finally:
            self.store.unlock(lock)
