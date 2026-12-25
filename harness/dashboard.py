"""Aetherius ONE — minimal dashboard generator (MVP UI, read-only).
Pure stdlib: reads the registry text files (no YAML library needed), the harness task board
(state root), and (optionally) a God's Eye snapshot JSON; renders ONE self-contained HTML page.
No network, no scripts in the page, no external assets. Written so the same data can later be
served by the web UI or a native app without changing the generator's contract."""
import html, json, os, re, time

def _count_ids(text, pat): return len(re.findall(pat, text, flags=re.M))

def registry_stats(repo_root):
    reg = os.path.join(repo_root, "registry")
    def rd(n):
        p = os.path.join(reg, n)
        try: return open(p, encoding="utf-8").read()
        except OSError: return ""
    inf = rd("INFRASTRUCTURE.yaml"); pat = rd("PATENTS.yaml"); caps = rd("CAPABILITIES.yaml"); res = rd("RESOURCES.yaml")
    cap_status = {}
    for m in re.finditer(r"^\s+status:\s*([a-z_]+)", caps, flags=re.M):
        cap_status[m.group(1)] = cap_status.get(m.group(1), 0) + 1
    return {
        "inf_total": _count_ids(inf, r"^\s+- id: INF-\d{3}$"),
        "pat_total": _count_ids(pat, r"id: PAT-\d{3}"),
        "cap_total": _count_ids(caps, r"^\s+- capability_id:"),
        "cap_status": cap_status,
        "resources_lines": len(res.splitlines()),
        "has_second_brain": os.path.isdir(os.path.join(repo_root, "second-brain")),
    }

def task_stats(state_root):
    out = {"tasks": 0, "status": {}, "audit_events": 0, "last_audit": []}
    tp = os.path.join(state_root, "state", "tasks.json")
    try:
        data = json.load(open(tp, encoding="utf-8"))
        ts = data.get("tasks", {})
        out["tasks"] = len(ts)
        for t in ts.values(): out["status"][t.get("status", "?")] = out["status"].get(t.get("status", "?"), 0) + 1
    except Exception:
        pass
    ap = os.path.join(state_root, "state", "audit.jsonl")
    try:
        lines = [l for l in open(ap, encoding="utf-8").read().splitlines() if l.strip()]
        out["audit_events"] = len(lines)
        out["last_audit"] = [json.loads(l) for l in lines[-6:]]
    except Exception:
        pass
    return out

def workflow_view(state_root):
    """Read-only workflow/task/approval visibility for Mission Control (no writable state)."""
    out = {"workflows": [], "pending_tasks": [], "blocked_tasks": [], "uncertain_operations": [],
           "required_approvals": [], "recent_failures": [], "recovery_requirements": [],
           "status_taxonomy": ["Defined (defined)", "Implemented (implemented)", "Tested (tested)",
                               "Operationally verified (operationally-verified)", "Blocked (blocked)", "Deferred (deferred)"]}
    try:
        wp = os.path.join(state_root, "state", "workflows.json")
        if os.path.isfile(wp):
            wd = json.load(open(wp, encoding="utf-8"))
            for w in sorted((wd.get("workflows") or {}).values(), key=lambda x: x.get("id", "")):
                rec = {"id": w.get("id"), "project_id": w.get("project_id"), "status": w.get("status"),
                       "phase": w.get("phase"), "task_id": w.get("task_id"),
                       "progress": len(w.get("checkpoints") or []), "plan": w.get("plan") or [],
                       "acceptance": w.get("acceptance") or [], "blocked": w.get("blocked"),
                       "uncertain": bool(w.get("uncertain")), "failure_class": w.get("failure_class"),
                       "cancelled": bool(w.get("cancelled")), "next_eligible_task": None,
                       "recovery_required": bool(w.get("uncertain") or w.get("status") in ("blocked", "failed", "uncertain"))}
                done = set(w.get("steps") or [])
                for item in rec["plan"]:
                    key = item if isinstance(item, str) else (item.get("key") or item.get("task"))
                    if key and key not in done:
                        rec["next_eligible_task"] = key; break
                out["workflows"].append(rec)
                if rec["uncertain"] or rec["status"] == "uncertain":
                    out["uncertain_operations"].append({"workflow_id": rec["id"], "task_id": rec["task_id"],
                                                        "reason": rec["failure_class"] or "uncertain outcome"})
                if rec["recovery_required"]:
                    out["recovery_requirements"].append({"workflow_id": rec["id"], "status": rec["status"],
                                                         "reason": rec["blocked"] or rec["failure_class"] or "recovery required"})
                if rec["status"] in ("failed", "blocked"):
                    out["recent_failures"].append({"workflow_id": rec["id"], "task_id": rec["task_id"],
                                                   "reason": rec["blocked"] or rec["failure_class"] or rec["status"]})
    except Exception:
        pass
    try:
        tp = os.path.join(state_root, "state", "tasks.json")
        if os.path.isfile(tp):
            td = json.load(open(tp, encoding="utf-8"))
            for tid, t in sorted((td.get("tasks") or {}).items()):
                status = t.get("status")
                mapped = {"queued": "defined", "in_progress": "implemented", "awaiting_evidence": "tested",
                          "verified": "operationally-verified", "failed": "blocked"}.get(status, "deferred")
                row = {"id": tid, "title": t.get("title"), "status": status, "mapped_status": mapped,
                       "acceptance": t.get("acceptance") or [], "assignee": t.get("assignee"),
                       "source_revision": t.get("source_revision"), "failure_reason": t.get("failure_reason")}
                if status in ("queued", "in_progress", "awaiting_evidence"):
                    out["pending_tasks"].append(row)
                if status == "failed":
                    out["blocked_tasks"].append(row)
                    out["recent_failures"].append({"task_id": tid, "reason": t.get("failure_reason") or "failed"})
    except Exception:
        pass
    try:
        ap = os.path.join(state_root, "state", "approvals.json")
        if os.path.isfile(ap):
            ad = json.load(open(ap, encoding="utf-8"))
            for aid, it in sorted((ad.get("items") or {}).items()):
                if it.get("state") == "pending":
                    out["required_approvals"].append({"id": aid, "action": it.get("action"),
                                                      "agent": it.get("agent"), "task": it.get("task"),
                                                      "requested_at": it.get("requested_at")})
    except Exception:
        pass
    return out

def worker_view(state_root):
    """Observational Agent Bridge / worker job visibility (read-only)."""
    out = {"jobs": [], "pending_jobs": [], "uncertain_jobs": [], "recent_failures": [],
           "recovery_requirements": [], "capabilities": {"connected_workers": False, "isolated_worker": False,
                                                          "os_sandbox": False, "isolation_demonstrated": False}}
    try:
        wp = os.path.join(state_root, "state", "workers.json")
        if os.path.isfile(wp):
            wd = json.load(open(wp, encoding="utf-8"))
            for j in sorted((wd.get("jobs") or {}).values(), key=lambda x: x.get("id", "")):
                row = {"id": j.get("id"), "project_id": j.get("project_id"), "workflow_id": j.get("workflow_id"),
                       "task_id": j.get("task_id"), "status": j.get("status"), "worker_id": j.get("worker_id"),
                       "attempts": j.get("attempts", 0), "failure_class": j.get("failure_class"),
                       "uncertain": bool(j.get("uncertain")), "recovery_required": bool(j.get("uncertain") or j.get("status") in ("uncertain", "blocked")),
                       "approval_id": j.get("approval_id"), "reservation_id": j.get("reservation_id")}
                out["jobs"].append(row)
                if row["status"] in ("queued", "leased", "running"):
                    out["pending_jobs"].append(row)
                if row["uncertain"] or row["status"] == "uncertain":
                    out["uncertain_jobs"].append(row)
                if row["recovery_required"]:
                    out["recovery_requirements"].append({"job_id": row["id"], "status": row["status"],
                                                         "reason": row["failure_class"] or "recovery required"})
                if row["status"] in ("failed", "blocked", "rejected"):
                    out["recent_failures"].append({"job_id": row["id"], "task_id": row["task_id"],
                                                   "reason": row["failure_class"] or row["status"]})
    except Exception:
        pass
    return out

def snapshot(repo_root, state_root, usage=None, live=None):
    return {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "registries": registry_stats(repo_root), "harness": task_stats(state_root),
            "gods_eye_usage": usage or {"note": "no Go usage snapshot supplied"},
            "live_sources": live or {"note": "no live public-source snapshot supplied"},
            "projects": project_view(state_root), "workflows": workflow_view(state_root),
            "workers": worker_view(state_root)}

def _run_gates(state_root, projects):
    """Round 10 PI-004: Mission Control verified status derives from the SAME validation gate."""
    import glob
    runs = []
    try:
        from .tasks import TaskBoard
        from .budgets import BudgetService
        from .validation import validate_checkpoint
        board = TaskBoard(state_root); budget = BudgetService(state_root)
        wfs = {}
        for wp in glob.glob(os.path.join(state_root, "workflow-*.json")):
            try:
                q = json.load(open(wp, encoding="utf-8")); wfs[q.get("task_id")] = q
            except Exception: pass
        for cp in sorted(glob.glob(os.path.join(state_root, "*-run-*", "checkpoint.json")) + glob.glob(os.path.join(state_root, "iface-run-*", "checkpoint.json"))):
            try:
                raw = json.load(open(cp, encoding="utf-8")); tid = raw.get("task_id"); wf = wfs.get(tid)
                g = validate_checkpoint(cp, board=board, budget=budget, workflow=wf)
                pid = (wf or {}).get("project_id")
                if not pid:
                    pid = next((k for k, p in projects.items() if tid and tid in (p.get("tasks") or {})), None)
                runs.append({"task_id": tid, "project_id": pid, "ready": bool(g.get("ready")), "reasons": g.get("reasons") or [],
                             "effective_status": "verified" if g.get("ready") else "stale-unverified", "checkpoint": cp})
            except Exception as e:
                runs.append({"task_id": None, "project_id": None, "ready": False, "reasons": ["gate error: %s" % e], "effective_status": "stale-unverified", "checkpoint": cp})
    except Exception as e:
        runs.append({"task_id": None, "project_id": None, "ready": False, "reasons": ["gate unavailable: %s" % e], "effective_status": "stale-unverified", "checkpoint": None})
    return runs

def project_view(state_root):
    """Persisted registry/assessment/budget data plus live validation-gate results."""
    out = {"projects": [], "assessment": None, "budget": None, "runs": []}
    try:
        d = json.load(open(os.path.join(state_root, "state", "projects.json"), encoding="utf-8"))
        out["rev"] = d.get("rev")
        raw_projects = d.get("projects") or {}
        runs = _run_gates(state_root, raw_projects); out["runs"] = runs
        for p in sorted(raw_projects.values(), key=lambda x: x.get("id", "")):
            pid = p.get("id"); pruns = [r for r in runs if r.get("project_id") == pid]
            stale = any(not r.get("ready") for r in pruns) if pruns else False
            status = p.get("status"); vlevel = p.get("verification_level")
            if stale:
                status = "stale-unverified"; vlevel = "L0-stale"
            out["projects"].append({"id": pid, "name": p.get("name"), "revision": p.get("current_revision") or "—",
                                    "status": status, "verification_level": vlevel,
                                    "pending_verification": bool(p.get("pending_verification")),
                                    "verification_valid": (None if not pruns else not stale),
                                    "stale_reasons": sorted({x for r in pruns if not r.get("ready") for x in r.get("reasons") or []}),
                                    "open_issues": len(p.get("issues") or []), "tasks": len(p.get("tasks") or {}),
                                    "last_checkpoint": p.get("last_checkpoint"), "next_action": p.get("next_action"),
                                    "tests": p.get("tests") or {}})
    except Exception:
        pass
    ad = os.path.join(state_root, "assessments")
    if os.path.isdir(ad):
        for f in sorted(os.listdir(ad), reverse=True):
            if f.endswith(".json"):
                try:
                    a = json.load(open(os.path.join(ad, f), encoding="utf-8"))
                    out["assessment"] = {"name": a.get("root_name"), "digest": a.get("digest"), "backlog": len(a.get("backlog") or []),
                                          "tests_detected": (a.get("overview") or {}).get("tests_detected"), "source_unchanged": a.get("source_unchanged")}
                    break
                except Exception:
                    pass
    b = None
    try:
        ex = os.path.join(state_root, "state", "execution.json")
        if os.path.isfile(ex):
            with open(ex, encoding="utf-8") as f:
                ed = json.load(f)
            if isinstance(ed, dict):
                b = ed.get("budgets")
        if b is None:
            legacy = os.path.join(state_root, "state", "budgets.json")
            if os.path.isfile(legacy):
                with open(legacy, encoding="utf-8") as f:
                    b = json.load(f)
    except Exception:
        b = None
    if isinstance(b, dict):
        try:
            lim = (b.get("limits") or {}).get("global")
            used = ((b.get("usage") or {}).get("global")) or 0
            out["budget"] = {"global_limit": lim, "used": used,
                             "remaining": None if lim is None else max(0, lim - used),
                             "emergency_stop": bool(b.get("emergency_stop")),
                             "active_reservations": len([r for r in (b.get("reservations") or {}).values() if r.get("status") == "reserved"])}
        except Exception:
            pass
    return out

def render_html(snap):
    e = html.escape
    r = snap["registries"]; h = snap["harness"]
    def card(title, big, sub=""):
        return f'<div class="card"><div class="t">{e(title)}</div><div class="n">{e(str(big))}</div><div class="s">{e(sub)}</div></div>'
    cards = "".join([
        card("Requirement IDs (proposed)", r["inf_total"], "INF-001…"),
        card("Patent research candidates", r["pat_total"], "not filed / not searched"),
        card("Capability records", r["cap_total"], ", ".join(f"{k}:{v}" for k, v in sorted(r["cap_status"].items()))),
        card("Harness tasks", h["tasks"], ", ".join(f"{k}:{v}" for k, v in h["status"].items()) or "no tasks yet"),
        card("Audit events", h["audit_events"], "append-only JSONL"),
        card("Second Brain", "yes" if r["has_second_brain"] else "no", "second-brain/"),
    ])
    rows = "".join(f'<tr><td>{e(str(a.get("at","")))}</td><td>{e(str(a.get("event","")))}</td><td>{e(str(a.get("task","")))}</td><td>{e(str(a.get("by","")))}</td></tr>' for a in h["last_audit"]) or '<tr><td colspan="4">no audit events</td></tr>'
    usage = snap.get("gods_eye_usage") or {}
    upre = e(json.dumps(usage, indent=2)[:1200])
    live = snap.get("live_sources") or {}
    ls = live.get("sources") or {}
    live_rows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (e(k), e(str(v.get("http_status") or "")), e(str(v.get("ms", "")) + " ms"), e("ok" if v.get("ok") else ("ERROR: " + str(v.get("error") or v.get("http_status") or ""))[:80])) for k, v in ls.items()) or '<tr><td colspan="4">no live sources collected</td></tr>'
    live_at = e(str(live.get("collected_at") or live.get("note") or ""))
    proj = snap.get("projects") or {}
    prows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        e(str(p.get("id"))), e(str(p.get("name"))), e(str(p.get("revision"))), e(str(p.get("status")) + (" · pending-verification" if p.get("pending_verification") else "")),
        e(str(p.get("verification_level"))), e("%s task(s), %s issue(s)" % (p.get("tasks"), p.get("open_issues"))),
        e(str(p.get("last_checkpoint") or "—")), e(str(p.get("next_action") or "—")), e(json.dumps(p.get("tests") or {}))) for p in proj.get("projects", [])) or '<tr><td colspan="9">no projects registered yet</td></tr>'
    runrows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        e(str(r.get("task_id") or "—")), e(str(r.get("project_id") or "—")), e(str(r.get("effective_status"))),
        e("yes" if r.get("ready") else "no"), e("; ".join(r.get("reasons") or [])[:400])) for r in proj.get("runs", [])) or '<tr><td colspan="5">no checkpoint gates stored</td></tr>'
    ass = proj.get("assessment")
    atext = "%s · backlog %s · tests detected %s · source unchanged: %s · digest %s" % (ass.get("name"), ass.get("backlog"), ass.get("tests_detected"), ass.get("source_unchanged"), str(ass.get("digest"))[:24]) if ass else "no assessment stored"
    bg = proj.get("budget")
    btext = ("remaining %s of %s · used %s · active reservations %s · emergency stop: %s" % (bg.get("remaining"), bg.get("global_limit"), bg.get("used"), bg.get("active_reservations"), bg.get("emergency_stop"))) if bg else "no budget ledger stored"
    wfview = snap.get("workflows") or {}
    wkview = snap.get("workers") or {}
    jobrows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        e(str(j.get("id") or "—")), e(str(j.get("project_id") or "—")), e(str(j.get("workflow_id") or "—")),
        e(str(j.get("task_id") or "—")), e(str(j.get("status") or "—")), e(str(j.get("worker_id") or "—")),
        e(str(j.get("attempts"))), e("yes" if j.get("recovery_required") else "no"),
        e(str(j.get("failure_class") or ""))) for j in wkview.get("jobs", [])) or '<tr><td colspan="9">no worker jobs recorded</td></tr>'
    wfrows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        e(str(w.get("id") or "—")), e(str(w.get("project_id") or "—")), e(str(w.get("status") or "—")),
        e(str(w.get("phase") or "—")), e(str(w.get("task_id") or "—")), e(str(w.get("next_eligible_task") or "—")),
        e("yes" if w.get("recovery_required") else "no"), e(str(w.get("blocked") or w.get("failure_class") or ""))) for w in wfview.get("workflows", [])) or '<tr><td colspan="8">no durable workflows recorded</td></tr>' 
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aetherius ONE — Mission Control (MVP)</title><style>
:root{{color-scheme:light dark}}body{{font-family:-apple-system,system-ui,sans-serif;margin:0;padding:16px;background:#0f1115;color:#e8eaf0}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{opacity:.65;font-size:12px;margin-bottom:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.card{{background:#171a21;border:1px solid #262b36;border-radius:14px;padding:12px}} .t{{font-size:11px;opacity:.7;text-transform:uppercase;letter-spacing:.06em}}
.n{{font-size:26px;font-weight:650;margin:4px 0}} .s{{font-size:11px;opacity:.6}}
h2{{font-size:14px;margin:18px 0 6px}} table{{border-collapse:collapse;width:100%;font-size:12px}} td,th{{border-bottom:1px solid #262b36;padding:5px 6px;text-align:left}}
pre{{background:#171a21;border:1px solid #262b36;border-radius:12px;padding:10px;font-size:11px;overflow:auto}}
.foot{{margin-top:16px;font-size:11px;opacity:.55}}</style></head><body>
<h1>AETHERIUS ONE — Mission Control</h1><div class="sub">MVP read-only snapshot · generated {e(snap['generated_at'])} · Pi-Agent harness</div>
<div class="grid">{cards}</div>
<h2>Projects (persisted registry, rev {e(str(proj.get('rev', '—')))})</h2><table><tr><th>id</th><th>name</th><th>revision</th><th>status</th><th>verify</th><th>tasks/issues</th><th>last checkpoint</th><th>next action</th><th>tests</th></tr>{prows}</table>
<div class="sub">Assessment: {e(atext)}<br>Budget: {e(btext)}</div>
<h2>Verification gates (authoritative checkpoint validation)</h2><table><tr><th>task</th><th>project</th><th>effective status</th><th>ready</th><th>reasons</th></tr>{runrows}</table>
<h2>Workflows, recovery and approvals (observational)</h2>
<table><tr><th>workflow</th><th>project</th><th>status</th><th>phase</th><th>task</th><th>next eligible</th><th>recovery</th><th>reason</th></tr>{wfrows}</table>
<div class="sub">Status taxonomy: {e(' · '.join(wfview.get('status_taxonomy') or []))}<br>Pending tasks: {e(str(len(wfview.get('pending_tasks') or [])))} · Blocked tasks: {e(str(len(wfview.get('blocked_tasks') or [])))} · Uncertain operations: {e(str(len(wfview.get('uncertain_operations') or [])))} · Required approvals: {e(str(len(wfview.get('required_approvals') or [])))} · Recent failures: {e(str(len(wfview.get('recent_failures') or [])))} · Recovery requirements: {e(str(len(wfview.get('recovery_requirements') or [])))}</div>
<h2>Agent Bridge / worker jobs (observational)</h2>
<table><tr><th>job</th><th>project</th><th>workflow</th><th>task</th><th>status</th><th>worker</th><th>attempts</th><th>recovery</th><th>reason</th></tr>{jobrows}</table>
<div class="sub">Worker capabilities: connected workers disabled · isolated worker unavailable · OS sandbox unavailable (genuine isolation pending owner-authorised environment). Pending jobs: {e(str(len(wkview.get('pending_jobs') or [])))} · Uncertain jobs: {e(str(len(wkview.get('uncertain_jobs') or [])))} · Worker recovery requirements: {e(str(len(wkview.get('recovery_requirements') or [])))}</div>
<h2>Live public sources (God's Eye) <span style="font-weight:400;opacity:.6;font-size:11px">{live_at}</span></h2><table><tr><th>source</th><th>HTTP</th><th>latency</th><th>result</th></tr>{live_rows}</table>
<h2>Recent harness audit</h2><table><tr><th>at</th><th>event</th><th>task</th><th>by</th></tr>{rows}</table>
<h2>God's Eye — Go usage snapshot</h2><pre>{upre}</pre>
<div class="foot">Static, self-contained page. No scripts, no network. Data: registry/*.yaml, harness state, optional usage JSON.</div></body></html>"""

def generate(repo_root, state_root, out_path, usage=None, live=None):
    snap = snapshot(repo_root, state_root, usage, live)
    page = render_html(snap)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: f.write(page)
    os.replace(tmp, out_path)
    snap_path = os.path.splitext(out_path)[0] + ".json"
    with open(snap_path, "w", encoding="utf-8") as f: json.dump(snap, f, indent=2)
    return {"html": out_path, "snapshot": snap_path, "bytes": len(page)}
