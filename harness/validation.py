"""Single validation gate (Round 8 Priority F) used by evidence retrieval, patch generation,
handover generation, Mission Control verified status and export readiness. Checks the current staging
digest, source revision, acceptance-test manifest, evidence hashes, patch hash and review record.
Any missing or changed artifact makes `ready` false with explicit reasons."""
import hashlib, json, os

def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""): h.update(c)
    return "sha256:" + h.hexdigest()

def _tree(root):
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from harness.project_engine import snapshot_digest
    return snapshot_digest(root)[0]

def validate_checkpoint(cp_path, board=None, check_board=True, budget=None, workflow=None):
    reasons = []
    out = {"ready": False, "reasons": reasons}
    if not os.path.isfile(cp_path):
        reasons.append("no checkpoint"); return out
    try: st = json.load(open(cp_path, encoding="utf-8"))
    except Exception as e:
        reasons.append("unreadable checkpoint: %s" % e); return out
    v = st.get("verdict") or {}
    out.update({"task_id": st.get("task_id"), "verdict_pass": bool(v.get("PASS")), "checks": v.get("checks")})
    if not v.get("PASS"): reasons.append("review verdict not PASS")
    staging = os.path.join(os.path.dirname(cp_path), "staging")
    if st.get("reviewed_staging_digest"):
        if not os.path.isdir(staging): reasons.append("reviewed staging directory missing")
        elif _tree(staging) != st["reviewed_staging_digest"]: reasons.append("staging changed after review")
    elif st.get("reviewed_revision"):
        reasons.append("no reviewed staging digest")
    # acceptance tests manifest
    tm = st.get("tests_manifest") or {}
    td = os.path.join(staging, "tests")
    if st.get("tests_manifest_digest"):
        cur = {}
        if os.path.isdir(td):
            for f in sorted(os.listdir(td)):
                if f.endswith(".py"): cur["tests/" + f] = hashlib.sha256(open(os.path.join(td, f), "rb").read()).hexdigest()
        if "sha256:" + hashlib.sha256(json.dumps(cur, sort_keys=True).encode()).hexdigest() != st["tests_manifest_digest"]:
            reasons.append("acceptance-test manifest changed or missing")
    else: reasons.append("no acceptance-test manifest recorded")
    tb = st.get("tests_before") or {}; ta = st.get("tests_after") or {}
    if not (tb.get("total", 0) > 0 and tb.get("skipped", 0) == 0): reasons.append("tests_before invalid (baseline must execute non-zero with no skips)")
    if not (ta.get("total", 0) > 0 and ta.get("ok") and ta.get("skipped", 0) == 0): reasons.append("tests_after invalid (must execute non-zero, no skips, passing)")
    # evidence hashes
    ev = st.get("evidence") or []
    if not ev and not (check_board and board): reasons.append("no evidence recorded")
    for p in ev:
        path = p.get("path") if isinstance(p, dict) else p
        want = p.get("sha256") if isinstance(p, dict) else None
        if not path or not os.path.isfile(str(path)): reasons.append("evidence file missing: %s" % path); continue
        if want and _sha(str(path)) != want: reasons.append("evidence hash mismatch: %s" % path)
    # patch hash (required for patch/handover/export)
    pp = st.get("patch_path")
    if not pp or not os.path.isfile(pp): reasons.append("patch file missing")
    elif st.get("patch_digest") and _sha(pp) != st["patch_digest"]: reasons.append("patch hash mismatch")
    elif not st.get("patch_digest"): reasons.append("no patch digest recorded")
    if st.get("patch_changed"): reasons.append("patch changed after verification")
    if st.get("staging_missing"): reasons.append("staging missing")
    if st.get("completion_error"): reasons.append(str(st["completion_error"]))
    out["task_id"] = st.get("task_id"); out["reviewed_revision"] = st.get("reviewed_revision")
    out["patch_path"] = pp; out["patch_digest"] = st.get("patch_digest")
    hp=st.get("handover_path"); out["handover_path"] = hp
    if not hp or not os.path.isfile(hp): reasons.append("handover file missing")
    elif not st.get("handover_digest"): reasons.append("no handover digest recorded")
    elif _sha(hp) != st.get("handover_digest"): reasons.append("handover hash mismatch")
    if workflow:
        if workflow.get("task_id") != st.get("task_id"): reasons.append("workflow/task identity mismatch")
        wpid = workflow.get("project_id")
        authorised_project = (wpid == "PROJ-SYNTHETIC-DEMO")
        if not authorised_project and wpid and board is not None:
            try:
                from .projects import ProjectRegistry
                p = ProjectRegistry(board.store.root).get(wpid)
                authorised_project = (not p.get("pending_verification")) and p.get("access_mode") == "local-synthetic"
            except Exception:
                authorised_project = False
        if not authorised_project:
            reasons.append("workflow project identity not authorised for synthetic execution")
        if workflow.get("phase") not in ("reconciled","validated","state_updated","outputs_ready","complete"): reasons.append("budget transaction not reconciled before validation")
        if not workflow.get("reservation_id") or not workflow.get("mock_reconciliation"): reasons.append("missing budget reservation/reconciliation")
        if workflow.get("cancelled"): reasons.append("workflow was cancelled")
        if workflow.get("uncertain"): reasons.append("workflow outcome is uncertain and requires recovery")
        if workflow.get("blocked"): reasons.append("workflow is blocked: %s" % workflow.get("blocked"))
        if workflow.get("failure_class"): reasons.append("workflow failure class: %s" % workflow.get("failure_class"))
        if st.get("project_id") and workflow.get("project_id") and st.get("project_id") != workflow.get("project_id"):
            reasons.append("checkpoint/workflow project identity mismatch")
        if st.get("workflow_id") and workflow.get("workflow_id") and st.get("workflow_id") != workflow.get("workflow_id"):
            reasons.append("checkpoint/workflow id mismatch")
    # Round 22: bound evidence manifest and change proposal verification when present.
    if st.get("evidence_manifest"):
        try:
            from .evidence import verify_manifest
            exp = {k: (workflow or {}).get(k) or st.get(k) for k in ("project_id", "workflow_id", "task_id")}
            exp["revision"] = st.get("source_digest")
            verify_manifest(st["evidence_manifest"], board.store.root if board is not None else os.path.dirname(os.path.dirname(cp_path)),
                            expected={k: v for k, v in exp.items() if v is not None}, require_bindings=True)
        except Exception as e:
            reasons.append("evidence manifest invalid: %s" % e)
    if st.get("change_proposal_path"):
        try:
            from .changes import verify_change_proposal
            import json as _json
            with open(st["change_proposal_path"], encoding="utf-8") as f:
                prop = _json.load(f)
            v = verify_change_proposal(prop, expected_digest=st.get("change_proposal_digest"))
            if not v["ok"]: reasons.extend("change proposal: %s" % r for r in v["reasons"])
        except Exception as e:
            reasons.append("change proposal invalid: %s" % e)
    if budget and workflow and workflow.get("reservation_id"):
        try:
            bd=budget.store.read(budget.DOC,{}) or {}; rr=(bd.get("reservations") or {}).get(workflow["reservation_id"])
            if not rr or rr.get("status") not in ("reconciled","conservative","overrun"): reasons.append("budget reservation is not settled")
            elif rr.get("task") != st.get("task_id") or rr.get("project") != workflow.get("project_id"): reasons.append("budget binding mismatch")
        except Exception as e: reasons.append("budget validation failed: %s"%e)
    if check_board and board and st.get("task_id"):
        try:
            t = board.get(st["task_id"])
            if t.get("status") != "verified": reasons.append("task is not verified (%s)" % t.get("status"))
            if t.get("source_revision") != st.get("reviewed_revision"): reasons.append("task source revision differs from reviewed revision")
            tev = t.get("evidence") or []
            for e in tev:
                ep = e.get("path"); want = e.get("sha256")
                actual = str(ep) if ep and os.path.isabs(str(ep)) else os.path.join(board.store.root, str(ep or ""))
                if not ep or not os.path.isfile(actual): reasons.append("task evidence file missing: %s" % ep); continue
                got = _sha(actual)
                if want and got not in (want, "sha256:" + str(want)): reasons.append("task evidence hash mismatch: %s" % ep)
            if ev:
                have = sorted((p.get("sha256") if isinstance(p, dict) else None) for p in ev)
                if sorted(e.get("sha256") for e in tev) != have: reasons.append("task evidence differs from checkpoint evidence")
            out["task_status"] = t.get("status")
        except Exception as e:
            reasons.append("task lookup failed: %s" % e)
    out["ready"] = not reasons
    return out
