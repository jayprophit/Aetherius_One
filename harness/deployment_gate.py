"""Explicit deployment safety boundaries for generated applications."""
from __future__ import annotations
import time

STATUSES = ["generated", "locally_executable", "functionally_qualified", "authentication_qualified",
            "security_reviewed", "staging_qualified", "production_deployment_eligible", "published"]
REQUIRED_FOR_PUBLIC = ["generated", "locally_executable", "functionally_qualified", "authentication_qualified",
                       "security_reviewed", "staging_qualified", "production_deployment_eligible"]

class DeploymentRefused(PermissionError):
    pass

def assess(evidence: dict):
    ev = evidence or {}
    gates = {
        "functional_tests_pass": bool(ev.get("functional_tests_pass")),
        "auth_implemented": bool(ev.get("auth_implemented")),
        "auth_tests_pass": bool(ev.get("auth_tests_pass")),
        "authorisation_deny_by_default": bool(ev.get("authorisation_deny_by_default")),
        "secrets_managed": bool(ev.get("secrets_managed")),
        "dependency_security_reviewed": bool(ev.get("dependency_security_reviewed")),
        "https_and_network_bounds": bool(ev.get("https_and_network_bounds")),
        "database_permissions": bool(ev.get("database_permissions")),
        "backup_and_recovery_tested": bool(ev.get("backup_and_recovery_tested")),
        "resource_limits": bool(ev.get("resource_limits")),
        "security_review_complete": bool(ev.get("security_review_complete")),
        "staging_qualified": bool(ev.get("staging_qualified")),
        "explicit_deployment_approval": bool(ev.get("explicit_deployment_approval")),
        "hosting_cost_authorised": bool(ev.get("hosting_cost_authorised")),
    }
    achieved = []
    if ev.get("generated"): achieved.append("generated")
    if gates["functional_tests_pass"]: achieved.append("locally_executable"); achieved.append("functionally_qualified")
    if gates["auth_implemented"] and gates["auth_tests_pass"]: achieved.append("authentication_qualified")
    if gates["security_review_complete"] and gates["secrets_managed"] and gates["dependency_security_reviewed"]: achieved.append("security_reviewed")
    if gates["staging_qualified"]: achieved.append("staging_qualified")
    if all(gates.values()): achieved.append("production_deployment_eligible")
    if all(gates.values()) and ev.get("published"): achieved.append("published")
    blockers = [k for k, v in gates.items() if not v]
    return {"status_order": STATUSES, "achieved": achieved, "gates": gates, "blockers": blockers,
            "public_deployment_eligible": not blockers,
            "max_status": achieved[-1] if achieved else "not_generated",
            "assessed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

def assert_public_deployment_allowed(evidence: dict):
    rep = assess(evidence)
    if not rep["public_deployment_eligible"]:
        raise DeploymentRefused("public deployment refused; blockers: " + ", ".join(rep["blockers"]))
    return rep

def generated_app_evidence(app_meta: dict, functional_tests_pass: bool):
    """Conservative evidence for local generated apps: auth explicitly not included."""
    return {"generated": True, "functional_tests_pass": bool(functional_tests_pass),
            "auth_implemented": bool(app_meta.get("authentication", {}).get("included", False)),
            "auth_tests_pass": False, "authorisation_deny_by_default": False,
            "secrets_managed": False, "dependency_security_reviewed": False,
            "https_and_network_bounds": False, "database_permissions": False,
            "backup_and_recovery_tested": False, "resource_limits": False,
            "security_review_complete": False, "staging_qualified": False,
            "explicit_deployment_approval": False, "hosting_cost_authorised": False}
