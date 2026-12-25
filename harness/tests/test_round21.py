"""Round 21 integration tests: transactional unification of JsonExecutionStore, BudgetService
and ProviderGate through one authoritative execution document."""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import budgets, projects, storage
from harness.provider_gate import ProviderGate, ProviderGateError
from harness.storage import JsonExecutionStore, StorageError, SchemaError, ExecutionCompatStore
from harness.store import JsonStore, StoreError
from harness.tasks import TaskBoard


class Round21Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.st = os.path.join(self.root, ".harness-state")
        projects.ProjectRegistry(self.st).seed_defaults()
        self.tid = TaskBoard(self.st).create("round21 task")["id"]
        self.owner = "owner-key"

    def gate(self, owner_key=None):
        return ProviderGate(self.st, owner_key=owner_key if owner_key is not None else self.owner)

    def auth(self, gate, project="PROJ-PI-AGENT", task=None, agent="researcher",
             provider="opencode-go", model="deepseek-v4.1-flash", system="s", user="u",
             max_output=10, ttl=300, **kw):
        return gate.authorise(project, task or self.tid, agent, provider, model, system, user,
                              max_output, ttl=ttl, **kw)

    def doc(self):
        return JsonExecutionStore(self.st).read()


class TestConcurrencyAndRaces(Round21Base):
    def test_concurrent_initialisation_preserves_committed_state(self):
        fresh = os.path.join(self.root, "fresh")
        errors = []
        barrier = threading.Barrier(8)

        def init_fresh():
            try:
                barrier.wait(timeout=5)
                st = JsonExecutionStore(fresh)
                st.read()
            except Exception as e:
                errors.append(e)

        ts = [threading.Thread(target=init_fresh) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        d = JsonExecutionStore(fresh).read()
        self.assertEqual(d["schema"], "execution/v1")
        self.assertEqual(d["version"], 0)

        # Committed state must not be overwritten by a concurrent service initialisation.
        st = JsonExecutionStore(self.st)
        st.transact(lambda d: d.setdefault("markers", []).append("committed"))
        errors2 = []
        barrier2 = threading.Barrier(6)

        def init_existing():
            try:
                barrier2.wait(timeout=5)
                b = budgets.BudgetService(self.st, owner_key=self.owner)
                b.status()
            except Exception as e:
                errors2.append(e)

        ts = [threading.Thread(target=init_existing) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors2, [])
        self.assertEqual(self.doc().get("markers"), ["committed"])

    def test_concurrent_authorisations_preserve_both_reservations(self):
        gate = self.gate()
        gate.budget.set_limits({"global": 100000, "max_concurrent": 10, "max_retries": 10}, owner_key=self.owner)
        barrier = threading.Barrier(2)
        results = {}
        errors = []

        def authorise(tag):
            try:
                barrier.wait(timeout=5)
                results[tag] = self.auth(gate, agent="agent-%s" % tag, system="system-%s" % tag, user="user-%s" % tag)
            except Exception as e:
                errors.append(e)

        ts = [threading.Thread(target=authorise, args=(i,)) for i in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        rids = {r["reservation_id"] for r in results.values()}
        reqs = {r["request_id"] for r in results.values()}
        self.assertEqual(len(rids), 2)
        self.assertEqual(len(reqs), 2)
        d = self.doc()
        self.assertEqual(len(d["budgets"]["reservations"]), 2)
        for rid in rids:
            self.assertEqual(d["budgets"]["reservations"][rid]["status"], "reserved")
        for req in reqs:
            self.assertEqual(d["provider_requests"]["requests"][req]["status"], "authorised")
        self.assertEqual(d["budgets"]["usage"]["global"], 0)
        self.assertEqual(gate.budget.status()["active_reservations"], 2)

    def test_dispatch_vs_release_race_invariants(self):
        gate = self.gate()
        gate.budget.set_limits({"max_retries": 50, "max_concurrent": 10}, owner_key=self.owner)
        for i in range(6):
            auth = self.auth(gate, system="s%d" % i, user="u%d" % i)
            gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                         "deepseek-v4.1-flash", "s%d" % i, "u%d" % i, 10)
            barrier = threading.Barrier(2)
            out = {}

            def do_dispatch():
                try:
                    barrier.wait(timeout=5)
                    out["dispatch"] = gate.dispatch(auth["request_id"])
                except Exception as e:
                    out["dispatch_error"] = e

            def do_release():
                try:
                    barrier.wait(timeout=5)
                    out["release"] = gate.budget.release_unused(auth["reservation_id"])
                except Exception as e:
                    out["release_error"] = e

            ts = [threading.Thread(target=do_dispatch), threading.Thread(target=do_release)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            d = self.doc()
            req = d["provider_requests"]["requests"][auth["request_id"]]
            resv = d["budgets"]["reservations"][auth["reservation_id"]]
            dispatched = "dispatch" in out
            released = bool((out.get("release") or {}).get("released"))
            # Never both: an irreversible dispatch and an unused release cannot both win.
            self.assertFalse(dispatched and released)
            if dispatched:
                self.assertEqual(req["status"], "dispatched")
                self.assertEqual(resv["status"], "reserved")
                self.assertFalse(gate.budget.release_unused(auth["reservation_id"])["released"])
            else:
                self.assertEqual(req["status"], "cancelled")
                self.assertEqual(resv["status"], "released")

    def test_emergency_stop_at_dispatch(self):
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.budget.emergency_stop("owner stop")
        with self.assertRaises(ProviderGateError):
            gate.dispatch(auth["request_id"])
        d = self.doc()
        req = d["provider_requests"]["requests"][auth["request_id"]]
        resv = d["budgets"]["reservations"][auth["reservation_id"]]
        self.assertEqual(req["status"], "cancelled")
        self.assertNotIn("dispatched_at", req)
        self.assertEqual(resv["status"], "released")
        self.assertEqual(gate.budget.status()["active_reservations"], 0)
        with self.assertRaises(budgets.BudgetError):
            self.auth(gate, system="s2", user="u2")


class TestAtomicLifecycle(Round21Base):
    def test_expiry_and_release_are_atomic(self):
        gate = self.gate()
        auth = self.auth(gate, ttl=-1)
        with self.assertRaises(ProviderGateError):
            gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                         "deepseek-v4.1-flash", "s", "u", 10)
        d = self.doc()
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "expired")
        self.assertEqual(d["budgets"]["reservations"][auth["reservation_id"]]["status"], "released")
        self.assertEqual(d["budgets"]["usage"]["global"], 0)

        auth2 = self.auth(gate, system="s2", user="u2", ttl=-1)
        expired = gate.expire_due()
        self.assertIn(auth2["request_id"], expired)
        d = self.doc()
        self.assertEqual(d["provider_requests"]["requests"][auth2["request_id"]]["status"], "expired")
        self.assertEqual(d["budgets"]["reservations"][auth2["reservation_id"]]["status"], "released")

    def test_interrupted_request_creation_orphan_recovery_not_mistaking_active_work(self):
        gate = self.gate()
        gate.budget.set_limits({"max_concurrent": 10, "max_retries": 10}, owner_key=self.owner)
        active = self.auth(gate)
        # Another active request that has already been consumed (dispatch-ready) must also be preserved.
        ready = self.auth(gate, system="s2", user="u2")
        gate.consume(ready, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s2", "u2", 10)
        # And a dispatched request must never be released as an orphan.
        dispatched = self.auth(gate, system="s3", user="u3")
        gate.consume(dispatched, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s3", "u3", 10)
        gate.dispatch(dispatched["request_id"])
        # Simulated interruption between reservation creation and request persistence.
        orphan = gate.budget.reserve("researcher", self.tid, "PROJ-PI-AGENT", 50, request_id="req-orphan")
        released = gate.recover_orphans()
        self.assertIn(orphan, released)
        d = self.doc()
        self.assertEqual(d["budgets"]["reservations"][orphan]["status"], "released")
        for a in (active, ready, dispatched):
            self.assertEqual(d["budgets"]["reservations"][a["reservation_id"]]["status"], "reserved")
            self.assertIn(a["request_id"], d["provider_requests"]["requests"])
        self.assertEqual(d["provider_requests"]["requests"][active["request_id"]]["status"], "authorised")
        self.assertEqual(d["provider_requests"]["requests"][ready["request_id"]]["status"], "consumed")
        self.assertEqual(d["provider_requests"]["requests"][dispatched["request_id"]]["status"], "dispatched")

    def test_interrupted_settlement_idempotent_no_double_charge(self):
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        rec = gate.settle(auth["request_id"], {"total_tokens": 7})
        again = gate.settle(auth["request_id"], {"total_tokens": 7})
        third = gate.settle(auth["request_id"], {"total_tokens": 999})
        self.assertEqual(rec["charged"], 7)
        self.assertTrue(again.get("already_settled"))
        self.assertTrue(third.get("already_settled"))
        d = self.doc()
        self.assertEqual(d["budgets"]["usage"]["global"], 7)
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "settled")
        self.assertEqual(d["budgets"]["reservations"][auth["reservation_id"]]["status"], "reconciled")
        self.assertEqual(d["budgets"]["reservations"][auth["reservation_id"]]["charged"], 7)

    def test_uncertain_recovery_never_double_charges_or_releases(self):
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        d0 = self.doc()
        estimate = d0["budgets"]["reservations"][auth["reservation_id"]]["estimate"]
        rec = gate.settle(auth["request_id"], uncertain=True)
        self.assertTrue(rec["conservative"])
        self.assertEqual(rec["charged"], estimate)
        d = self.doc()
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "uncertain")
        self.assertEqual(d["budgets"]["reservations"][auth["reservation_id"]]["status"], "conservative")
        self.assertEqual(d["budgets"]["usage"]["global"], estimate)
        # Orphan recovery and unused-release must refuse to touch uncertain work.
        self.assertEqual(gate.recover_orphans(), [])
        self.assertFalse(gate.budget.release_unused(auth["reservation_id"])["released"])
        # Repeated/uncertain recovery is idempotent and never double charges.
        again = gate.settle(auth["request_id"], uncertain=True)
        self.assertTrue(again.get("already_settled"))
        self.assertEqual(self.doc()["budgets"]["usage"]["global"], estimate)
        late = gate.settle(auth["request_id"], {"total_tokens": 1})
        self.assertEqual(late["charged"], estimate)
        self.assertEqual(self.doc()["budgets"]["usage"]["global"], estimate)

    def test_retry_allowance_preserved_after_policy_refusal(self):
        gate = self.gate()
        gate.budget.set_limits({"max_retries": 1, "max_concurrent": 10}, owner_key=self.owner)
        # Policy refusals happen before retry accounting.
        with self.assertRaises(ProviderGateError):
            gate.authorise("PROJ-PI-AGENT", self.tid, "researcher", "paid-provider", "model", "s", "u", 10)
        gate.budget.emergency_stop("stop")
        with self.assertRaises(budgets.BudgetError):
            self.auth(gate)
        gate.budget.clear_emergency_stop(owner_key=self.owner)
        d = self.doc()
        self.assertEqual(d["budgets"]["attempts"], {})
        # Retry accounting and reservation are atomic: a refused retry does not consume allowance.
        scope = "researcher:%s" % self.tid
        gate.budget.reset_attempts(scope)
        a1 = self.auth(gate, system="s1", user="u1")
        a2 = self.auth(gate, system="s2", user="u2")
        before = self.doc()
        attempts_before = before["budgets"]["attempts"][scope]
        reservations_before = len(before["budgets"]["reservations"])
        with self.assertRaises(budgets.BudgetError):
            self.auth(gate, system="s3", user="u3")
        after = self.doc()
        self.assertEqual(after["budgets"]["attempts"][scope], attempts_before)
        self.assertEqual(len(after["budgets"]["reservations"]), reservations_before)
        # Successful settlement resets attempts atomically with accounting.
        gate.consume(a1, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s1", "u1", 10)
        gate.dispatch(a1["request_id"])
        gate.settle(a1["request_id"], {"total_tokens": 2})
        self.assertNotIn(scope, self.doc()["budgets"]["attempts"])
        self.assertTrue(a2["request_id"])


class TestMigrationAndFailClosed(Round21Base):
    def _legacy_docs(self):
        b = budgets.default_budget()
        b["usage"]["global"] = 40
        b["usage"]["task"][self.tid] = 40
        b["reservations"]["res-legacy"] = {"id": "res-legacy", "agent": "researcher", "task": self.tid,
                                           "project": "PROJ-PI-AGENT", "scope": "task", "key": self.tid,
                                           "estimate": 60, "status": "reserved", "at": "2025-01-01T00:00:00Z",
                                           "request_id": None}
        p = {"schema": "provider-requests/v1", "requests": {}}
        store = JsonStore(self.st)
        store.write("budgets", b)
        store.write("provider_requests", p)
        return b, p

    def test_populated_migration_and_subsequent_settlement_updates_unified_doc(self):
        legacy_b, legacy_p = self._legacy_docs()
        st = JsonExecutionStore(self.st)
        backup_dir = os.path.join(self.root, "backup")
        res = st.migrate_legacy(backup_dir)
        self.assertTrue(res["migrated"])
        self.assertEqual(res["migration"]["budget_usage_global"], 40)
        self.assertEqual(res["migration"]["reservations"], 1)
        self.assertTrue(os.path.isfile(res["backup"]))
        self.assertEqual(stat.S_IMODE(os.stat(res["backup"]).st_mode), 0o600)
        with open(res["backup"], encoding="utf-8") as f:
            backup = json.load(f)
        self.assertIn("manifest", backup)
        self.assertEqual(backup["manifest"]["digest"], res["digest"])
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "budgets.json")) and
                         os.access(os.path.join(self.st, "state", "budgets.json"), os.W_OK))
        # Idempotent second migration does not advance the document or overwrite state.
        v_before = st.read()["version"]
        again = st.migrate_legacy(backup_dir)
        self.assertFalse(again["migrated"])
        self.assertEqual(st.read()["version"], v_before)
        # Services now operate on the unified document; subsequent settlement updates it.
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        gate.settle(auth["request_id"], {"total_tokens": 9})
        d = self.doc()
        self.assertEqual(d["budgets"]["usage"]["global"], 49)
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "settled")
        # Legacy files remain untouched compatibility backups.
        with open(os.path.join(self.st, "state", "budgets.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), legacy_b)
        with open(os.path.join(self.st, "state", "provider_requests.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), legacy_p)

    def test_legacy_writer_rejection_after_cutover(self):
        self._legacy_docs()
        st = JsonExecutionStore(self.st)
        st.migrate_legacy(os.path.join(self.root, "backup"))
        raw = JsonStore(self.st)
        with self.assertRaises(StoreError):
            raw.write("budgets", {"schema": "budgets/v1"})
        with self.assertRaises(StoreError):
            raw.write("provider_requests", {"schema": "provider-requests/v1", "requests": {}})
        compat = ExecutionCompatStore(self.st)
        with self.assertRaises(StoreError):
            compat.write("budgets", {"schema": "budgets/v1"})
        # Direct legacy file writes are blocked by read-only permissions as well.
        legacy_budget = os.path.join(self.st, "state", "budgets.json")
        with self.assertRaises(PermissionError):
            with open(legacy_budget, "w", encoding="utf-8") as f:
                f.write("{}")
        # Service paths still operate only on the unified document.
        gate = self.gate()
        auth = self.auth(gate)
        self.assertIn(auth["request_id"], self.doc()["provider_requests"]["requests"])
        with open(legacy_budget, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["usage"]["global"], 40)

    def test_stale_rollback_refusal_and_backup_integrity(self):
        self._legacy_docs()
        st = JsonExecutionStore(self.st)
        res = st.migrate_legacy(os.path.join(self.root, "backup"))
        backup = res["backup"]
        # Advance state after migration: rollback must refuse.
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        gate.settle(auth["request_id"], {"total_tokens": 4})
        before = self.doc()
        with self.assertRaises(StorageError):
            st.rollback_from(backup)
        self.assertEqual(self.doc()["budgets"]["usage"]["global"], before["budgets"]["usage"]["global"])
        self.assertEqual(self.doc()["budgets"]["usage"]["global"], 44)
        # Tampered backup is refused by the integrity manifest.
        with open(backup, encoding="utf-8") as f:
            data = json.load(f)
        data["prev_execution"]["version"] = 999
        tampered = os.path.join(self.root, "backup", "tampered.json")
        with open(tampered, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with self.assertRaises(StorageError):
            st.rollback_from(tampered)

    def test_invalid_schema_and_state_fail_closed(self):
        fresh = os.path.join(self.root, "bad")
        os.makedirs(os.path.join(fresh, "state"))
        p = os.path.join(fresh, "state", "execution.json")
        bad_schema = {"schema": "execution/v999", "version": 0, "generation": 0,
                      "budgets": None, "provider_requests": None, "migration": {}}
        with open(p, "w", encoding="utf-8") as f:
            json.dump(bad_schema, f)
        with self.assertRaises(SchemaError):
            JsonExecutionStore(fresh)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(json.load(f), bad_schema)  # not overwritten
        with open(p, "w", encoding="utf-8") as f:
            f.write("{not json")
        with self.assertRaises(StorageError):
            JsonExecutionStore(fresh)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")

        # Valid schema but invalid budget state: service fails closed without overwriting.
        bad = os.path.join(self.root, "badstate")
        os.makedirs(os.path.join(bad, "state"))
        b = budgets.default_budget()
        b["reservations"]["bad"] = {"id": "bad", "agent": "a", "task": "t", "project": "P",
                                    "estimate": 10, "status": "made-up"}
        doc = {"schema": "execution/v1", "version": 0, "revision": 0, "generation": 0,
               "budgets": b, "provider_requests": None, "migration": {}}
        bp = os.path.join(bad, "state", "execution.json")
        with open(bp, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        with self.assertRaises((budgets.BudgetError, StorageError)):
            budgets.BudgetService(bad)
        with open(bp, encoding="utf-8") as f:
            self.assertEqual(json.load(f), doc)

        # Malformed legacy document during migration fails closed.
        leg = os.path.join(self.root, "badlegacy")
        os.makedirs(os.path.join(leg, "state"))
        with open(os.path.join(leg, "state", "budgets.json"), "w", encoding="utf-8") as f:
            json.dump({"schema": "budgets/v0"}, f)
        st = JsonExecutionStore(leg)
        before = st.read()
        with self.assertRaises(StorageError):
            st.migrate_legacy(os.path.join(self.root, "badlegacy-backup"))
        self.assertEqual(st.read(), before)


class TestBindingsAndStateMachine(Round21Base):
    def test_project_task_agent_binding_and_one_use_challenge(self):
        gate = self.gate()
        auth = self.auth(gate, identity="id-1", approval="app-1")
        # Wrong project/task/agent/provider/model/payload/max_output/identity/approval all refused.
        bad_calls = [
            dict(project="PROJ-OTHER"),
            dict(task="TASK-OTHER"),
            dict(agent="other"),
            dict(provider="openrouter-free", model="openrouter/free"),
            dict(model="deepseek-v4-pro"),
            dict(system="different"),
            dict(max_output=99),
            dict(identity="id-2"),
            dict(approval="app-2"),
        ]
        for override in bad_calls:
            kwargs = dict(project="PROJ-PI-AGENT", task=self.tid, agent="researcher",
                          provider="opencode-go", model="deepseek-v4.1-flash", system="s", user="u",
                          max_output=10, identity="id-1", approval="app-1")
            kwargs.update(override)
            with self.assertRaises(ProviderGateError):
                gate.consume(auth, kwargs["project"], kwargs["task"], kwargs["agent"], kwargs["provider"],
                             kwargs["model"], kwargs["system"], kwargs["user"], kwargs["max_output"],
                             identity=kwargs["identity"], approval=kwargs["approval"])
        # Failed challenge attempts must not consume the authorisation.
        d = self.doc()
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "authorised")
        self.assertEqual(d["budgets"]["reservations"][auth["reservation_id"]]["status"], "reserved")
        # Token mismatch is also refused.
        bad_token = dict(auth, token="invented")
        with self.assertRaises(ProviderGateError):
            gate.consume(bad_token, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                         "deepseek-v4.1-flash", "s", "u", 10, identity="id-1", approval="app-1")
        # Correct binding consumes exactly once.
        req = gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                           "deepseek-v4.1-flash", "s", "u", 10, identity="id-1", approval="app-1")
        self.assertEqual(req["status"], "consumed")
        with self.assertRaises(ProviderGateError):
            gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                         "deepseek-v4.1-flash", "s", "u", 10, identity="id-1", approval="app-1")

    def test_explicit_state_machine_and_verification_requires_accounting_and_evidence(self):
        gate = self.gate()
        auth = self.auth(gate)
        self.assertEqual(self.doc()["provider_requests"]["requests"][auth["request_id"]]["status"], "authorised")
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        self.assertEqual(self.doc()["provider_requests"]["requests"][auth["request_id"]]["state"], "dispatch-ready")
        gate.dispatch(auth["request_id"])
        # Verification before settlement is refused.
        with self.assertRaises(ProviderGateError):
            gate.verify(auth["request_id"], {"request_id": auth["request_id"]})
        rec = gate.settle(auth["request_id"], {"total_tokens": 3})
        self.assertEqual(rec["charged"], 3)
        # Verification with invalid/mismatched evidence is refused.
        with self.assertRaises(ProviderGateError):
            gate.verify(auth["request_id"], {})
        with self.assertRaises(ProviderGateError):
            gate.verify(auth["request_id"], {"request_id": "req-other"})
        with self.assertRaises(ProviderGateError):
            gate.verify(auth["request_id"], {"payload_digest": "sha256:wrong"})
        with self.assertRaises(ProviderGateError):
            gate.verify(auth["request_id"], {"request_id": auth["request_id"], "valid": False})
        ok = gate.verify(auth["request_id"], {"request_id": auth["request_id"],
                                             "payload_digest": auth["payload_digest"]})
        self.assertTrue(ok["verified"])
        d = self.doc()
        r = d["provider_requests"]["requests"][auth["request_id"]]
        self.assertEqual(r["status"], "verified")
        self.assertEqual(r["state"], "verified")
        states = [h["state"] for h in r["history"]]
        for expected in ("requested", "authorised", "reserved", "dispatch-ready",
                         "dispatched", "result-received", "settled", "verified"):
            self.assertIn(expected, states)
        self.assertEqual(r["project"], "PROJ-PI-AGENT")
        self.assertEqual(r["task"], self.tid)
        self.assertEqual(r["agent"], "researcher")
        self.assertEqual(r["provider"], "opencode-go")
        self.assertEqual(r["model"], "deepseek-v4.1-flash")
        self.assertEqual(r["payload_digest"], auth["payload_digest"])
        self.assertEqual(r["reservation"], auth["reservation_id"])
        self.assertEqual(r["evidence"]["request_id"], auth["request_id"])
        # No double charge after verification.
        again = gate.settle(auth["request_id"], {"total_tokens": 3})
        self.assertTrue(again.get("already_settled"))
        self.assertEqual(self.doc()["budgets"]["usage"]["global"], 3)

    def test_single_unified_authority_no_legacy_files_created(self):
        gate = self.gate()
        auth = self.auth(gate)
        gate.consume(auth, "PROJ-PI-AGENT", self.tid, "researcher", "opencode-go",
                     "deepseek-v4.1-flash", "s", "u", 10)
        gate.dispatch(auth["request_id"])
        gate.settle(auth["request_id"], {"total_tokens": 2})
        self.assertTrue(os.path.isfile(os.path.join(self.st, "state", "execution.json")))
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "budgets.json")))
        self.assertFalse(os.path.exists(os.path.join(self.st, "state", "provider_requests.json")))
        d = self.doc()
        self.assertEqual(d["budgets"]["usage"]["global"], 2)
        self.assertEqual(d["provider_requests"]["requests"][auth["request_id"]]["status"], "settled")


if __name__ == "__main__":
    unittest.main()
