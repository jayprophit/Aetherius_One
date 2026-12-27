import importlib.util, os, tempfile, unittest
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from harness.inventory_builder import build_inventory_spec, generate_inventory_application

class InventoryBuilderTests(unittest.TestCase):
    def test_spec_manifest_and_shared_primitives(self):
        idea = "Build an inventory and equipment management application with categories, stock movements, low-stock alerts and dashboard."
        spec = build_inventory_spec(idea)
        self.assertEqual(spec["app_type"], "inventory-equipment-manager")
        self.assertTrue(spec["authentication"]["included"]); self.assertTrue(spec["authentication"]["ownership_scoped"])
        self.assertEqual(set(spec["entities"]), {"categories", "items", "stock_movements"})
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"inv"; manifest = generate_inventory_application(spec, out)
            for f in ("backend/db.py", "backend/server.py", "static/index.html", "README.md"):
                self.assertIn(f, manifest["files"]); self.assertTrue((out/f).is_file())
            html = (out/"static/index.html").read_text()
            self.assertIn("Inventory dashboard", html)
            self.assertIn("--accent:#0f6b63", html)  # shared generation primitive CSS token
            self.assertIn("record_movement", (out/"backend/db.py").read_text())
    def test_generated_database_business_rules_and_persistence(self):
        spec = build_inventory_spec("Inventory equipment management with stock movements and low-stock dashboard.")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"inv"; generate_inventory_application(spec, out)
            sp = importlib.util.spec_from_file_location("inv_db", out/"backend/db.py"); mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod)
            db = mod.Database(out/"data"/"app.db")
            c1 = db.create_category("Sensors"); c2 = db.create_category("Cables")
            with self.assertRaises(mod.ConflictError): db.create_category("sensors")
            with self.assertRaises(mod.ValidationError): db.create_item("", "SKU-0", c1["id"])
            with self.assertRaises(mod.ValidationError): db.create_item("Bad", "SKU-X", 9999)
            with self.assertRaises(mod.ValidationError): db.create_item("Bad", "SKU-Y", c1["id"], quantity=-1)
            i1 = db.create_item("Temp sensor", "SN-001", c1["id"], quantity=5, low_stock_threshold=2)
            with self.assertRaises(mod.ConflictError): db.create_item("Duplicate", "sn-001", c2["id"])
            self.assertFalse(i1["low_stock"])
            r = db.record_movement(i1["id"], 3, "Purchase"); self.assertEqual(r["item"]["quantity"], 8)
            r = db.record_movement(i1["id"], -8, "Issue"); self.assertEqual(r["item"]["quantity"], 0); self.assertTrue(r["item"]["low_stock"])
            with self.assertRaises(mod.ValidationError): db.record_movement(i1["id"], -1, "Too many removed")
            self.assertEqual(db.get_item(i1["id"])["quantity"], 0)
            with self.assertRaises(mod.ValidationError): db.record_movement(i1["id"], 0, "zero")
            i2 = db.create_item("USB cable", "CB-010", c2["id"], quantity=20, low_stock_threshold=5)
            self.assertEqual(len(db.list_items(q="sensor")), 1)
            self.assertEqual(len(db.list_items(category_id=c2["id"])), 1)
            low = db.list_items(low_stock=True); self.assertEqual([x["id"] for x in low], [i1["id"]])
            dash = db.dashboard(); self.assertEqual(dash["summary"]["item_count"], 2); self.assertEqual(dash["summary"]["total_units"], 20); self.assertEqual(dash["summary"]["low_stock_count"], 1)
            reopened = mod.Database(out/"data"/"app.db")
            self.assertEqual(reopened.get_item(i1["id"])["quantity"], 0)
            self.assertEqual(len(reopened.get_item(i1["id"])["movements"]), 2)
if __name__ == "__main__": unittest.main()
