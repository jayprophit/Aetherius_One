# Foundation-hardening remediation report — branch `foundation-hardening`

Base: `main` @ `3ecaef2fe0e83a813eb9a0b5fe7a43fb6e402ac8` (87 files, 98 tests, 620 INF, 50 CAP, 90 PAT). This branch is **not merged**; `main` was not modified. Awaiting independent review.

## Per-item status (14 audit items)

| # | Item | Status | What was actually done / what remains |
|---|---|---|---|
| 1 | YAML validation/schema | **PARTIAL — unresolved** | Could not reproduce the CI PyYAML errors on-device (PyYAML wheel unavailable for iOS Python). No YAML file was edited. **Must be verified by CI / a Linux run (`python3 -m pip install pyyaml`) before merge.** Add json-schema-style validation next. |
| 2 | .gitignore + repo_sync hardening | **PARTIAL** | `.gitignore` hardened (`.harness-state/`, `.work-demo/`, `dist/`, `*.a1bk`, caches, `*.log`, `*.jsonl`). repo_sync NOT yet given export allowlists/secret-detection/owner-approval/atomic-branch commits → see item 14/open work. Pushed files were pre-scanned by `.work/prepush_check.py` (0 findings). |
| 3 | Remove paid OpenRouter routes; reject unknown-cost | **DONE (Python + TS), tested** | `providers.is_zero_cost()` = only `openrouter/free` or ids ending `:free`. Default fallback model is `openrouter/free` (no `openrouter/auto`, no `OPENROUTER_DEFAULT_MODEL` override). Python `llm.chat` / `route_and_call` and `providers.candidates` reject unknown-cost; TS gateway `isFreeModel` = `openrouter/free` || `:free`, explicit non-free OpenRouter model now throws `GatewayError` "rejected (unknown or non-zero cost)". Selftest 10/10 PASS; Python tests include rejection cases. OpenCode Go Flash (`deepseek-v4.1-flash`) + V4 Pro (`deepseek-v4-pro`) preserved. |
| 4 | Budgets/concurrency/quota/cancel/cooldown | **PARTIAL** | Existing: quota cooldown (10 min) in gateway, providers quota cooldown, cancellation in gateway/selftest, per-task `budget_tokens` field (stored, not enforced). Missing: enforceable per-task/per-agent/global token budgets, concurrency semaphore, quota ledger, usage tracking. Not implemented this branch. |
| 5 | Task verification binding | **PARTIAL** | Existing: evidence required, SHA-256 recorded + re-hashed at complete including after verification (tamper detection), independent `verified_by` required (author/assignee/genesis refused), verifier signature content in receipts. Missing: reviewer authentication beyond caller identity, binding verify() to acceptance-criteria snapshot + source revision hash. Not implemented. |
| 6 | Approval scoping/expiry/owner auth/replay/atomic consume | **PARTIAL** | Existing: single-use consume, owner-identity check, action/task match, audit trail. Missing: expiry timestamps, authenticated owner identity (caller-asserted), cryptographic replay protection, locked/atomic consume. Not implemented this branch. |
| 7 | Authority plane hardening | **PARTIAL** | Existing: policy dir written only at init, write guard blocks policy dir, policy has no public mutator (tested). Missing: symlink-resolution check (`realpath`) in guard, import protection, documented OS-isolation requirements. Not implemented. |
| 8 | Web research hardening | **DONE (part) / PARTIAL** | Existing: SSRF host_blocked literal/DNS checks, fail-closed robots. NEW: `SafeRedirect` re-validates **every redirect hop** with DNS (`blocked redirect` HTTPError; unit tests for 127.0.0.1 and 169.254.169.254 redirect targets, no real-network probing). Missing: DNS-rebinding TOCTOU pinning (resolve → connect same IP), unavailable-robots handling beyond fail-closed. |
| 9 | Pagination mid-page resume | **NOT DONE** | Paginator persists at page boundaries only; stopping mid-generation of a page is not checkpointed (tests cover page-boundary resume, dedupe, caps, errors). |
| 10 | Backup review | **PARTIAL** | Existing: stdlib RFC 8439 ChaCha20-Poly1305 + scrypt, Poly1305 RFC vector, tamper/wrong-passphrase rejection, restore containment (`..`/absolute refused), hash verification; **explicitly experimental, NOT independently audited**. Missing: trusted-identity key pinning, crash-recovery test, secret-exclusion audit. |
| 11 | CI secret scanning + regressions | **DONE** | `validate.yml` secret step: pattern no longer matched its own file (literal split), excludes `.git`, `harness/tests`, `validate.yml`; scans `sk-`/`ghp_`/`github_pat_`/private-key blocks. Regression tests added: zero-cost rejection, redirect SSRF block (98 → **100 tests OK**). |
| 12 | Reconcile docs vs implementation | **PARTIAL** | This report records true statuses; CAP additions record hardening facts. TODO/HANDOVER/README/COMPONENT_MAP full reconciliation not completed this branch. |
| 13 | Repo/account recommendations | **Provided (no account changes made)** | See recommendations below. |
| 14 | Offline tests + evidence + draft PR | **DONE** | `RAN 100 tests — OK` on iPad Pro (Python 3.14.7, Pi app), gateway selftest 10/10 PASS, prepush secret scan 0 findings. Evidence this file + CAPABILITIES + draft PR body. |

## Owner recommendations (item 13 — not executed by us)
1. **Set the repository private** (Settings → General → Danger Zone → Change visibility) — the audit found it public. Until then treat everything committed as disclosed.
2. **Protect `main`**: require PR + 1 approving review, disallow force-push and deletion, require status checks (`validate`) and linear history; route all changes through branches.
3. **Rotate exposed historical credentials** (the two credentials from the independent review — OpenAI key in `self-building-ai` history, GitHub token in `aetherial-platform` history) and enable GitHub secret scanning + push protection on every repo (note: secret scanning is disabled on `Agent-Bridge` and `IDE-Workspace` per earlier API reads).
4. **Delete the old mis-scoped fine-grained token `Aetherius-Pi-Agent`**; keep `pi-agent-repo-sync` scoped only to `Pi-Agent` + `Aetherius_One` (short expiry).
5. **Mandatory review** via branch protection; consider a CODEOWNERS/required reviewers rule and signed commits.
6. **Close the unresolved items** (1, 2, 4–7, 9, 10, 12 partials above) before merge; item 1 needs a CI/PyYAML-capable run to see the real validation errors and a schema.

## Honest limitations
- These changes were authored and self-tested on the same device; **independent review is the next required step** (draft PR).
- The backup vault is experimental cryptography; do not describe it as audited.
- GitHub API write path from the Pi app is broken (body double-encoding) so commit/PR creation uses the Keychain-PAT extension + browser web UI.

---

## Round 2 remediation (independent review of PR #1 @ 3e860279)

**Branch `foundation-hardening` only; `main` unchanged (`3ecaef2f…`); PR #1 updated, not merged.**

| Phase | Item | Status |
|---|---|---|
| A | CAPABILITIES.yaml L68 (block scalar), L321 (quoted Laya name); RESOURCES.yaml L271 quoted guardrail, initial_stack note+`items:` indentation, quoted comma-separated item, quoted ord name | DONE (pending CI confirmation) |
| A | Schema/duplicate-key/uniqueness validator | NOT DONE (CI PyYAML still the only parse gate) |
| B | .gitignore rewritten one pattern per line (all listed classes) | DONE |
| B | repo_sync hardening (allowlists/dry-run/secret scan/owner approval/atomic Git Data commits) | NOT DONE this round — extension copied to repo/extensions (round-1 branch auto-create now committed) |
| B | CI secret scan rewritten: python scanner, redacted locations only, errors fail (exit 2), exact-file allowlist instead of ineffective dir exclusion | DONE |
| C | parseExplicitModel accepts literal `openrouter/free`; `tier=free` pins free route (explicit Go cannot consume subscription); ProviderRegistry validates the selected (advanced) model for zero cost; llm.py final policy checks: unknown-cost rejected, Go models restricted to authorised Flash/V4 Pro set | DONE + 3 tests |
| D | Deleted evidence rejected (missing file raises); verify requires registered reviewer (`policy.reviewers`), evidence hashes must equal submitted set, acceptance snapshot + source_revision recorded; task-scoped approval cannot be consumed without matching task; approvals expiry; symlink(realpath) into policy dir rejected; robots permission not established → fail closed; pagination mid-page interruption stored as `pending` and drained on resume without loss/duplication | DONE + 9 regression tests (`harness/tests/test_hardening2.py`) |
| E | Budgets enforcement, DNS-rebinding pinning, backup key custody | NOT DONE (still open, stated) |
| F | This delta section + TODO/HANDOVER pointers | PARTIAL |

**Independent of this claim:** evidence = suite output below; CI run status must be read from GitHub Actions (previous two runs failed on YAML parse; corrected here).

### Tests (on iPad, offline)
- `python3 -W ignore -c "unittest discover harness/tests"` → **Ran 112 tests — OK** (100 previous + 12 new: 9 Phase D, 3 Phase C; one earlier policy mutator test updated to include `is_reviewer`).
- Gateway TS: `gateway_selftest` re-run after routing edits (10/10 expected; recorded in PR update if changed).

### Remaining blockers (honest)
1. CI green not yet observed after push (YAML parse gates nothing locally — PyYAML unavailable on iPad).
2. repo_sync hardening items and atomic commits still open; `extensions/repo_sync.ts` in repo now matches the session extension (branch auto-create included).
3. Phase E (budgets enforcement, DNS-rebinding, backup custody) not started this round.
4. Identity authentication for reviewer/owner is registry-based, not cryptographic; signed receipts remain per-task via `receipt_sign`.

---

## Round 3 remediation (review of Round 2 @ eeb80eb9) — priorities 1–3

**Branch `foundation-hardening`; main untouched; PR #1 was observed closed (not merged) at an older head — a fresh open draft PR is created for this head (reported in chat/PR link).**

### Priority 1 — verification integrity (DONE, 7 tests)
- `harness/tasks.py`: `verify(tid, verifier, evidence_paths, source_revision=None, authenticator=None)` now **requires a concrete source revision** (recorded on task; optional `authenticator` hook for a trusted identity layer; registry reviewer check retained and documented as caller-asserted where no authenticator is supplied); canonical **workspace-relative evidence path + sha256 manifest** must equal the submitted evidence; verification record stores `evidence_hashes`, `acceptance_snapshot`, `source_revision`, canonical paths.
- **Stale verification invalidated automatically**: any `submit_evidence` (replace/supplement/change), `set_acceptance`, or `set_source_revision` clears `verified_by`/`verification`. `complete()` calls `_check_verification_current()` and rejects unless the stored verification matches the CURRENT evidence hashes, acceptance snapshot and source revision exactly.
- `import_state` rejects malformed/unvalidated state (unknown status, id mismatch, bad evidence type).
- Tautological acceptance assertion removed: `assertEqual(acceptance_snapshot, ["c1"])` with an independently expected value.

### Priority 2 — atomic approvals (DONE, 2 tests)
- `harness/approvals.py`: `decide()` and `consume()` now take the approvals **file lock, reload state from disk inside the lock**, validate (owner-only decide; approved state; expiry; agent/action; exact task for task-scoped; uses_left) and decrement/write inside the same lock. Two separate `Approvals` instances (and 4 concurrent threads) → **exactly one** consumption of a single-use grant.
- Owner identity remains the configured owner label at this layer (no cryptographic owner auth yet — open); no keys/credentials exposed.

### Priority 3 — lossless pagination (DONE, 4 tests in `test_round3.py` + prior tests)
- `harness/pagination.py` v3: items are marked **seen/processed only after `on_item` succeeds**. States: discovered (`pending`) → processed (`seen` + `items`).
- Item-cap at a page middle retains the remaining queue in `pending`; page-cap / final page / exceptions retain `pending` with successor cursor; next run drains `pending` (through dedupe + `on_item`) before fetching. **Item-limit restart fixture (pages 1,2,3 then 4) now yields 1,2,3,4.** Callback failure leaves the item unprocessed and retryable; duplicates not processed twice.

### Test evidence (iPad, offline)
- Full suite: **Ran 125 tests — OK** (112 from R2 + 13 new round-3 tests: 7 stale-verification/import, 2 atomic approvals incl. concurrency, 4 pagination).
- Gateway selftest after TS `harness_loop` revision binding: **10/10 PASS**.
- `harness_loop` (extensions/subagents.ts) now calls `set_source_revision(tid, 'harness_loop', 'genesis')` before `verify(..., source_revision='harness_loop')`.

### Still open after Round 3 (NOT done)
- Priority 4 repo_sync hardening (allowlists / dry-run / owner approval / secret scan in-extension / atomic Git Data commits / no default main) — not implemented this round.
- Priority 5 remaining gateway/budget enforcement (TS unauthorised OpenCode model rejection still missing; budgets/concurrency/quota persistence not built).
- Priority 6 DNS-failure fail-closed + workspace-wide containment beyond policy dir; production-network paths not unified.
- Priority 7 backup key custody/crash-safe restore, schema validator, split CI checks.
- Priority 8 INF/CAP/PAT crosswalk (620 requirements) not produced.
- Authenticated owner/reviewer identity is still registry/label-level; signed receipts cover individual receipts only.

---

## Round 4 remediation (review of Round 3 @ d7e1129) — Phase A first, partial

**Branch `foundation-hardening`, PR #2 remains draft/open (not merged); main unchanged (`3ecaef2f…`).**

### Phase A1 — verification state machine (7 new tests, `harness/tasks.py`)
- **Transactional/locked mutations**: `verify`, `set_acceptance`, `set_source_revision`, `complete`, `submit_evidence`, `create`, `_transition`, `fail` all take the tasks lock and reload from disk inside it; stale writer's verify cannot overwrite newer acceptance criteria (test A1_4).
- **Reopens instead of leaving stale verified**: changing acceptance or source revision on a `verified` task now also **reopens** it (`awaiting_evidence`/`in_progress`, events++, verification cleared) and preserves the previous review findings in `review_history` (test A1_1).
- **Access-time revalidation**: `TaskBoard.get()` on a `verified` task re-validates evidence files (existence + hashes), manifest paths, acceptance snapshot and source revision; tampered/deleted/edited state raises (EvidenceError/VerificationError).
- **Path-exact manifest**: `submit_evidence` stores canonical workspace-relative `path` + `sha256` + `size` (containment enforced); `verify()` requires the submitted **manifest (paths + hashes)** to equal what is under review — identical bytes at a different path are rejected (test A1_2).
- **Untrusted import cannot establish completion**: `import_state` validates structure and **demotes** any imported `verified` task to `awaiting_evidence`/`in_progress`, clearing verified_by/verification and recording review_history (test A1_3).
- `harness_loop` (extensions/subagents.ts) now sets revision to a reproducible digest `snapshot-sha256:<sha256(evidence file)>` instead of the literal `harness_loop`; low-level verification binding uses that value.

### Phase A2 — approvals (2 new tests, `harness/approvals.py`)
- `request()` now reloads under the approvals lock and writes inside it (a stale manager can no longer restore a consumed grant — reproduced). New optional bindings: `resource`, `payload_digest`, `nonce`; strict validation of `uses` (positive int) and `ttl_seconds` (finite, > 0); new owner-only `revoke()` (tested: revoked grant cannot be consumed). `decide/consume` already locked+reloading from R3.

### Phase A3 — pagination v4 (`harness/pagination.py`, 3 new tests + all R2/R3 tests)
- **Final-page interrupt no refetch**: `pending_terminal` recorded; draining pending on resume marks done without re-fetching any page (Kai fixture: 1,2 then 99 no longer occurs).
- **Crash after successful callback**: durable `in_flight` record is saved BEFORE `on_item`; if the process dies inside the callback, restart moves the key to `uncertain` (with its item) and **does not auto-replay**; caller resolves via `resolve_uncertain(key, succeeded=...)` or explicitly re-drives with `retry_uncertain=True` (idempotency key = item key). Live-handled callback exceptions clear `in_flight` and keep the item pending as before.
- **Cursor-cycle detection**: cursor marked visited only after a valid page is returned; a repeated non-None cursor stops with `error.cycle` ("cursor cycle detected") instead of looping to the cap; a fetch error's cursor may be retried (fixes over-eager detection found during tests).

### Small Phase D / C items done this round
- `harness/web.py` `host_blocked`: **DNS resolution failure now returns blocked** ("dns resolution failed (fail closed)") — tested with a non-resolving `.invalid` host (no real network probing).
- TS gateway: `chatOnce()` now enforces policy at the **lowest request boundary** — non-free OpenRouter models and unauthorised OpenCode Go models are rejected there; `addOpenCode` no longer plans unauthorised Go models. Selftest expected 10/10.

### Test evidence
- **Ran 136 tests — OK** on iPad (125 R3 + 11 new R4 tests: A1×5, A2×2, A3×3, DNS fail-closed×1).
- Gateway selftest: see this round's tool run (10/10 expected after TS edits).

### NOT done this round (honest, open)
- **Phase B** — repo_sync hardening/atomic Git Data export is NOT implemented; branch still uses per-file Contents API commits (branch commit count inflated; noisy history noted).
- **Phase C** — budgets/concurrency/global token accounting/emergency stop not implemented; TS/Python policy divergence partially fixed at request boundary only.
- **Phase D (remaining)** — workspace-wide containment beyond policy dir, DNS-rebinding pinning, unified robots/fetch path: not done; backup key custody, schema validator, split CI checks: not done.
- **Phase E** — Project Completion Engine not started.
- **INF/CAP/PAT crosswalk** still not produced (620 requirements).
- Owner/reviewer identity for task verification remains registry/label-level (authenticator hook exists, not wired to cryptographic identity); approval has no cryptographic owner auth; custom vault crypto still experimental.
- Repo public (temporary, per owner), main branch protection not enabled.

---

## Round 5 (review of Round 4 @ 2de54ea7) — A targeted fixes + C Project Completion Engine v0.1 + B atomic export

### A1 verification consistency (6 new tests)
- **Single canonical validator** `_evidence_ok()`: exact workspace-relative path only (containment, existence, size, sha256); **never searches alternative directories by basename**. Used by submit/verify/complete/get/list/dashboard data.
- **Nested evidence** (subdirectory paths) now completes.
- **Changed canonical evidence masked by same-named file elsewhere** is rejected; verified tasks revalidate on `get()`; `list("verified")` drops stale verified tasks.
- **import_state strips verified_by/verification from ALL imported tasks regardless of status** (moving them into review_history).
- **Shared transaction boundary**: start/fail/save_checkpoint now lock+reload like create/verify/complete/acceptance/revision (no stale checkpoint/task writes).
- Engine (C) records the **actual project source snapshot digest** (`sha256:` over sorted path+file hashes) as the verification source_revision, separate from generated evidence hashes. (`harness_loop` still uses snapshot-sha256 of the evidence file — a real runtime source snapshot requires running against a project tree; documented as partial.)

### A2 approvals (1 new test)
- `consume()` now **enforces every stored binding**: resource, payload_digest, nonce (omitted or mismatched → refused), plus agent/action/exact task/expiry/uses/state. Request keeps explicit nonce only when supplied.

### A3 pagination v5 (2 new tests + existing)
- A fetched page is **persisted in full as `pending` with successor cursor + pending_terminal BEFORE any callback** → mid-page crash retains the remaining queue (Kai: items 1,2 processed, crash on 2 → pending [2,3], cursor P2 preserved; reconcile 2 succeeded → continue → 3 then 4, finished).
- **Callback raising an exception is conservative by default**: item goes to `uncertain` (in_flight cleared, item removed from pending, recorded), NOT auto-retried; caller reconciles via `resolve_uncertain(key, succeeded=…)`. `retry_failed_callbacks=True` / KeyboardInterrupt (interruption stop) keep the retryable-pending path.

### C — Project Completion Engine v0.1 (`harness/project_engine.py`, `harness/demo_project.py`, 4 end-to-end tests)
- Restricted offline engine, independent of Pi conversation: authorised synthetic **inventory demo project** imported into an isolated **staging copy**; real source snapshot digest recorded (`sha256:…`) and separately from evidence; inspections of README/AGENTS/REQUIREMENTS; baseline in-process unittest run **(genuinely fails: qty ignored)**; dependency plan; **deterministic MockProvider** (no network/keys) proposes a specific source amendment; change applied **only inside staging** (containment rejects `../`, absolute and original-project paths); tests re-run **pass**; independent reviewer verdict computed from artefacts (before-failed, after-passed, original-digest-unchanged, staging-changed); harness task evidence submitted, verified with the real source digest, completed (`verified`); **patch** (unified diff) + **HANDOVER.md** written; **checkpoint/resume** demonstrated in tests (stopped after apply → resumed → same task, no duplicate); **unauthorised destination rejected** with PolicyPathError; with no fix available the run is correctly reported incomplete (reviewer FAIL, task not verified).
- Demo evidence: tests before = 1 failing (2 tests), after = pass; patch contains the exact qty line change; original digest identical before/after.

### B — secure atomic export (`extensions/repo_batch.ts`, live use this round)
- Single-commit export via Git Data API: repo allowlist (`Pi-Agent`), **explicit branch allowlist (`foundation-hardening`, never main)**, staging containment, deny-listed sensitive files/dirs, symlink exclusion, redacted secret scan (refuses on findings), **dry-run preview** (destination, expected head, added/modified/deleted/excluded, total bytes, manifest digest, approval phrase), approval bound to the exact manifest digest, expected-head binding, base_tree diff, blobs→tree→commit, **non-forced ref update** (stale head fails without moving the branch), deletions excluded unless explicit `allow_deletions`, no-op detection. Round 5 changes are synced with this tool as ONE commit — ending the per-file push pattern from Round 6 onward.

### Tests
- **Ran 147 tests — OK** on iPad (136 R4 + 11 R5: 6 A1, 1 A2, 2 A3, PCE 4 — note PCE/A overlap count 11 files; exact: test_round5 adds 11). All old tests retained (two R3/R4 pagination tests updated to pass `retry_failed_callbacks=True` for the idempotent-retry semantics they assert).

### Still open after Round 5
- Project registry (project IDs for Genesis/Aetherius/Agent Bridge/IDE etc.) not yet written (interface defined by PCE fields; synthetic demo only).
- Budget/cost service (per-task/agent/global token accounting, reservations) still not implemented; live providers remain disabled for the demonstration.
- Runtime capability detector + Android/GitHub-Actions adapters: PCE runs in-process for Python tests on iPad; adapter stubs documented, not implemented.
- Owner/reviewer authentication still registry-level (no cryptographic owner auth); custom vault crypto still experimental; repo public and main unprotected (owner decisions).
- `harness_loop` source revision is evidence-digest based, not a project source snapshot digest (PCE path uses the correct digest).

---

## Round 6 (review of Round 5 @ 1dbadb1b) — PCE v0.2 trustworthiness + exporter hardening + pagination lease

### PCE v0.2 (`harness/project_engine.py`, `harness/demo_project.py`, 7 new tests)
- **A1 test integrity:** baseline test-file manifest (sha256) + executed test-id inventory captured; verdict requires **non-zero executed tests before AND after**, baseline test ids still present, and **test files unchanged** (any edit to tests/ fails `tests_preserved` unless explicitly authorised via `authorised_test_changes`). Removing/disabling/weakening acceptance tests → reviewer FAIL, task not verified (two tests: disabling tests; weakening an assertion while production tests pass).
- **A2 staging-revision binding & digests:** review applies to the exact **amended staging snapshot** (`reviewed_revision = "staging:" + snapshot_digest(staging)` used as the harness verification source_revision, separate from original snapshot/requirements/tests proposers/evidence/patch digests recorded in `state.digests`). If staging changes **after** review/verification, resume detects it, sets `staging_changed_after_review`, reopens the task via `set_source_revision` (successful verification removed) and reports "new tests and review required". Reviewer checks are computed from artefacts (tests executed non-zero, before failed, tests preserved, after passed, original unchanged, staging changed).
- **A3 idempotent recovery:** task created with deterministic `client_key = pce:<name>:<source-digest16>`; a completed unchanged run returns validated result (`idempotent_resume=True`) with **no duplicate evidence submitted and no extra transitions**; incompatible/stale checkpoints (engine version mismatch or source digest mismatch) are ignored or refused rather than trusted; generic project modules + `__pycache__` are purged between test runs (no stale module reuse).
- **A4 trust gate:** in-process runner is explicitly **trusted-synthetic only**. `trust_mode != "synthetic"` (e.g. untrusted-import) refuses to execute imported code, records blocker "isolated worker required", verdict FAIL. (No OS isolation claimed. Android/Actions adapters not implemented.)
- **A5 generalised planning:** structured provider responses with multiple tasks, `depends_on` dependency ordering and multiple file changes; demonstrated on a **second synthetic project** (`expense.py`: 2 dependent tasks "exp-1"→"exp-2", 2/2 tests before failing → pass, patch contains both fixes, task verified).
- Mock provider remains offline/deterministic; no live model, no network, no credentials.

### Exporter (`extensions/repo_batch.ts`) hardening + repo_sync retired
- **expected_head now mandatory** (omitted → refused; mismatch → refused) so an old approval cannot be reused after the remote head moves.
- **Staging containment**: `src_dir` resolving outside the workspace is refused.
- **Immutable approved snapshot**: file bytes are captured once (base64 in the scanned manifest) and the upload sends those exact approved bytes (no re-read); each remote blob hash is verified equal to the expected git-blob sha before tree creation; mismatch → refuse, branch untouched.
- **Deletion scope**: implicit deletions are never applied; deletions require `allow_deletions=true` **and** explicit `delete_paths` restricted to remote paths not matching sensitive names/directories.
- **Old `repo_sync.ts` retired** — its write path now always refuses with "use repo_batch"; no alternative tool defaults to main.
- Approval phrase remains an exporter-generated manifest digest (functional gate against accidental drift); it is **not cryptographic owner authentication** — still open.

### Pagination (3 new tests)
- **KeyboardInterrupt is now conservative too** (treated as uncertain after the callback may have acted; not replayed). `retry_failed_callbacks=True` remains the explicit idempotent-callback contract.
- **Lease/lock**: `run()` takes an exclusive lock beside the state file, reloads state under the lock, and raises `PaginationError` if another worker holds it — a stale second instance reloads and sees completed state (no reprocessing); concurrent worker blocked.
- Exactly-once external side effects are **not claimed** without downstream idempotency support.

### Still open (honest)
- Multi-project registry (Phase D) and read-only assessment of Pi-Agent snapshot: **not implemented** this round.
- Budget/concurrency service (Phase E): **not implemented**.
- Independent-harness interface (Phase F): **not implemented** (PCE remains a Python module invoked in-process).
- TS exporter negative fixtures cannot be executed on this iPad (no Node); logic reviewed, live path used for this commit's dry-run/publish. Kai's mocked-API suite should re-check.
- Owner authentication remains non-cryptographic; repo public; main unprotected (owner decisions).
- Tests: **Ran 157 — OK** on iPad (147 R5 preserved + 10 new R6: 7 PCE v0.2 + 3 pagination).
