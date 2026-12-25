# Round 13 report — Phase 1 slice: schema validation and stale-verified coherence

Starting revision: `2e0471d3ca466bd65892e6392389d98ad57556a1`. Work is Pi-assisted in the ordinary Pi session; self-tested, not independently reviewed. No merge, no `main` change, no live calls.

## What changed
1. **`harness/schema.py`** — stdlib-only structural validation (no PyYAML dependency):
   - Registries: unique well-formed INF/CAP/PAT IDs, INF count vs `total_proposed_ids`, every CAP record has name and status, malformed CAP IDs rejected.
   - Crosswalk: schema, unique `INF-xxx` IDs, required structural fields.
   - Pi-Agent backlog: schema, unique task IDs, valid project IDs, acceptance non-empty, owner_approval only pending/approved.
   - Project registry state: schema, `PROJ-…` IDs, required fields, pending-verification records may not claim a concrete access mode.
   - Budget ledger: schema, non-negative int limits, global usage not lower than sum of settled reservation charges.
   - Task state: schema, sequence ≥ task count, known status only.
   - CLI: `python3 harness/schema.py .` and `--state <state_root>`; exit non-zero on errors. **Shape/uniqueness only — not truth of claims.**
2. **CI** — `.github/workflows/validate.yml` runs schema validation before crosswalk evidence check.
3. **Authoritative task filtering (`harness/iface.py`)** — `task.list` with `status="verified"` now runs the validation gate and excludes stale tasks; stale items remain visible in unfiltered lists / `task.get` as `stale-unverified`. Closes a gap where filtered verified lists could include stale tasks.
4. **`docs/MILESTONE_STATUS.md`** — honest self-assessed map of M0–M5, phases 1–12, v0.1/v0.5/v1.0/v2.0 targets and immediate next batches; explicitly states no release achieved and no completion percentage claimed.

## Verification
- **216/216 tests passed, 0 skipped** (213 preserved + 3 new in `harness/tests/test_round13.py`).
- New tests cover: repo registries/crosswalk pass schema; duplicate backlog IDs, empty acceptance, pending project with claimed access mode, budget usage below settled charges, unknown kind; workflow state validates; stale staging removes task from verified filter and marks `task.get` stale; corrupted task status rejected.

## Remaining Phase 1 blockers (not done here)
- Cryptographic owner/reviewer identity (Secure Enclave challenge-response) for budget recovery, approvals, review attribution.
- Cross-runtime TypeScript↔Python reservation channel or formal single-runtime restriction with TypeScript transport disabled.
- Isolated execution worker for imported projects (requires owner-selected environment).
- Independent re-verification of DNS rebinding/filesystem containment and audit of experimental backup crypto.
- Independent review of this and prior commits; CI status for this commit is reported in the delivery message.

## Next best step
Owner decision on PI-003/PI-008: implement Secure Enclave challenge-response for owner/reviewer actions, then re-run a self-audit; do not start PI-002 worker on iPad where it cannot be enforced.
