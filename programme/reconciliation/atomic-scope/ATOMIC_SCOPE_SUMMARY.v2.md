# Atomic scope register v2 — fenced extraction and triage (TASK-SCOPE-ATOMIC-TRIAGE)

v1 register is unchanged; this generation adds fenced-block content and triage classes.

| Measure | Count |
|---|---:|
| v1_atoms | 1860 |
| fenced_atoms | 534 |
| short_line_atoms_for_zero_sections | 28 |
| atoms_total | 2422 |
| zero_atom_sections_in_v1 | 6 |
| zero_atom_sections_recovered | 2 |
| fenced_blocks_parsed | 75 |

## Triage classes

| Class | Atoms |
|---|---:|
| unresolved_candidate | 1366 |
| architecture_requirement_candidate | 404 |
| existing_requirement_candidate | 233 |
| functional_requirement_candidate | 126 |
| research_requirement_candidate | 122 |
| security_requirement_candidate | 64 |
| integration_requirement_candidate | 55 |
| non_functional_requirement_candidate | 42 |
| duplicate_or_overlapping_candidate | 10 |

## Limits

- Candidate identifiers are register-local and NOT permanent requirement/feature/gap IDs.
- Candidate scope is unassessed for implementation, testing and acceptance (all false/unverified).
- Matching is lexical (token overlap) and may miss semantic matches or produce false candidates.
- Only the two recovered handoff files are consumed; exhaustive Genesis conversation coverage is not claimed.
- No implementation, parity or acceptance claim is made for any atom.
- Triage classes are rule-based candidates, not semantic approval; unresolved atoms require reviewer/owner triage.
- Fenced blocks are parsed mechanically (JSON flattening, key: value lines, raw text lines); formatting context is not interpreted.
- No new permanent IDs assigned; all candidate IDs remain register-local.
