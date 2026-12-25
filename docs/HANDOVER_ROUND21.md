# Round 21 fresh-session handover

## Exact checkpoint
- Repo: `jayprophit/Pi-Agent`, branch `foundation-hardening`, PR #2 draft/open.
- Last independently reviewed revision: `c254c2a5256a0f48b622f259de90e3e1b4e029ab`.
- Verified baseline: 232/232 Python tests pass, 0 skipped; CI push/PR and GitGuardian pass; 157 files integrity-verified.
- Attribution: all work so far is Pi-assisted in the ordinary Pi session, not autonomous Aetherius execution.
- Product scope: customised Hermes-to-Pi → Aetherius ONE build; preserve 620 INF / 90 PAT candidates, capability IDs, `docs/MASTER_SPEC.md`, `docs/MASTER_BUILD_PROMPT.md`, `docs/MASTER_DELIVERY_PLAN.md`, `research/HERMES_PI_GAP_ANALYSIS.md`, registries.

## Sole open objective: finish Round 21 transactional storage integration
**Current gap:** `harness/storage.py` exists as `JsonExecutionStore` (single `execution/v1` JSON doc, lock+atomic transact, legacy migration backup/rollback primitive), but `BudgetService` still writes `budgets.json` and `ProviderGate` still writes `provider_requests.json`. Two independently writable authorities remain.

### 1. Fix `harness/storage.py` first
- Lazy `sqlite3` import inside `sqlite_available()` (JSON works without SQLite; SQLite probe only).
- Initialisation must run under the same exclusive lock and reload (no overwriting committed state on concurrent init).
- Refuse unsupported/malformed schema without overwriting; fail closed.
- Migration: idempotent, durable backup with integrity manifest, restrictive permissions, monotonic generation/revision; rollback must refuse if current version/generation advanced past backup.
- Atomic paths with containment; document stale-lock recovery; never silently reset state.

### 2. Connect services to one transaction boundary
- Add transaction-scoped helpers operating on the execution doc; refactor `BudgetService` and `ProviderGate` public APIs to each run inside one `JsonExecutionStore.transact(fn)` (no nested same-lock acquisition).
- Operations needing atomic single commits: authorise+reserve, challenge consume/eligibility, dispatch, expiry/cancel, release unused, reconcile/settle usage, emergency stop, retry accounting, orphan recovery, migration/cutover.
- Persist irreversible dispatch decision before external action; interrupted in-flight work is conservative; never release dispatched/uncertain work as unused.
- Do not hold the store lock across transport/worker execution.
- After cutover, legacy files are read-only backups/compatibility views; legacy service paths must fail closed (no split-brain). Do not migrate operational state until tests pass; prove on disposable fixtures.

### 3. Required real-service integration tests (preserve 232 baseline)
Concurrent initialisation; concurrent authorisations preserving both legitimate reservations; dispatch vs release race; emergency stop at dispatch; expiry+release atomic; interrupted request creation (orphan recovery not mistaking active work); interrupted settlement idempotent (no double charge); uncertain recovery; retry allowance preserved after policy refusal; populated migration; subsequent settlement updates unified doc; legacy writer rejection; stale rollback refusal; invalid schema/state fail closed; project/task/agent binding; no double charging.

### 4. Explicit state machine
Requested → authorised → reserved → dispatch-ready → dispatched → result-received → settled → verified (plus expired/cancelled/failed/uncertain). Bind project/task/agent/identity/approval/provider/model/payload digest/reservation/expiry/retry/evidence. Verification only after successful accounting + evidence validation.

## Constraints / restrictions
- Keep live Python + TypeScript model transport and `harness_llm` disabled; mocked transport only. OpenCode Go Flash/Pro + verified-free OpenRouter policy; no paid fallback.
- No merge, `main` change, force-push, repo settings, expenditure, worker dispatch, private-source transmission, or operational migration without owner approval.
- Publish only via existing `repo_batch` dry-run → `APPROVE <manifest_digest>` → expected_head, non-forced ref update.
- After Round 21: Round 22 PCE/workflow/project isolation → Round 23 Agent Bridge/GitHub Actions worker → Round 24 providers/subagents (owner-authorised bounded live smoke only after gates) → Round 25 first real supervised project release. Do not start these before Round 21 passes.

## Environment note
The exhausted Pi session could not perform this refactor safely; use a fresh, higher-capacity authorised session with full repository access (or authorised Linux/Crabbox workspace) and run the full test suite before delivery.
