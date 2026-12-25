# Round 11 report — follow-up hardening of PI-004 and PI-005

Starting revision: `de0c1fd60df0f3498c4ec87152b1da2efa87084c`. This round implements the two P1 backlog items from `registry/PI_AGENT_BACKLOG.json`; they are **implemented and self-tested**, not independently verified or operational. Work is Pi-assisted in the ordinary Pi session under the attribution vocabulary in `docs/ATTRIBUTION_AND_STATUS.md`.

## PI-004 — Mission Control verified status derives from the authoritative gate
`harness/dashboard.py`:
- `project_view` now scans authoritative checkpoint gates via `_run_gates`, calling `validation.validate_checkpoint` with the shared `TaskBoard`, budget ledger and matching workflow record.
- If any gate for a project is not ready (staging modified/missing, altered patch/handover, invalid tests/evidence, unsettled budget), the project row is displayed as `stale-unverified` / `L0-stale` with reasons, instead of its stored status.
- Added a “Verification gates” table showing task, project, effective status, ready flag and reasons.
- Honest limit: a project with no gate-bearing checkpoints retains its persisted status (`verification_valid: null`); persisted status is not proof of verification.

## PI-005 — CI crosswalk guard
- `harness/crosswalk.py` now has `verify(root)` and `--check` mode (exit non-zero on failure). It checks: 620 records match `INFRASTRUCTURE.yaml` IDs, every mapped implementation path exists, every mapped test path exists and contains the named test function, required mapping fields exist, counts match, unmapped records stay `unmapped`/`requires_verification`, no evidence-free record claims `operational` or independent verification, and a mapped record cannot claim `operational`.
- `.github/workflows/validate.yml` runs `python3 harness/crosswalk.py --check .` before the Mission Control artifact step.
- No new claims were added to the crosswalk; mapped count stays 13, unmapped 607.

## Tests
`harness/tests/test_round11.py` (3 new tests):
1. Workflow complete → Mission Control shows `synthetic-task-verified` and no stale marker; after staging tamper → page shows `stale-unverified`, `staging changed after review`, and the stored verified label is no longer rendered.
2. Crosswalk CI guard passes on the repo (620/13/607).
3. Guard rejects a missing/misnamed mapped test and an evidence-free record claiming `operational`.

Total suite: **211/211 passed, 0 skipped**. CI/GitGuardian status for the new commit is reported separately; not assumed.

## Backlog status
- `PI-004`: implemented-self-tested (owner/independent verification pending).
- `PI-005`: implemented-self-tested; also expanded scope to all mapped evidence records (still 13 INF, 607 unmapped).
- P0 items `PI-001` (cross-runtime reservation protocol), `PI-002` (isolated worker), `PI-003` (Secure Enclave owner authorisation) remain **proposed, owner approval pending**.

## Remaining restrictions
No live provider requests, no external-project execution, no merge/main change, no autonomous Aetherius execution claim.
