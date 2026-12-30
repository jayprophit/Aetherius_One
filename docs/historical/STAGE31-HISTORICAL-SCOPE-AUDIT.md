# Stage 31 historical scope audit

See `STAGE31-HISTORICAL-SCOPE-AUDIT.json` in this directory for machine-readable findings.

## Confirmed findings
- Genesis README incorrectly marked Genesis superseded by Genesis-Model; corrected and merged to Genesis main commit `e1b72a50eb183e0de174874a0987fd667af247e8`.
- Aetherius_One README expanded with full intended architecture scope and historical index on Stage 31 branch.
- Aetherius-OS retains broad architecture; detailed revision-by-revision comparison pending.
- Agent-Bridge and MAT READMEs remain narrower; detailed historical comparison pending.
- Verbatim 102-section master handoff attachment was **not present in workspace**; recorded blocker `SCOPE-REC-001`; no fabricated reconstruction.

## Deleted-repository restoration audit
- CryptoMonopoly (4 refs, main `ed93a1c1`), Pi-Agent (48 refs), LedgerLands (6 refs, main `039961d4`), football-card-game (2 refs, main `07b965b9`) all extracted into isolated workspaces from retained native mirror backups; branch heads matched recorded revisions.
- Backup recoverability verified; full historical-to-destination functional equivalence audit remains outstanding. Source code loss not yet established.
