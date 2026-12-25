# Independent review package — INF-357 Tool execution security (targeted slice)

Status: implemented locally + self-tested; **not independently verified**. No full requirement completion claimed.

- Canonical requirement ID: **INF-357**
- Requirement title: **Tool execution security** (canonical registry; original full wording in `registry/INFRASTRUCTURE.yaml`)
- Implementation files: `harness/engineering_tools.py`, `harness/agent_bridge_tools.py`, `harness/sandbox.py`, `harness/tool_boundary.py` (PR #4/#5 integration candidate), `harness/agent_bridge_integration.py`.
- Actual changes: trust classifications (`trusted-reviewed-local`, `untrusted-repository-test`, `ai-generated-executable`, `isolated-worker-required`); `TrustedTestPolicy` exact path+SHA-256 allowlist; immediate pre-execution digest recheck; callable authenticator requirement; credential-like env temporary removal; explicit `trusted-inprocess-not-sandbox`; ToolSandbox permission/schema/output checks; audit + canonical emergency stop.
- Reproduction: `python3 -B -W ignore -m unittest harness.tests.test_targeted_requirement_slice harness.tests.test_tools_authority harness.tests.test_tool_boundary harness.tests.test_agent_bridge_integration -v`
- Security limitations: in-process unittest is not a Python/OS sandbox; imported modules/dependencies not covered by file digest; residual TOCTOU; process memory mutable; env stripping not isolation; `authorised_by` authenticated only by callback contract; untrusted/AI code must use a qualified isolated worker.
- Remaining unmet criteria: OS/container isolation for untrusted/AI-generated execution; qualified remote worker acceptance; independent verification.
- Provenance: repository baseline `1d35e6cf41ac94fd326fdd45d5d51a8d0777ed` (latest consolidated publication) plus staged trust/policy changes; no external writes/live calls.
