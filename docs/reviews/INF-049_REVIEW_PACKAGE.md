# Independent review package — INF-049 Resource and budget monitoring (targeted slice)

Status: implemented locally + self-tested; **not independently verified**. No full requirement completion claimed.

- Canonical requirement ID: **INF-049**
- Requirement title: **Resource and budget monitoring**
- Implementation files: `harness/standing_policy.py`, `harness/requirements_authority.py`, `harness/provider_policy_bridge.py`, `harness/budgets.py`, `harness/storage.py`.
- Actual changes: `StandingPolicy` uses canonical `JsonExecutionStore` (`standing_policy` section); session/aggregate request, token, duration, cost limits; single-transaction policy request + canonical budget reservation; single-transaction canonical budget settlement + policy token accounting; `ProviderPolicyBridge` durable intent log around ProviderGate authorise/consume/dispatch/settle with conservative uncertain handling and recovery; no automatic retry.
- Reproduction: `python3 -B -W ignore -m unittest harness.tests.test_targeted_requirement_slice harness.tests.test_provider_policy_bridge harness.tests.test_tools_authority -v`
- Remaining limitations: ProviderPolicyBridge policy accounting and ProviderGate dispatch intent are separate transactions reconciled conservatively by durable intent records; crash recovery marks uncertain rather than auto-retrying; no live provider settlement evidence; policy not owner-approved/active.
- Provenance: latest consolidated baseline `1d35e6cf41ac94fd326fdd45d5d51a8d0777ed` plus staged bridge and verification package; zero financial cost/live requests.
