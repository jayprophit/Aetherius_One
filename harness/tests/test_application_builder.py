import importlib.util, json, os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.application_builder import build_application_spec, generate_application, generate_from_idea, ApplicationBuildError

class ApplicationBuilderTests(unittest.TestCase):
    def test_idea_generates_spec_and_manifest(self):
        idea = "Build a project and research management application for projects, notes, tasks, status and progress."
        spec = build_application_spec(idea)
        self.assertEqual(spec["schema"], "aetherius.application-spec/v1")
        self.assertEqual(spec["app_type"], "project-research-manager")
        self.assertTrue(spec["authentication"]["included"])
        self.assertTrue(spec["authentication"]["ownership_scoped"])
        self.assertFalse(spec["authentication"]["public_deployment_allowed"])
        self.assertIn("projects", spec["entities"]); self.assertIn("tasks", spec["entities"]); self.assertIn("research_notes", spec["entities"])
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"app"
            res = generate_from_idea(idea, out)
            m = res["manifest"]
            for f in ["backend/db.py", "backend/server.py", "static/index.html", "README.md"]:
                self.assertIn(f, m["files"])
                self.assertTrue((out/f).is_file())
            self.assertEqual(len(m["files"]["static/index.html"]["sha256"]), 64)
            self.assertIn("Project Research Manager", (out/"static/index.html").read_text())
            self.assertIn("CREATE TABLE IF NOT EXISTS projects", (out/"backend/db.py").read_text())
            # refuses overwrite unless explicit force
            with self.assertRaises(ApplicationBuildError):
                generate_application(spec, out)
    def test_generated_database_crud_validation_and_progress(self):
        idea = "Build a project and research management application with notes tasks and progress."
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"app"; generate_from_idea(idea, out)
            spec = importlib.util.spec_from_file_location("gen_db", out/"backend/db.py")
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            db = mod.Database(out/"data"/"app.db")
            with self.assertRaises(mod.ValidationError): db.create_project("")
            with self.assertRaises(mod.ValidationError): db.create_project("x"*121)
            p = db.create_project("Lab notes", "Research")
            t1 = db.create_task(p["id"], "Collect papers")
            t2 = db.create_task(p["id"], "Draft findings")
            db.update_task(t1["id"], status="done")
            n = db.add_note(p["id"], "Initial evidence")
            self.assertEqual(n["project_id"], p["id"])
            detail = db.get_project(p["id"])
            self.assertEqual(detail["progress_percent"], 50.0)
            self.assertEqual(detail["completed_tasks"], 1); self.assertEqual(detail["task_count"], 2)
            with self.assertRaises(mod.ValidationError): db.create_task(p["id"], "", "todo")
            with self.assertRaises(mod.ValidationError): db.update_task(t2["id"], status="bogus")
            with self.assertRaises(mod.NotFoundError): db.get_project(9999)
            # persistence after reopening database
            db2 = mod.Database(out/"data"/"app.db")
            self.assertEqual(len(db2.list_projects()), 1)
            self.assertEqual(db2.get_project(p["id"])["notes"][0]["content"], "Initial evidence")
            self.assertIn("api('/api/projects'", (out/"static/index.html").read_text())

if __name__ == "__main__": unittest.main()
