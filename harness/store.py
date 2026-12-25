"""Atomic JSON state store with a simple lock directory (stdlib only).

Stale-lock recovery is explicit: a lock directory left by a crashed process causes ``StateLocked``
and is never silently removed.  An operator may remove the stale lock directory after verifying
no writer is alive; committed state is then reloaded unchanged.
"""
import json, os, tempfile, time, errno

class StoreError(Exception): pass
class StateLocked(StoreError): pass

class JsonStore:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.state = os.path.join(self.root, "state")
        os.makedirs(self.state, exist_ok=True)

    def _legacy_path_locked(self, name):
        """After execution cutover, legacy budget/provider_request files are read-only views."""
        if name not in ("budgets", "provider_requests"):
            return False
        p = os.path.join(self.state, "execution.json")
        if not os.path.isfile(p):
            return False
        try:
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return True  # fail closed on malformed execution authority
        return bool(isinstance(d, dict) and (d.get("migration") or {}).get("completed"))

    def _path(self, name):
        if not isinstance(name, str) or "/" in name or "\\" in name or name.startswith(".") or ".." in name:
            raise StoreError("invalid state key: %r" % (name,))
        return os.path.join(self.state, name + ".json")

    def lock(self, name, timeout=5.0):
        lockdir = self._path(name) + ".lock"
        start = time.time()
        while True:
            try:
                os.mkdir(lockdir)
                return lockdir
            except OSError as e:
                if e.errno != errno.EEXIST:
                    raise
                if time.time() - start > timeout:
                    raise StateLocked("state %s is locked (stale lock %s?)" % (name, lockdir))
                time.sleep(0.05)

    def unlock(self, lockdir):
        try: os.rmdir(lockdir)
        except OSError: pass

    def read(self, name, default=None):
        p = self._path(name)
        if not os.path.exists(p):
            return default
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def write(self, name, obj):
        """Atomic replace: write to temp file in same dir, fsync, rename."""
        if self._legacy_path_locked(name):
            raise StoreError("legacy state path %r is read-only after execution migration; use the unified execution store" % (name,))
        p = self._path(name)
        d = os.path.dirname(p)
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=d)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, indent=2, sort_keys=True)
                f.flush()
                try: os.fsync(f.fileno())
                except OSError: pass
            os.replace(tmp, p)
            try:
                dfd = os.open(d, os.O_RDONLY)
                try: os.fsync(dfd)
                finally: os.close(dfd)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try: os.remove(tmp)
                except OSError: pass
        return p

    def append_jsonl(self, name, record):
        p = self._path(name).replace(".json", ".jsonl")
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
        return p

    def read_jsonl(self, name):
        p = self._path(name).replace(".json", ".jsonl")
        if not os.path.exists(p):
            return []
        out = []
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
