"""Functional IDE-Workspace workflow using existing Aetherius ONE tools.

Demonstrates an actual local project development loop: create/edit code,
run trusted unit tests in-process, observe a failure, apply a bounded patch
through the Genesis proposal adapter boundary, retest, and emit evidence.

It does not require or mock an external bridge process; the adapter only
translates an untrusted proposal into a typed request and is never authority.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any

from .engineering_tools import (
    TRUSTED_LOCAL, TrustedTestPolicy, WorkspaceTools, _sha256_file,
)

_ROOT = Path(__file__).resolve().parents[1]
_IDE_WORKSPACE = _ROOT / "ide" / "workspace"
if str(_IDE_WORKSPACE) not in sys.path:
    sys.path.insert(0, str(_IDE_WORKSPACE))
try:
    from integration.proposal_adapter import adapt_proposal, canonical_parameters_digest
except Exception as exc:  # pragma: no cover - canonical repo always ships IDE
    raise ImportError("IDE proposal adapter missing at %s" % _IDE_WORKSPACE) from exc


def _digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def run_project_workflow(root: str | os.PathLike[str], *, session: str = "ide-functional-session") -> dict[str, Any]:
    project = Path(root).resolve() / "project"
    project.mkdir(parents=True, exist_ok=True)
    tools = WorkspaceTools(project, authorised_by=session,
                           authenticator=lambda who: who == session)
    # 1. Create a small project with a deliberately failing test.
    tools.write_file({"path": "main.py", "content": "def add(a, b):\n    return a - b\n"})
    tools.write_file({"path": "test_main.py",
                      "content": "import unittest\nfrom main import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"})
    files = tools.list_dir({"path": "."})
    source_before = tools.read_file({"path": "main.py"})
    search = tools.search_text({"query": "return a - b"})
    policy = TrustedTestPolicy({"test_main.py": _sha256_file(str(project / "test_main.py"))})
    tools.test_runner = lambda target=".": _run_tests(project, target, policy, session)
    tests_before = tools.run_tests({"target": "test_main.py", "classification": TRUSTED_LOCAL})
    # 2. Translate an untrusted Genesis proposal through the existing adapter.
    parameters = {"path": "main.py", "find": "return a - b", "replace": "return a + b"}
    proposal = {
        "proposal_id": "prop-ide-workflow-1",
        "genesis_id": "genesis-runtime-1",
        "run_id": "run-ide-workflow-1",
        "capability_id": "cap-editing",
        "tool_id": "tool-apply-patch",
        "action": "patch",
        "resource": "project/main.py",
        "disposition": "proposed",
        "parameter_digest": canonical_parameters_digest(parameters),
    }
    adapted = adapt_proposal(proposal, parameters, workspace=str(project),
                             session_id=session, approval="owner-authorised-edit",
                             interactive=False, owner_mode="", wait_ms=5000)
    # 3. Apply the bounded edit described by the adapted request, then retest.
    patch = tools.apply_patch(adapted["payload"])
    source_after = tools.read_file({"path": "main.py"})
    tests_after = tools.run_tests({"target": "test_main.py", "classification": TRUSTED_LOCAL})
    evidence = {
        "schema": "aetherius.ide-functional-workflow/v1",
        "ok": bool(tests_before.get("ok") is False and tests_after.get("ok") is True and patch.get("changed")),
        "session": session,
        "workspace": str(project),
        "files": files,
        "search": search,
        "source_before_sha256": hashlib.sha256(source_before.encode()).hexdigest(),
        "source_after_sha256": hashlib.sha256(source_after.encode()).hexdigest(),
        "patch": patch,
        "tests_before": tests_before,
        "tests_after": tests_after,
        "proposal": proposal,
        "adapted_request": adapted,
        "adapted_request_digest": _digest(adapted),
        "execution_boundary": "trusted-inprocess-not-sandbox",
        "limits": ["Local in-process test execution is not an OS sandbox.",
                   "Adapter translation is not approval or authority; authority remains external."],
    }
    evidence["evidence_digest"] = _digest(evidence)
    return evidence


def _run_tests(project: Path, target: str, policy: TrustedTestPolicy, session: str) -> dict[str, Any]:
    # Imported lazily to keep module import independent of test runner state.
    from .engineering_tools import run_unittest_inprocess
    import shutil
    for name in ("main", "test_main"):
        sys.modules.pop(name, None)
    shutil.rmtree(project / "__pycache__", ignore_errors=True)
    old_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return run_unittest_inprocess(str(project), target, trust_policy=policy,
                                      trust_classification=TRUSTED_LOCAL,
                                      authorised_by=session,
                                      authenticator=lambda who: who == session)
    finally:
        sys.dont_write_bytecode = old_dont_write


__all__ = ["run_project_workflow"]
