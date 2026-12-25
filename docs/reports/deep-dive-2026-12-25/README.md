# Deep-dive exhaustive inventory — canonical repositories, retired repositories and remaining predecessors

Generated 2026-12-25 from pinned trees and retained local extracted snapshots. This is a static source inventory, not independent acceptance or verification evidence.

## Files

- `EVERYTHING_CATALOG.md`: every extracted module/subsystem group with files, class/function/method/export/route/hook/native counts, environment-variable counts and symbols; settings/config/policy/schema paths; plugin/adapter/extension/skill/provider paths; workflow/deployment paths; complete top-level folder inventory for all 14 repositories.
- `COMPLETE_SYMBOL_INDEX.md`: every extracted code file with docstring summary, classes and methods, functions, constants, TS/JS exports, routes, hooks, C structs/enums/macros, SQL tables, PowerShell functions, Rust traits, environment variables and CLI arguments.
- `CONFIG_SETTINGS_KEYS.md`: config-like JSON/YAML/TOML/env files in retained snapshots with parsed top-level keys.
- `FULL_FILE_INDEX.md`: every path in each repository.
- `symbol_catalog.json.gz`: machine-readable catalogue (uncompressed ~2.7 MB).
- `symbol_summary.json`: per-repository aggregate counts.
- `repo_stats.json`: earlier repository tree statistics.

## Extraction coverage

- Python AST: classes, methods, top-level functions, uppercase constants, environment variables, argparse flags.
- TS/TSX/JS: exported functions/classes/consts/defaults/interfaces/types/enums, component-like names, routes, React hooks, `process.env` names.
- C/C++ headers/sources: structs, enums and enum constants, macros, function definitions.
- SQL: `CREATE TABLE` names.
- PowerShell: function definitions (cmdlets).
- Rust: public functions, structs, enums, traits.
- Config-like files: top-level keys for JSON; colon-leading keys for YAML/TOML/env.
- File paths and folder inventory cover every path in the current canonical trees and retained mirrors/extracts.

## Provenance (canonical heads at scan time)

- Aetherius-OS `master` `2e2e80b0c982d0f761a584afea35f39f3041fa0c`: current path list + extracted snapshot `537bfd1` + Stage deliverables in `migration/stage/OS` and `migration/stage/OS_KERNEL`.
- Aetherius_One `main` `807968cadbbaba972b8f035cf5dcc1013ea304b9ef16b603d3c61e5b29462bb6`: current path list + snapshot `f0538ab` + Stage deliverables in `migration/stage/A1S`.
- Genesis `main` `ac7a77c01444aa3fe4cac52f514eb9ec2b2d07ed`: current path list + snapshot `5dfa029` + scope documents in `migration/stage/GEN_SCOPE`.
- Agent-Bridge `main` `67f25ad9fc68426f3bdb93e11477757308e3a080`: current path list + snapshot `70f2c22` + repairs in `migration/stage/AB2` and `migration/stage/ABR`.
- MAT `main` `c5d7cd2d9c8c59c9d41e33ed3b1289814c8fa372`: current path list + snapshot `14b01e5`.
- Retired/predecessor repositories: retained native mirrors/extracted trees. Poietek and Universal-Bridge are path-only here (their mirrors have not yet been symbol-extracted).

## Limits

- Method lists are capped at 40 methods per class in the extracted catalog; function/export/env lists have per-file caps.
- Poietek and Universal-Bridge path inventories are exact but lack symbol extraction in this pass.
- Static inventory does not change status: native vs simulated vs emulated vs physical separation remains as recorded elsewhere. No independent-acceptance verdict is recorded. 0/620 requirements, 0/46 AUDF findings, 0/25 TCB findings and 0/5 five-star criteria are accepted.
