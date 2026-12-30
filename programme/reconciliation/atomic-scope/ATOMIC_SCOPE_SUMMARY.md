# Atomic scope extraction — TASK-SCOPE-ATOMIC

Source: jayprophit/Genesis `9ff0b2316be513303b1a02f58269b8c18c03c9a4` — two recovered handoff files, 145 indexed sections.

**Not permanent IDs. Not implementation evidence. Not acceptance.** Candidate IDs are register-local (`ATOMIC-CAND-*`, `GAPCAND-ATOMIC-*`).

## Counts

| Measure | Count |
|---|---:|
| Sections covered | 145 / 145 |
| Atomic candidate scope items | 1860 |
| Matched an existing INF requirement (lexical candidate) | 177 |
| Matched an existing GMR/AOS architecture record only | 315 |
| Unmatched scope candidates | 1368 |
| Distinct INF requirements referenced | 152 / 620 |
| Distinct GMR entries referenced | 467 / 3433 |
| Distinct AOS capability blocks referenced | 40 / 197 |
| Sections yielding zero atoms (manual review flagged) | 6 |
| Fenced code lines not extracted (coverage gap) | 681 in 41 sections |
| Repeated-text duplicate groups (relationship recorded, not merged) | 11 groups / 23 atoms |

## By candidate kind

| Kind | Atoms |
|---|---:|
| scope_statement | 1135 |
| research | 167 |
| component | 119 |
| test_criterion | 113 |
| mechanism | 93 |
| hardware | 56 |
| dependency | 36 |
| ui | 33 |
| api | 31 |
| setting | 26 |
| asset | 23 |
| third_party | 14 |
| plugin | 8 |
| driver | 6 |

## By disposition

| Disposition | Atoms |
|---|---:|
| unmatched_scope_candidate | 1368 |
| existing_architecture_candidate | 315 |
| existing_requirement_candidate | 177 |

## Gap candidates (per owner × kind, awaiting owner triage)

| Gap candidate | Owner | Kind | Atoms |
|---|---|---|---:|
| GAPCAND-ATOMIC-001 | Genesis | scope_statement | 273 |
| GAPCAND-ATOMIC-002 | Aetherius_One | scope_statement | 224 |
| GAPCAND-ATOMIC-003 | Aetherius-OS | scope_statement | 175 |
| GAPCAND-ATOMIC-004 | MAT | scope_statement | 126 |
| GAPCAND-ATOMIC-005 | Aetherius_One | test_criterion | 66 |
| GAPCAND-ATOMIC-006 | Aetherius_One | component | 62 |
| GAPCAND-ATOMIC-007 | Aetherius_One | research | 52 |
| GAPCAND-ATOMIC-008 | Agent-Bridge | scope_statement | 48 |
| GAPCAND-ATOMIC-009 | MAT | research | 37 |
| GAPCAND-ATOMIC-010 | Genesis | research | 26 |
| GAPCAND-ATOMIC-011 | Aetherius_One | mechanism | 24 |
| GAPCAND-ATOMIC-012 | Genesis | mechanism | 20 |
| GAPCAND-ATOMIC-013 | Aetherius-OS | component | 18 |
| GAPCAND-ATOMIC-014 | Aetherius-OS | research | 13 |
| GAPCAND-ATOMIC-015 | Aetherius-OS | setting | 13 |
| GAPCAND-ATOMIC-016 | Aetherius_One | dependency | 13 |
| GAPCAND-ATOMIC-017 | Aetherius-OS | ui | 12 |
| GAPCAND-ATOMIC-018 | Genesis | component | 12 |
| GAPCAND-ATOMIC-019 | Aetherius-OS | hardware | 11 |
| GAPCAND-ATOMIC-020 | Aetherius-OS | mechanism | 11 |
| GAPCAND-ATOMIC-021 | Genesis | test_criterion | 10 |
| GAPCAND-ATOMIC-022 | Aetherius-OS | dependency | 9 |
| GAPCAND-ATOMIC-023 | Genesis | hardware | 9 |
| GAPCAND-ATOMIC-024 | Aetherius-OS | api | 8 |
| GAPCAND-ATOMIC-025 | MAT | mechanism | 8 |
| GAPCAND-ATOMIC-026 | Aetherius_One | api | 6 |
| GAPCAND-ATOMIC-027 | Aetherius_One | hardware | 5 |
| GAPCAND-ATOMIC-028 | Agent-Bridge | api | 5 |
| GAPCAND-ATOMIC-029 | Genesis | dependency | 5 |
| GAPCAND-ATOMIC-030 | Aetherius-OS | test_criterion | 4 |
| GAPCAND-ATOMIC-031 | Aetherius_One | asset | 4 |
| GAPCAND-ATOMIC-032 | Agent-Bridge | plugin | 4 |
| GAPCAND-ATOMIC-033 | Genesis | api | 4 |
| GAPCAND-ATOMIC-034 | Genesis | asset | 4 |
| GAPCAND-ATOMIC-035 | MAT | dependency | 4 |
| GAPCAND-ATOMIC-036 | Aetherius-OS | asset | 3 |
| GAPCAND-ATOMIC-037 | Aetherius-OS | driver | 3 |
| GAPCAND-ATOMIC-038 | Aetherius-OS | plugin | 3 |
| GAPCAND-ATOMIC-039 | Aetherius_One | third_party | 3 |
| GAPCAND-ATOMIC-040 | MAT | hardware | 3 |
| GAPCAND-ATOMIC-041 | MAT | test_criterion | 3 |
| GAPCAND-ATOMIC-042 | Aetherius_One | setting | 2 |
| GAPCAND-ATOMIC-043 | Agent-Bridge | component | 2 |
| GAPCAND-ATOMIC-044 | Agent-Bridge | hardware | 2 |
| GAPCAND-ATOMIC-045 | Agent-Bridge | test_criterion | 2 |
| GAPCAND-ATOMIC-046 | Genesis | setting | 2 |
| GAPCAND-ATOMIC-047 | Genesis | ui | 2 |
| GAPCAND-ATOMIC-048 | MAT | component | 2 |
| GAPCAND-ATOMIC-049 | Aetherius-OS | third_party | 1 |
| GAPCAND-ATOMIC-050 | Aetherius_One | driver | 1 |
| GAPCAND-ATOMIC-051 | Aetherius_One | plugin | 1 |
| GAPCAND-ATOMIC-052 | Aetherius_One | ui | 1 |
| GAPCAND-ATOMIC-053 | Agent-Bridge | dependency | 1 |
| GAPCAND-ATOMIC-054 | Agent-Bridge | mechanism | 1 |
| GAPCAND-ATOMIC-055 | Agent-Bridge | research | 1 |
| GAPCAND-ATOMIC-056 | Genesis | third_party | 1 |
| GAPCAND-ATOMIC-057 | MAT | api | 1 |
| GAPCAND-ATOMIC-058 | MAT | asset | 1 |
| GAPCAND-ATOMIC-059 | MAT | third_party | 1 |

## Deduplication decisions

- Repeated identical atom text is grouped under a `DUP-ATOMIC-NNN` group and cross-linked via `related_candidate_ids`; nothing is merged or deleted.
- Atoms matched to >1 existing register record keep every match with its score (no single forced match).
- No superseded relationships were inferred; the sources do not state any (count 0, none invented).

## Sections yielding no atomic candidates (manual review needed)

master:21, master:83, master:94, low-bit:19, low-bit:37, low-bit:39

## Limits

- Candidate identifiers are register-local and NOT permanent requirement/feature/gap IDs.
- Candidate scope is unassessed for implementation, testing and acceptance (all false/unverified).
- Matching is lexical (token overlap) and may miss semantic matches or produce false candidates.
- Only the two recovered handoff files are consumed; exhaustive Genesis conversation coverage is not claimed.
- No implementation, parity or acceptance claim is made for any atom.

