import json, sqlite3, tempfile, unittest, shutil
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from harness.application_builder import generate_from_idea
from harness import app_change_manager as cm

IDEA = "Build a project and research management application with notes tasks and progress."

def make_pair(td):
    app = Path(td)/"app"; prop = Path(td)/"proposed"
    generate_from_idea(IDEA, app); cm.ensure_baseline(app)
    # proposed is a fresh generated app with a changed static headline
    generate_from_idea(IDEA, prop)
    html = (prop/"static"/"index.html").read_text().replace("<h1>Project Research Manager</h1>", "<h1>Project Research Manager v2</h1>")
    (prop/"static"/"index.html").write_text(html)
    # update proposed manifest hash
    m = json.loads((prop/"generation-manifest.json").read_text())
    m["files"]["static/index.html"]["sha256"] = cm.sha_bytes(html.encode())
    (prop/"generation-manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True)+"\n")
    return app, prop

class AppChangeTests(unittest.TestCase):
    def test_untouched_file_updates_safely_and_data_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            app, prop = make_pair(td)
            (app/"data").mkdir(exist_ok=True); (app/"data"/"keep.txt").write_text("user data")
            r = cm.regenerate_application(app, prop)
            self.assertTrue(r["ok"]); self.assertIn("static/index.html", r["applied"])
            self.assertIn("v2", (app/"static"/"index.html").read_text())
            self.assertEqual((app/"data"/"keep.txt").read_text(), "user data")
    def test_user_edit_preserved_when_proposed_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td)/"app"; prop = Path(td)/"prop"
            generate_from_idea(IDEA, app); cm.ensure_baseline(app); generate_from_idea(IDEA, prop)
            p = app/"static"/"index.html"; p.write_text(p.read_text()+"\n<!-- user custom -->\n")
            r = cm.regenerate_application(app, prop)
            self.assertTrue(r["ok"]); self.assertIn("user custom", p.read_text()); self.assertIn("static/index.html", r["preserved"])
    def test_non_overlapping_changes_merge(self):
        with tempfile.TemporaryDirectory() as td:
            app, prop = make_pair(td)
            p = app/"static"/"index.html"; text = p.read_text(); first = text.splitlines(keepends=True)
            first[1] = first[1] + "<!-- user top edit -->\n"; p.write_text("".join(first))
            r = cm.regenerate_application(app, prop)
            self.assertTrue(r["ok"]); self.assertIn("static/index.html", r["merged"])
            final = p.read_text(); self.assertIn("user top edit", final); self.assertIn("Project Research Manager v2", final)
    def test_conflicting_changes_refused_and_file_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            app, prop = make_pair(td)
            p = app/"static"/"index.html"
            cur = p.read_text()
            p.write_text(cur.replace("Project Research Manager", "User Renamed App"))
            before = p.read_text()
            r = cm.regenerate_application(app, prop)
            self.assertFalse(r["ok"]); self.assertTrue(r["conflicts"]); self.assertEqual(p.read_text(), before)
    def test_failed_change_rolls_back(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td)/"app"; generate_from_idea(IDEA, app); cm.ensure_baseline(app)
            p = app/"static"/"index.html"; before = p.read_text()
            def mutate(a): (a/"static"/"index.html").write_text("broken")
            def verify(): raise RuntimeError("build failed")
            out = cm.apply_change_request(app, "req-fail", mutate, verify, "broken change")
            self.assertEqual(out["status"], "failed_rolled_back"); self.assertEqual(p.read_text(), before)
    def test_repeated_request_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td)/"app"; generate_from_idea(IDEA, app); cm.ensure_baseline(app)
            p = app/"static"/"index.html"
            calls = {"n": 0}
            def mutate(a): calls["n"] += 1; (a/"static"/"index.html").write_text((a/"static"/"index.html").read_text()+"\n<!-- once -->\n")
            r1 = cm.apply_change_request(app, "same-request", mutate, lambda: None, "add once")
            self.assertEqual(r1["status"], "applied"); self.assertEqual((app/"static"/"index.html").read_text().count("<!-- once -->"), 1)
            r2 = cm.apply_change_request(app, "same-request", mutate, lambda: None, "add once")
            self.assertEqual(r2["status"], "duplicate_suppressed"); self.assertEqual(calls["n"], 1)
            self.assertEqual((app/"static"/"index.html").read_text().count("<!-- once -->"), 1)
    def test_checkpoint_restore(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td)/"app"; generate_from_idea(IDEA, app); cm.ensure_baseline(app)
            cid = cm.checkpoint(app, "manual"); p = app/"README.md"; p.write_text("changed")
            cm.restore_checkpoint(app, cid); self.assertIn("Generated Project Research Manager", p.read_text())
if __name__ == "__main__": unittest.main()
