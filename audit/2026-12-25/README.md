# Recursive repository audit — inventory baseline (2026-12-25)

This directory publishes the first executable recursive inventory baseline requested by the
Universal Recursive Repository Audit directive.

## Files

- `repository_inventory.json` — exact revisions, branch, archive SHA-256, file/directory totals,
  category/language/top-directory summaries, inspection outcomes, duplicate groups and detected
  conflicting architecture statements.
- `file_inventory.jsonl.gz` — one JSON record per tracked file across 6 repositories (20,390 files),
  including exact repo/ref/path, git blob identity, archive size, SHA-256 content digest, language,
  category, text/binary status, line count where text, inspection outcome and heuristic flags.
- `requirements_baseline.json` — extracted existing authoritative registry inventory (620
  requirements, 280 research candidates, 601 repository inventory records) at Aetherius ONE revision
  `f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6`.
- `INVENTORY_SUMMARY.md` — human-readable summary.
- Generator: `../tools/generate_inventory.py` (pure standard library; reproducible from exact
  GitHub tree JSON and tarball captures).

## Scope and honest inspection boundary

Captured repositories and revisions:

| Repository | Branch | Revision |
| --- | --- | --- |
| Genesis | `consolidation/authorized-2026-12-25` | `5dfa029e3cb54a0e2b6021f905309083a489b8fa` |
| Aetherius_One | `consolidation/pi-agent-into-aetherius-one-2026-12-25` | `f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6` |
| Aetherius-OS | `consolidation/master-integration-2026-12-25` | `537bfd1e93a24241ecba119f36f74d0c486aaf56` |
| Agent-Bridge | `main` | `70f2c227aa8d827f29166b0df10affc5b059c1c3` |
| MAT | `main` | `14b01e55fc72d99179de3fd0fb17c56b2d2c891d` |
| hive-mind-rea-template | `main` | `151e7ef36bcfd7e68533ca43019669e829b4805e` |

Every tracked file has an explicit inspection outcome. All files were content-hashed; text files
up to 10MB were heuristically scanned (placeholders/TODOs, conflicting statements, classification)
and line-counted. Binary files and oversized files were content-hashed but **not semantically
decoded**. This is a recursive inventory and coverage foundation, not a functional acceptance,
security audit, benchmark or independent qualification. It does not close G19 (still 0/620
independently verified) and does not approve any repository retirement.

## Findings recorded at capture time

- Genesis `README.md` and `TODO_AI_HANDOFF.md` contained conflicting "superseded by Genesis-Model"
  instructions. Both are corrected by a separate Genesis documentation commit; this inventory
  captures the pre-correction revision for traceability.
- Duplicate-content concentrations are recorded per repository (Aetherius-OS and MAT are largest).
- Requirements baseline confirms 620 requirement records, 35 with implementation-evidence fields,
  0 independently verified, and 280 proposed research candidates. This registry extraction is not
  new independent acceptance.
