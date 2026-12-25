"""Requirement package integrity validator (INF-411..414 v3 packages).

Machine-enforces requirement identity, authoritative criterion identity/count,
AST-backed symbol/test existence, path containment, duplicate rejection,
actual Git revision provenance, execution-record-bound outcomes, manifest
completeness/integrity, structured approval/reviewer provenance, resource
bounds, deterministic malformed-input handling and verdict rules.

The validator never infers VERIFIED from passing tests and never treats a
synthetic fixture as provenance-qualified evidence.
"""
import ast
import hashlib
import json
import os
import re

try:
    from . import test_evidence as _test_evidence
except Exception:  # pragma: no cover - defensive import boundary
    _test_evidence = None

HEX40 = re.compile(r"^[0-9a-f]{40}$")
ALLOWED_VERDICTS = {"PARTIAL", "INSUFFICIENT", "REJECTED", "PROPOSED"}
ALLOWED_APPROVAL = ("PROPOSED — OWNER APPROVAL PENDING", "OWNER-APPROVED (documented)")
ALLOWED_INDEPENDENCE = ("unresolved-F006", "independent")
ALLOWED_PACKAGE_KINDS = ("draft", "qualification")
ALLOWED_OUTCOMES = {
    "pass", "failure", "error", "skip", "expected_failure", "unexpected_success",
    "passed", "failed", "skipped", "unexecuted", "not_run",
}
OUTCOME_ALIASES = {
    "passed": "pass", "failed": "failure", "skipped": "skip",
}
OWNER_IDENTITIES = {"Jonathan Powell", "jayprophit"}
MAX_PACKAGES = 1000
MAX_CRITERIA = 100
MAX_LIST_ITEMS = 1000
MAX_ARTIFACT_BYTES = 5_000_000
MAX_MANIFEST_LINES = 10_000
DEFAULT_CRITERIA_REGISTRY = "registry/REQUIREMENT_CRITERIA.json"

TOP_LEVEL_REQUIRED = {"schema", "generated_from_revision", "status", "packages"}
TOP_LEVEL_ALLOWED = set(TOP_LEVEL_REQUIRED)
PACKAGE_REQUIRED = {
    "requirement_id", "name", "registry_status", "capability_refs",
    "reviewed_source_revision", "execution_revision", "approval_status",
    "approval_evidence", "normative_specification", "reviewer_independence",
    "proposed_verdict", "criteria_approval_note", "expected_criteria_count",
    "criteria", "implementation_symbols", "supplementary_observed_tests",
    "historical_supplementary_classification", "oracle_method_counts",
    "evidence_manifest", "unsupported_functionality", "known_limitations",
    "outstanding_blockers",
}
PACKAGE_ALLOWED = PACKAGE_REQUIRED | {
    "reviewer_independence_evidence", "test_outcomes", "execution_record",
    "package_kind",
}
CRITERION_REQUIRED = {"id", "text", "assertions", "evidence_logs"}
CRITERION_ALLOWED = set(CRITERION_REQUIRED)
NORMATIVE_REQUIRED = {"proposal", "recovery", "status"}
NORMATIVE_ALLOWED = set(NORMATIVE_REQUIRED)
APPROVAL_REQUIRED = {
    "schema", "approval_id", "owner", "decision", "approved_at", "scope",
    "specification_revision", "criteria",
}
APPROVAL_ALLOWED = set(APPROVAL_REQUIRED)
REVIEWER_REQUIRED = {
    "schema", "reviewer", "implementer", "independent",
    "implementation_revision", "scope", "attestation", "reviewed_at",
}
REVIEWER_ALLOWED = set(REVIEWER_REQUIRED)


def _root_real(root):
    if not isinstance(root, str) or not root:
        return None
    try:
        return os.path.realpath(os.path.abspath(root))
    except (OSError, TypeError, ValueError):
        return None


def _resolve_safe(root, rel):
    """Return an absolute contained path for a repository-relative path, or None."""
    base = _root_real(root)
    if base is None or not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    if os.path.isabs(rel) or "\\" in rel:
        return None
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    full = os.path.realpath(os.path.join(base, rel))
    if full != base and not full.startswith(base + os.sep):
        return None
    return full


def _exists(root, rel):
    full = _resolve_safe(root, rel)
    return bool(full and os.path.isfile(full))


def _size_ok(full, limit=MAX_ARTIFACT_BYTES):
    try:
        return os.path.getsize(full) <= limit
    except OSError:
        return False


def _sha256(root, rel):
    full = _resolve_safe(root, rel)
    if not full or not os.path.isfile(full) or not _size_ok(full):
        return None
    try:
        h = hashlib.sha256()
        with open(full, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _text(root, rel):
    full = _resolve_safe(root, rel)
    if not full or not os.path.isfile(full) or not _size_ok(full):
        return None
    try:
        with open(full, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def _read_small_file(path, limit=65536):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > limit:
            return None
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def _git_head(root):
    """Resolve the actual repository HEAD without subprocesses."""
    base = _root_real(root)
    if base is None:
        return None
    gitpath = os.path.join(base, ".git")
    gitdir = None
    if os.path.isfile(gitpath):
        raw = _read_small_file(gitpath)
        if raw:
            m = re.match(r"^gitdir:\s*(.+?)\s*$", raw.strip())
            if m:
                candidate = os.path.realpath(os.path.join(base, m.group(1)))
                if candidate == base or candidate.startswith(base + os.sep):
                    gitdir = candidate
    elif os.path.isdir(gitpath):
        gitdir = gitpath
    if not gitdir:
        return None
    head = _read_small_file(os.path.join(gitdir, "HEAD"))
    if not head:
        return None
    head = head.strip()
    if HEX40.match(head.lower()):
        return head.lower()
    m = re.match(r"^ref:\s*(refs/\S+)$", head)
    if not m:
        return None
    ref_rel = m.group(1)
    full_ref = _resolve_safe(gitdir, ref_rel)
    if full_ref and os.path.isfile(full_ref):
        val = _read_small_file(full_ref)
        if val and HEX40.match(val.strip().lower()):
            return val.strip().lower()
    packed = _read_small_file(os.path.join(gitdir, "packed-refs"), limit=1_000_000)
    if packed:
        for line in packed.splitlines():
            if not line or line.startswith("#") or line.startswith("^"):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[1].strip() == ref_rel and HEX40.match(parts[0].lower()):
                return parts[0].lower()
    return None


def _as_list(value):
    return value if isinstance(value, list) else []


def _is_str_list(value, allow_empty=True):
    return (isinstance(value, list) and (allow_empty or bool(value))
            and all(isinstance(x, str) and x for x in value))


def _is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _ast_for(root, rel):
    if not isinstance(rel, str) or not rel.endswith(".py"):
        return None
    src = _text(root, rel)
    if src is None:
        return None
    try:
        return ast.parse(src, filename=rel)
    except (SyntaxError, ValueError):
        return None


def _symbol_ok(root, spec):
    if not isinstance(spec, str) or spec.count(":") != 1:
        return False
    path, sym = spec.split(":", 1)
    if not re.match(r"^[A-Za-z_]\w*$", sym):
        return False
    tree = _ast_for(root, path)
    if tree is None:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                and node.name == sym:
            return True
    return False


def _test_ok(root, ident):
    """True only when ident names a real ``Class.test_*`` method parsed by AST."""
    if not isinstance(ident, str) or ident.count("::") != 1:
        return False
    path, qual = ident.split("::", 1)
    if qual.count(".") != 1:
        return False
    cls, meth = qual.split(".", 1)
    if not re.match(r"^[A-Za-z_]\w*$", cls) or not re.match(r"^[A-Za-z_]\w*$", meth):
        return False
    if not meth.startswith("test_"):
        return False
    tree = _ast_for(root, path)
    if tree is None:
        return False
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and child.name == meth:
                    return True
    return False


def _count_tests(root, rel):
    tree = _ast_for(root, rel)
    if tree is None:
        return -1
    count = 0
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name.startswith("test_"):
            count += 1
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and child.name.startswith("test_"):
                    count += 1
    return count


def _normalize_criteria_row(row, errors, prefix):
    if not isinstance(row, dict):
        errors.append("%s: criteria registry row must be an object" % prefix)
        return None
    rid = row.get("requirement_id")
    if not _is_nonempty_str(rid):
        errors.append("%s: criteria registry requirement_id missing" % prefix)
        return None
    ids = row.get("ids")
    if ids is None and isinstance(row.get("criteria"), list):
        ids = [c.get("id") if isinstance(c, dict) else None for c in row["criteria"]]
    if not isinstance(ids, list) or not ids or not all(isinstance(x, str) and x for x in ids):
        errors.append("%s/%s: criteria registry ids missing or malformed" % (prefix, rid))
        return None
    if len(ids) > MAX_CRITERIA:
        errors.append("%s/%s: criteria registry count exceeds resource bound" % (prefix, rid))
        return None
    if len(ids) != len(set(ids)):
        errors.append("%s/%s: duplicate criteria registry ids" % (prefix, rid))
        return None
    if "count" in row and (not isinstance(row.get("count"), int) or isinstance(row.get("count"), bool)
                           or row.get("count") != len(ids)):
        errors.append("%s/%s: criteria registry count does not match ids" % (prefix, rid))
        return None
    return rid, {"ids": list(ids), "count": len(ids)}


def _normalize_criteria_registry(obj, errors):
    out = {}
    if not isinstance(obj, dict):
        errors.append("criteria registry: must be a JSON object")
        return out
    if obj.get("schema") not in (None, "requirement-criteria/v1"):
        errors.append("criteria registry: schema must be requirement-criteria/v1")
    rows = obj.get("requirements")
    if not isinstance(rows, list) or not rows:
        errors.append("criteria registry: requirements must be a non-empty list")
        return out
    if len(rows) > MAX_PACKAGES:
        errors.append("criteria registry: requirement count exceeds resource bound")
        return out
    for row in rows:
        item = _normalize_criteria_row(row, errors, "criteria registry")
        if item is None:
            continue
        rid, data = item
        if rid in out:
            errors.append("criteria registry: duplicate requirement identifier: %s" % rid)
            continue
        out[rid] = data
    return out


def _normalize_criteria_argument(value, errors):
    """Accept either a registry document or a rid -> ids/mapping dictionary."""
    if isinstance(value, dict) and "requirements" in value:
        return _normalize_criteria_registry(value, errors)
    out = {}
    if not isinstance(value, dict):
        errors.append("authoritative criteria: must be an object")
        return out
    for rid, item in sorted(value.items(), key=lambda kv: str(kv[0])):
        if not _is_nonempty_str(rid):
            errors.append("authoritative criteria: requirement id must be a string")
            continue
        if isinstance(item, list):
            row = {"requirement_id": rid, "ids": item}
        elif isinstance(item, dict):
            row = dict(item)
            row["requirement_id"] = rid
        else:
            errors.append("authoritative criteria/%s: invalid entry" % rid)
            continue
        normalized = _normalize_criteria_row(row, errors, "authoritative criteria")
        if normalized:
            out[normalized[0]] = normalized[1]
    return out


def _load_authoritative_criteria(root, path, errors):
    if _resolve_safe(root, path) is None:
        errors.append("criteria registry: unsafe path: %r" % path)
        return {}
    if not _exists(root, path):
        errors.append("criteria registry: missing authoritative registry: %s" % path)
        return {}
    text = _text(root, path)
    if text is None:
        errors.append("criteria registry: unreadable or exceeds resource bound")
        return {}
    try:
        obj = json.loads(text)
    except (ValueError, TypeError) as exc:
        errors.append("criteria registry: invalid JSON: %s" % exc.__class__.__name__)
        return {}
    return _normalize_criteria_registry(obj, errors)


def _schema_payload(payload, errors):
    if not isinstance(payload, dict):
        errors.append("payload: must be a JSON object")
        return False
    for key in sorted(set(payload) - TOP_LEVEL_ALLOWED, key=str):
        errors.append("payload: unknown field %s" % key)
    for key in sorted(TOP_LEVEL_REQUIRED - set(payload)):
        errors.append("payload: missing required field %s" % key)
    if payload.get("schema") != "requirement-packages/v3":
        errors.append("payload: schema must be requirement-packages/v3")
    rev = payload.get("generated_from_revision")
    if not isinstance(rev, str) or not HEX40.match(rev):
        errors.append("payload: generated_from_revision must be a full 40-hex commit")
    if not _is_nonempty_str(payload.get("status")):
        errors.append("payload: status missing")
    packages = payload.get("packages")
    if not isinstance(packages, list):
        errors.append("payload: packages must be a list")
        return False
    if not packages:
        errors.append("packages list missing or empty")
        return False
    if len(packages) > MAX_PACKAGES:
        errors.append("payload: package count exceeds resource bound")
        return False
    return True


def _schema_crosswalk(crosswalk, errors):
    if not isinstance(crosswalk, dict):
        errors.append("crosswalk: must be a JSON object")
        return {}
    requirements = crosswalk.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        errors.append("crosswalk: requirements must be a non-empty list")
        return {}
    reqs = {}
    for row in requirements:
        if not isinstance(row, dict):
            errors.append("crosswalk: requirement row must be an object")
            continue
        rid = row.get("requirement_id")
        if not _is_nonempty_str(rid):
            errors.append("crosswalk: requirement_id missing or not a string")
            continue
        if rid in reqs:
            errors.append("crosswalk: duplicate requirement identifier: %s" % rid)
            continue
        if not _is_nonempty_str(row.get("name")):
            errors.append("crosswalk/%s: name missing" % rid)
        if not _is_nonempty_str(row.get("registry_status")):
            errors.append("crosswalk/%s: registry_status missing" % rid)
        rev = row.get("reviewed_source_revision")
        if rev is not None and (not isinstance(rev, str) or not HEX40.match(rev)):
            errors.append("crosswalk/%s: reviewed_source_revision must be a full 40-hex commit when present" % rid)
        refs = row.get("capability_refs", [])
        if not _is_str_list(refs):
            errors.append("crosswalk/%s: capability_refs must be a list of strings" % rid)
        reqs[rid] = row
    return reqs


def _schema_package(pkg, errors, tag):
    if not isinstance(pkg, dict):
        errors.append("%s: package must be an object" % tag)
        return False
    for key in sorted(set(pkg) - PACKAGE_ALLOWED, key=str):
        errors.append("%s: unknown package field %s" % (tag, key))
    for key in sorted(PACKAGE_REQUIRED - set(pkg)):
        errors.append("%s: missing required field %s" % (tag, key))
    criteria = pkg.get("criteria")
    criteria_len = len(criteria) if isinstance(criteria, list) else -1
    expected = pkg.get("expected_criteria_count")
    checks = [
        ("requirement_id", _is_nonempty_str(pkg.get("requirement_id")), "requirement_id must be a non-empty string"),
        ("name", _is_nonempty_str(pkg.get("name")), "name must be a non-empty string"),
        ("registry_status", _is_nonempty_str(pkg.get("registry_status")), "registry_status must be a non-empty string"),
        ("capability_refs", _is_str_list(pkg.get("capability_refs")), "capability_refs must be a list of strings"),
        ("reviewed_source_revision", isinstance(pkg.get("reviewed_source_revision"), str) and bool(HEX40.match(pkg.get("reviewed_source_revision", ""))), "reviewed_source_revision must be a full 40-hex commit"),
        ("execution_revision", isinstance(pkg.get("execution_revision"), str) and bool(HEX40.match(pkg.get("execution_revision", ""))), "execution_revision missing or not a full 40-hex commit"),
        ("approval_status", _is_nonempty_str(pkg.get("approval_status")), "approval_status must be a string"),
        ("approval_evidence", _is_nonempty_str(pkg.get("approval_evidence")), "approval_evidence must be a non-empty string"),
        ("normative_specification", isinstance(pkg.get("normative_specification"), dict), "normative_specification must be an object"),
        ("reviewer_independence", _is_nonempty_str(pkg.get("reviewer_independence")), "reviewer_independence must be a string"),
        ("proposed_verdict", _is_nonempty_str(pkg.get("proposed_verdict")), "proposed_verdict must be a string"),
        ("criteria_approval_note", _is_nonempty_str(pkg.get("criteria_approval_note")), "criteria_approval_note must be a string"),
        ("expected_criteria_count", isinstance(expected, int) and not isinstance(expected, bool) and 1 <= expected <= MAX_CRITERIA, "expected_criteria_count must be an integer within resource bounds"),
        ("criteria", isinstance(criteria, list) and bool(criteria) and criteria_len <= MAX_CRITERIA, "criteria must be a non-empty list within resource bounds"),
        ("implementation_symbols", _is_str_list(pkg.get("implementation_symbols"), False) and len(_as_list(pkg.get("implementation_symbols"))) <= MAX_LIST_ITEMS, "implementation_symbols must be a non-empty bounded list of strings"),
        ("supplementary_observed_tests", _is_str_list(pkg.get("supplementary_observed_tests")) and len(_as_list(pkg.get("supplementary_observed_tests"))) <= MAX_LIST_ITEMS, "supplementary_observed_tests must be a bounded list of strings"),
        ("historical_supplementary_classification", isinstance(pkg.get("historical_supplementary_classification"), dict) and bool(pkg.get("historical_supplementary_classification")), "historical_supplementary_classification must be a non-empty object"),
        ("oracle_method_counts", isinstance(pkg.get("oracle_method_counts"), dict) and bool(pkg.get("oracle_method_counts")) and len(pkg.get("oracle_method_counts")) <= MAX_LIST_ITEMS, "oracle_method_counts must be a non-empty bounded object"),
        ("evidence_manifest", _is_nonempty_str(pkg.get("evidence_manifest")), "evidence_manifest must be a non-empty string"),
        ("unsupported_functionality", _is_str_list(pkg.get("unsupported_functionality"), False) and len(_as_list(pkg.get("unsupported_functionality"))) <= MAX_LIST_ITEMS, "unsupported_functionality must be a non-empty bounded list of strings"),
        ("known_limitations", _is_str_list(pkg.get("known_limitations")), "known_limitations must be a list of strings"),
        ("outstanding_blockers", _is_str_list(pkg.get("outstanding_blockers")), "outstanding_blockers must be a list of strings"),
    ]
    if "package_kind" in pkg and pkg.get("package_kind") not in ALLOWED_PACKAGE_KINDS:
        errors.append("%s: package_kind must be draft or qualification" % tag)
    if "execution_record" in pkg and not _is_nonempty_str(pkg.get("execution_record")):
        errors.append("%s: execution_record must be a non-empty string" % tag)
    if "test_outcomes" in pkg and not isinstance(pkg.get("test_outcomes"), dict):
        errors.append("%s: test_outcomes must be an object" % tag)
    for _field, ok, msg in checks:
        if not ok:
            errors.append("%s: %s" % (tag, msg))
    return True


def _schema_normative(pkg, errors, tag):
    spec = pkg.get("normative_specification")
    if not isinstance(spec, dict):
        return
    for key in sorted(set(spec) - NORMATIVE_ALLOWED, key=str):
        errors.append("%s: normative_specification unknown field %s" % (tag, key))
    for key in sorted(NORMATIVE_REQUIRED - set(spec)):
        errors.append("%s: normative_specification missing field %s" % (tag, key))
    for key in ("proposal", "recovery"):
        if not _is_nonempty_str(spec.get(key)):
            errors.append("%s: normative_specification %s path missing" % (tag, key))
    status = spec.get("status")
    if status not in ALLOWED_APPROVAL:
        errors.append("%s: normative_specification status invalid" % tag)
    elif pkg.get("approval_status") in ALLOWED_APPROVAL and status != pkg.get("approval_status"):
        errors.append("%s: normative_specification status does not match approval_status" % tag)


def _load_json_ref(root, rel, errors, tag, label):
    if not _is_nonempty_str(rel) or _resolve_safe(root, rel) is None:
        errors.append("%s: unsafe or missing %s path" % (tag, label))
        return None
    if not _exists(root, rel):
        errors.append("%s: %s file missing: %s" % (tag, label, rel))
        return None
    text = _text(root, rel)
    if text is None:
        errors.append("%s: %s unreadable or exceeds resource bound: %s" % (tag, label, rel))
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError) as exc:
        errors.append("%s: %s invalid JSON: %s" % (tag, label, exc.__class__.__name__))
        return None


def _validate_paths_for_package(pkg, root, errors, tag, referenced):
    """Validate path containment and collect every referenced artifact path."""
    def add_path(rel, label, must_exist=True):
        if not _is_nonempty_str(rel):
            errors.append("%s: %s missing or not a string" % (tag, label))
            return False
        if _resolve_safe(root, rel) is None:
            errors.append("%s: unsafe %s path: %s" % (tag, label, rel))
            return False
        referenced.add(rel)
        if must_exist and not _exists(root, rel):
            errors.append("%s: %s missing: %s" % (tag, label, rel))
            return False
        return True

    spec = pkg.get("normative_specification")
    if isinstance(spec, dict):
        add_path(spec.get("proposal"), "normative proposal")
        add_path(spec.get("recovery"), "normative recovery")

    add_path(pkg.get("approval_evidence"), "approval_evidence")
    if _is_nonempty_str(pkg.get("execution_record")):
        add_path(pkg.get("execution_record"), "execution_record")
    if _is_nonempty_str(pkg.get("reviewer_independence_evidence")):
        add_path(pkg.get("reviewer_independence_evidence"), "reviewer_independence_evidence")

    for spec_item in _as_list(pkg.get("implementation_symbols")):
        if not isinstance(spec_item, str) or spec_item.count(":") != 1:
            errors.append("%s: malformed implementation symbol: %r" % (tag, spec_item))
            continue
        path = spec_item.split(":", 1)[0]
        add_path(path, "implementation symbol file")

    for ident in _as_list(pkg.get("supplementary_observed_tests")):
        if not isinstance(ident, str) or ident.count("::") != 1:
            errors.append("%s: malformed supplementary test identity: %r" % (tag, ident))
            continue
        add_path(ident.split("::", 1)[0], "supplementary test file")

    for c in _as_list(pkg.get("criteria")):
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        for ident in _as_list(c.get("assertions")):
            if not isinstance(ident, str) or ident.count("::") != 1:
                errors.append("%s/%s: malformed assertion test identity: %r" % (tag, cid, ident))
                continue
            add_path(ident.split("::", 1)[0], "assertion test file")
        for log in _as_list(c.get("evidence_logs")):
            add_path(log, "evidence log")

    omc = pkg.get("oracle_method_counts")
    if isinstance(omc, dict):
        for rel in sorted(omc, key=str):
            add_path(rel, "oracle method count file")

    outcomes = pkg.get("test_outcomes")
    if isinstance(outcomes, dict):
        for ident in sorted(outcomes, key=str):
            if not isinstance(ident, str) or ident.count("::") != 1:
                errors.append("%s: malformed test outcome identity: %r" % (tag, ident))
                continue
            add_path(ident.split("::", 1)[0], "test outcome test file")


def _parse_manifest(root, manifest, errors, tag):
    if not _is_nonempty_str(manifest) or _resolve_safe(root, manifest) is None:
        errors.append("%s: evidence manifest missing or unsafe" % tag)
        return None
    if not _exists(root, manifest):
        errors.append("%s: evidence manifest missing" % tag)
        return None
    text = _text(root, manifest)
    if text is None:
        errors.append("%s: evidence manifest unreadable or exceeds resource bound" % tag)
        return None
    lines = text.splitlines()
    if len(lines) > MAX_MANIFEST_LINES:
        errors.append("%s: evidence manifest exceeds line bound" % tag)
        return None
    entries = {}
    for line in lines:
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            errors.append("%s: malformed manifest line" % tag)
            continue
        digest, rel = parts[0], parts[1].strip()
        if not isinstance(rel, str) or not rel:
            errors.append("%s: malformed manifest artifact path" % tag)
            continue
        if rel in entries:
            errors.append("%s: duplicate manifest artifact: %s" % (tag, rel))
            continue
        if _resolve_safe(root, rel) is None:
            errors.append("%s: unsafe manifest artifact path: %s" % (tag, rel))
            continue
        entries[rel] = digest
        if not _exists(root, rel):
            errors.append("%s: manifest artifact missing: %s" % (tag, rel))
            continue
        full = _resolve_safe(root, rel)
        if full and not _size_ok(full):
            errors.append("%s: manifest artifact exceeds resource bound: %s" % (tag, rel))
            continue
        got = _sha256(root, rel)
        if got is None:
            errors.append("%s: manifest artifact unreadable: %s" % (tag, rel))
        elif got != digest:
            errors.append("%s: manifest digest mismatch for %s" % (tag, rel))
    return entries


def _validate_approval(pkg, root, errors, tag, reqs, auth, referenced):
    approval = pkg.get("approval_status")
    if approval not in ALLOWED_APPROVAL:
        errors.append("%s: invalid approval status wording" % tag)
    rel = pkg.get("approval_evidence")
    if not _is_nonempty_str(rel) or _resolve_safe(root, rel) is None:
        errors.append("%s: unsafe approval_evidence path: %s" % (tag, rel))
        return
    if not _exists(root, rel):
        if approval != "PROPOSED — OWNER APPROVAL PENDING":
            errors.append("%s: approval asserted without existing owner approval evidence" % tag)
        else:
            errors.append("%s: approval_evidence file missing: %s" % (tag, rel))
        return
    if approval == "PROPOSED — OWNER APPROVAL PENDING":
        return
    doc = _load_json_ref(root, rel, errors, tag, "approval_evidence")
    if not isinstance(doc, dict):
        errors.append("%s: approval evidence must be structured owner-approval/v1 JSON" % tag)
        return
    for key in sorted(set(doc) - APPROVAL_ALLOWED, key=str):
        errors.append("%s: approval evidence unknown field %s" % (tag, key))
    for key in sorted(APPROVAL_REQUIRED - set(doc)):
        errors.append("%s: approval evidence missing field %s" % (tag, key))
    if doc.get("schema") != "owner-approval/v1":
        errors.append("%s: approval evidence schema must be owner-approval/v1" % tag)
    if not _is_nonempty_str(doc.get("approval_id")):
        errors.append("%s: approval_id missing" % tag)
    if doc.get("owner") not in OWNER_IDENTITIES:
        errors.append("%s: approval owner identity not recognised" % tag)
    if doc.get("decision") != "APPROVED":
        errors.append("%s: approval decision must be APPROVED" % tag)
    if not _is_nonempty_str(doc.get("approved_at")):
        errors.append("%s: approval approved_at missing" % tag)
    scope = doc.get("scope")
    if not _is_str_list(scope, False) or len(scope) > MAX_LIST_ITEMS:
        errors.append("%s: approval scope must be a non-empty bounded list" % tag)
    else:
        if pkg.get("requirement_id") not in scope:
            errors.append("%s: approval scope does not include requirement" % tag)
        if any(x not in reqs for x in scope):
            errors.append("%s: approval scope contains unknown requirement" % tag)
    spec_rev = doc.get("specification_revision")
    if not isinstance(spec_rev, str) or not HEX40.match(spec_rev):
        errors.append("%s: approval specification_revision must be a full 40-hex commit" % tag)
    elif spec_rev != pkg.get("reviewed_source_revision"):
        errors.append("%s: approval specification_revision does not match reviewed_source_revision" % tag)
    approved_criteria = doc.get("criteria")
    if not _is_str_list(approved_criteria, False) or len(approved_criteria) > MAX_CRITERIA:
        errors.append("%s: approval criteria must be a non-empty bounded list" % tag)
    else:
        rid = pkg.get("requirement_id")
        expected = auth.get(rid, {}).get("ids")
        if expected is None:
            errors.append("%s: approval criteria cannot be verified without authoritative criteria registry" % tag)
        elif sorted(set(approved_criteria)) != sorted(expected) or len(approved_criteria) != len(set(approved_criteria)):
            errors.append("%s: approval criteria do not match authoritative criterion IDs" % tag)


def _validate_reviewer(pkg, root, errors, tag):
    indep = pkg.get("reviewer_independence")
    if indep not in ALLOWED_INDEPENDENCE:
        errors.append("%s: reviewer_independence not classified" % tag)
        return
    if indep != "independent":
        return
    rel = pkg.get("reviewer_independence_evidence")
    if not _is_nonempty_str(rel):
        errors.append("%s: independent reviewer claim without evidence" % tag)
        return
    doc = _load_json_ref(root, rel, errors, tag, "reviewer_independence_evidence")
    if not isinstance(doc, dict):
        errors.append("%s: reviewer independence evidence must be structured reviewer-independence/v1 JSON" % tag)
        return
    for key in sorted(set(doc) - REVIEWER_ALLOWED, key=str):
        errors.append("%s: reviewer evidence unknown field %s" % (tag, key))
    for key in sorted(REVIEWER_REQUIRED - set(doc)):
        errors.append("%s: reviewer evidence missing field %s" % (tag, key))
    if doc.get("schema") != "reviewer-independence/v1":
        errors.append("%s: reviewer evidence schema must be reviewer-independence/v1" % tag)
    reviewer = doc.get("reviewer")
    implementer = doc.get("implementer")
    if not _is_nonempty_str(reviewer) or not _is_nonempty_str(implementer):
        errors.append("%s: reviewer evidence requires reviewer and implementer identities" % tag)
    elif reviewer.strip().lower() == implementer.strip().lower():
        errors.append("%s: reviewer identity equals implementer identity" % tag)
    if doc.get("independent") is not True:
        errors.append("%s: reviewer evidence must assert independent=true" % tag)
    rev = doc.get("implementation_revision")
    if not isinstance(rev, str) or not HEX40.match(rev):
        errors.append("%s: reviewer implementation_revision malformed" % tag)
    elif rev != pkg.get("execution_revision"):
        errors.append("%s: reviewer implementation_revision does not match package execution_revision" % tag)
    scope = doc.get("scope")
    if not _is_str_list(scope, False) or len(scope) > MAX_LIST_ITEMS:
        errors.append("%s: reviewer scope must be a non-empty bounded list" % tag)
    elif pkg.get("requirement_id") not in scope:
        errors.append("%s: reviewer scope does not include requirement" % tag)
    if not _is_nonempty_str(doc.get("attestation")):
        errors.append("%s: reviewer attestation missing" % tag)
    if not _is_nonempty_str(doc.get("reviewed_at")):
        errors.append("%s: reviewer reviewed_at missing" % tag)


def _validate_execution_record(pkg, root, errors, tag):
    rel = pkg.get("execution_record")
    if rel is None:
        return None
    doc = _load_json_ref(root, rel, errors, tag, "execution_record")
    if not isinstance(doc, dict):
        return None
    if doc.get("schema") != "engineering/test-evidence/v3.1":
        errors.append("%s: execution_record schema must be engineering/test-evidence/v3.1" % tag)
        return None
    revision = doc.get("revision")
    if not isinstance(revision, dict):
        errors.append("%s: execution_record revision missing" % tag)
    else:
        impl = revision.get("implementation")
        if not isinstance(impl, str) or not HEX40.match(impl):
            errors.append("%s: execution_record implementation revision malformed" % tag)
        elif impl != pkg.get("execution_revision"):
            errors.append("%s: execution_record revision does not match package execution_revision" % tag)
    if _test_evidence is None:
        errors.append("%s: structured evidence validation authority unavailable" % tag)
        return None
    try:
        validation = doc.get("validation") if isinstance(doc.get("validation"), dict) else {}
        native_ok = validation.get("native_was_successful")
        if not isinstance(native_ok, bool):
            rows = _as_list(doc.get("tests"))
            failing = any(isinstance(r, dict) and r.get("outcome") in ("failure", "error", "unexpected_success") for r in rows)
            loader_errors = (doc.get("discovery") or {}).get("loader_errors") if isinstance(doc.get("discovery"), dict) else []
            native_ok = (not failing) and not loader_errors
        ev_errors = _test_evidence.validate(doc, native_ok)
    except Exception as exc:
        errors.append("%s: execution_record validation failed deterministically: %s" % (tag, exc.__class__.__name__))
        return None
    for msg in ev_errors:
        errors.append("%s: execution_record invalid: %s" % (tag, msg))
    if validation.get("valid_evidence") is not True:
        errors.append("%s: execution_record validation.valid_evidence must be true" % tag)
    outcomes = {}
    for row in _as_list(doc.get("tests")):
        if not isinstance(row, dict):
            continue
        ident = row.get("id")
        outcome = row.get("outcome")
        if not isinstance(ident, str) or not isinstance(outcome, str):
            errors.append("%s: execution_record test row malformed" % tag)
            continue
        if ident in outcomes:
            errors.append("%s: execution_record duplicate test id: %s" % (tag, ident))
            continue
        if outcome not in _test_evidence.VALID:
            errors.append("%s: execution_record unknown outcome for %s" % (tag, ident))
            continue
        outcomes[ident] = outcome
    return outcomes


def _is_qualification_package(pkg, payload):
    kind = pkg.get("package_kind")
    if kind == "qualification":
        return True
    if kind == "draft":
        return False
    status = str(payload.get("status", "")).upper()
    return "QUALIFICATION" in status and "DRAFT" not in status


def _validate_outcomes(pkg, root, errors, tag, record_outcomes, actual_head, payload):
    outcomes = pkg.get("test_outcomes")
    qualification = _is_qualification_package(pkg, payload)
    assertion_ids = set()
    for c in _as_list(pkg.get("criteria")):
        if isinstance(c, dict):
            for a in _as_list(c.get("assertions")):
                if isinstance(a, str):
                    assertion_ids.add(a)
    if outcomes is None:
        if qualification:
            errors.append("%s: qualification package requires test_outcomes" % tag)
        return
    if not isinstance(outcomes, dict):
        errors.append("%s: test_outcomes must be an object" % tag)
        return
    if len(outcomes) > MAX_LIST_ITEMS:
        errors.append("%s: test_outcomes exceeds resource bound" % tag)
        return
    if pkg.get("execution_record") is None:
        errors.append("%s: test_outcomes requires bound execution_record" % tag)
    rev = pkg.get("execution_revision")
    for ident in sorted(outcomes, key=str):
        record = outcomes.get(ident)
        if not isinstance(ident, str):
            errors.append("%s: test outcome identity must be a string" % tag)
            continue
        if not _test_ok(root, ident):
            errors.append("%s: test outcome references unknown test identity: %s" % (tag, ident))
        if not isinstance(record, dict):
            errors.append("%s: test outcome for %s must be an object" % (tag, ident))
            continue
        status = record.get("status")
        normalized = OUTCOME_ALIASES.get(status, status)
        if status not in ALLOWED_OUTCOMES:
            errors.append("%s: invalid test outcome status for %s" % (tag, ident))
        outcome_rev = record.get("revision")
        if not isinstance(outcome_rev, str) or not HEX40.match(outcome_rev):
            errors.append("%s: test outcome revision missing or malformed for %s" % (tag, ident))
        elif outcome_rev != rev:
            errors.append("%s: test outcome revision does not match package execution_revision for %s" % (tag, ident))
        elif actual_head and outcome_rev != actual_head:
            errors.append("%s: test outcome revision does not match repository HEAD for %s" % (tag, ident))
        if record_outcomes is not None:
            if ident not in record_outcomes:
                errors.append("%s: test outcome not found in execution_record: %s" % (tag, ident))
            elif normalized != record_outcomes[ident]:
                errors.append("%s: test outcome status disagrees with execution_record for %s" % (tag, ident))
        if qualification and normalized != "pass":
            errors.append("%s: qualification assertion outcome is not pass for %s" % (tag, ident))
    for ident in sorted(assertion_ids):
        if ident not in outcomes:
            errors.append("%s: missing actual test outcome for assertion: %s" % (tag, ident))


def validate_packages(payload, crosswalk, root, expected_revision=None,
                      authoritative_criteria=None,
                      criteria_registry_path=DEFAULT_CRITERIA_REGISTRY):
    errors = []
    if _root_real(root) is None:
        return ["root: invalid repository root"]
    if not _schema_payload(payload, errors):
        return sorted(set(errors))
    try:
        reqs = _schema_crosswalk(crosswalk, errors)
        actual_head = _git_head(root)
        if expected_revision is not None:
            if not isinstance(expected_revision, str) or not HEX40.match(expected_revision):
                errors.append("expected_revision: must be a full 40-hex commit")
            else:
                if payload.get("generated_from_revision") != expected_revision:
                    errors.append("payload: generated_from_revision does not match expected_revision")
                if actual_head and actual_head != expected_revision:
                    errors.append("expected_revision: does not match actual repository HEAD")
        if actual_head is None:
            if expected_revision is None:
                errors.append("execution revision provenance unavailable: repository HEAD could not be resolved")
            effective_head = expected_revision if isinstance(expected_revision, str) and HEX40.match(expected_revision) else None
        else:
            effective_head = actual_head
            if payload.get("generated_from_revision") != actual_head:
                errors.append("payload: generated_from_revision does not match actual repository HEAD")
        payload_rev = payload.get("generated_from_revision")

        if authoritative_criteria is None:
            auth = _load_authoritative_criteria(root, criteria_registry_path, errors)
        else:
            auth = _normalize_criteria_argument(authoritative_criteria, errors)

        seen_packages = set()
        for pkg in _as_list(payload.get("packages")):
            if not isinstance(pkg, dict):
                errors.append("<missing-id>: package must be an object")
                continue
            rid = pkg.get("requirement_id")
            tag = rid if isinstance(rid, str) and rid else "<missing-id>"
            if not _schema_package(pkg, errors, tag):
                continue
            if isinstance(rid, str):
                if rid in seen_packages:
                    errors.append("%s: duplicate package requirement_id" % tag)
                    continue
                seen_packages.add(rid)
            rec = reqs.get(rid) if isinstance(rid, str) else None
            if rec is None:
                errors.append("%s: unknown requirement identifier" % tag)
                continue

            _schema_normative(pkg, errors, tag)
            if pkg.get("name") != rec.get("name"):
                errors.append("%s: registered name mismatch (declared %r, registry %r)" %
                              (tag, pkg.get("name"), rec.get("name")))
            if pkg.get("registry_status") != rec.get("registry_status"):
                errors.append("%s: registry_status not echoed from crosswalk" % tag)
            if pkg.get("capability_refs") != rec.get("capability_refs", []):
                errors.append("%s: capability_refs do not match crosswalk" % tag)
            if pkg.get("reviewed_source_revision") != rec.get("reviewed_source_revision"):
                errors.append("%s: historical reviewed_source_revision not preserved" % tag)
            exec_rev = pkg.get("execution_revision")
            if not isinstance(exec_rev, str) or not HEX40.match(exec_rev):
                errors.append("%s: execution_revision missing or not a full 40-hex commit" % tag)
            elif payload_rev != exec_rev:
                errors.append("%s: execution_revision does not match generated_from_revision" % tag)
            elif effective_head and exec_rev != effective_head:
                errors.append("%s: execution_revision does not match actual repository HEAD" % tag)

            impl_symbols = _as_list(pkg.get("implementation_symbols"))
            seen_impl = set()
            for spec in impl_symbols:
                if not isinstance(spec, str):
                    errors.append("%s: malformed implementation symbol: %r" % (tag, spec))
                    continue
                if spec in seen_impl:
                    errors.append("%s: duplicate implementation symbol: %s" % (tag, spec))
                seen_impl.add(spec)
                if not _symbol_ok(root, spec):
                    errors.append("%s: implementation symbol missing: %s" % (tag, spec))
            supp = _as_list(pkg.get("supplementary_observed_tests"))
            seen_supp = set()
            for ident in supp:
                if not isinstance(ident, str):
                    errors.append("%s: malformed supplementary test identity: %r" % (tag, ident))
                    continue
                if ident in seen_supp:
                    errors.append("%s: duplicate supplementary test identity: %s" % (tag, ident))
                seen_supp.add(ident)
                if not _test_ok(root, ident):
                    errors.append("%s: supplementary test identity not found: %s" % (tag, ident))

            _validate_approval(pkg, root, errors, tag, reqs, auth, set())
            _validate_reviewer(pkg, root, errors, tag)

            verdict = pkg.get("proposed_verdict")
            if verdict not in ALLOWED_VERDICTS:
                errors.append("%s: unsupported verdict %r (VERIFIED cannot be derived from tests)" % (tag, verdict))
            if verdict == "PARTIAL" and not pkg.get("criteria"):
                errors.append("%s: PARTIAL verdict without criterion mappings" % tag)
            if not pkg.get("unsupported_functionality"):
                errors.append("%s: unsupported functionality not recorded" % tag)
            if not pkg.get("historical_supplementary_classification"):
                errors.append("%s: historical vs supplementary evidence classification missing" % tag)

            auth_entry = auth.get(rid)
            auth_ids = auth_entry.get("ids") if auth_entry else None
            auth_count = auth_entry.get("count") if auth_entry else None
            if auth_entry is None:
                errors.append("%s: authoritative criteria registry missing requirement" % tag)
            elif pkg.get("expected_criteria_count") != auth_count:
                errors.append("%s: expected_criteria_count does not match authoritative criteria registry" % tag)

            crit = _as_list(pkg.get("criteria"))
            ids = []
            for c in crit:
                if not isinstance(c, dict):
                    errors.append("%s: criterion must be an object" % tag)
                    continue
                for key in sorted(set(c) - CRITERION_ALLOWED, key=str):
                    errors.append("%s/%s: unknown criterion field %s" % (tag, c.get("id"), key))
                for key in sorted(CRITERION_REQUIRED - set(c)):
                    errors.append("%s/%s: criterion missing field %s" % (tag, c.get("id"), key))
                cid = c.get("id")
                ids.append(cid)
                if not isinstance(cid, str):
                    errors.append("%s: criterion id must be a string" % tag)
                    continue
                if cid in ids[:-1]:
                    errors.append("%s: duplicate criterion id: %s" % (tag, cid))
                if not cid.startswith(rid + "-AC"):
                    errors.append("%s: criterion ID with wrong requirement prefix" % tag)
                if not _is_nonempty_str(c.get("text")):
                    errors.append("%s/%s: criterion text missing" % (tag, cid))
                assertions = _as_list(c.get("assertions"))
                if not isinstance(c.get("assertions"), list) or not assertions:
                    errors.append("%s/%s: criterion has no assertion mapping" % (tag, cid))
                if len(assertions) > MAX_LIST_ITEMS:
                    errors.append("%s/%s: assertion mapping exceeds resource bound" % (tag, cid))
                seen_assertions = set()
                for a in assertions:
                    if not isinstance(a, str) or not a:
                        errors.append("%s/%s: malformed assertion mapping: %r" % (tag, cid, a))
                        continue
                    if a in seen_assertions:
                        errors.append("%s/%s: duplicate assertion mapping: %s" % (tag, cid, a))
                    seen_assertions.add(a)
                    if not _test_ok(root, a):
                        errors.append("%s/%s: assertion test identity not found: %s" % (tag, cid, a))
                logs = _as_list(c.get("evidence_logs"))
                if not isinstance(c.get("evidence_logs"), list) or not logs:
                    errors.append("%s/%s: criterion evidence_logs missing" % (tag, cid))
                if len(logs) > MAX_LIST_ITEMS:
                    errors.append("%s/%s: evidence_logs exceeds resource bound" % (tag, cid))
                seen_logs = set()
                for log in logs:
                    if not isinstance(log, str) or not log:
                        errors.append("%s/%s: malformed evidence log path" % (tag, cid))
                        continue
                    if log in seen_logs:
                        errors.append("%s/%s: duplicate evidence log: %s" % (tag, cid, log))
                    seen_logs.add(log)
                    if _resolve_safe(root, log) is None:
                        errors.append("%s/%s: unsafe evidence log path: %s" % (tag, cid, log))
                    elif not _exists(root, log):
                        errors.append("%s/%s: evidence log missing: %s" % (tag, cid, log))
            prefix = rid + "-AC"
            string_ids = sorted(i for i in ids if isinstance(i, str))
            expected_ids = sorted(auth_ids) if auth_ids is not None else []
            if any(isinstance(i, str) and not i.startswith(prefix) for i in ids):
                if not any("criterion ID with wrong requirement prefix" in e for e in errors if e.startswith(tag)):
                    errors.append("%s: criterion ID with wrong requirement prefix" % tag)
            if auth_ids is not None and string_ids != expected_ids:
                errors.append("%s: permanent criterion IDs incomplete: expected %s got %s" %
                              (tag, expected_ids, ids))
            if len(ids) != len(string_ids):
                errors.append("%s: criterion IDs contain malformed entries" % tag)

            omc = pkg.get("oracle_method_counts")
            if isinstance(omc, dict):
                for rel in sorted(omc, key=str):
                    claimed = omc.get(rel)
                    if not isinstance(rel, str) or _resolve_safe(root, rel) is None:
                        errors.append("%s: unsafe oracle file path: %s" % (tag, rel))
                        continue
                    if not isinstance(claimed, int) or isinstance(claimed, bool) or claimed < 0:
                        errors.append("%s: invalid oracle method count for %s" % (tag, rel))
                        continue
                    if not _exists(root, rel):
                        errors.append("%s: oracle file missing: %s" % (tag, rel))
                        continue
                    actual = _count_tests(root, rel)
                    if actual < 0:
                        errors.append("%s: oracle file unreadable or invalid Python: %s" % (tag, rel))
                    elif claimed != actual:
                        errors.append("%s: oracle method count wrong for %s (claimed %s, actual %s)" %
                                      (tag, rel, claimed, actual))

            referenced = set()
            _validate_paths_for_package(pkg, root, errors, tag, referenced)
            manifest_entries = _parse_manifest(root, pkg.get("evidence_manifest"), errors, tag)
            if manifest_entries is not None:
                for rel in sorted(referenced):
                    if rel not in manifest_entries:
                        errors.append("%s: manifest missing referenced artifact: %s" % (tag, rel))

            record_outcomes = _validate_execution_record(pkg, root, errors, tag)
            _validate_outcomes(pkg, root, errors, tag, record_outcomes, effective_head, payload)
        return sorted(set(errors))
    finally:
        pass


def load_and_validate(packages_path, crosswalk_path, root, expected_revision=None,
                      authoritative_criteria=None,
                      criteria_registry_path=DEFAULT_CRITERIA_REGISTRY):
    for label, rel in (("packages", packages_path), ("crosswalk", crosswalk_path)):
        if _resolve_safe(root, rel) is None:
            return ["%s: unsafe path: %r" % (label, rel)]
    payload = crosswalk = None
    try:
        with open(os.path.join(root, packages_path), encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError) as exc:
        return ["packages: failed to load: %s" % exc.__class__.__name__]
    try:
        with open(os.path.join(root, crosswalk_path), encoding="utf-8") as fh:
            crosswalk = json.load(fh)
    except (OSError, ValueError) as exc:
        return ["crosswalk: failed to load: %s" % exc.__class__.__name__]
    return validate_packages(
        payload, crosswalk, root, expected_revision=expected_revision,
        authoritative_criteria=authoritative_criteria,
        criteria_registry_path=criteria_registry_path)
