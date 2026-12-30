"""Evidence-schema validator v2 (EVV-001..010; EV3-005/009/011).

Usage: python3 -m harness.test_evidence_validate file.json [more.json ...]
Exit 0 only when every file has acceptance_eligible == True.
"""
import json
import sys

CURRENT = "engineering/test-evidence/v3.1"
LEGACY = ("engineering/test-evidence/v3",)
VALID = {"pass", "failure", "error", "skip", "expected_failure", "unexpected_success"}


def _isb(v):
    return isinstance(v, bool)


def _isint(v):
    return isinstance(v, int) and not isinstance(v, bool)


_SEVERITY = {"pass": 0, "skip": 1, "expected_failure": 1,
             "failure": 2, "unexpected_success": 3, "error": 4}


def row_integrity_errors(row):
    """Reject incomplete rows and adverse callback evidence hidden by a summary."""
    if not isinstance(row, dict):
        return ["malformed result row"]
    rid = row.get("id")
    errs = []
    if row.get("started") is not True:
        errs.append("row not marked started: %s" % rid)
    if row.get("completed") is not True:
        errs.append("row not marked completed: %s" % rid)
    outcome = row.get("outcome")
    declared = _SEVERITY.get(outcome) if isinstance(outcome, str) else None
    observations = []
    events = row.get("events")
    if not isinstance(events, list):
        errs.append("malformed callback events: %s" % rid)
    else:
        observations.extend(events)
    subtests = row.get("subtests")
    if not isinstance(subtests, list):
        errs.append("malformed subtests: %s" % rid)
    else:
        for sub in subtests:
            if not isinstance(sub, dict) or not isinstance(sub.get("subtest"), str):
                errs.append("malformed subtest row: %s" % rid)
                continue
            observations.append(sub.get("outcome"))
    for observed in observations:
        if not isinstance(observed, str) or observed not in _SEVERITY:
            errs.append("unknown callback/subtest outcome: %s" % rid)
        elif declared is not None and _SEVERITY[observed] > declared:
            errs.append("callback/subtest contradicts declared outcome: %s" % rid)
    return errs


def check_v31(doc):
    se, ie, pe = [], [], []
    if not isinstance(doc, dict):
        return {"schema": "invalid", "errors": ["document is not an object"]}
    for k, t in (("revision", dict), ("summary", dict), ("discovery", dict), ("validation", dict), ("tests", list)):
        if not isinstance(doc.get(k), t):
            se.append("missing or malformed field: %s" % k)
    if se:
        return {"schema_valid": False, "integrity_valid": False, "provenance_valid": False,
                "native_success": False, "diagnostic_evidence_valid": False, "acceptance_eligible": False,
                "errors": se}
    rev, sm, ds, vl, rows = doc["revision"], doc["summary"], doc["discovery"], doc["validation"], doc["tests"]
    # --- provenance
    if not isinstance(rev.get("implementation"), str) or not rev["implementation"].strip():
        pe.append("missing implementation revision")
    for f in ("tree_before", "tree_after"):
        v = rev.get(f)
        if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
            pe.append("missing/malformed provenance: %s" % f)
        elif v:
            pe.append("dirty working tree %s: %d paths" % (f, len(v)))
    if not _isb(rev.get("same_revision")):
        pe.append("same_revision missing or not a boolean")
    elif rev["same_revision"] is not True:
        pe.append("revision changed during execution")
    ns = vl.get("native_was_successful")
    if not _isb(ns):
        pe.append("native_was_successful missing or not a boolean")
    for flag in ("acceptance_eligible", "valid_evidence", "clean_tree"):
        if flag in vl and vl[flag] is not True:
            pe.append("collector flag %s is not true" % flag)
    cerr = vl.get("errors")
    if not isinstance(cerr, list) or any(not isinstance(x, str) for x in cerr):
        pe.append("collector validation errors malformed")
    elif cerr:
        pe.append("collector rejected this evidence: %s" % str(cerr)[:200])
    # --- discovery shape
    dsc, counted = ds.get("discovered"), ds.get("counted")
    if not _isint(dsc):
        ie.append("malformed discovered count")
    if not _isint(counted):
        ie.append("malformed counted value")
    elif _isint(dsc) and counted != dsc:
        ie.append("counted %s != discovered %s" % (counted, dsc))
    if ds.get("duplicate_ids"):
        ie.append("duplicate discovered identities reported")
    if ds.get("loader_errors"):
        ie.append("loader errors reported")
    if ds.get("unexecuted") is not None:
        ue = ds.get("unexecuted")
        if not isinstance(ue, list) or any(not isinstance(x, str) for x in ue):
            ie.append("malformed unexecuted identities field")
        elif ue:
            ie.append("unexecuted identities reported: %d" % len(ue))
    # --- rows
    if not rows:
        ie.append("empty execution (no result rows)")
    ids, counts = set(), {}
    for r in rows:
        if not isinstance(r, dict):
            ie.append("malformed result row")
            continue
        rid = r.get("id")
        if not isinstance(rid, str) or not rid.strip():
            ie.append("row with missing or invalid test identity")
            continue
        if rid in ids:
            ie.append("duplicate result identity: %s" % rid)
        ids.add(rid)
        out = r.get("outcome")
        if not isinstance(out, str) or out not in VALID:
            ie.append("unknown outcome for %s" % rid)
            continue
        counts[out] = counts.get(out, 0) + 1
        ie.extend(row_integrity_errors(r))
    if _isint(dsc) and len(rows) != dsc:
        ie.append("result rows %d != discovered %d" % (len(rows), dsc))
    tr = sm.get("tests_run")
    if not _isint(tr):
        ie.append("tests_run missing or not an integer")
    elif tr != len(rows):
        ie.append("tests_run %d != reconstructed rows %d" % (tr, len(rows)))
    sr = sm.get("rows")
    if not _isint(sr):
        ie.append("summary.rows missing or not an integer")
    elif sr != len(rows):
        ie.append("summary.rows %d != reconstructed rows %d" % (sr, len(rows)))
    dec = sm.get("counts")
    if not isinstance(dec, dict) or any(not isinstance(k, str) or not _isint(v) for k, v in dec.items()):
        ie.append("summary.counts malformed or contains non-integer values")
    elif dec != counts:
        ie.append("declared counts != reconstructed counts %s" % counts)
    failing = counts.get("failure", 0) + counts.get("error", 0) + counts.get("unexpected_success", 0)
    if _isb(ns):
        if ns and failing:
            ie.append("native success contradicts %d failing rows" % failing)
        if (not ns) and failing == 0 and not ds.get("loader_errors"):
            ie.append("native failure unexplained by rows or loader errors")
    if sm.get("unraisable"):
        ie.append("unraisable exceptions recorded: %d" % len(sm["unraisable"]))
    errs = se + pe + ie
    schema_valid = not se
    integrity_valid = not ie
    provenance_valid = not pe
    diag_valid = schema_valid and integrity_valid and provenance_valid
    return {"schema_valid": schema_valid, "integrity_valid": integrity_valid, "provenance_valid": provenance_valid,
            "native_success": ns is True if _isb(ns) else False,
            "diagnostic_evidence_valid": diag_valid,
            "acceptance_eligible": diag_valid and ns is True,
            "errors": errs}


def validate_doc(doc):
    sch = doc.get("schema") if isinstance(doc, dict) else None
    if sch == CURRENT:
        v = check_v31(doc)
        v.update({"file_schema": sch, "contract": "current"})
        return v
    if sch in LEGACY:
        ok = isinstance(doc, dict) and isinstance(doc.get("tests"), list) and isinstance(doc.get("summary"), dict)
        return {"file_schema": sch, "contract": "historical", "schema_valid": ok,
                "integrity_valid": False, "provenance_valid": False, "native_success": False,
                "diagnostic_evidence_valid": False, "acceptance_eligible": False,
                "errors": [] if ok else ["historical document lacks expected structure"],
                "note": "historical contract only; not eligible for v3.1 acceptance"}
    return {"file_schema": sch, "contract": "unknown", "schema_valid": False, "integrity_valid": False,
            "provenance_valid": False, "native_success": False, "diagnostic_evidence_valid": False,
            "acceptance_eligible": False, "errors": ["unsupported or missing schema version"]}


def main(paths):
    if not paths:
        print(json.dumps({"error": "no input files", "accepted": 0}))
        return 2
    bad = 0
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception as ex:
            print(json.dumps({"file": p, "schema_valid": False, "integrity_valid": False, "provenance_valid": False,
                              "native_success": False, "diagnostic_evidence_valid": False,
                              "acceptance_eligible": False, "errors": ["unreadable or malformed JSON: %s" % str(ex)[:200]]}))
            bad += 1
            continue
        try:
            v = validate_doc(doc)
        except Exception as ex:
            v = {"schema_valid": False, "integrity_valid": False, "provenance_valid": False,
                 "native_success": False, "diagnostic_evidence_valid": False, "acceptance_eligible": False,
                 "errors": ["validator exception: %s" % str(ex)[:200]]}
        print(json.dumps({"file": p, **v}))
        if not v.get("acceptance_eligible"):
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
