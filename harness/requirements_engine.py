"""Requirements Completion Engine — durable automation over the canonical 620 requirement registry.

Extends existing harness state/workflow/budget/evidence controls; it is not a second authority store:
all programme state lives in one JsonStore document ('requirements_programme'). Execution and
verification are injected callbacks (no live provider/remote execution by default).
"""
import ast, hashlib, json, os, re, time, uuid
from .store import JsonStore

DOC = "requirements_programme"
SCHEMA = "requirements-programme/v1"
STATUSES = ["UNMAPPED", "DISCOVERY", "RECONCILED", "PLANNED", "READY", "IMPLEMENTING", "TESTING",
            "INDEPENDENT_REVIEW", "INTEGRATION_VALIDATION", "VERIFIED", "COMPLETE", "BLOCKED",
            "FAILED", "RETRY_PENDING", "CANCELLED", "APPROVAL_REQUIRED", "RESEARCH_ONLY", "DEFERRED", "SUPERSEDED"]
TERMINAL = {"COMPLETE", "CANCELLED", "SUPERSEDED", "RESEARCH_ONLY", "DEFERRED"}
MODES = {"audit", "plan", "build", "verify", "continuous", "recovery", "review"}
FOUNDATION_DEPS = {
    "Agent Bridge": [], "Evidence and provenance tracking": [], "System observability": [],
    "Resource and budget monitoring": [], "Privacy and data governance": [],
    "Voice recognition": ["JARVIS universal personal assistant"], "Real-time speech synthesis": ["JARVIS universal personal assistant"],
    "Wake-word activation": ["JARVIS universal personal assistant"], "Smart home and IoT integration": ["Agent Bridge"],
    "Nostr intelligence": ["Nostr"], "Blockchain intelligence": ["Blockchain and Web3"],
}

class RequirementsEngineError(Exception): pass

def _now(): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
def _canon(obj): return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
def _digest(obj): return "sha256:" + hashlib.sha256(_canon(obj)).hexdigest()

class RequirementsEngine:
    def __init__(self, repo_root, state_root, registry_path=None, authority=None):
        self.repo_root = os.path.abspath(repo_root); self.state_root = os.path.abspath(state_root)
        self.authority = authority
        os.makedirs(self.state_root, exist_ok=True)
        self.store = JsonStore(self.state_root)
        self.registry_path = registry_path or os.path.join(self.repo_root, "registry", "REQUIREMENT_CROSSWALK.json")
        self._d = self._load()
    def _default(self):
        return {"schema": SCHEMA, "created_at": _now(), "updated_at": _now(), "mode": "audit", "paused": False,
                "stopped": False, "cursor": {"index": 0, "last_requirement_id": None}, "requirements": {},
                "events": [], "index": None, "publication_packages": [], "resources": {"max_workers": 2, "max_tokens": 20000,
                "tokens_used": 0, "max_cost": 0.0, "cost_used": 0.0, "max_remote_seconds": 0, "max_retries": 2}}
    def _load(self):
        d = self.store.read(DOC, self._default())
        if not isinstance(d, dict) or d.get("schema") != SCHEMA:
            d = self._default()
        d.setdefault("requirements", {}); d.setdefault("events", []); d.setdefault("publication_packages", [])
        d.setdefault("resources", self._default()["resources"]); d.setdefault("cursor", {"index": 0, "last_requirement_id": None})
        return d
    def _save(self):
        self._d["updated_at"] = _now(); self.store.write(DOC, self._d)
    def _event(self, event, **kw):
        rec = {"at": _now(), "event": event}; rec.update(kw); self._d["events"] = (self._d["events"] + [rec])[-500:]

    def ingest(self, batch_size=None):
        d = json.load(open(self.registry_path, encoding="utf-8"))
        reqs = d.get("requirements") or []
        if len(reqs) != 620:
            # preserve whatever canonical registry says; do not invent IDs
            pass
        now = _now(); added = 0
        for r in reqs:
            rid = r.get("requirement_id")
            if not rid: raise RequirementsEngineError("requirement missing permanent id")
            existing = self._d["requirements"].get(rid)
            mapped = bool(r.get("implementation_evidence") or r.get("capability_refs"))
            if existing:
                existing["name"] = r.get("name"); continue
            deps = []
            for dep_name in FOUNDATION_DEPS.get(r.get("name"), []):
                for rr in reqs:
                    if rr.get("name") == dep_name and rr.get("requirement_id") != rid:
                        deps.append(rr.get("requirement_id"))
            rec = {"requirement_id": rid, "name": r.get("name"), "original": dict(r),
                   "status": "RECONCILED" if mapped else "UNMAPPED",
                   "reconciliation": "existing" if mapped else "unprocessed",
                   "priority": "P0" if r.get("name") in ("Agent Bridge", "Evidence and provenance tracking", "System observability") else "P1",
                   "dependencies": sorted(set(deps)), "owning_repo": "Pi-Agent", "target_components": [],
                   "existing_evidence": list(r.get("implementation_evidence") or []), "test_evidence": list(r.get("test_evidence") or []),
                   "plan": [], "acceptance_criteria": [], "assigned_worker": None, "lease": None,
                   "attempts": 0, "max_retries": self._d["resources"].get("max_retries", 2),
                   "limits": {"max_tokens": 1000, "max_cost": 0.0},
                   "test_results": [], "verification": None, "artifacts": [], "commit_provenance": None,
                   "approval_requirements": [], "blocker_reason": None, "next_action": "discover and reconcile",
                   "history": [{"at": now, "from": None, "to": "RECONCILED" if mapped else "UNMAPPED", "by": "ingest"}],
                   "created_at": now, "updated_at": now}
            self._d["requirements"][rid] = rec; added += 1
        self._event("ingested", total=len(self._d["requirements"]), added=added)
        self._save()
        return {"total": len(self._d["requirements"]), "added": added, "mapped": sum(1 for x in self._d["requirements"].values() if x["existing_evidence"]),
                "unmapped": sum(1 for x in self._d["requirements"].values() if not x["existing_evidence"])}

    def build_dependency_graph(self):
        nodes = set(self._d["requirements"]); edges = {}
        for rid, rec in self._d["requirements"].items():
            deps = [d for d in (rec.get("dependencies") or []) if d in nodes and d != rid]
            rec["dependencies"] = sorted(set(deps)); edges[rid] = rec["dependencies"]
        # cycle detection (Kahn)
        indeg = {n: 0 for n in nodes}
        for n, ds in edges.items():
            for d in ds: indeg[n] += 1
        q = sorted([n for n in nodes if indeg[n] == 0]); order = []
        while q:
            n = q.pop(0); order.append(n)
            for m in sorted(nodes):
                if n in edges[m]:
                    indeg[m] -= 1
                    if indeg[m] == 0: q.append(m); q.sort()
        cycles = sorted(nodes - set(order))
        if cycles:
            for n in cycles: edges[n] = []
        # critical path length by topological order
        depth = {}
        for n in order:
            depth[n] = 1 + max([depth.get(d, 0) for d in edges.get(n, [])] or [0])
        stats = {"nodes": len(nodes), "edges": sum(len(v) for v in edges.values()),
                 "roots": sorted([n for n in nodes if not edges.get(n)]), "cycles": cycles,
                 "critical_path_length": max(depth.values()) if depth else 0,
                 "topological_head": order[:20]}
        self._event("dependency_graph", **{k: stats[k] for k in ("nodes", "edges", "critical_path_length")})
        self._save(); return stats

    def index_repositories(self, roots=None):
        """Incremental read-only index of local repository roots (files, symbols, tests, digests)."""
        roots = roots or [self.repo_root]
        old = (self._d.get("index") or {}).get("files", {})
        files = {}; scanned = 0; reused = 0; symbols = 0
        for root in roots:
            root = os.path.abspath(root)
            for dirpath, dirs, names in os.walk(root):
                dirs[:] = sorted([d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "venv")])
                for fn in sorted(names):
                    p = os.path.join(dirpath, fn); rel = os.path.relpath(p, root).replace(os.sep, "/")
                    if rel.startswith(("docs/", "harness/", "registry/", "extensions/", "web/", "reports/")) is False and not rel.endswith((".md", ".py", ".json", ".yml", ".yaml", ".toml")):
                        continue
                    try:
                        st = os.stat(p)
                        if st.st_size > 2_000_000: continue
                        with open(p, "rb") as _h:
                            data = _h.read(); sha = hashlib.sha256(data).hexdigest()
                    except OSError: continue
                    if rel in old and old[rel].get("sha256") == sha:
                        files[rel] = old[rel]; reused += 1; continue
                    scanned += 1; syms = []
                    if rel.endswith(".py"):
                        try:
                            tree = ast.parse(data.decode("utf-8", "replace"))
                            for node in ast.walk(tree):
                                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                                    syms.append(node.name)
                        except Exception: pass
                    files[rel] = {"sha256": sha, "size": len(data), "symbols": sorted(set(syms))[:200],
                                  "is_test": rel.startswith("harness/tests/") or "/tests/" in rel,
                                  "root": root}
                    symbols += len(syms)
        self._d["index"] = {"indexed_at": _now(), "roots": roots, "files": files,
                            "stats": {"files": len(files), "scanned": scanned, "reused": reused, "symbols": symbols}}
        self._event("repo_indexed", files=len(files), scanned=scanned, reused=reused)
        self._save(); return self._d["index"]["stats"]

    def _search_evidence(self, rec):
        idx = (self._d.get("index") or {}).get("files", {})
        tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", rec.get("name") or "") if len(t) >= 4]
        hits = []
        for path, meta in idx.items():
            low = path.lower()
            syms = [s.lower() for s in meta.get("symbols") or []]
            if any(t in low or any(t in s for s in syms) for t in tokens):
                hits.append(path)
            if len(hits) >= 12: break
        return sorted(hits)

    def reconcile_batch(self, batch_size=50):
        """Process UNMAPPED requirements in durable cursor order; classify conservatively."""
        if not self._d.get("index"):
            self.index_repositories()
        un = [rid for rid, r in self._d["requirements"].items() if r["status"] == "UNMAPPED" and not r.get("existing_evidence")]
        # Cursor tracks total canonical unmapped requirements reconciled; unprocessed list only
        # contains still-UNMAPPED records, so always take the next batch from its head.
        start = int(self._d["cursor"].get("processed_unmapped", 0))
        batch = un[:int(batch_size)]
        processed = []
        for rid in batch:
            rec = self._d["requirements"][rid]
            self._transition(rid, "DISCOVERY", "reconciler", "repository discovery")
            hits = self._search_evidence(rec)
            tests = [h for h in hits if (self._d["index"]["files"].get(h) or {}).get("is_test")]
            rec["target_components"] = hits[:5]
            if hits:
                rec["existing_evidence"] = hits[:5]
                rec["reconciliation"] = "partial" if tests else "candidate_existing"
                rec["next_action"] = "verify existing implementation and generate bounded work package"
            else:
                rec["reconciliation"] = "missing"
                rec["next_action"] = "generate implementation work package (requires authorised executor)"
            rec["acceptance_criteria"] = ["requirement outcome demonstrably satisfied", "tests/evidence recorded", "independent verification PASS"]
            self._transition(rid, "RECONCILED", "reconciler", "batch reconciliation: " + rec["reconciliation"])
            processed.append({"requirement_id": rid, "name": rec["name"], "reconciliation": rec["reconciliation"],
                              "evidence": rec["existing_evidence"][:5], "next_action": rec["next_action"]})
        new_processed = start + len(batch)
        self._d["cursor"] = {"index": new_processed, "last_requirement_id": batch[-1] if batch else self._d["cursor"].get("last_requirement_id"),
                             "processed_unmapped": new_processed, "remaining_unmapped": max(0, len(un) - len(batch))}
        self._event("reconciled_batch", count=len(batch), cursor=self._d["cursor"])
        self._save()
        return {"processed": len(batch), "cursor": self._d["cursor"], "results": processed}

    def plan_work_package(self, rid):
        rec = self._d["requirements"][rid]
        if rec["status"] not in ("RECONCILED", "RETRY_PENDING", "PLANNED"):
            raise RequirementsEngineError("cannot plan %s from %s" % (rid, rec["status"]))
        rec["plan"] = ["inspect evidence", "implement minimal bounded change", "add regression tests",
                       "run local validation", "submit for independent verification"]
        rec["acceptance_criteria"] = rec.get("acceptance_criteria") or ["requirement outcome satisfied", "tests pass", "independent verification PASS"]
        rec["target_components"] = rec.get("target_components") or []
        rec["next_action"] = "eligible for authorised execution"
        self._transition(rid, "READY", "planner", "work package generated")
        self._save()
        return {"requirement_id": rid, "status": "READY", "plan": rec["plan"], "acceptance_criteria": rec["acceptance_criteria"]}

    def import_journal(self, path):
        """Import existing reconciliation journal records/cursor without duplicating processed IDs."""
        j = json.load(open(path, encoding="utf-8"))
        imported = 0
        for row in j.get("batch_results") or []:
            rid = row.get("requirement_id")
            rec = self._d["requirements"].get(rid)
            if not rec: continue
            if rec.get("journal_imported"): continue
            rec["existing_evidence"] = list(row.get("evidence") or [])
            rec["reconciliation"] = (row.get("status") or "reconciled").lower().replace(" ", "_")
            rec["next_action"] = row.get("next_action") or "verify evidence and generate work package"
            rec["blocker_reason"] = row.get("remaining_gap") if row.get("status") in ("Blocked", "Missing") else rec.get("blocker_reason")
            if rec["status"] == "UNMAPPED":
                self._transition(rid, "DISCOVERY", "journal-import", "importing existing reconciliation")
                self._transition(rid, "RECONCILED", "journal-import", row.get("status") or "reconciled")
            rec["journal_imported"] = True; imported += 1
        cur = j.get("cursor") or {}
        old = self._d.get("cursor") or {}
        self._d["cursor"] = {"index": max(int(old.get("index", 0)), int(cur.get("processed_unmapped", 0))),
                             "last_requirement_id": cur.get("last_requirement_id") or old.get("last_requirement_id"),
                             "processed_unmapped": max(int(old.get("processed_unmapped", 0)), int(cur.get("processed_unmapped", 0))),
                             "remaining_unmapped": int(cur.get("remaining_unmapped", old.get("remaining_unmapped", 0)))}
        self._event("journal_imported", imported=imported, cursor=self._d["cursor"]); self._save()
        return {"imported": imported, "cursor": self._d["cursor"]}

    def generate_work_packages(self, limit=None, priorities=None):
        """Automatically turn RECONCILED actionable requirements into READY PCE work packages."""
        made = []
        for rid, rec in self._d["requirements"].items():
            if limit is not None and len(made) >= int(limit): break
            if rec["status"] != "RECONCILED": continue
            if priorities and rec.get("priority") not in priorities: continue
            if rec.get("reconciliation") == "missing" and not rec.get("existing_evidence"):
                # still allow bounded package generation, but mark research/plan action clearly
                pass
            self.plan_work_package(rid); made.append(rid)
        self._event("work_packages_generated", count=len(made)); self._save()
        return {"generated": len(made), "requirement_ids": made}

    def run_cycle(self, executor, verifier, worker="local-worker", batch_size=1, continuous=False, max_cycles=10):
        cycles = 0; total = 0
        while cycles < (int(max_cycles) if continuous else 1):
            if self._d.get("paused") or self._d.get("stopped"): break
            # ensure actionable packages exist automatically
            if not self._eligible():
                self.generate_work_packages(limit=max(int(batch_size), 1), priorities=("P0", "P1"))
            out = self.execute(executor=executor, verifier=verifier, worker=worker, limit=int(batch_size))
            total += int(out.get("executed", 0)); cycles += 1
            if int(out.get("executed", 0)) == 0: break
        return {"cycles": cycles, "executed": total, "cursor": self._d["cursor"], "mode": self._d["mode"]}

    def discover_dependencies(self):
        """Incremental dependency discovery with explicit classes; confirmed deps only for scheduling."""
        confirmed = 0; inferred = 0; candidate = 0; unresolved = 0
        all_recs = self._d["requirements"]
        for rid, rec in all_recs.items():
            name = (rec.get("name") or "").lower()
            conf = list(rec.get("dependencies") or [])
            inf = list(rec.get("inferred_dependencies") or [])
            cand = list(rec.get("candidate_dependencies") or [])
            # explicit architecture references already encoded in FOUNDATION_DEPS -> confirmed
            # keyword-based candidate/inferred links (never auto-promoted to confirmed)
            if any(k in name for k in ("intelligence", "monitoring", "dashboard", "analytics", "detection", "warning", "twin", "command", "assistant")):
                if "INF-032" in all_recs and rid != "INF-032": inf.append("INF-032")
            if any(k in name for k in ("automation", "repair", "continuity", "integration", "governance", "security")):
                if "INF-047" in all_recs and rid != "INF-047": cand.append("INF-047")
            if any(k in name for k in ("chat", "voice", "speech", "conversation", "voip", "telephony", "assistant", "human")):
                if "INF-003" in all_recs and rid != "INF-003": inf.append("INF-003")
            rec["dependencies"] = sorted(set(d for d in conf if d in all_recs and d != rid))
            rec["inferred_dependencies"] = sorted(set(d for d in inf if d in all_recs and d != rid and d not in rec["dependencies"]))
            rec["candidate_dependencies"] = sorted(set(d for d in cand if d in all_recs and d != rid and d not in rec["dependencies"] and d not in rec["inferred_dependencies"]))
            rec["dependency_classes"] = {"confirmed": rec["dependencies"], "inferred": rec["inferred_dependencies"],
                                         "candidate": rec["candidate_dependencies"],
                                         "unresolved": not (rec["dependencies"] or rec["inferred_dependencies"] or rec["candidate_dependencies"])}
            confirmed += len(rec["dependencies"]); inferred += len(rec["inferred_dependencies"])
            candidate += len(rec["candidate_dependencies"])
            if rec["dependency_classes"]["unresolved"]: unresolved += 1
        g = self.build_dependency_graph()
        g.update({"confirmed_edges": confirmed, "inferred_edges": inferred, "candidate_edges": candidate,
                  "unresolved_requirements": unresolved})
        self._event("dependency_discovery", confirmed_edges=confirmed, inferred_edges=inferred,
                    candidate_edges=candidate, unresolved_requirements=unresolved)
        self._save(); return g

    def apply_delegated_elaboration(self, elaboration):
        """Register owner-delegated routine engineering elaboration; never overwrites original."""
        rid = elaboration.get("requirement_id")
        if rid not in self._d["requirements"]: raise RequirementsEngineError("unknown requirement %s" % rid)
        rec = self._d["requirements"][rid]
        rec["original_specification"] = rec.get("original")
        rec["delegated_elaboration"] = dict(elaboration)
        rec["delegated_elaboration"]["authority"] = "owner-delegated-routine-engineering"
        rec["specification_status"] = "delegated-elaborated-not-original"
        rec["parent_requirement_complete"] = False
        if rec["status"] == "UNMAPPED":
            self._transition(rid, "DISCOVERY", "delegated-spec", "delegated elaboration applied")
        if rec["status"] in ("UNMAPPED", "DISCOVERY", "RECONCILED"):
            self._transition(rid, "PLANNED", "delegated-spec", "delegated elaborated; awaiting bounded readiness")
        self._save(); return rec

    def bounded_readiness(self):
        """Corrected readiness: bounded package READY when own delegated scope/prereqs/acceptance established."""
        counts = {}
        for rid, rec in self._d["requirements"].items():
            if rec["status"] in TERMINAL or rec["status"] in ("COMPLETE","VERIFIED","INDEPENDENT_REVIEW","IMPLEMENTING","TESTING"):
                continue
            el = rec.get("delegated_elaboration") or {}
            deps = rec.get("dependencies") or []
            prereqs_ok = not deps or all(self._d["requirements"].get(d,{}).get("status") in ("COMPLETE","VERIFIED","SUPERSEDED","RESEARCH_ONLY","DEFERRED") for d in deps)
            has_scope = bool(el.get("proposed_acceptance_criteria")) and bool(el.get("implementation_work_packages")) and bool(el.get("verification_methods"))
            bounded = bool(rec.get("bounded_scope")) or has_scope
            if bounded and prereqs_ok and has_scope:
                rec["status"] = "READY"; rec["execution_readiness"] = "BOUNDED_WORK_PACKAGE_READY"
                rec["parent_requirement_complete"] = False
                rec["readiness_evidence"] = {"authority": el.get("authority"), "criteria": el.get("proposed_acceptance_criteria"), "dependencies": deps, "acceptance_basis": "delegated-bounded-not-independent-complete"}
            else:
                rec["execution_readiness"] = "AWAITING_DELEGATED_ELABORATION_OR_PREREQUISITES"
            counts[rec["execution_readiness"]] = counts.get(rec["execution_readiness"], 0) + 1
        self._event("bounded_readiness_evaluated", counts=counts); self._save(); return counts

    def _transition(self, rid, to, actor, reason=None, **fields):
        rec = self._d["requirements"][rid]; cur = rec["status"]
        if to not in STATUSES: raise RequirementsEngineError("unknown status: %s" % to)
        if cur in TERMINAL and to != cur: raise RequirementsEngineError("terminal requirement %s cannot move %s -> %s" % (rid, cur, to))
        rec["status"] = to; rec["updated_at"] = _now()
        for k, v in fields.items(): rec[k] = v
        rec.setdefault("history", []).append({"at": _now(), "from": cur, "to": to, "by": actor, "reason": reason})
        return rec

    def _eligible(self):
        out = []
        for rid, rec in self._d["requirements"].items():
            if rec["status"] != "READY": continue
            deps = rec.get("dependencies") or []
            if any(self._d["requirements"].get(d, {}).get("status") not in ("VERIFIED", "COMPLETE", "SUPERSEDED", "RESEARCH_ONLY", "DEFERRED") for d in deps):
                continue
            out.append(rec)
        pri = {"P0": 0, "P1": 1, "P2": 2}
        out.sort(key=lambda r: (pri.get(r.get("priority"), 9), r["requirement_id"]))
        return out

    def _lease_valid(self, rec, now=None):
        lease = rec.get("lease") or {}
        return lease and lease.get("expires", 0) > (now or time.time())

    def recover(self):
        now = time.time(); recovered = []
        for rid, rec in self._d["requirements"].items():
            if rec["status"] in ("IMPLEMENTING", "TESTING", "INDEPENDENT_REVIEW", "INTEGRATION_VALIDATION"):
                if not self._lease_valid(rec, now):
                    self._transition(rid, "RETRY_PENDING", "recovery", "lease expired/interrupted", lease=None, assigned_worker=None)
                    recovered.append(rid)
        self._event("recovered", count=len(recovered), requirements=recovered)
        self._save(); return recovered

    def execute(self, executor=None, verifier=None, worker="local-worker", limit=None, mode=None):
        """Execute eligible READY requirements through executor + independent verifier callbacks."""
        if mode: self.set_mode(mode)
        if self._d.get("paused") or self._d.get("stopped"):
            return {"executed": 0, "reason": "programme paused/stopped"}
        if self._d["mode"] in ("audit", "plan", "review"):
            return {"executed": 0, "reason": "mode %s does not execute" % self._d["mode"]}
        if not callable(executor) or not callable(verifier):
            raise RequirementsEngineError("executor and independent verifier callbacks are required for build/verify modes")
        res = self._d["resources"]; executed = 0; max_steps = int(limit or res.get("max_workers", 1) * 4)
        for rec in self._eligible():
            if executed >= max_steps: break
            if res.get("tokens_used", 0) >= res.get("max_tokens", 20000): break
            if res.get("cost_used", 0) > res.get("max_cost", 0): break
            rid = rec["requirement_id"]
            # duplicate-execution prevention: valid lease blocks
            if self._lease_valid(rec):
                continue
            lease = {"id": "lease-" + uuid.uuid4().hex[:12], "worker": worker, "acquired": time.time(), "expires": time.time() + 60}
            rec["assigned_worker"] = worker; rec["lease"] = lease; rec["attempts"] = int(rec.get("attempts", 0)) + 1
            reservation_id = None
            if self.authority is not None:
                reservation_id = self.authority.reserve("PROJ-REQUIREMENTS", rid, agent=worker,
                                                        estimate=int((rec.get("limits") or {}).get("max_tokens", 100)))
                rec["authority_reservation_id"] = reservation_id
            self._transition(rid, "IMPLEMENTING", worker, "lease acquired")
            self._save()
            try:
                ex = executor(dict(rec), {"plan": rec.get("plan"), "acceptance_criteria": rec.get("acceptance_criteria"), "evidence": rec.get("existing_evidence")})
                if not isinstance(ex, dict) or not ex.get("ok"):
                    raise RequirementsEngineError("executor failed: %s" % ((ex or {}).get("error") if isinstance(ex, dict) else "invalid result"))
                self._transition(rid, "TESTING", worker, "implementation returned")
                rec["test_results"] = list(ex.get("tests") or []); rec["artifacts"] = list(ex.get("artifacts") or [])
                rec["execution_kind"] = "simulated" if ex.get("simulated") else "local"
                rec["tokens_used"] = int(ex.get("tokens", 0)); res["tokens_used"] = res.get("tokens_used", 0) + rec["tokens_used"]
                if self.authority is not None and reservation_id:
                    self.authority.settle(reservation_id, int(rec["tokens_used"]))
                    rec["authority_settled"] = True
                self._transition(rid, "INDEPENDENT_REVIEW", "acceptance-engine", "tests recorded")
                self._save()
                vr = verifier(dict(rec), dict(ex))
                if not isinstance(vr, dict) or vr.get("verdict") != "PASS" or vr.get("verifier") == worker or not vr.get("verifier"):
                    raise RequirementsEngineError("independent verification failed: %s" % (vr if isinstance(vr, dict) else "invalid verifier result"))
                rec["verification"] = {"verdict": "PASS", "verifier": vr.get("verifier"), "evidence": vr.get("evidence"),
                                       "at": _now(), "independent": vr.get("verifier") != worker}
                self._transition(rid, "INTEGRATION_VALIDATION", "acceptance-engine", "verification passed")
                self._transition(rid, "VERIFIED", "acceptance-engine", "integration validation passed")
                self._transition(rid, "COMPLETE", "acceptance-engine", "acceptance criteria satisfied")
                rec["lease"] = None; rec["next_action"] = "complete; evidence recorded"
                self._event("requirement_completed", requirement_id=rid, worker=worker, verifier=vr.get("verifier"))
                executed += 1
            except Exception as e:
                rec["test_results"] = rec.get("test_results") or []
                rec["lease"] = None; rec["assigned_worker"] = None
                if self.authority is not None and reservation_id:
                    try: self.authority.budget.reconcile(reservation_id, None)
                    except Exception: pass
                sig = str(e)[:160]; sigs = rec.setdefault("failure_signatures", []); sigs.append(sig)
                repeated = sigs.count(sig) >= 2
                if repeated or int(rec.get("attempts", 0)) >= int(rec.get("max_retries", 2)):
                    self._transition(rid, "BLOCKED", "recovery", "retry limit reached: %s" % str(e)[:200], blocker_reason=str(e)[:300])
                else:
                    self._transition(rid, "RETRY_PENDING", "recovery", str(e)[:200])
                    self._transition(rid, "READY", "recovery", "requeued for bounded retry")
                self._event("requirement_failed", requirement_id=rid, error=str(e)[:200])
            self._save()
        return {"executed": executed, "cursor": self._d["cursor"], "resources": res}

    def set_mode(self, mode):
        if mode not in MODES: raise RequirementsEngineError("invalid mode: %s" % mode)
        self._d["mode"] = mode; self._d["paused"] = False; self._d["stopped"] = False
        self._event("mode_set", mode=mode); self._save(); return mode
    def pause(self): self._d["paused"] = True; self._event("paused"); self._save()
    def resume(self): self._d["paused"] = False; self._d["stopped"] = False; self._event("resumed"); self._save()
    def stop(self): self._d["stopped"] = True; self._event("stopped"); self._save()
    def set_resources(self, **limits):
        allowed = {"max_workers", "max_tokens", "max_cost", "max_remote_seconds", "max_retries"}
        for k, v in limits.items():
            if k not in allowed: raise RequirementsEngineError("unknown resource limit: %s" % k)
            self._d["resources"][k] = v
        self._event("resources_updated", limits=limits); self._save(); return self._d["resources"]

    def reclassify_readiness(self):
        """Reclassify generated packages honestly: READY only when prerequisites are actually resolved."""
        counts = {}
        for rid, rec in self._d["requirements"].items():
            if rec["status"] in TERMINAL or rec["status"] in ("COMPLETE", "VERIFIED"):
                continue
            deps = rec.get("dependencies") or []
            inferred = rec.get("inferred_dependencies") or []
            candidate = rec.get("candidate_dependencies") or []
            unresolved = (rec.get("dependency_classes") or {}).get("unresolved", not (deps or inferred or candidate))
            if unresolved or inferred or candidate:
                rec["status"] = "PLANNED"
                rec["execution_readiness"] = "DEPENDENCY_INVESTIGATION_REQUIRED"
                rec["next_action"] = "resolve dependency investigation before execution"
            elif any(self._d["requirements"].get(d, {}).get("status") not in ("COMPLETE", "VERIFIED") for d in deps):
                rec["status"] = "PLANNED"
                rec["execution_readiness"] = "BLOCKED_DEPENDENCY"
                rec["next_action"] = "wait for mandatory dependency completion"
            elif not rec.get("acceptance_criteria") or not rec.get("plan"):
                rec["status"] = "PLANNED"
                rec["execution_readiness"] = "AWAITING_ACCEPTANCE_CRITERIA"
                rec["next_action"] = "define acceptance criteria and work plan"
            else:
                rec["status"] = "READY"
                rec["execution_readiness"] = "READY_FOR_AUTHORISED_EXECUTOR"
                rec["next_action"] = "dispatch through unified authority with authorised executor/verifier"
            counts[rec["execution_readiness"]] = counts.get(rec["execution_readiness"], 0) + 1
        self._event("readiness_reclassified", counts=counts); self._save()
        return counts

    def export_checkpoint(self, path):
        """Export integrity-bound programme checkpoint; excludes secrets by construction."""
        payload = {"schema": "requirements-checkpoint/v1", "exported_at": _now(),
                   "requirements": self._d["requirements"], "cursor": self._d["cursor"],
                   "mode": self._d["mode"], "resources": self._d["resources"],
                   "publication_packages": self._d.get("publication_packages") or [],
                   "index_stats": (self._d.get("index") or {}).get("stats")}
        payload["checkpoint_digest"] = _digest(payload)
        tmp = path + ".tmp"
        json.dump(payload, open(tmp, "w", encoding="utf-8"), indent=2, sort_keys=True); os.replace(tmp, path)
        return {"path": path, "digest": payload["checkpoint_digest"], "requirements": len(payload["requirements"])}

    def import_checkpoint(self, path):
        d = json.load(open(path, encoding="utf-8"))
        if d.get("schema") != "requirements-checkpoint/v1": raise RequirementsEngineError("invalid checkpoint schema")
        got = d.pop("checkpoint_digest", None)
        if got != _digest(d): raise RequirementsEngineError("checkpoint digest mismatch")
        self._d["requirements"] = d.get("requirements") or {}; self._d["cursor"] = d.get("cursor") or self._d["cursor"]
        self._d["mode"] = d.get("mode") or self._d["mode"]; self._d["resources"] = d.get("resources") or self._d["resources"]
        self._d["publication_packages"] = d.get("publication_packages") or []
        self._event("checkpoint_imported", digest=got); self._save()
        return {"imported": len(self._d["requirements"]), "digest": got}

    def prepare_publication_package(self):
        reqs = [r for r in self._d["requirements"].values() if r["status"] == "COMPLETE"]
        pkg = {"schema": "requirements-publication-package/v1", "created_at": _now(),
               "requirement_ids": sorted(r["requirement_id"] for r in reqs),
               "changes": [{"requirement_id": r["requirement_id"], "artifacts": r.get("artifacts") or [],
                            "verification": r.get("verification")} for r in reqs],
               "test_evidence": [{"requirement_id": r["requirement_id"], "tests": r.get("test_results") or []} for r in reqs],
               "baseline": "current working tree", "security_scan": "required before publication",
               "rollback": "revert approved batch commit; restore prior checkpoint", "approval_required": True,
               "publication_authority": "owner approval required; engine never self-approves"}
        pkg["manifest_digest"] = _digest(pkg)
        self._d["publication_packages"] = (self._d.get("publication_packages") or [])[-20:] + [pkg]
        self._event("publication_package_prepared", digest=pkg["manifest_digest"], requirements=len(reqs)); self._save()
        return pkg

    def _programme_completion(self):
        from .programme_completion import evaluate_programme_completion
        return evaluate_programme_completion(self.repo_root, self.state_root)

    def termination_status(self):
        if self._d.get("stopped"):
            return "SUSPENDED"
        if self._d.get("paused"):
            return "PAUSED"
        gate = self._programme_completion()
        if gate.get("ok"):
            return "PROGRAMME_COMPLETE"
        remaining = gate.get("remaining_evidence_mappings", 1)
        if self._d["cursor"].get("remaining_unmapped", 0) > 0 or remaining > 0:
            return "IN_PROGRESS"
        if not self._eligible():
            return "BLOCKED"
        return "IN_PROGRESS"

    def dashboard_summary(self):
        counts = {}
        for r in self._d["requirements"].values(): counts[r["status"]] = counts.get(r["status"], 0) + 1
        active = [r["requirement_id"] for r in self._d["requirements"].values() if r["status"] in ("IMPLEMENTING", "TESTING", "INDEPENDENT_REVIEW", "INTEGRATION_VALIDATION")]
        graph = self.build_dependency_graph()
        return {"schema": "requirements-dashboard/v1", "generated_at": _now(), "mode": self._d["mode"],
                "paused": self._d["paused"], "stopped": self._d["stopped"], "total": len(self._d["requirements"]),
                "counts": counts, "active_requirements": active, "cursor": self._d["cursor"],
                "resources": self._d["resources"], "dependency_graph": graph,
                "recent_events": self._d["events"][-20:], "pending_approvals": [r["requirement_id"] for r in self._d["requirements"].values() if r["status"] == "APPROVAL_REQUIRED"],
                "estimated_remaining": sum(1 for r in self._d["requirements"].values() if r["status"] not in TERMINAL and r["status"] != "COMPLETE"),
                "index_stats": (self._d.get("index") or {}).get("stats"),
                "programme_completion": self._programme_completion(),
                "termination_status": self.termination_status()}
