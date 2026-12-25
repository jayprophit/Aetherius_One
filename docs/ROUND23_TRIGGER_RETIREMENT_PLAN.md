# Round 23 one-shot qualification trigger retirement plan

Status: **PREPARED IN FINAL DELETION BATCH; NOT PUBLISHED pending explicit owner approval**
(`allow_deletions=true` with exact `delete_paths`). Historical evidence is preserved. This batch also
removes the consumed ROUNDTRIP-0001 push trigger from `isolated-worker.yml` in the same commit so
the request deletion cannot trigger a remote run.

## QUAL-0001 retirement (ready to publish after approval)
Delete:
- `.github/qualification-requests/QUAL-0001.json`

Preserve immutable historical evidence:
- `docs/qualification-history/QUAL-0001.json`
- `docs/qualification-history/QUAL-0002.json`
- `docs/qualification-history/ROUNDTRIP-0001.json`
- `docs/qualification-history/isolated-worker-qualification-push.yml`
- `docs/ROUND23_QUALIFICATION_EVIDENCE.md`, `docs/ROUND23_QUALIFICATION_EVIDENCE_QUAL-0002.md`
- `reports/round23-qualification-evidence*.json`, `reports/round23-qualification-proof-QUAL-*.json`
- `docs/ROUND23_REPORT.md`, `docs/HANDOVER_ROUND24.md`

Do not rerun or extend QUAL-0001. Its one-shot push trigger path is no longer bound to QUAL-0001;
the current push workflow is QUAL-0002-specific.

## QUAL-0002 retirement (only after operational roundtrip acceptance / proof expiry)
Delete:
- `.github/qualification-requests/QUAL-0002.json`
- `.github/workflows/isolated-worker-qualification-push.yml`
- any approved one-shot operational roundtrip request file after its use

Preserve:
- `docs/ROUND23_QUALIFICATION_EVIDENCE_QUAL-0002.md`
- `reports/round23-qualification-evidence-qual0002.json`
- `reports/round23-qualification-proof-QUAL-0002.json`
- durable local `qual-state` records outside the repository (not published)

Do not delete QUAL-0002 trigger while operational approval/roundtrip still relies on its proof.
