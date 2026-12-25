# Round 9 — operational readiness report

Starting revision: `d8da3f9d4fe69ff4663d59a3982ec7d962cfdf3b`. Final revision is assigned by atomic export. Status: **supervised prototype, not production-ready**.

## Implemented
- Budget-first workflow: emergency stop/policy → reservation → execution → mock reconciliation → validation. Recovery checkpoints cover every phase; a task ID cannot replace a settled budget transaction.
- Separate `PROJ-SYNTHETIC-DEMO`; synthetic completion no longer implies Pi-Agent was repaired.
- `ProviderGate`: one-use request authority bound to registered project/task/agent, provider/model, payload digest, max output, expiry and scope. Python `chat`/`route_and_call` refuse without it. Fabricated/replayed/mismatched authorisations invoke mocked transport zero times. Caller-supplied zero reconciliation is refused in strict mode.
- TypeScript model gateway and `harness_llm` bridge refuse real transport; environment variables are not authority. Ordinary Pi conversation model access is separate and not claimed as ledger-controlled.
- PCE verifies exact pinned executable fixture before baseline and exact source-plus-approved-amendments before post-change execution. Unexpected staging never executes.
- Common gate validates staging, tests/no skips, evidence, task/source review, patch, handover and settled budget binding. Task interface reports stale verification rather than silently returning verified.
- One global qualified dependency graph controls cross-project cycles, missing dependencies, failed/cancelled prerequisites and blocked descendants.
- Assessment atomic output rejects destination symlinks/non-files, hashes/scans one safe inventory, checks source stability and redacts quoted/multi-word sensitive values.

## Real Pi-Agent assessment and crosswalk
`assessments/pi-agent-round9.{json,md}` is a static assessment of the Round 9 staging tree. Source digest remained unchanged during assessment. Static inventory at generation: 119 files and 205 detected test functions; these counts are not executed-test results. `registry/REQUIREMENT_CROSSWALK.json` parses all **620 INF records**, **59 CAP records after CAP-GOV-0010** (58 before Round 9), and **90 PAT research candidates**. PAT records are not patents or implemented features. Unmapped evidence remains explicitly unmapped rather than invented.

## Verification
- Python: **205/205 passed, zero skipped** (197 preserved + 8 Round 9 negative/recovery tests).
- Gateway offline mocked suite: **10/10 passed** after extension reload (no keys/network).
- Integrated workflow evidence: `reports/round9-workflow.json`; project `PROJ-SYNTHETIC-DEMO`, task `TASK-0001`, phase `complete`, gate ready, mock usage 180 once.
- Negative tests cover emergency/zero-budget refusal, reservation-before-execution recovery, direct Python bypass, fabricated/replayed auth, unauthorised zero settlement, altered staging, handover/staging stale status, global cycles/blocked descendants/cancelled prerequisites, report symlink and multi-word redaction.

## First bounded real task proposal
Project `PROJ-PI-AGENT`; proposed ID `TASK-PROPOSAL-R9-001`; source revision: final Round 9 commit after review; refs: `CAP-GOV-0010` plus provider/budget INF records pending semantic mapping; acceptance: mocked Python and TypeScript boundaries demonstrate zero transport without valid authority, all tests pass, no live calls; allowed scope: provider gate, budget, gateway/bridge, tests/docs; estimated mock budget 2,000 tokens (no charge); dependencies: owner approval and independent review; evidence: transport invocation log, reservation/reconciliation record, source hashes; rollback: revert one atomic Round 9 commit; owner approval: **pending**.

## Runtime limitations/blockers
No isolated worker; no live provider requests; no cryptographic owner identity; TypeScript-to-Python one-use reservation channel is not implemented, therefore TS transport is disabled; static assessment is heuristic; runtime receipt cannot inspect an already-loaded closure except by explicit extension reload/selftest; no native Android client; automated publishing remains owner-mediated.
