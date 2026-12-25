"""Round 20 storage primitive tests: single-doc transaction, concurrent commutation, migration/rollback."""
import json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import storage

class TestRound20(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        from harness import budgets, projects
        from harness.tasks import TaskBoard
        projects.ProjectRegistry(self.root).seed_defaults(); self.tid = TaskBoard(self.root).create("t")["id"]
        self.b = budgets.BudgetService(self.root); self.rid = self.b.reserve("a", self.tid, "PROJ-PI-AGENT", 100)
        self.b.reconcile(self.rid, 40)
    def test_sqlite_probe_and_single_doc_transactions_commute(self):
        self.assertIsInstance(storage.sqlite_available(), bool)
        st = storage.JsonExecutionStore(self.root)
        def inc(d):
            cur = (d.get("counter") or 0); d["counter"] = cur + 1
        ts = [threading.Thread(target=st.transact, args=(inc,)) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        d = st.read(); self.assertEqual(d["counter"], 8); self.assertEqual(d["version"], 8)

    def test_migration_preserves_usage_and_rolls_back(self):
        st = storage.JsonExecutionStore(self.root); backup_dir = os.path.join(self.root, "bak")
        res = st.migrate_legacy(backup_dir)
        self.assertTrue(res["migrated"]); self.assertEqual(res["migration"]["budget_usage_global"], 40); self.assertEqual(res["migration"]["reservations"], 1)
        self.assertTrue(os.path.isfile(res["backup"]))
        again = st.migrate_legacy(backup_dir); self.assertFalse(again["migrated"])
        rb = st.rollback_from(res["backup"]); self.assertTrue(rb["rolled_back"])
        d = st.read(); self.assertIsNone(d.get("budgets")); self.assertGreaterEqual(d["version"], 3)

if __name__ == "__main__": unittest.main()
