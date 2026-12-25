"""Round 20/21 storage abstraction: one authoritative transactional execution document.

The JSON document is the single authority for execution state (budgets and provider request
lifecycle).  It is protected by one exclusive lock directory and atomic replacement.  All
mutations must go through :meth:`JsonExecutionStore.transact`.

Stale-lock recovery is deliberately *not* automatic: a lock directory left behind by a crashed
process makes transactions fail closed with ``StateLocked`` rather than silently resetting or
guessing ownership.  An operator may remove ``state/execution.json.lock`` only after verifying
that no writer is alive; the next transaction then reloads the committed document.
"""
import copy
import hashlib
import json
import os
import tempfile
import time

DOC = "execution"
SCHEMA = "execution/v1"
BACKUP_SCHEMA = "execution-migration-backup/v1"


class StorageError(Exception):
    pass


class SchemaError(StorageError):
    pass


class MigrationError(StorageError):
    pass


def sqlite_available():
    """Probe SQLite availability lazily; the JSON execution store works without SQLite."""
    try:
        import sqlite3
        con = sqlite3.connect(":memory:")
        try:
            con.execute("create table t(x)")
        finally:
            con.close()
        return True
    except Exception:
        return False


_RESERVATION_STATUSES = {"reserved", "reconciled", "conservative", "overrun", "released",
                         "expired", "cancelled", "failed"}
_REQUEST_STATUSES = {"requested", "authorised", "reserved", "dispatch-ready", "consumed",
                     "dispatched", "result-received", "settled", "verified",
                     "expired", "cancelled", "failed", "uncertain"}


def _initial_doc():
    return {"schema": SCHEMA, "version": 0, "revision": 0, "generation": 0, "budgets": None,
            "provider_requests": None, "migration": {}}


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(obj):
    return "sha256:" + hashlib.sha256(_canonical(obj)).hexdigest()


class JsonExecutionStore:
    """Single versioned JSON document protected by one exclusive lock and atomic replacement.

    ``version`` advances monotonically on every committed transaction.  ``generation`` advances
    monotonically on migration/cutover and rollback so stale backups can be detected.
    """
    DOC = DOC
    SCHEMA = SCHEMA

    def __init__(self, root):
        from .store import JsonStore
        self.store = JsonStore(root)
        self.root = self.store.root
        # Initialisation runs under the same exclusive lock as transactions and reloads the
        # committed document so a concurrent initialiser never overwrites committed state.
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            try:
                d = self.store.read(self.DOC, None)
            except Exception as e:
                raise SchemaError("malformed execution document; refusing to overwrite: %s" % e)
            if d is None:
                d = _initial_doc()
                self._validate_doc(d)
                self.store.write(self.DOC, d)
            else:
                self._validate_doc(d)
        finally:
            self.store.unlock(lock)

    # ---- schema validation -------------------------------------------------
    def _validate_doc(self, d):
        if not isinstance(d, dict):
            raise SchemaError("execution document must be a JSON object")
        if d.get("schema") != self.SCHEMA:
            raise SchemaError("unsupported execution schema: %r (expected %r)" % (d.get("schema"), self.SCHEMA))
        for key in ("version", "generation"):
            v = d.get(key)
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise SchemaError("execution %s must be a non-negative integer" % key)
        rev = d.get("revision", d.get("version"))
        if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
            raise SchemaError("execution revision must be a non-negative integer")
        for key in ("budgets", "provider_requests"):
            if d.get(key) is not None and not isinstance(d.get(key), dict):
                raise SchemaError("execution %s section must be an object or null" % key)
        if not isinstance(d.get("migration"), dict):
            raise SchemaError("execution migration section must be an object")
        te = d.get("tool_executions")
        if te is not None:
            if not isinstance(te, dict) or te.get("schema") != "tool-executions/v1":
                raise SchemaError("malformed tool_executions section schema")
            for key in ("requests", "delegations"):
                if not isinstance(te.get(key), dict):
                    raise SchemaError("malformed tool_executions section: %s" % key)
            if not isinstance(te.get("cancelled"), list):
                raise SchemaError("malformed tool_executions section: cancelled")
            if not isinstance(te.get("emergency_stop"), bool):
                raise SchemaError("malformed tool_executions section: emergency_stop")
        b = d.get("budgets")
        if b is not None:
            if not isinstance(b, dict) or b.get("schema") != "budgets/v1":
                raise SchemaError("malformed budgets section schema")
            for key in ("limits", "usage", "reservations", "cooldowns", "attempts"):
                if not isinstance(b.get(key), dict):
                    raise SchemaError("malformed budgets section: %s" % key)
            if not isinstance(b.get("emergency_stop"), bool):
                raise SchemaError("malformed budgets section: emergency_stop")
            ug = (b.get("usage") or {}).get("global")
            if not isinstance(ug, int) or isinstance(ug, bool) or ug < 0:
                raise SchemaError("malformed budgets section: usage.global")
            for rid, r in (b.get("reservations") or {}).items():
                if not isinstance(r, dict) or r.get("status") not in _RESERVATION_STATUSES:
                    raise SchemaError("malformed reservation state: %s" % rid)
        p = d.get("provider_requests")
        if p is not None:
            if not isinstance(p, dict) or p.get("schema") != "provider-requests/v1":
                raise SchemaError("malformed provider_requests section schema")
            if not isinstance(p.get("requests"), dict):
                raise SchemaError("malformed provider_requests section: requests")
            for rid, r in p["requests"].items():
                if not isinstance(r, dict) or r.get("status") not in _REQUEST_STATUSES:
                    raise SchemaError("malformed provider request state: %s" % rid)
        return d

    def _read_locked(self):
        try:
            d = self.store.read(self.DOC, None)
        except Exception as e:
            raise SchemaError("malformed execution document; refusing to reset state: %s" % e)
        if d is None:
            raise StorageError("execution document is missing; refusing to reset state silently")
        return self._validate_doc(d)

    # ---- public read / transact -------------------------------------------
    def read(self):
        return self._read_locked()

    def transact(self, fn, internal=False):
        """Run fn(doc) under the exclusive lock and atomically commit.

        ``revision`` advances monotonically on every committed transaction.  ``version`` advances
        on direct document transactions (migration/rollback) while internal service transactions
        keep the legacy document version stable for compatibility with existing baselines.
        """
        lock = self.store.lock(self.DOC, timeout=10.0)
        try:
            d = self._read_locked()
            start_version = d["version"]
            start_revision = int(d.get("revision", start_version))
            start_generation = d["generation"]
            result = fn(d)
            if isinstance(result, dict) and result.pop("_no_commit", False):
                return result
            # Enforce monotonic revision and generation even if a caller mutated them.
            if not isinstance(d.get("generation"), int) or isinstance(d.get("generation"), bool) or d["generation"] < start_generation:
                raise SchemaError("execution generation must not decrease")
            d["schema"] = self.SCHEMA
            fn_revision = d.get("revision", start_revision)
            fn_version = d.get("version", start_version)
            d["revision"] = max(start_revision, fn_revision) + 1
            d["version"] = start_version if internal else max(start_version, fn_version) + 1
            self._validate_doc(d)
            self.store.write(self.DOC, d)
            return result
        finally:
            self.store.unlock(lock)

    # ---- migration / cutover ----------------------------------------------
    def _validate_legacy_budget(self, b):
        if not isinstance(b, dict) or b.get("schema") != "budgets/v1":
            raise SchemaError("legacy budgets document has unsupported/malformed schema")
        for key in ("limits", "usage", "reservations", "cooldowns", "attempts"):
            if not isinstance(b.get(key), dict):
                raise SchemaError("legacy budgets document is missing/malformed %s" % key)
        if not isinstance(b.get("emergency_stop"), bool):
            raise SchemaError("legacy budgets document has malformed emergency_stop")

    def _validate_legacy_requests(self, p):
        if not isinstance(p, dict) or p.get("schema") != "provider-requests/v1":
            raise SchemaError("legacy provider_requests document has unsupported/malformed schema")
        if not isinstance(p.get("requests"), dict):
            raise SchemaError("legacy provider_requests document has malformed requests")

    def _allowed_roots(self):
        root = os.path.realpath(self.root)
        parent = os.path.dirname(root)
        return (root, parent) if parent and parent != root else (root,)

    def _contained(self, real):
        return any(real == base or real.startswith(base + os.sep) for base in self._allowed_roots())

    def _safe_backup_dir(self, backup_dir):
        if backup_dir is None:
            backup_dir = os.path.join(self.root, "state", "backups")
        backup_dir = os.path.abspath(backup_dir)
        if os.path.islink(backup_dir):
            raise StorageError("backup directory must not be a symlink")
        real = os.path.realpath(backup_dir)
        if not self._contained(real):
            raise StorageError("backup directory escapes the authorised workspace")
        os.makedirs(backup_dir, exist_ok=True)
        try:
            os.chmod(backup_dir, 0o700)
        except OSError:
            pass
        return backup_dir

    def _write_backup(self, backup_dir, payload):
        bdir = self._safe_backup_dir(backup_dir)
        body = dict(payload)
        body["schema"] = BACKUP_SCHEMA
        manifest_digest = _digest({k: v for k, v in body.items() if k != "manifest"})
        body["manifest"] = {"algorithm": "sha256", "digest": manifest_digest,
                            "created_at": body.get("created_at")}
        stamp = int(time.time())
        name = "execution-migration-%d-g%d-v%d.json" % (stamp, int(body.get("post_migration_generation", 0)),
                                                        int(body.get("post_migration_version", 0)))
        path = os.path.join(bdir, name)
        n = 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(bdir, "execution-migration-%d-g%d-v%d-%d.json" % (
                stamp, int(body.get("post_migration_generation", 0)),
                int(body.get("post_migration_version", 0)), n))
        # Atomic durable write with restrictive permissions.
        fd, tmp = tempfile.mkstemp(prefix=".tmp-migration-", dir=bdir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(body, f, indent=2, sort_keys=True)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, path)
            try:
                dfd = os.open(bdir, os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return path, manifest_digest

    def migrate_legacy(self, backup_dir=None):
        """Atomically copy legacy budgets/provider_requests documents into the unified doc once.

        The backup is durable, permission-restricted and carries an integrity manifest.  Legacy
        files are then read-only compatibility views; all subsequent writes must use transact().
        """
        legacy_paths = []
        for name in ("budgets", "provider_requests"):
            p = self.store._path(name)
            if os.path.isfile(p):
                legacy_paths.append(p)

        def _do(d):
            mig = d.get("migration") or {}
            if mig.get("completed"):
                return {"migrated": False, "reason": "already migrated", "version": d.get("version", 0),
                        "backup": mig.get("backup"), "_no_commit": True}
            b_legacy = self.store.read("budgets", None)
            p_legacy = self.store.read("provider_requests", None)
            if b_legacy is not None:
                self._validate_legacy_budget(b_legacy)
            if p_legacy is not None:
                self._validate_legacy_requests(p_legacy)
            cur_b = d.get("budgets")
            cur_p = d.get("provider_requests")
            if cur_b is not None:
                self._validate_doc({"schema": SCHEMA, "version": 0, "generation": 0, "budgets": cur_b,
                                    "provider_requests": None, "migration": {}})
            if cur_p is not None:
                self._validate_doc({"schema": SCHEMA, "version": 0, "generation": 0, "budgets": None,
                                    "provider_requests": cur_p, "migration": {}})
            if b_legacy is not None and cur_b is not None and b_legacy != cur_b:
                raise MigrationError("conflicting legacy and unified budgets state; refusing split-brain migration")
            if p_legacy is not None and cur_p is not None and p_legacy != cur_p:
                raise MigrationError("conflicting legacy and unified provider_requests state; refusing split-brain migration")
            new_b = cur_b if cur_b is not None else b_legacy
            new_p = cur_p if cur_p is not None else p_legacy
            snapshot = copy.deepcopy(d)
            prev_exec = copy.deepcopy(d)
            if b_legacy is None and p_legacy is None:
                # Nothing was copied from legacy files: rollback returns to an empty pre-cutover doc.
                prev_exec["budgets"] = None
                prev_exec["provider_requests"] = None
                prev_exec["migration"] = {}
            post_version = int(d.get("version", 0)) + 1
            post_revision = int(d.get("revision", d.get("version", 0))) + 1
            post_gen = int(d.get("generation", 0)) + 1
            created_at = time.time()
            payload = {"created_at": created_at, "store_schema": SCHEMA,
                       "snapshot": snapshot, "prev_execution": prev_exec,
                       "legacy_budgets": b_legacy, "legacy_provider_requests": p_legacy,
                       "post_migration_version": post_version,
                       "post_migration_revision": post_revision,
                       "post_migration_generation": post_gen}
            backup_path, digest = self._write_backup(backup_dir, payload)
            d["budgets"] = new_b
            d["provider_requests"] = new_p
            d["generation"] = post_gen
            d["migration"] = {
                "completed": True, "at": created_at, "backup": backup_path,
                "backup_digest": digest, "generation": post_gen, "version_after": post_version,
                "revision_after": post_revision,
                "budget_usage_global": ((new_b or {}).get("usage") or {}).get("global"),
                "reservations": len((new_b or {}).get("reservations") or {}),
                "requests": len((new_p or {}).get("requests") or {}),
                "legacy_files": sorted(os.path.basename(x) for x in legacy_paths),
            }
            return {"migrated": True, "version": post_version, "backup": backup_path,
                    "digest": digest, "migration": dict(d["migration"])}

        res = self.transact(_do)
        if res.get("migrated"):
            # Legacy files become read-only backups/compatibility views.
            for p in legacy_paths:
                try:
                    os.chmod(p, 0o444)
                except OSError:
                    pass
        return res

    def _read_backup(self, backup_path):
        if not isinstance(backup_path, str) or not backup_path:
            raise StorageError("backup path required")
        if os.path.islink(backup_path):
            raise StorageError("backup path must not be a symlink")
        real = os.path.realpath(backup_path)
        if not self._contained(real):
            raise StorageError("backup path escapes the authorised workspace")
        if not os.path.isfile(real):
            raise StorageError("backup file not found")
        try:
            with open(real, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            raise StorageError("backup file is unreadable: %s" % e)
        if not isinstance(data, dict) or data.get("schema") != BACKUP_SCHEMA:
            raise StorageError("unsupported/malformed migration backup")
        manifest = data.get("manifest")
        if not isinstance(manifest, dict) or manifest.get("algorithm") != "sha256" or not manifest.get("digest"):
            raise StorageError("migration backup is missing its integrity manifest")
        expected = _digest({k: v for k, v in data.items() if k != "manifest"})
        if expected != manifest["digest"]:
            raise StorageError("migration backup integrity check failed")
        return data, real

    def rollback_from(self, backup_path):
        data, real = self._read_backup(backup_path)
        post_version = data.get("post_migration_version")
        post_revision = data.get("post_migration_revision")
        post_gen = data.get("post_migration_generation")
        if not isinstance(post_version, int) or not isinstance(post_gen, int) or not isinstance(post_revision, int):
            raise StorageError("migration backup is missing version/revision/generation metadata")

        def _do(d):
            cur_version = int(d.get("version", 0))
            cur_revision = int(d.get("revision", cur_version))
            cur_gen = int(d.get("generation", 0))
            if cur_version > post_version or cur_revision > post_revision or cur_gen > post_gen:
                raise StorageError("rollback refused: execution state advanced past backup (current v%d/r%d/g%d > backup v%d/r%d/g%d)" % (
                    cur_version, cur_revision, cur_gen, post_version, post_revision, post_gen))
            if cur_version != post_version or cur_revision != post_revision or cur_gen != post_gen:
                raise StorageError("rollback refused: backup is not the latest migration boundary (current v%d/r%d/g%d != backup v%d/r%d/g%d)" % (
                    cur_version, cur_revision, cur_gen, post_version, post_revision, post_gen))
            prev = copy.deepcopy(data.get("prev_execution") or {})
            if not isinstance(prev, dict):
                raise StorageError("malformed rollback snapshot")
            prev["schema"] = self.SCHEMA
            # Preserve monotonic revision/generation (transact advances version once more).
            prev["version"] = cur_version + 1
            prev["revision"] = cur_revision + 1
            prev["generation"] = cur_gen + 1
            if not isinstance(prev.get("migration"), dict):
                prev["migration"] = {}
            if prev.get("budgets") is not None:
                prev["budgets"] = prev["budgets"]
            d.clear()
            d.update(prev)
            return {"rolled_back": True, "version": cur_version + 2, "generation": cur_gen + 1,
                    "backup": real, "digest": data.get("manifest", {}).get("digest")}

        res = self.transact(_do)
        # After rollback the cutover is undone; legacy compatibility files may be written again by
        # the legacy path (though normal services still use the unified store).
        for name in ("budgets", "provider_requests"):
            p = self.store._path(name)
            if os.path.isfile(p):
                try:
                    os.chmod(p, 0o600)
                except OSError:
                    pass
        return res


class ExecutionCompatStore:
    """Read-only compatibility view over the unified execution document.

    Existing internal callers historically used ``budget.store.read("budgets")`` and
    ``store.read("provider_requests")``.  Those reads now return the unified sections.  Writes to
    legacy service documents are refused: only ``JsonExecutionStore.transact`` may mutate state.
    """
    LEGACY = ("budgets", "provider_requests")

    def __init__(self, root, exec_store=None):
        from .store import JsonStore, StoreError
        self._StoreError = StoreError
        self.raw = JsonStore(root)
        self.root = self.raw.root
        self.state = self.raw.state
        self.exec_store = exec_store or JsonExecutionStore(root)

    def read(self, name, default=None):
        if name == self.exec_store.DOC:
            return self.exec_store.read()
        if name in self.LEGACY:
            d = self.exec_store.read()
            val = d.get(name)
            return default if val is None else val
        return self.raw.read(name, default)

    def write(self, name, obj):
        if name in self.LEGACY or name == self.exec_store.DOC:
            raise self._StoreError("legacy/raw write to %r is not permitted; use JsonExecutionStore.transact" % name)
        return self.raw.write(name, obj)

    def lock(self, name, timeout=5.0):
        return self.raw.lock(name, timeout)

    def unlock(self, lockdir):
        return self.raw.unlock(lockdir)

    def append_jsonl(self, name, record):
        return self.raw.append_jsonl(name, record)

    def read_jsonl(self, name):
        return self.raw.read_jsonl(name)
