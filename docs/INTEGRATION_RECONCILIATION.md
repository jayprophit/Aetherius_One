# Integration reconciliation — foundation-hardening, PR #3 and pending continuation

Date: 2026-12-21. Verified via GitHub API.

## Repository/branch state
| Ref | SHA | Notes |
|---|---|---|
| `foundation-hardening` | `2b131b7ef2c8afa0c25166202ca1d357d2a8f8f9` | Published roadmap foundation |
| `feat/skill-security-preflight-hardening` (draft PR #3) | `75e591a8eafe8c9c8c0c99dd74ff06d851cb35d3` | Base `2b131b7e…`; modifies `harness/skills.py` + adds `harness/tests/test_skill_security_hardening.py`; PR mergeable/clean, draft, unmerged |
| Local staged continuation | pending consolidated manifest | Includes PR #3 files + MCP client, provider stream, web control plane, docs |

## Conflict analysis
- PR #3 changes only `harness/skills.py` and adds `harness/tests/test_skill_security_hardening.py`.
- Local pending continuation previously changed `harness/mcp_client.py`, `harness/provider_stream.py`, `web/app.py`, tests, docs and benchmark; it did not modify `harness/skills.py`.
- Therefore PR #3 integrated cleanly with no overlapping edits. PR #3's extended skill security scanner (bounded scan, symlink refusal, excerpt redaction, extra high-risk patterns) is preserved.
- `main` remains unchanged.

## Integration order
1. Apply PR #3 changes onto local pending continuation (done).
2. Run full suite/schema/crosswalk (328 tests expected).
3. Produce a **new consolidated publication manifest**; previous `4f54f12f…` manifest is invalidated because staged content changed.
4. Publish only after explicit owner approval of the new digest.

## Test verification (local iPad, Python 3.14.7, stdlib only)
- Full suite: **328 passed, 0 failures, 0 skipped** (323 + 5 PR #3 tests).
- `harness/schema.py .`: ok.
- `harness/crosswalk.py --check .`: ok (620 total, 19 mapped, 601 unmapped).

## Requirement crosswalk status
- Preserved 620 permanent requirement IDs; no replacement IDs.
- Current mapped: 13; unmapped: 607. Unmapped requirements are not claimed complete; next tranche is bounded reconciliation against actual repo evidence (see `docs/DEEP_DIVE_BENCHMARK.md` and `registry/REQUIREMENT_CROSSWALK.json`).
