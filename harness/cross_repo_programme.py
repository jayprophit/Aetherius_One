"""Cross-repository programme policy and fail-closed publication report validation.

Authoritative inventory and requirement membership are loaded from repository
registries (XRP-013/014). Remote commits, dependencies, artifacts, CI, stage
evidence and reviewer independence require resolver callbacks (XRP-015..024).
"""
import json
import os
import re

SCHEMA = "cross-repo-publication-report/v1"
HASH_RE = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REQ_RE = re.compile(r"^INF-\d{3,4}$")
REQUIRED_FIELDS = (
    "repository", "branch", "requirements", "source_revision", "evidence_revision",
    "dependencies", "push", "readback", "ci", "independent_review", "remaining_work",
    "stage_status", "implementing_agent",
)
ALLOWED_REVIEW = {"verified", "rejected", "insufficient", "pending"}
PROTECTED_BRANCHES = {"main", "master"}
STAGE_KEYS = ("policy_propagation", "functional_implementation",
              "integration_qualification", "production_readiness")
STAGE_ALLOWED = {
    "policy_propagation": {"pending", "published", "blocked"},
    "functional_implementation": {"not_claimed", "in_progress", "implemented", "verified"},
    "integration_qualification": {"not_qualified", "qualified", "blocked"},
    "production_readiness": {"not_qualified", "qualified", "blocked"},
}
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _hash_ok(v):
    return isinstance(v, str) and HASH_RE.fullmatch(v) is not None


def _registry_paths(root):
    return (os.path.join(root, "registry", "CROSS_REPO_PROGRAMME.json"),
            os.path.join(root, "registry", "REQUIREMENT_CROSSWALK.json"))


def load_authorized_repositories(root=None):
    root = REPO_ROOT if root is None else root
    p, _ = _registry_paths(root)
    try:
        with open(p, encoding="utf-8") as fh:
            obj = json.load(fh)
        return {r["slug"] for r in obj.get("repositories", []) if isinstance(r, dict) and isinstance(r.get("slug"), str)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def load_authoritative_requirement_ids(root=None):
    root = REPO_ROOT if root is None else root
    _, p = _registry_paths(root)
    try:
        with open(p, encoding="utf-8") as fh:
            obj = json.load(fh)
        return {r["requirement_id"] for r in obj.get("requirements", [])
                if isinstance(r, dict) and isinstance(r.get("requirement_id"), str)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def _safe_rel_path(p):
    if not isinstance(p, str) or not p or "\x00" in p or "\\" in p or os.path.isabs(p):
        return False
    parts = p.split("/")
    return not any(x in ("", ".", "..") for x in parts)


def _verify_remote(report, errors, remote_head_resolver, commit_resolver):
    if not callable(remote_head_resolver):
        errors.append("authoritative remote_head_resolver is required")
        return
    if not callable(commit_resolver):
        errors.append("authoritative commit_resolver is required for exact historical revisions")
        return
    repo, branch = report.get("repository"), report.get("branch")
    try:
        head_res = remote_head_resolver(repo, branch)
        head_sha = head_res.get("sha") if isinstance(head_res, dict) else head_res
        ref = head_res.get("ref") if isinstance(head_res, dict) else None
    except Exception as exc:
        errors.append("remote_head_resolver failed: %s" % exc.__class__.__name__)
        return
    if not _hash_ok(head_sha):
        errors.append("remote_head_resolver did not return exact commit SHA")
    expected_ref = "refs/heads/%s" % branch
    push = report.get("push") if isinstance(report.get("push"), dict) else {}
    if push.get("confirmed") is not True:
        errors.append("push.confirmed must be true")
    if push.get("remote_ref") != expected_ref:
        errors.append("push.remote_ref must equal %s" % expected_ref)
    if ref is not None and ref != expected_ref:
        errors.append("remote resolver ref does not match reported branch")
    for key in ("source_revision", "evidence_revision"):
        rev = report.get(key)
        try:
            got = commit_resolver(repo, rev)
        except Exception as exc:
            errors.append("commit_resolver failed for %s: %s" % (key, exc.__class__.__name__))
            continue
        if isinstance(got, dict):
            ok = got.get("present") is True and got.get("sha") == rev
        else:
            ok = got is True
        if not ok:
            errors.append("remote exact commit not verified for %s" % key)
    # XRP-024: branch head may advance after historical publication; both exact revisions
    # are verified through commit_resolver rather than requiring branch HEAD equality.
    if _hash_ok(head_sha):
        pass


def _verify_artifacts(report, errors, artifact_resolver, required_artifacts):
    if not callable(artifact_resolver):
        errors.append("authoritative artifact_resolver is required")
        return
    if not isinstance(required_artifacts, (list, tuple)) or not required_artifacts:
        errors.append("authoritative required_artifacts inventory is required")
        return
    req = list(required_artifacts)
    if len(req) != len(set(req)) or any(not _safe_rel_path(x) for x in req):
        errors.append("required_artifacts contains duplicate or unsafe paths")
        return
    repo, ev = report.get("repository"), report.get("evidence_revision")
    try:
        actual = artifact_resolver(repo, ev)
    except Exception as exc:
        errors.append("artifact_resolver failed: %s" % exc.__class__.__name__)
        return
    if not isinstance(actual, dict):
        errors.append("artifact_resolver must return mapping path->sha256 for evidence revision")
        return
    if any(not _safe_rel_path(p) for p in actual) or len(actual) != len(set(actual)):
        errors.append("artifact_resolver returned unsafe/duplicate artifact paths")
        return
    for p, h in actual.items():
        if not SHA256.fullmatch(str(h)):
            errors.append("artifact_resolver returned malformed digest for %s" % p)
    rb = report.get("readback") if isinstance(report.get("readback"), dict) else {}
    if rb.get("verified") is not True:
        errors.append("readback.verified must be true")
    if rb.get("evidence_revision") != ev:
        errors.append("readback.evidence_revision must bind artifact verification to evidence_revision")
    if rb.get("artifacts") != len(actual):
        errors.append("readback.artifacts does not match authoritative artifact count")
    declared = rb.get("artifact_digests")
    if not isinstance(declared, list):
        errors.append("readback.artifact_digests must list path/sha256 records")
        return
    decl = {}
    for item in declared:
        if not isinstance(item, dict) or not _safe_rel_path(item.get("path")) or \
                not SHA256.fullmatch(str(item.get("sha256"))):
            errors.append("malformed readback artifact digest record")
            continue
        if item["path"] in decl:
            errors.append("duplicate declared artifact path: %s" % item["path"])
            continue
        decl[item["path"]] = item["sha256"]
    if decl != actual:
        errors.append("reported artifact digests do not match authoritative evidence-revision readback")
    for p in req:
        if p not in actual or p not in decl:
            errors.append("required artifact missing from readback: %s" % p)


def _verify_ci(report, errors, ci_resolver):
    if not callable(ci_resolver):
        errors.append("authoritative ci_resolver is required")
        return
    repo, ev = report.get("repository"), report.get("evidence_revision")
    ci = report.get("ci") if isinstance(report.get("ci"), dict) else {}
    try:
        actual = ci_resolver(repo, ev)
    except Exception as exc:
        errors.append("ci_resolver failed: %s" % exc.__class__.__name__)
        return
    if not isinstance(actual, dict):
        errors.append("ci_resolver returned malformed result")
        return
    if actual.get("head_sha") != ev:
        errors.append("CI run head_sha does not match evidence_revision")
    actual_run = actual.get("run_id")
    if not isinstance(actual_run, (str, int)) or isinstance(actual_run, bool) or str(actual_run).strip() == "":
        errors.append("authoritative CI run_id missing")
    reported_run = ci.get("run_id")
    if not isinstance(reported_run, (str, int)) or isinstance(reported_run, bool) or \
            str(reported_run).strip() == "" or str(reported_run) != str(actual_run):
        errors.append("reported CI run_id missing or does not match authoritative run")
    if actual.get("status") != "completed":
        errors.append("CI lifecycle status must be completed")
    if ci.get("status") != actual.get("status"):
        errors.append("reported CI lifecycle status does not match authoritative status")
    conclusion = actual.get("conclusion")
    if ci.get("conclusion") != conclusion:
        errors.append("reported CI conclusion does not match authoritative conclusion")
    diag = ci.get("diagnostic_evidence")
    if not isinstance(diag, bool):
        errors.append("ci.diagnostic_evidence boolean required")
        return
    if diag:
        if ci.get("diagnostic_evidence_preserved") is not True:
            errors.append("failed diagnostic evidence must be explicitly preserved")
        if conclusion not in ("success", "failure"):
            errors.append("diagnostic evidence CI conclusion must be success or failure")
    elif conclusion != "success":
        errors.append("publication gate CI conclusion is not successful")


def _verify_dependencies(report, errors, dependency_resolver):
    deps = report.get("dependencies")
    if isinstance(deps, dict):
        items = list(deps.items())
    elif isinstance(deps, list):
        items = []
        for d in deps:
            if not isinstance(d, dict):
                errors.append("malformed dependency record")
                continue
            items.append((d.get("repository"), d.get("revision")))
    else:
        errors.append("dependencies must be mapping or list")
        return
    if not callable(dependency_resolver) and items:
        errors.append("authoritative dependency_resolver is required for dependency revisions")
        return
    for repo, rev in items:
        if not isinstance(repo, str) or not REPO_RE.fullmatch(repo) or not _hash_ok(rev):
            errors.append("invalid dependency repository or revision")
            continue
        try:
            got = dependency_resolver(repo, rev)
        except Exception as exc:
            errors.append("dependency_resolver failed for %s: %s" % (repo, exc.__class__.__name__))
            continue
        ok = (isinstance(got, dict) and got.get("present") is True and got.get("sha") == rev) or got is True
        if not ok:
            errors.append("dependency revision not remotely verified: %s@%s" % (repo, rev))


def _verify_stage_evidence(report, errors, stage_evidence_resolver):
    stages = report.get("stage_status") if isinstance(report.get("stage_status"), dict) else {}
    advanced = [k for k in ("functional_implementation", "integration_qualification", "production_readiness")
                if stages.get(k) in ("implemented", "verified", "qualified")]
    if not advanced:
        return
    if not callable(stage_evidence_resolver):
        errors.append("authoritative stage_evidence_resolver required for qualification claims")
        return
    ev = report.get("evidence_revision")
    declared = report.get("stage_evidence")
    if not isinstance(declared, list) or not declared or not all(isinstance(x, str) and SHA256.fullmatch(x) for x in declared):
        errors.append("stage_evidence must list SHA-256 evidence digests for advanced claims")
        return
    if len(declared) != len(set(declared)):
        errors.append("duplicate stage_evidence digest")
    try:
        actual = stage_evidence_resolver(report.get("repository"), ev)
    except Exception as exc:
        errors.append("stage_evidence_resolver failed: %s" % exc.__class__.__name__)
        return
    if isinstance(actual, dict):
        actual_hashes = set(str(v) for v in actual.values())
    elif isinstance(actual, list):
        actual_hashes = set(x if isinstance(x, str) else (x.get("sha256") if isinstance(x, dict) else "")
                            for x in actual)
    else:
        errors.append("stage_evidence_resolver returned malformed result")
        return
    if not set(declared) <= actual_hashes:
        errors.append("stage_evidence digest not found in authoritative evidence revision")


def validate_publication_report(report, *, authorized_repositories=None,
                                authorized_requirement_ids=None, protected_branches=None,
                                remote_head_resolver=None, commit_resolver=None,
                                artifact_resolver=None, required_artifacts=None,
                                dependency_resolver=None, stage_evidence_resolver=None,
                                ci_resolver=None, reviewer_resolver=None,
                                repository_root=None):
    errors = []
    if not isinstance(report, dict):
        return {"ok": False, "publication_ok": False, "qualification_ok": False,
                "evidence_class": "invalid", "errors": ["report must be an object"]}
    try:
        root = REPO_ROOT if repository_root is None else repository_root
        allowed_repos = load_authorized_repositories(root) if authorized_repositories is None \
            else set(authorized_repositories)
        if not allowed_repos:
            errors.append("authoritative repository inventory unavailable")
        valid_ids = load_authoritative_requirement_ids(root) if authorized_requirement_ids is None \
            else set(authorized_requirement_ids)
        if not valid_ids:
            errors.append("authoritative requirement membership registry unavailable")
        for key in REQUIRED_FIELDS:
            if key not in report:
                errors.append("missing required report field: %s" % key)
        if report.get("schema") not in (None, SCHEMA):
            errors.append("report schema must be %s" % SCHEMA)
        repo = report.get("repository")
        if not isinstance(repo, str) or not REPO_RE.fullmatch(repo):
            errors.append("repository must be owner/name")
        elif repo not in allowed_repos:
            errors.append("repository is not in authoritative programme inventory: %s" % repo)
        branch = report.get("branch")
        protected = set(PROTECTED_BRANCHES if protected_branches is None else protected_branches)
        if not isinstance(branch, str) or not branch.strip():
            errors.append("branch missing")
        elif branch in protected or branch.startswith("refs/heads/"):
            errors.append("publication branch protected or malformed: %s" % branch)
        for key in ("source_revision", "evidence_revision"):
            if not _hash_ok(report.get(key)):
                errors.append("%s must be an exact commit SHA" % key)
        reqs = report.get("requirements")
        if not isinstance(reqs, list) or not reqs or not all(isinstance(x, str) and REQ_RE.fullmatch(x) for x in reqs):
            errors.append("requirements must be a non-empty list of permanent INF IDs")
        elif len(reqs) != len(set(reqs)):
            errors.append("duplicate requirement IDs in report")
        elif not set(reqs) <= valid_ids:
            errors.append("report references unknown requirement IDs")
        impl = report.get("implementing_agent")
        if not isinstance(impl, str) or not impl.strip():
            errors.append("implementing_agent identity is required")
        review = report.get("independent_review")
        if not isinstance(review, dict) or review.get("status") not in ALLOWED_REVIEW:
            errors.append("independent_review must include an allowed status")
        elif review.get("status") == "verified":
            rid = review.get("reviewer_id")
            if not isinstance(rid, str) or not rid.strip():
                errors.append("verified independent review requires reviewer_id")
            elif isinstance(impl, str) and rid.strip().lower() == impl.strip().lower():
                errors.append("reviewer_id must differ from implementing_agent")
            if review.get("independent") is not True:
                errors.append("verified independent review requires independent=true")
            if not isinstance(review.get("evidence_sha256"), str) or not SHA256.fullmatch(review.get("evidence_sha256", "")):
                errors.append("verified independent review requires evidence_sha256")
            if not callable(reviewer_resolver):
                errors.append("authoritative reviewer_resolver required for verified independence")
            else:
                for req in reqs if isinstance(reqs, list) else []:
                    try:
                        rr = reviewer_resolver(req, rid, report.get("evidence_revision"))
                    except Exception as exc:
                        errors.append("reviewer_resolver failed: %s" % exc.__class__.__name__)
                        continue
                    if not isinstance(rr, dict) or rr.get("authorized") is not True or \
                            rr.get("independent") is not True or rr.get("reviewer_id") != rid or \
                            rr.get("requirement_id") != req or rr.get("revision") != report.get("evidence_revision") or \
                            rr.get("evidence_sha256") != review.get("evidence_sha256"):
                        errors.append("reviewer independence not established for %s at evidence revision" % req)
        if not isinstance(report.get("remaining_work"), list):
            errors.append("remaining_work must be a list")
        stages = report.get("stage_status")
        if not isinstance(stages, dict):
            errors.append("stage_status must distinguish stages")
        else:
            for key in STAGE_KEYS:
                if stages.get(key) not in STAGE_ALLOWED[key]:
                    errors.append("stage_status.%s invalid or missing" % key)
            if stages.get("policy_propagation") not in ("published", "published_remote_verified", "verified"):
                errors.append("stage_status.policy_propagation must be published/verified")
        _verify_dependencies(report, errors, dependency_resolver)
        _verify_remote(report, errors, remote_head_resolver, commit_resolver)
        _verify_artifacts(report, errors, artifact_resolver, required_artifacts)
        _verify_ci(report, errors, ci_resolver)
        _verify_stage_evidence(report, errors, stage_evidence_resolver)
    except Exception as exc:
        return {"ok": False, "publication_ok": False, "qualification_ok": False,
                "evidence_class": "invalid", "errors": ["malformed report rejected: %s" % exc.__class__.__name__]}
    pub_ok = not errors
    ci = report.get("ci") if isinstance(report.get("ci"), dict) else {}
    diagnostic = ci.get("diagnostic_evidence") is True
    stages = report.get("stage_status") if isinstance(report.get("stage_status"), dict) else {}
    review = report.get("independent_review") if isinstance(report.get("independent_review"), dict) else {}
    qualification_ok = bool(
        pub_ok and not diagnostic and review.get("status") == "verified" and
        stages.get("functional_implementation") in ("implemented", "verified") and
        stages.get("integration_qualification") == "qualified" and
        stages.get("production_readiness") == "qualified")
    return {"ok": pub_ok, "publication_ok": pub_ok, "qualification_ok": qualification_ok,
            "evidence_class": "diagnostic-failure" if diagnostic else "publication-gate",
            "errors": sorted(set(errors))}
