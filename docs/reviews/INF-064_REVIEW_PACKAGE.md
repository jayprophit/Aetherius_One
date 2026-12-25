# Independent review package — INF-064 Universal command interface (bounded slice)

Status: **implemented-awaiting-independent-verification**; full requirement not complete.

- Canonical requirement ID: **INF-064**
- Original registry wording: `id: INF-064`, `name: Universal command interface`, `status: proposed` (`registry/INFRASTRUCTURE.yaml`). The registry currently contains no fuller specification or mandatory acceptance criteria beyond this title/status; full original acceptance criteria cannot be reproduced without owner/registry expansion.
- Bounded slice acceptance criteria used:
  1. `harness.cli` exposes `req-status` showing authoritative programme dashboard JSON.
  2. `harness.cli` exposes `req-evidence REQUIREMENT_ID` showing evidence fields.
  3. Deterministic test `test_req_status_and_evidence` passes.
- Actual changes: `harness/cli.py` (`req-status`, `req-evidence`), `harness/tests/test_requirements_cli_commands.py`.
- Workflow: `WF-0001`, client key `req:INF-064:cli-command`; durable transitions through `verified`, checkpoint `awaiting_independent_verification`; requirement programme status `INDEPENDENT_REVIEW`.
- Agent Bridge operation: `EngineeringToolBridge` applied patch, created test, ran trusted in-process test.
- Historical failure retained: initial test failed because handler branch missing; corrective handler patch applied; rerun passed 1 test.
- Evidence: `requirements-evidence/INF-064/evidence.json`, updated digest recorded in checkpoint/summary.
- Trusted-test provenance limitation: test was authored by Pi session and run in-process with an authenticator callback controlled by the Pi implementation session; not independently authorised. Retain as historical execution evidence only; do not treat as secure acceptance evidence.
- Workflow semantics: `WF-0001` verified means local workflow/test reconciliation passed, **not** independent requirement acceptance or full completion.
- Reproduction: `python3 -B -W ignore -m unittest harness.tests.test_requirements_cli_commands -v` plus full suite.
- Remaining unmet criteria: complete Universal command interface specification/acceptance criteria, independent verification, secure trusted-test authorisation or isolated execution.
