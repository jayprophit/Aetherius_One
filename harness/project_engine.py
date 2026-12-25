"""Project Completion Engine v0.2 — trustworthy restricted completion (Round 6).
Adds: test integrity (non-zero executed tests, baseline test manifest/names must be preserved),
staging-revision binding (review applies to exact amended staging snapshot; later change invalidates),
distinct immutable digests (original / requirements / tests / staging / evidence / patch),
idempotent resume (client_key per project+source; completed unchanged run returns validated result),
checkpoint compatibility checks, trust-mode gating (in-process runner = trusted-synthetic fixtures
ONLY; other modes refuse execution and report a blocker), multi-task dependency-ordered planning,
structured provider responses and multiple file changes. No network, no credentials, no spend."""
import difflib, hashlib, json, os, shutil, sys, time, unittest
import importlib.util as _ilu

from .policy import PolicyPathError
from .tasks import TaskBoard, TaskError, VerificationError
from .workspace import Workspace, WorkspaceDenied, ignore_protected, is_protected
from . import evidence as _evidence

ENGINE_VERSION = "pce-0.2"
# In-process execution is allowed ONLY for these known synthetic fixtures (policy, not caller default).
APPROVED_SYNTHETIC = {"demo", "demo-inventory", "expenses"}


def _sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()

def _sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()

def snapshot_digest(root, skip_dirs=(".git", "__pycache__", ".pytest_cache")):
    entries = []
    for d, dirs, fs in os.walk(root, followlinks=False):
        dirs[:] = [x for x in dirs if x not in skip_dirs and not os.path.islink(os.path.join(d, x))]
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if is_protected(rel) or os.path.islink(p):
                continue
            entries.append((rel, _sha256_file(p)))
    entries.sort()
    blob = "\n".join("%s:%s" % kv for kv in entries).encode()
    return "sha256:" + hashlib.sha256(blob).hexdigest(), dict(entries)

class MockProvider:
    name = "mock-deterministic-v1"
    def __init__(self, fixes): self.fixes = fixes
    def propose(self, task_key):
        fix = self.fixes.get(task_key)
        if not fix: return None
        return {"task": task_key, "depends_on": list(fix.get("depends_on", [])), "changes": list(fix.get("changes", []))}

def run_tests_inprocess(project_dir):
    """trusted-synthetic ONLY in-process runner. Purges project modules and pycache between runs.
    Returns total, failed, errors, ok, failing names, executed test ids."""
    for d, dirs, fs in os.walk(project_dir):
        if "__pycache__" in dirs:
            shutil.rmtree(os.path.join(d, "__pycache__"), ignore_errors=True); dirs.remove("__pycache__")
    tests_dir = os.path.join(project_dir, "tests")
    if not os.path.isdir(tests_dir): return {"total": 0, "failed": 0, "errors": 0, "ok": False, "names": [], "test_names": []}
    sys.path.insert(0, project_dir)
    before_mods = set(sys.modules)
    try:
        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        for f in sorted(os.listdir(tests_dir)):
            if f.startswith("test_") and f.endswith(".py"):
                spec = _ilu.spec_from_file_location("pce_test_" + f[:-3], os.path.join(tests_dir, f))
                mod = _ilu.module_from_spec(spec); spec.loader.exec_module(mod)
                suite.addTests(loader.loadTestsFromModule(mod))
        def _iter(s):
            for x in s:
                if isinstance(x, unittest.TestSuite): yield from _iter(x)
                else: yield x
        test_ids = [str(t) for t in _iter(suite)]
        class Cap(unittest.TextTestResult):
            def __init__(self, *a, **k): super().__init__(*a, **k); self.fail_names = []
            def addFailure(self, test, err): self.fail_names.append(str(test)); super().addFailure(test, err)
            def addError(self, test, err): self.fail_names.append(str(test)); super().addError(test, err)
        res = unittest.TextTestRunner(stream=None, verbosity=0, resultclass=Cap).run(suite)
        return {"total": res.testsRun, "failed": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped), "ok": res.wasSuccessful(),
                "names": list(res.fail_names), "test_names": test_ids}
    finally:
        if sys.path and sys.path[0] == project_dir: sys.path.pop(0)
        rp = os.path.realpath(project_dir)
        for name in list(sys.modules):
            if name not in before_mods:
                mod = sys.modules.get(name)
                mf = getattr(mod, "__file__", None)
                if name.startswith("pce_test_") or (mf and os.path.realpath(str(mf)).startswith(rp)):
                    sys.modules.pop(name, None)

_FIXTURE_CACHE = {}
def _approved_fixture_digest(project_name):
    """Trusted fixture manifest: digest of the canonical fixture generated here, independent of caller input."""
    if project_name not in APPROVED_SYNTHETIC: return None
    if project_name in _FIXTURE_CACHE: return _FIXTURE_CACHE[project_name]
    import tempfile
    from .demo_project import make_demo_project, make_expenses_project
    with tempfile.TemporaryDirectory() as td:
        d = os.path.join(td, "f")
        if project_name == "expenses": make_expenses_project(d)
        else: make_demo_project(d)
        _FIXTURE_CACHE[project_name] = snapshot_digest(d)[0]
    return _FIXTURE_CACHE[project_name]

class CompletionEngine:
    def __init__(self, source_dir, work_dir, fixes=None, actor="engineer", reviewer="reviewer", trust_mode="library-policy", board=None,
                 budget=None, reservation_id=None, project_id=None, workflow_id=None, repo=None):
        self.source_dir = os.path.abspath(source_dir)
        self.work_dir = os.path.abspath(work_dir)
        self.staging = os.path.join(self.work_dir, "staging")
        self.state_root = os.path.join(self.work_dir, "state")
        self.evidence_dir = os.path.join(self.state_root, "evidence")
        self.actor = actor; self.reviewer = reviewer; self.trust_mode = trust_mode
        self.fixes = fixes or {}
        self.provider = MockProvider(self.fixes)
        self.board = board or TaskBoard(self.state_root)
        self.cp_path = os.path.join(self.work_dir, "checkpoint.json")
        self.budget = budget; self.reservation_id = reservation_id
        self.project_id = project_id; self.workflow_id = workflow_id; self.repo = repo

    def _cp_load(self):
        try: return json.load(open(self.cp_path, encoding="utf-8"))
        except Exception: return {}
    def _cp_save(self, state):
        tmp = self.cp_path + ".tmp"; json.dump(state, open(tmp, "w", encoding="utf-8")); os.replace(tmp, self.cp_path)

    def _staging_path(self, rel):
        try:
            ws = Workspace(self.work_dir, project_id=self.project_id)
            rp = ws.resolve(os.path.join("staging", str(rel)), write=True)
        except WorkspaceDenied as e:
            raise PolicyPathError("refusing to write outside staging: %s (%s)" % (rel, e))
        st = os.path.realpath(self.staging); src = os.path.realpath(self.source_dir)
        if not (rp == st or rp.startswith(st + os.sep)): raise PolicyPathError("refusing to write outside staging: %s" % rel)
        if rp == src or rp.startswith(src + os.sep): raise PolicyPathError("refusing to write to the original project: %s" % rel)
        return rp

    def _check_execution_authority(self, task_id=None):
        """When invoked inside the authoritative workflow, refuse execution unless the Round 21
        reservation is active, bound to this project/task and no emergency stop is active."""
        if self.budget is None:
            return True
        st = self.budget.status()
        if st.get("emergency_stop"):
            raise TaskError("emergency stop active — PCE execution refused")
        if not self.reservation_id:
            raise TaskError("PCE execution requires an active budget reservation")
        bd = self.budget.store.read(self.budget.DOC, {}) or {}
        rr = (bd.get("reservations") or {}).get(self.reservation_id)
        if not rr or rr.get("status") != "reserved":
            raise TaskError("PCE execution refused: reservation is not active/reserved")
        if self.project_id is not None and rr.get("project") != self.project_id:
            raise TaskError("PCE execution refused: reservation project binding mismatch")
        if task_id is not None and rr.get("task") != task_id:
            raise TaskError("PCE execution refused: reservation task binding mismatch")
        return True

    def _ordered_plan(self):
        """Dependency-aware ordering of proposed provider tasks."""
        steps = {}; 
        for k in self.fixes:
            p = self.provider.propose(k)
            if p: steps[k] = p
        ordered = []; seen = set(); blocked = []
        def visit(k, stack=()):
            if k in seen: return
            if k in stack: raise TaskError("dependency cycle in plan: %s" % k)
            for d in steps[k]["depends_on"]:
                if d not in steps:
                    blocked.append({"task": k, "missing_dependency": d}); continue
                visit(d, stack + (k,))
            seen.add(k); ordered.append(k)
        for k in steps: visit(k)
        return [steps[k] for k in ordered], blocked

    def _expected_staging_ok(self, amended=False):
        """Exact executable-content trust: source plus only the approved deterministic amendment plan."""
        import tempfile
        if not os.path.isdir(self.staging): return False
        with tempfile.TemporaryDirectory() as td:
            exp=os.path.join(td,"expected")
            shutil.copytree(self.source_dir,exp,ignore=ignore_protected)
            if amended:
                for k in self.fixes:
                    p=self.provider.propose(k)
                    if not p: continue
                    for ch in p["changes"]:
                        target=os.path.join(exp,ch["file"])
                        if not os.path.isfile(target): return False
                        txt=open(target,encoding="utf-8").read()
                        if ch["find"] not in txt: return False
                        open(target,"w",encoding="utf-8").write(txt.replace(ch["find"],ch["replace"],1))
            return snapshot_digest(exp)[0] == snapshot_digest(self.staging)[0]

    def run(self, project_name="demo", stop_after=None, resume=False, authorised_test_changes=None):
        cp = self._cp_load() if resume else {}
        if cp and cp.get("engine") and cp.get("engine") != ENGINE_VERSION:
            cp = {}  # incompatible checkpoint version: ignore safely (do not trust stale state)
        state = cp or {"engine": ENGINE_VERSION, "name": project_name, "stage": "start", "steps": []}
        orig_digest, orig_files = snapshot_digest(self.source_dir)
        if state.get("source_digest") and state["source_digest"] != orig_digest and state["stage"] not in ("start",):
            raise TaskError("checkpoint source digest does not match the current project snapshot — refusing stale resume")
        os.makedirs(self.work_dir, exist_ok=True); os.makedirs(self.evidence_dir, exist_ok=True)
        def done(stage): state["stage"] = stage; state["steps"].append(stage); self._cp_save(state)
        def halt(stage):
            if stop_after == stage: done(stage); return {"stopped_at": stage, "checkpoint": state}
            return None
        # invalidation check: missing staging or changed staging after review -> invalidate completion
        def _invalidate(reason, rev_tag):
            state.setdefault("verdict", {})["PASS"] = False
            state["completion_error"] = reason
            if state.get("task_id"):
                try: self.board.set_source_revision(state["task_id"], "invalidated:" + rev_tag, "reviewer")
                except TaskError: pass
            self._cp_save(state); return state
        if state.get("reviewed_staging_digest") and not os.path.isdir(self.staging):
            state["staging_missing"] = True
            return _invalidate("reviewed staging directory is missing — verified completion invalidated", "staging-missing")
        if state.get("patch_digest") and state.get("patch_path") and (not os.path.isfile(state["patch_path"]) or "sha256:" + _sha256_file(state["patch_path"]) != state["patch_digest"]):
            state["patch_changed"] = True
            return _invalidate("generated patch was changed or deleted after verification — export readiness invalidated", "patch-changed")
        if state.get("reviewed_staging_digest") and os.path.isdir(self.staging):
            cur = snapshot_digest(self.staging)[0]
            if cur != state["reviewed_staging_digest"]:
                state.setdefault("verdict", {})["PASS"] = False
                state["staging_changed_after_review"] = True
                state["completion_error"] = "staging changed after review — new tests and review required"
                if state.get("task_id"):
                    try: self.board.set_source_revision(state["task_id"], "staging:" + cur, "reviewer")
                    except TaskError: pass
                self._cp_save(state)
                return state
        if state["stage"] == "start":
            if os.path.isdir(self.staging): shutil.rmtree(self.staging)
            ws = Workspace(self.work_dir, project_id=self.project_id)
            ws.prepare_staging(self.source_dir, rel="staging", clean=True)
            done("imported")
        if "project_id" not in state and self.project_id:
            state["project_id"] = self.project_id
        if "workflow_id" not in state and self.workflow_id:
            state["workflow_id"] = self.workflow_id
        if "workspace" not in state:
            state["workspace"] = {"root": self.work_dir, "staging": self.staging,
                                  "source": self.source_dir, "repo": self.repo,
                                  "revision": orig_digest}
        if "source_revision" not in state:
            state["source_revision"] = orig_digest
        if "source_digest" not in state:
            state["source_digest"] = orig_digest; state["source_files"] = orig_files
            req = os.path.join(self.staging, "REQUIREMENTS.md")
            state["requirements_digest"] = "sha256:" + (_sha256_file(req) if os.path.isfile(req) else _sha256_bytes(b""))
            tm = {}
            td = os.path.join(self.staging, "tests")
            if os.path.isdir(td):
                for f in sorted(os.listdir(td)):
                    if f.endswith(".py"): tm["tests/" + f] = _sha256_file(os.path.join(td, f))
            state["tests_manifest"] = tm
            state["tests_manifest_digest"] = "sha256:" + _sha256_bytes(json.dumps(tm, sort_keys=True).encode())
            done("source_digest"); r = halt("source_digest")
            if r: return r
        if "inspection" not in state:
            readme = os.path.join(self.staging, "README.md"); req = os.path.join(self.staging, "REQUIREMENTS.md")
            state["inspection"] = {"README": _rd(readme)[:500] if os.path.isfile(readme) else "",
                "requirements": [l.strip("- ").strip() for l in (_rd(req).splitlines() if os.path.isfile(req) else []) if l.strip().startswith("- ")],
                "agents_md": os.path.isfile(os.path.join(self.staging, "AGENTS.md"))}
            done("inspected")
        # trust gate: content-bound fixture manifest (digest of a freshly generated canonical fixture), not the name alone
        approved_digest = _approved_fixture_digest(project_name) if self.trust_mode in ("library-policy", "synthetic") else None
        actual_digest = snapshot_digest(self.source_dir)[0]
        if not (approved_digest and actual_digest == approved_digest):
            state["blocker"] = ("code execution refused: fixture digest %s does not match the approved canonical manifest for %r (trust_mode=%s)" % (actual_digest, project_name, self.trust_mode)) if approved_digest else ("code execution refused: trust_mode=%s — an isolated worker (no OS isolation on this runtime) is required" % self.trust_mode)
            state.setdefault("verdict", {"PASS": False, "checks": {"execution_refused": False}, "by": self.reviewer})
            state["verdict"]["PASS"] = False
            done("blocked"); return state
        if "tests_before" not in state:
            self._check_execution_authority(state.get("task_id"))
            if not self._expected_staging_ok(False):
                state["blocker"]="unexpected executable staging content before execution"; state["verdict"]={"PASS":False,"checks":{"staging_manifest":False},"by":self.reviewer}; self._cp_save(state); return state
            res = run_tests_inprocess(self.staging); state["tests_before"] = res
            p = os.path.join(self.evidence_dir, "tests-before.txt")
            open(p, "w").write("tests before: total=%d failed=%d errors=%d ok=%s\nfailing: %s\n" % (res["total"], res["failed"], res["errors"], res["ok"], "; ".join(res["names"])))
            state["evidence_before"] = p; done("baseline_tests"); r = halt("baseline_tests")
            if r: return r
        if "task_id" not in state:
            t = self.board.create("Complete %s requirements" % project_name, agent="genesis",
                acceptance=["baseline tests fail before the change", "acceptance tests preserved and non-zero executed", "tests pass after the change", "original project unchanged", "amended staging revision reviewed", "reviewer verdict PASS"],
                client_key="pce:%s:%s:%s" % (self.project_id or project_name, project_name, orig_digest[:16]))
            tid = t["id"]
            if t["status"] == "queued": self.board.start(tid, "genesis")
            state["task_id"] = tid; done("planned")
        self._check_execution_authority(state.get("task_id"))
        plan, blocked = self._ordered_plan()
        state["blocked_tasks"] = blocked
        if "plan" not in state:
            state["plan"] = [{"key": p["task"], "depends_on": p["depends_on"], "files": [c["file"] for c in p["changes"]]} for p in plan]
        if not state.get("applied") and plan:
            applied = []
            for step in plan:
                for ch in step["changes"]:
                    target = self._staging_path(ch["file"]); txt = _rd(target, encoding="utf-8")
                    if ch["find"] not in txt: raise TaskError("anchor not found in %s" % ch["file"])
                    open(target, "w", encoding="utf-8").write(txt.replace(ch["find"], ch["replace"], 1))
                    applied.append({"task": step["task"], "file": ch["file"], "provider": self.provider.name})
            state["applied"] = applied; done("applied"); r = halt("applied")
            if r: return r
        if "tests_after" not in state:
            if not self._expected_staging_ok(True):
                state["blocker"]="amended staging differs from approved deterministic plan"; state["verdict"]={"PASS":False,"checks":{"staging_manifest":False},"by":self.reviewer}; self._cp_save(state); return state
            # A1 test integrity: baseline acceptance-test manifest & names must be preserved
            tm = {}
            td = os.path.join(self.staging, "tests")
            if os.path.isdir(td):
                for f in sorted(os.listdir(td)):
                    if f.endswith(".py"): tm["tests/" + f] = _sha256_file(os.path.join(td, f))
            test_files_changed = [p for p in set(tm) | set(state["tests_manifest"]) if tm.get(p) != state["tests_manifest"].get(p)]
            res = run_tests_inprocess(self.staging); state["tests_after"] = res
            before_names = set(state["tests_before"].get("test_names") or [])
            after_names = set(res.get("test_names") or [])
            state["tests_removed"] = sorted(before_names - after_names)
            state["test_files_changed"] = test_files_changed if not authorised_test_changes else []
            p = os.path.join(self.evidence_dir, "tests-after.txt")
            open(p, "w").write("tests after: total=%d failed=%d errors=%d ok=%s\n" % (res["total"], res["failed"], res["errors"], res["ok"]))
            state["evidence_after"] = p
            state["staging_digest"] = snapshot_digest(self.staging)[0]
            done("tests_after")
        if "verdict" not in state or not state.get("reviewed_staging_digest"):
            cur_digest = snapshot_digest(self.staging)[0]
            if state.get("staging_digest") and cur_digest != state["staging_digest"]:
                state["tests_after"] = run_tests_inprocess(self.staging)
                state["staging_digest"] = snapshot_digest(self.staging)[0]
            checks = {
                "no_blocked_tasks": not blocked,
                "tests_executed_nonzero": (state["tests_before"]["total"] > 0 and state["tests_after"]["total"] > 0),
                "no_skipped_tests": state["tests_after"].get("skipped", 0) == 0 and state["tests_before"].get("skipped", 0) == 0,
                "before_failed": (state["tests_before"]["failed"] + state["tests_before"]["errors"]) > 0 and not state["tests_before"]["ok"],
                "tests_preserved": (not state.get("tests_removed")) and (not state.get("test_files_changed")),
                "after_passed": bool(state["tests_after"]["ok"]),
                "original_unchanged": snapshot_digest(self.source_dir)[0] == state["source_digest"],
                "staging_changed": bool(state.get("applied")),
            }
            state["verdict"] = {"PASS": all(checks.values()), "checks": checks, "by": self.reviewer, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            state["reviewed_staging_digest"] = cur_digest
            state["reviewed_revision"] = "staging:" + cur_digest
            done("reviewed")
        tid = state["task_id"]; ev = [state["evidence_before"], state["evidence_after"]]
        state["completion_error"] = None
        t = self.board.get(tid)
        if state["verdict"]["PASS"]:
            already = (t.get("status") == "verified" and t.get("source_revision") == state["reviewed_revision"]
                       and sorted(e.get("sha256") for e in t.get("evidence") or []) == sorted(_sha256_file(p) for p in ev))
            if already:
                state["idempotent_resume"] = True     # validated result returned; no duplicate submit/verify
            else:
                try:
                    if t.get("status") == "verified":
                        # evidence or revision changed: reopen via set_source_revision first
                        self.board.set_source_revision(tid, state["reviewed_revision"], "genesis")
                    else:
                        self.board.set_source_revision(tid, state["reviewed_revision"], "genesis")
                    cur_t = self.board.get(tid)
                    if cur_t["status"] not in ("awaiting_evidence",):
                        self.board.submit_evidence(tid, ev)
                    else:
                        self.board.submit_evidence(tid, ev)
                    self.board.verify(tid, self.reviewer, ev, source_revision=state["reviewed_revision"])
                    self.board.complete(tid)
                except (TaskError, VerificationError) as e:
                    state["completion_error"] = str(e)
                    if "just changed" in str(e): pass
        else:
            state["completion_error"] = "reviewer verdict FAIL: %s" % {k: v for k, v in state["verdict"]["checks"].items() if not v}
        # post-completion staging integrity
        if os.path.isdir(self.staging) and state.get("reviewed_staging_digest"):
            now = snapshot_digest(self.staging)[0]
            if now != state["reviewed_staging_digest"]:
                state["staging_changed_after_review"] = True
                state["completion_error"] = "staging changed after review — completion invalidated"
                try: self.board.set_source_revision(tid, "staging:" + now, "reviewer")
                except TaskError: pass
        if "patch_path" not in state:
            rels = sorted(set(state["source_files"]) | set(snapshot_digest(self.staging)[1]))
            diffs = []
            for rel in rels:
                a = os.path.join(self.source_dir, rel); b = os.path.join(self.staging, rel)
                at = _rd(a, encoding="utf-8", errors="replace").splitlines(True) if os.path.isfile(a) else []
                bt = _rd(b, encoding="utf-8", errors="replace").splitlines(True) if os.path.isfile(b) else []
                if at != bt: diffs.extend(difflib.unified_diff(at, bt, fromfile="a/" + rel, tofile="b/" + rel))
            pp = os.path.join(self.work_dir, "change.patch"); open(pp, "w", encoding="utf-8").write("".join(diffs))
            state["patch_path"] = pp; state["patch_bytes"] = os.path.getsize(pp)
            state["patch_digest"] = "sha256:" + _sha256_file(pp)
            state["digests"] = {"original_source": state["source_digest"], "requirements": state["requirements_digest"],
                "tests_manifest": state["tests_manifest_digest"], "staging_amended": state.get("staging_digest"),
                "evidence_before": "sha256:" + _sha256_file(state["evidence_before"]),
                "evidence_after": "sha256:" + _sha256_file(state["evidence_after"]),
                "patch": state["patch_digest"]}
            hp = os.path.join(self.work_dir, "HANDOVER.md")
            open(hp, "w", encoding="utf-8").write("# Project Completion Engine %s — handover (%s)\n\n" % (ENGINE_VERSION, project_name)
                + "- Digests: `%s`\n- Reviewer verdict: %s (%s)\n- Applied changes: %s\n- Task: %s (status: %s)\n- Completion error: %s\n- Patch: %s (%d bytes)\n- Idempotent resume: %s\n"
                % (json.dumps(state.get("digests"), indent=None), state["verdict"]["PASS"], state["verdict"]["checks"], state.get("applied"),
                   tid, self.board.get(tid)["status"] if tid else None, state.get("completion_error"), state["patch_path"], state["patch_bytes"], state.get("idempotent_resume", False)))
            state["handover_path"] = hp; state["handover_digest"] = "sha256:" + _sha256_file(hp); done("packaged")
        if "change_proposal" not in state or not os.path.isfile(state.get("change_proposal_path") or ""):
            # Bound evidence manifest (project/workflow/task/revision/agent/attempt).
            ev_manifest = []
            acceptance = []
            try:
                acceptance = list(self.board.get(state["task_id"]).get("acceptance") or [])
            except Exception:
                pass
            for kind, p in (("tests_before", state.get("evidence_before")), ("tests_after", state.get("evidence_after"))):
                if p and os.path.isfile(p):
                    try:
                        rec = _evidence.make_record(p, getattr(self.board.store, "root", self.state_root), project_id=state.get("project_id") or project_name,
                                                    workflow_id=state.get("workflow_id"), task_id=state.get("task_id"),
                                                    agent=self.actor, repo=self.repo, revision=state.get("source_digest"),
                                                    workspace=self.work_dir, attempt=1, acceptance=acceptance, kind=kind)
                        ev_manifest.append(rec)
                    except Exception:
                        pass
            if ev_manifest:
                state["evidence_manifest"] = ev_manifest
            from .changes import build_change_proposal, write_change_proposal, write_completion_report
            try:
                proposal = build_change_proposal(state, self.source_dir, self.staging,
                                                 project_id=state.get("project_id") or project_name,
                                                 workflow_id=state.get("workflow_id"), repo=self.repo,
                                                 acceptance=acceptance)
                cp_path, cp_digest = write_change_proposal(self.work_dir, proposal)
                cr_path, cr_digest = write_completion_report(self.work_dir, proposal)
                state["change_proposal"] = proposal
                state["change_proposal_path"] = cp_path; state["change_proposal_digest"] = cp_digest
                state["completion_report_path"] = cr_path; state["completion_report_digest"] = cr_digest
                self._cp_save(state)
            except Exception as e:
                state["change_proposal_error"] = str(e)
                self._cp_save(state)
        return state


def _rd(p, **k):
    with open(p, **k) as _h:
        return _h.read()
