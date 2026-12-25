"""Round 13 (Phase 1 batch) — structural registry/state schema validation (stdlib only, no PyYAML).
Fails closed on missing/invalid records and duplicate permanent IDs. This validates SHAPE and
uniqueness, not truth of claims; evidence checks live in harness/crosswalk.py."""
import json, os, re, sys

CAP_RE = re.compile(r"CAP-[A-Z]+-\d{4}")
INF_RE = re.compile(r"INF-\d{3,4}")
PAT_RE = re.compile(r"PAT-\d{3,4}")

def _yaml_ids(text, key):
    return re.findall(r"^\s*- %s:\s*\"?([A-Z]+-[A-Z0-9]+-\d+|[A-Z]+-\d+)\"?" % re.escape(key), text, re.M)

def validate_registries(root):
    errs = []
    try:
        inf = open(os.path.join(root, "registry", "INFRASTRUCTURE.yaml"), encoding="utf-8").read()
    except OSError as e:
        return ["INFRASTRUCTURE.yaml unreadable: %s" % e.__class__.__name__]
    ids = _yaml_ids(inf, "id")
    if len(ids) != len(set(ids)): errs.append("duplicate INF ids in INFRASTRUCTURE.yaml")
        # expected count is declared inside the file; compare if present
    m = re.search(r"^total_proposed_ids:\s*(\d+)", inf, re.M)
    if m and int(m.group(1)) != len(ids): errs.append("INF count %d does not match total_proposed_ids %s" % (len(ids), m.group(1)))
    if not ids: errs.append("no INF records parsed")
    try:
        cap = open(os.path.join(root, "registry", "CAPABILITIES.yaml"), encoding="utf-8").read()
    except OSError as e:
        return errs + ["CAPABILITIES.yaml unreadable: %s" % e.__class__.__name__]
    cids = _yaml_ids(cap, "capability_id")
    if len(cids) != len(set(cids)): errs.append("duplicate CAP ids in CAPABILITIES.yaml")
    if not cids: errs.append("no CAP records parsed")
    for c in cids:
        if not CAP_RE.fullmatch(c): errs.append("malformed capability id: %s" % c)
    # every CAP record must have a name and a status field
    blocks = re.split(r"^\s*- capability_id:", cap, flags=re.M)[1:]
    for b in blocks:
        if not re.search(r"^\s+name:", b, re.M): errs.append("CAP record missing name: %s" % b.splitlines()[0].strip())
        if not re.search(r"^\s+status:", b, re.M): errs.append("CAP record missing status: %s" % b.splitlines()[0].strip())
    try:
        pat = open(os.path.join(root, "registry", "PATENTS.yaml"), encoding="utf-8").read()
        pids = re.findall(r"^\s*- id:\s*\"?(PAT-\d+)\"?", pat, re.M)
        if len(pids) != len(set(pids)): errs.append("duplicate PAT ids in PATENTS.yaml")
    except OSError:
        errs.append("PATENTS.yaml unreadable")
    return errs

def validate_json_object(kind, obj, root=None):
    errs = []
    def need(cond, msg):
        if not cond: errs.append(msg)
    if kind == "crosswalk":
        need(isinstance(obj, dict) and obj.get("schema") == "requirement-crosswalk/v1", "crosswalk schema mismatch")
        reqs = obj.get("requirements") if isinstance(obj, dict) else None
        need(isinstance(reqs, list), "crosswalk requirements must be a list")
        if isinstance(reqs, list):
            ids = [r.get("requirement_id") for r in reqs if isinstance(r, dict)]
            need(len(ids) == len(set(ids)), "duplicate requirement ids in crosswalk")
            need(all(re.fullmatch(r"INF-\d{3,4}", str(i)) for i in ids), "malformed requirement id in crosswalk")
            for r in reqs:
                if not isinstance(r, dict): errs.append("crosswalk row is not an object"); continue
                for f in ("requirement_id", "registry_status", "integration_status", "independent_verification"):
                    if f not in r: errs.append("crosswalk row missing %s: %s" % (f, r.get("requirement_id")))
    elif kind == "backlog":
        need(isinstance(obj, dict) and obj.get("schema") == "pi-agent-backlog/v1", "backlog schema mismatch")
        ts = obj.get("tasks") if isinstance(obj, dict) else None
        need(isinstance(ts, list) and len(ts) > 0, "backlog tasks missing")
        if isinstance(ts, list):
            ids = [t.get("task_id") for t in ts if isinstance(t, dict)]
            need(len(ids) == len(set(ids)), "duplicate backlog task ids")
            for t in ts:
                need(isinstance(t, dict) and t.get("project_id", "").startswith("PROJ-"), "backlog task bad project id")
                need(t.get("owner_approval") in ("pending", "approved"), "backlog task bad owner_approval")
                need(isinstance(t.get("acceptance"), list) and t.get("acceptance"), "backlog task missing acceptance: %s" % t.get("task_id"))
    elif kind == "projects":
        need(isinstance(obj, dict) and obj.get("schema") == "projects/v1", "projects schema mismatch")
        ps = obj.get("projects") if isinstance(obj, dict) else None
        need(isinstance(ps, dict), "projects container must be an object")
        if isinstance(ps, dict):
            for pid, p in ps.items():
                need(isinstance(p, dict) and p.get("id") == pid and str(pid).startswith("PROJ-"), "bad project record: %s" % pid)
                if isinstance(p, dict):
                    need("status" in p and "verification_level" in p and "tasks" in p, "project record missing required fields: %s" % pid)
                    if p.get("pending_verification"):
                        need(p.get("repo") in (None, "", p.get("repo")) and p.get("access_mode") == "pending-verification",
                             "pending-verification project must not claim an access mode: %s" % pid)
    elif kind == "budgets":
        need(isinstance(obj, dict) and obj.get("schema") == "budgets/v1", "budgets schema mismatch")
        if isinstance(obj, dict):
            need(isinstance(obj.get("limits"), dict) and isinstance(obj.get("usage"), dict), "budgets limits/usage missing")
            for k in ("global", "max_concurrent"):
                need(isinstance(obj.get("limits", {}).get(k), int) and obj["limits"][k] >= 0, "budget limit invalid: %s" % k)
            reservations = obj.get("reservations") or {}
            used = sum(r.get("charged", 0) for r in reservations.values() if isinstance(r, dict) and r.get("status") != "reserved")
            need(isinstance(obj.get("usage", {}).get("global"), int), "budget global usage invalid")
            need(obj.get("usage", {}).get("global", 0) >= 0, "negative budget usage")
            # charged reservations must be reflected in global usage
            need(obj.get("usage", {}).get("global", 0) >= used, "global usage lower than sum of settled reservations")
    elif kind == "workflows":
        need(isinstance(obj, dict) and obj.get("schema") == "workflows/v1", "workflows schema mismatch")
        if isinstance(obj, dict):
            wfs = obj.get("workflows")
            need(isinstance(wfs, dict), "workflows container invalid")
            if isinstance(wfs, dict):
                need(isinstance(obj.get("seq", 0), int) and obj.get("seq", 0) >= len(wfs), "workflow sequence lower than workflow count")
                allowed = {"defined", "planned", "reserved", "running", "reconciled", "verified", "completed", "blocked", "failed", "cancelled", "uncertain"}
                for wid, w in wfs.items():
                    need(isinstance(w, dict) and w.get("id") == wid, "bad workflow record: %s" % wid)
                    if isinstance(w, dict):
                        need(w.get("status") in allowed, "unknown workflow status: %s" % w.get("status"))
                        need(str(w.get("project_id", "")).startswith("PROJ-"), "workflow project id invalid: %s" % wid)
    elif kind == "workspaces":
        need(isinstance(obj, dict) and obj.get("schema") == "workspaces/v1", "workspaces schema mismatch")
        if isinstance(obj, dict):
            ws = obj.get("workspaces")
            need(isinstance(ws, dict), "workspaces container invalid")
            if isinstance(ws, dict):
                for pid, w in ws.items():
                    need(isinstance(w, dict) and w.get("project_id") == pid and str(pid).startswith("PROJ-"), "bad workspace record: %s" % pid)
    elif kind == "workers":
        need(isinstance(obj, dict) and obj.get("schema") == "workers/v1", "workers schema mismatch")
        if isinstance(obj, dict):
            jobs = obj.get("jobs")
            need(isinstance(jobs, dict), "worker jobs container invalid")
            if isinstance(jobs, dict):
                need(isinstance(obj.get("seq", 0), int) and obj.get("seq", 0) >= len(jobs), "worker job sequence lower than job count")
                allowed = {"queued", "leased", "running", "completed", "failed", "cancelled", "uncertain", "blocked", "rejected"}
                for jid, j in jobs.items():
                    need(isinstance(j, dict) and j.get("id") == jid, "bad worker job record: %s" % jid)
                    if isinstance(j, dict):
                        need(j.get("status") in allowed, "unknown worker job status: %s" % j.get("status"))
                        need(str(j.get("project_id", "")).startswith("PROJ-"), "worker job project id invalid: %s" % jid)
                        need(isinstance(j.get("spec"), dict) and j["spec"].get("schema") == "worker-job/v1", "worker job spec invalid: %s" % jid)
    elif kind == "worker_qualifications":
        need(isinstance(obj, dict) and obj.get("schema") == "worker-qualifications/v1", "worker_qualifications schema mismatch")
        if isinstance(obj, dict):
            qs = obj.get("qualifications")
            need(isinstance(qs, dict), "qualifications container invalid")
            if isinstance(qs, dict):
                need(isinstance(obj.get("seq", 0), int) and obj.get("seq", 0) >= len(qs), "qualification sequence lower than count")
                allowed = {"UNCONFIGURED", "CANDIDATE", "QUALIFICATION_AUTHORISED", "QUALIFICATION_RUNNING",
                           "QUALIFICATION_FAILED", "PROOF_PENDING_REVIEW", "QUALIFIED",
                           "OPERATIONALLY_APPROVED", "SUSPENDED", "REVOKED", "EXPIRED"}
                for qid, q in qs.items():
                    need(isinstance(q, dict) and q.get("id") == qid, "bad qualification record: %s" % qid)
                    if isinstance(q, dict):
                        need(q.get("state") in allowed, "unknown qualification state: %s" % q.get("state"))
                        need(isinstance(q.get("config_digest"), str) and q["config_digest"].startswith("sha256:"), "qualification config digest invalid: %s" % qid)
    elif kind == "tasks":
        need(isinstance(obj, dict) and isinstance(obj.get("tasks"), dict), "tasks container invalid")
        if isinstance(obj, dict) and isinstance(obj.get("tasks"), dict):
            seq = obj.get("seq", 0)
            need(isinstance(seq, int) and seq >= len(obj["tasks"]), "task sequence lower than task count")
            for tid, t in obj["tasks"].items():
                need(isinstance(t, dict) and t.get("id") == tid, "bad task record: %s" % tid)
                if isinstance(t, dict):
                    need(t.get("status") in ("queued", "in_progress", "awaiting_evidence", "verified", "failed"), "unknown task status: %s" % t.get("status"))
    elif kind == "requirement_criteria":
        need(isinstance(obj, dict) and obj.get("schema") == "requirement-criteria/v1", "requirement_criteria schema mismatch")
        rows = obj.get("requirements") if isinstance(obj, dict) else None
        need(isinstance(rows, list) and len(rows) > 0, "requirement_criteria requirements missing")
        if isinstance(rows, list):
            ids = [r.get("requirement_id") for r in rows if isinstance(r, dict)]
            need(len(ids) == len(set(ids)), "duplicate requirement_criteria requirement ids")
            for r in rows:
                need(isinstance(r, dict) and re.fullmatch(r"INF-\d{3,4}", str(r.get("requirement_id"))), "bad requirement_criteria requirement id")
                if isinstance(r, dict):
                    crit = r.get("criteria")
                    need(isinstance(crit, list) and bool(crit), "requirement_criteria criteria missing: %s" % r.get("requirement_id"))
                    if isinstance(crit, list):
                        cids = [c.get("id") for c in crit if isinstance(c, dict)]
                        need(len(cids) == len(set(cids)), "duplicate criterion ids: %s" % r.get("requirement_id"))
                        need(r.get("count") == len(cids), "requirement_criteria count mismatch: %s" % r.get("requirement_id"))
    elif kind == "research_candidates":
        need(isinstance(obj, dict) and obj.get("schema") == "research-candidates/v1", "research_candidates schema mismatch")
        subsystems = obj.get("subsystems") if isinstance(obj, dict) else None
        need(isinstance(subsystems, list) and len(subsystems) > 0, "research_candidates subsystems missing")
        subsystem_ids = set()
        if isinstance(subsystems, list):
            for s in subsystems:
                need(isinstance(s, dict) and isinstance(s.get("id"), str) and bool(s.get("id")), "bad research subsystem")
                if isinstance(s, dict):
                    need(s.get("status") == "proposed_research_architecture", "research subsystem must remain proposed: %s" % s.get("id"))
                    need(s.get("authoritative_requirement_added") is False, "research subsystem must not claim authoritative registration: %s" % s.get("id"))
                    subsystem_ids.add(s.get("id"))
            need(len(subsystem_ids) == len(subsystems), "duplicate research subsystem ids")
        cs = obj.get("candidates") if isinstance(obj, dict) else None
        need(isinstance(cs, list) and len(cs) > 0, "research_candidates candidates missing")
        if isinstance(cs, list):
            ids = [c.get("id") for c in cs if isinstance(c, dict)]
            need(len(ids) == len(set(ids)), "duplicate research candidate ids")
            for c in cs:
                need(isinstance(c, dict) and re.fullmatch(r"[A-Z]+-\d{3}", str(c.get("id"))), "bad research candidate id")
                if isinstance(c, dict):
                    need(c.get("subsystem") in subsystem_ids, "research candidate subsystem invalid: %s" % c.get("id"))
                    need(isinstance(c.get("name"), str) and bool(c.get("name")), "research candidate missing name: %s" % c.get("id"))
                    need(c.get("status") == "proposed_research_candidate", "research candidate must remain proposed: %s" % c.get("id"))
                    need(c.get("authoritative_requirement_registered") is False, "research candidate must not claim authoritative registration: %s" % c.get("id"))
                    rel = c.get("related_existing_requirements")
                    need(isinstance(rel, list) and all(isinstance(x, str) and x for x in rel), "research candidate related requirements invalid: %s" % c.get("id"))
    elif kind == "cross_repo_programme":
        need(isinstance(obj, dict) and obj.get("schema") == "cross-repo-programme/v1", "cross_repo_programme schema mismatch")
        pol = obj.get("policy") if isinstance(obj, dict) else None
        need(isinstance(pol, dict) and pol.get("status") == "owner-directed-standing", "cross_repo_programme policy not standing")
        if isinstance(pol, dict):
            need(isinstance(pol.get("cycle"), list) and bool(pol.get("cycle")), "cross_repo_programme cycle missing")
            need(isinstance(pol.get("mandatory_publication_fields"), list) and len(pol.get("mandatory_publication_fields", [])) > 0, "cross_repo_programme report fields missing")
        repos = obj.get("repositories") if isinstance(obj, dict) else None
        need(isinstance(repos, list) and len(repos) > 0, "cross_repo_programme repositories missing")
        if isinstance(repos, list):
            slugs = [r.get("slug") for r in repos if isinstance(r, dict)]
            need(len(slugs) == len(set(slugs)), "duplicate repository slugs")
            for r in repos:
                need(isinstance(r, dict) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", str(r.get("slug"))), "bad repository slug")
                if isinstance(r, dict):
                    need(isinstance(r.get("responsibility"), str) and bool(r.get("responsibility")), "repository responsibility missing: %s" % r.get("slug"))
                    need(r.get("integration_status") in ("not_qualified", "qualified", "blocked"), "bad repository integration status: %s" % r.get("slug"))
                    pstat = r.get("policy_propagation_status")
                    need(pstat in ("published_remote_verified", "pending_predecessor_recovery_assessment", "pending_discovery_assessment", "pending", "blocked"), "bad policy propagation status: %s" % r.get("slug"))
                    if pstat == "published_remote_verified":
                        need(isinstance(r.get("policy_source_revision"), str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", r.get("policy_source_revision", "")), "published repository requires exact policy source revision: %s" % r.get("slug"))
                        need(r.get("remote_readback_verified") is True, "published repository requires verified remote readback: %s" % r.get("slug"))
                    need(r.get("implementation_status") == "not_implemented_in_this_batch" or isinstance(r.get("implementation_status"), str), "repository implementation status missing: %s" % r.get("slug"))
                    need(r.get("production_readiness_status") in ("not_qualified", "qualified", "blocked"), "bad production readiness status: %s" % r.get("slug"))
                    cls = r.get("classification")
                    allowed_cls = {"OWNER_ORIGINAL_SOURCE", "OWNER_ORIGINAL_PREDECESSOR", "OWNER_MAINTAINED_FORK", "THIRD_PARTY_OPEN_SOURCE_FORK", "THIRD_PARTY_OPEN_SOURCE", "THIRD_PARTY_PROPRIETARY", "EXPERIMENTAL", "ARCHIVED", "UNCLASSIFIED", "CONSOLIDATED_PENDING_RETIREMENT"}
                    need(cls in allowed_cls, "bad repository classification: %s" % r.get("slug"))
                    need(isinstance(r.get("primary_development_target"), bool), "repository primary_development_target missing: %s" % r.get("slug"))
                    meta = r.get("github_metadata")
                    need(isinstance(meta, dict), "repository github_metadata missing: %s" % r.get("slug"))
                    if isinstance(meta, dict):
                        need(isinstance(meta.get("fork"), bool), "repository fork metadata missing: %s" % r.get("slug"))
                        if cls in ("OWNER_MAINTAINED_FORK", "THIRD_PARTY_OPEN_SOURCE_FORK"):
                            need(meta.get("fork") is True and bool(meta.get("parent_repository")) and bool(meta.get("source_repository")), "fork classification requires parent/source metadata: %s" % r.get("slug"))
                            need(r.get("primary_development_target") is False, "third-party fork cannot be primary owner-source target: %s" % r.get("slug"))
                        if cls == "OWNER_ORIGINAL_SOURCE":
                            need(meta.get("fork") is False, "original source classification conflicts with fork metadata: %s" % r.get("slug"))
                            need(r.get("primary_development_target") is True, "original source must be primary target: %s" % r.get("slug"))
                        if cls == "CONSOLIDATED_PENDING_RETIREMENT":
                            need(meta.get("fork") is False, "consolidated source classification conflicts with fork metadata: %s" % r.get("slug"))
                            need(r.get("primary_development_target") is False, "consolidated source must not be an active primary target: %s" % r.get("slug"))
                            need(bool(r.get("historical_classification")), "consolidated source requires historical classification: %s" % r.get("slug"))
                            c = r.get("consolidation")
                            need(isinstance(c, dict) and bool(c.get("consolidated_into")) and bool(c.get("destination_commit")) and c.get("original_repository_preserved") is True, "consolidated source requires migration evidence: %s" % r.get("slug"))
        psum = obj.get("propagation_summary") if isinstance(obj, dict) else None
        need(isinstance(psum, dict) and isinstance(psum.get("policy_propagation_verified"), int), "cross_repo_programme propagation summary missing")
        if isinstance(psum, dict):
            need(psum.get("discovered_repositories") == len(repos or []), "discovered repository count mismatch")
            need(psum.get("policy_propagation_verified") == sum(1 for r in repos or [] if isinstance(r, dict) and r.get("policy_propagation_status") == "published_remote_verified"), "policy propagation verified count mismatch")
        lim = obj.get("discovery_limitations") if isinstance(obj, dict) else None
        need(isinstance(lim, list) and len(lim) > 0, "cross_repo_programme discovery limitations must be explicit")
        snap = obj.get("programme_snapshot") if isinstance(obj, dict) else None
        need(isinstance(snap, dict) and isinstance(snap.get("independently_verified_requirements"), int), "cross_repo_programme snapshot missing")
        osp = obj.get("owner_source_policy") if isinstance(obj, dict) else None
        need(isinstance(osp, dict) and osp.get("status") == "owner-directed-standing", "owner_source_policy extension missing")
        need(isinstance(obj.get("owner_original_primary_repositories"), list), "owner original primary repository list missing")
    elif kind == "third_party_provenance":
        need(isinstance(obj, dict) and obj.get("schema") == "third-party-provenance/v1", "third_party_provenance schema mismatch")
        comps = obj.get("components") if isinstance(obj, dict) else None
        need(isinstance(comps, list) and len(comps) > 0, "third_party_provenance components missing")
        if isinstance(comps, list):
            ids = [c.get("component_id") for c in comps if isinstance(c, dict)]
            need(len(ids) == len(set(ids)), "duplicate third_party component ids")
            for c in comps:
                need(isinstance(c, dict) and isinstance(c.get("component_id"), str), "bad third_party component")
                if isinstance(c, dict):
                    for k in ("repository", "upstream_repository", "upstream_url", "license", "original_authorship", "security_assessment", "license_obligations", "update_strategy"):
                        need(isinstance(c.get(k), str) and bool(c.get(k)), "third_party component missing %s: %s" % (k, c.get("component_id")))
                    need(isinstance(c.get("imported_files_or_functionality"), list), "third_party imported files must be list")
                    need(c.get("integration_status") in ("supporting_resource_not_integrated", "assessed_not_integrated", "adapter_integrated", "vendored", "reimplemented"), "bad third_party integration status: %s" % c.get("component_id"))
    elif kind == "work_packages":
        need(isinstance(obj, dict) and obj.get("schema") == "work-packages/v1", "work_packages schema mismatch")
        wps = obj.get("work_packages") if isinstance(obj, dict) else None
        need(isinstance(wps, list) and len(wps) > 0, "work_packages list missing")
        if isinstance(wps, list):
            ids = [w.get("id") for w in wps if isinstance(w, dict)]
            need(len(ids) == len(set(ids)), "duplicate work package ids")
            for w in wps:
                need(isinstance(w, dict) and re.fullmatch(r"WPK-[A-Z]", str(w.get("id"))), "bad work package id")
                if isinstance(w, dict):
                    need(isinstance(w.get("title"), str) and bool(w.get("title")), "work package missing title: %s" % w.get("id"))
                    need(isinstance(w.get("status"), str) and bool(w.get("status")), "work package missing status: %s" % w.get("id"))
                    need(isinstance(w.get("acceptance"), list) and bool(w.get("acceptance")), "work package missing acceptance: %s" % w.get("id"))
                    need(isinstance(w.get("findings"), list) and all(isinstance(x, str) and x for x in w.get("findings")), "work package findings invalid: %s" % w.get("id"))
    else:
        errs.append("unknown object kind: %s" % kind)
    return errs

def validate_repo(root="."):
    errs = validate_registries(root)
    for rel, kind in (("registry/REQUIREMENT_CROSSWALK.json", "crosswalk"), ("registry/PI_AGENT_BACKLOG.json", "backlog"), ("registry/WORK_PACKAGES.json", "work_packages"), ("registry/REQUIREMENT_CRITERIA.json", "requirement_criteria"), ("registry/RESEARCH_CANDIDATES.json", "research_candidates"), ("registry/CROSS_REPO_PROGRAMME.json", "cross_repo_programme"), ("registry/THIRD_PARTY_PROVENANCE.json", "third_party_provenance")):
        try:
            obj = json.load(open(os.path.join(root, rel), encoding="utf-8"))
            errs.extend("%s: %s" % (rel, e) for e in validate_json_object(kind, obj, root))
        except Exception as e:
            errs.append("%s unreadable or invalid JSON: %s" % (rel, e.__class__.__name__))
    return {"ok": not errs, "errors": errs}

def validate_state(state_root):
    errs = []
    ip = os.path.join(state_root, "state", "identities.json")
    if os.path.isfile(ip):
        try:
            d = json.load(open(ip, encoding="utf-8"))
            if d.get("schema") != "identities/v1": errs.append("identities: schema mismatch")
            for k, v in (d.get("identities") or {}).items():
                if k != (str(v.get("role")) + ":" + str(v.get("actor"))) or v.get("role") not in ("owner", "reviewer") or not v.get("public_key"):
                    errs.append("identities: bad record %s" % k)
            for cid, c in (d.get("challenges") or {}).items():
                if c.get("challenge_id") != cid or c.get("role") not in ("owner", "reviewer") or "expires" not in c:
                    errs.append("identities: bad challenge %s" % cid)
        except Exception as e:
            errs.append("identities state unreadable: %s" % e.__class__.__name__)
    for name, kind in (("projects", "projects"), ("budgets", "budgets"), ("tasks", "tasks"), ("workflows", "workflows"), ("workspaces", "workspaces"), ("workers", "workers"), ("worker_qualifications", "worker_qualifications")):
        p = os.path.join(state_root, "state", name + ".json")
        if not os.path.isfile(p): continue
        try:
            obj = json.load(open(p, encoding="utf-8"))
            errs.extend("%s: %s" % (name, e) for e in validate_json_object(kind, obj))
        except Exception as e:
            errs.append("%s state unreadable: %s" % (name, e.__class__.__name__))
    return {"ok": not errs, "errors": errs}

def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--state":
        out = validate_state(args[1] if len(args) > 1 else ".harness-state")
    else:
        out = validate_repo(args[0] if args else ".")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0 if out["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
