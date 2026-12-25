"""Standing routine publication policy (owner-authorised in mandate; does not bypass repo_batch digest gate)."""
import hashlib, json, time

class PublicationPolicyError(Exception): pass

DEFAULT_POLICY = {"schema":"standing-publication-policy/v1","policy_id":"POL-PUB-0001",
 "status":"owner-authorized-standing","owner_authority":"owner message: mandatory continuous GitHub publication policy (2026-12-21)",
 "repos":{"jayprophit/Pi-Agent":["foundation-hardening"]},"protected_branches":["main"],
 "routine_operations":["commit","push"],"required_gates":["full_test_suite","schema","crosswalk","security_secret_scan","checkpoint","diff_review"],
 "prohibited":["force_push","history_rewrite","branch_delete","protected_branch_write","credential_commit","private_state_commit"],
 "ci":{"monitor":True,"correct_failures_bounded":3},"approval_gate":"repo_batch exact manifest digest + expected_head remains enforced"}

def policy_digest(p=None):
    p=p or DEFAULT_POLICY
    return "sha256:"+hashlib.sha256(json.dumps(p,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def validate_publication(repo, branch, gates, changed_files, policy=None):
    p=policy or DEFAULT_POLICY; reasons=[]
    if p.get("status")!="owner-authorized-standing": reasons.append("policy not owner-authorized")
    if branch not in (p.get("repos") or {}).get(repo,[]): reasons.append("repo/branch not authorised by standing policy")
    if branch in p.get("protected_branches",[]): reasons.append("protected branch publication forbidden")
    for g in p.get("required_gates",[]):
        if not gates.get(g): reasons.append("missing required gate: %s" % g)
    for f in changed_files:
        low=str(f).lower()
        if any(tok in low for tok in (".env","secret","credential","qual-state","requirements-state","live-test-state")):
            reasons.append("sensitive/private file forbidden: %s" % f)
    return {"ok": not reasons, "reasons": reasons, "policy_digest": policy_digest(p),
            "authority_boundary":"repo_batch still requires explicit exact manifest digest/head each publication; standing policy records routine authorization but does not bypass tool gate"}


# --- Standing publication authority v2 -------------------------------------------------
# POL-PUB-0001 above is preserved as historical policy-record validation.  Autonomous
# publication requires a time-bounded policy, revocation check, authoritative current HEAD,
# exact package bindings and real evidence records verified from files (never booleans).
import os
from . import evidence as _evidence

POLICY_V2_SCHEMA = "standing-publication-policy/v2"
PUBLICATION_POLICY_V2 = {
    "schema": POLICY_V2_SCHEMA, "policy_id": "POL-PUB-0002", "version": 2,
    "status": "owner-authorized-standing",
    "owner_authority": "owner message: mandatory continuous GitHub publication policy (2026-12-21)",
    "valid_from": "2026-12-21T00:00:00Z", "valid_until": "2026-12-31T23:59:59Z",
    "repos": {"jayprophit/Pi-Agent": ["foundation-hardening"]},
    "protected_branches": ["main"], "routine_operations": ["commit", "push"],
    "required_gates": ["full_test_suite", "schema", "crosswalk",
                       "security_secret_scan", "checkpoint", "diff_review"],
    "prohibited": ["force_push", "history_rewrite", "branch_delete",
                   "protected_branch_write", "credential_commit", "private_state_commit"],
}


def _parse_ts(value):
    import datetime
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except Exception:
        return None


def _norm_time(now):
    import datetime, math
    if now is None:
        now = time.time()
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        return None
    return datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)


def _canonical_digest(obj):
    return "sha256:" + hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class PublicationAuthority:
    """Fail-closed standing publication authorisation bound to real evidence and remote HEAD."""

    def __init__(self, evidence_root, revocation_log=None, policy=None, now=None):
        self.evidence_root = os.path.abspath(evidence_root)
        self.revocation_log = revocation_log or {}
        self.policy = policy or PUBLICATION_POLICY_V2
        self._now = now

    def verify(self, package, head_resolver, now=None):
        reasons = []
        p = self.policy if isinstance(self.policy, dict) else {}
        if p.get("schema") != POLICY_V2_SCHEMA:
            reasons.append("policy schema is not v2")
        if p.get("status") != "owner-authorized-standing":
            reasons.append("policy is not owner-authorised standing")
        policy_id = p.get("policy_id")
        if p.get("revoked") is True or p.get("revoked_at") is not None:
            reasons.append("policy revoked")
        if not policy_id or self.revocation_log.get(policy_id) or \
                self.revocation_log.get(str(policy_id).lower()) or \
                self.revocation_log.get(p.get("policy_digest")):
            reasons.append("policy revoked")
        pv_from, pv_until = _parse_ts(p.get("valid_from")), _parse_ts(p.get("valid_until"))
        clock = _norm_time(now if now is not None else self._now)
        if clock is None or pv_from is None or pv_until is None or pv_until <= pv_from:
            reasons.append("policy validity window malformed or time reference invalid")
        elif not (pv_from <= clock < pv_until):
            reasons.append("policy expired or not yet valid")
        if not isinstance(package, dict) or not callable(head_resolver):
            return {"ok": False, "reasons": ["package and authoritative head resolver required"]}
        repo, branch = package.get("repo"), package.get("branch")
        if branch not in (p.get("repos") or {}).get(repo, []):
            reasons.append("repo/branch not authorised by standing policy")
        if branch in (p.get("protected_branches") or []):
            reasons.append("protected branch publication forbidden")
        op = package.get("operation", "push")
        if op not in (p.get("routine_operations") or []):
            reasons.append("operation not permitted by standing policy")
        if any(x in package for x in ("force_push", "history_rewrite", "branch_delete")) and \
                any(package.get(x) for x in ("force_push", "history_rewrite", "branch_delete")):
            reasons.append("destructive/prohibited publication requested")
        expected = package.get("expected_head")
        try:
            remote = head_resolver(repo, branch)
        except Exception as exc:
            remote = None
            reasons.append("authoritative remote HEAD lookup failed: %s" % str(exc)[:120])
        if not isinstance(expected, str) or len(expected) != 40 or \
                any(c not in "0123456789abcdefABCDEF" for c in expected):
            reasons.append("expected_head must be exact 40-hex SHA")
        if not isinstance(remote, str) or remote.lower() != str(expected).lower():
            reasons.append("stale expected_head does not match authoritative remote HEAD")
        # Verify actual staged file contents and bind their digest to the manifest claim.
        root = package.get("package_root")
        manifest = package.get("package_manifest")
        if not isinstance(root, str) or not os.path.isdir(root) or not isinstance(manifest, dict) or not manifest:
            reasons.append("actual package root and file manifest required")
        else:
            root = os.path.abspath(root)
            for rel, want in sorted(manifest.items()):
                if os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
                    reasons.append("manifest path traversal: %s" % rel); continue
                fp = os.path.join(root, rel)
                if os.path.islink(fp) or not os.path.isfile(fp):
                    reasons.append("manifest file missing or symlink: %s" % rel); continue
                got = "sha256:" + _evidence.sha256_file(fp)
                if got != want:
                    reasons.append("manifest content drift: %s" % rel)
            computed = _canonical_digest({"files": manifest})
            if package.get("manifest_digest") != computed:
                reasons.append("manifest digest does not bind exact staged file contents")
        changed = package.get("changed_files")
        if not isinstance(changed, list) or not changed:
            reasons.append("changed_files must be a non-empty list")
        else:
            for f in changed:
                low = str(f).lower()
                if os.path.isabs(str(f)) or ".." in low.split("/") or any(
                        tok in low for tok in (".env", "secret", "credential", "qual-state",
                                               "requirements-state", "live-test-state",
                                               "model-eng-v4-state", "private")):
                    reasons.append("sensitive/private file forbidden: %s" % f)
            if isinstance(manifest, dict) and set(changed) != set(manifest):
                reasons.append("changed_files does not equal exact package manifest")
        # Gate evidence must be real hash-verified files containing passed gate records.
        ge = package.get("gate_evidence")
        records = []
        if not isinstance(ge, list) or not ge:
            reasons.append("authentic gate evidence is required")
        else:
            for rec in ge:
                if not isinstance(rec, dict) or not rec.get("path"):
                    reasons.append("malformed gate evidence record"); continue
                ok = False
                try:
                    _evidence.verify_record(rec, self.evidence_root)
                    fp = os.path.join(self.evidence_root, rec["path"])
                    content = json.load(open(fp))
                    gate = rec.get("gate")
                    if gate not in (p.get("required_gates") or []):
                        reasons.append("unexpected gate evidence: %s" % gate)
                    elif content.get("gate") != gate or content.get("status") != "passed" or \
                            content.get("exit_code") != 0 or not content.get("command"):
                        reasons.append("gate evidence failed or incomplete: %s" % gate)
                    elif content.get("manifest_digest") != package.get("manifest_digest") or \
                            content.get("expected_head") != expected:
                        reasons.append("gate evidence binding mismatch: %s" % gate)
                    else:
                        ok = True
                except Exception as exc:
                    reasons.append("gate evidence verification failed: %s" % str(exc)[:120])
                if ok:
                    records.append(rec.get("gate"))
            for g in p.get("required_gates", []):
                if g not in records:
                    reasons.append("missing verified required gate: %s" % g)
        return {"ok": not reasons, "reasons": reasons,
                "policy_id": policy_id, "policy_digest": _canonical_digest(p),
                "manifest_digest": package.get("manifest_digest") if isinstance(package, dict) else None,
                "authority_boundary": "does not bypass immutable repo_batch exact manifest approval gate"}
