# Deep-dive exhaustive inventory — 5 canonical repositories, 4 retired repositories and 5 remaining predecessors

Generated 2026-12-25 from pinned trees and local extracted snapshots. Describes what exists in the repositories; it is an inventory, not acceptance or verification evidence.

## Files

- `EVERYTHING_CATALOG.md` (263 KB): every extracted module/subsystem group with files, class/function/method/export/route/hook counts, environment-variable counts, representative/all symbols, plus settings/config/policy/schema paths, plugin/adapter/extension/skill/provider paths, workflow/deployment paths, and complete top-level folder inventory for all 14 repositories.
- `FULL_FILE_INDEX.md` (1.4 MB): every path in each repository.
- `COMPLETE_SYMBOL_INDEX.md` (1.7 MB): every extracted code file with docstring summary, classes (and methods, truncated at 40 per class only in this view), functions, constants, TS/JS exports, routes, hooks, environment variables and CLI arguments. The raw JSON retains the extracted records.
- `symbol_catalog.json.gz`: machine-readable symbol catalogue (uncompressed 2.6 MB), including class method lists truncated at 40 per class.
- `repo_stats.json`: previously captured repository tree statistics.

## Provenance (canonical heads at scan time)

- Aetherius-OS `master` `2e2e80b0c982d0f761a584afea35f39f3041fa0c`: current canonical path list + extracted snapshot `537bfd1` overlaid with current Stage-27/30 deliverables in `migration/stage/OS` and `migration/stage/OS_KERNEL`.
- Aetherius_One `main` `807968cadbbaba972b8f035cf5dcc1013ea304b9ef16b603d3c61e5b29462bb6`: current canonical paths + snapshot `f0538ab` + Stage-27 deliverables in `migration/stage/A1S`.
- Genesis `main` `ac7a77c01444aa3fe4cac52f514eb9ec2b2d07ed`: current canonical paths + snapshot `5dfa029` + scope documents in `migration/stage/GEN_SCOPE`.
- Agent-Bridge `main` `67f25ad9fc68426f3bdb93e11477757308e3a080`: current canonical paths + snapshot `70f2c22` + Stage-27 repairs in `migration/stage/AB2` and `migration/stage/ABR`.
- MAT `main` `c5d7cd2d9c8c59c9d41e33ed3b1289814c8fa372`: current canonical paths + snapshot `14b01e5`.
- Retired/predecessor repositories: retained native mirrors/extracted trees; Poietek and Universal-Bridge are path-only in this pass (their mirrors have not yet been symbol-extracted).

## Separation

This is static source inventory only: native / simulated / emulated / physical distinctions are not upgraded by this report. No independent-acceptance verdict is recorded. 0/620 requirements, 0/46 AUDF findings, 0/25 TCB findings and 0/5 five-star criteria remain accepted.
