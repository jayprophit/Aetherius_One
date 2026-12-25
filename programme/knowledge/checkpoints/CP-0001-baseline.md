# Engineering knowledge baseline — cycle CP-0001
schema: engineering-knowledge/v1
created: 2026-12-23
phase: AUDIT (master loop v2.0, phase 01)
scope: jayprophit ecosystem, the 10 named projects + account-wide 602 public repos
status: BASELINE_ONLY

## Environment facts (measured this session)
- Local workspace was EMPTY at session start (0 files).
- GitHub: signed in as jayprophit (id 28801967), 602 public repos.
- Environment: iOS/iPad app sandbox; no node/npm/compiler; Python 3 stdlib only; git = libgit2 lg2 wrapper (`git clone <url> <path>`, no --depth).
- BLOCKER ENV-001: bash tool became unresponsive mid-session (exit 2/127/no output even for `echo`).
  Cause unknown (possible OOM after cloning 205 MB Aetherius-OS). Not resolved in this cycle.

## Sources inspected (cloned, read locally)
| ID | Repo | Size | Notes |
|---|---|---|---|
| SRC-000001 | jayprophit/Pi-Agent | 6.1 MB | Holds the authoritative 620-requirement crosswalk + 35 elaborations |
| SRC-000002 | jayprophit/Agent-Bridge | 23 MB | Holds v3 requirement programme metadata (6,162 claimed) — pseudo-JSON |
| SRC-000003 | jayprophit/Aetherius-OS | 205 MB | Separate registry universe: ~2,714 REQ mentions, 132 ADR, 772 GAP, legacy-imports/ |
| SRC-000004 | jayprophit/Genesis | 2.8 MB | registry/ has 1 file |
| SRC-000005 | jayprophit/Genesis-Model | 1.9 MB | no registry IDs found |
| SRC-000006 | jayprophit/Aetherius_One | tiny | EXISTS, docs-only (8 root files + docs/), clone failed ("error parsing REF pkt-line") |
| SRC-000007 | jayprophit/IDE-Workspace | ~54 MB | located, NOT cloned |
| SRC-000008 | jayprophit/Materials-Atlas-Table-Codex---MAT | ~171 MB | located, NOT cloned |
| SRC-000009 | jayprophit/hive-mind-rea-template | n/a | located (search), NOT cloned |
| — | other ~593 public repos | — | NOT inspected |

## The 620 requirements (Pi-Agent/registry/REQUIREMENT_CROSSWALK.json)
schema: requirement-crosswalk/v1, source_revision captured in file
- total: 620
- registry_status: proposed = 620 (all)
- independent_verification: false = 620 (all)
- evidence_status present: 35 (33 partial, 1 not_implemented, 1 experimental); missing = 585
- integration_status: unmapped 585, self-tested 33, restricted/manual 1, design_only 1
- implementation_evidence entries: 89; referenced file paths missing: 0
- test_evidence entries: 63; referenced file paths missing: 0
- distinct INF-xxxx tokens found in the file text: 622 (620 record ids + 2 other mentions); record count itself is 620
- reported by file itself: capability_records 64, evidence_mapped 35, patent_research_candidates 90,
  requirements 620, unmapped_or_unverified 585

## The 6,162-requirement claim (Agent-Bridge)
- REQUIREMENT_REGISTRY_v3.json header: TOTAL_REQUIREMENTS 6162, UNIQUE_CAPABILITIES 5980,
  BY_PROJECT ... UNKNOWN 4066. This is a CLAIM inside a file; no 6,162 records were counted.
- 11 files in Agent-Bridge carry the .json extension but are NOT valid JSON
  (leading `#` comments, Python-style assignments, multiple concatenated documents).
  Standard parsers reject them. Content is only accessible by tolerant/custom parsing.
  Files: REQUIREMENT_REGISTRY_v3.json, CORPUS_MANIFEST.json, CONTRADICTION_REGISTER.json,
  DECISION_LEDGER.json, SUPERSESSION_REGISTER.json, GLOBAL_CAPABILITY_CLOSURE_MATRIX.json,
  UNKNOWN_REQUIREMENT_RECONCILIATION.json, SHARED_COMPONENT_REGISTRY.json,
  AETHERIUS_REPOSITORY_REGISTRY.json (BOM), deduplicated_candidate_registry.json (BOM),
  normalized_candidate_registry.json (BOM).
- Agent-Bridge/docs/requirements/ has valid JSON: PROBLEM_SOLUTION_REGISTRY.json (450 problems),
  AUDIT_SOURCE_MANIFEST.json (450), PREVIOUS_REGISTRY_DISPOSITION.json (178 entries).

## Duplicate/competing authorities found (not resolved)
1. Requirement universes: Pi-Agent 620 (INF-xxx) vs Agent-Bridge v3 6,162 claimed vs
   Agent-Bridge UNKNOWN 4,066 vs Aetherius-OS ~2,714 REQ mentions. No crosswalk between them found yet.
2. Genesis and Genesis-Model are near-identical directory trees (both carry genesis_model/,
   registry/, ARCHITECTURE.md, CHANGELOG.md) — possible duplicate projects; unverified.
3. governance docs duplicated in every repo root (AGENTS.md, AI_ASSISTANCE.md,
   DECENTRALISED_DATA_POLICY.md, GOVERNANCE_AND_COMPLIANCE.md, ONBOARDING_AND_NETWORK_ID.md)
   with unknown divergence.

## Metrics (this cycle)
| metric | value | numerator | denominator | method |
|---|---|---|---|---|
| Named projects located | 90.0% | 9 | 10 | GitHub API search (separate 'Codex' repo not found; MAT is the Codex project) |
| Named projects cloned+inspected | 50.0% | 5 | 10 | git clone + local read |
| Account-wide repos inspected | 0.83% | 5 | 602 | /user |
| INF requirements carrying a permanent ID | 100% | 620 | 620 | JSON field requirement_id |
| INF requirements elaborated (any evidence_status) | 5.65% | 35 | 620 | JSON field |
| INF requirements with evidence paths resolving | 100% of referenced | 152/152 refs | 152 | os.path.exists |
| INF requirements independently verified | 0.0% | 0 | 620 | field independent_verification=false for all |
| INF requirements mapped to an implementation (non-unmapped integration_status) | 5.65% | 35 | 620 | field integration_status |
| Requirement universes reconciled | 0% (not attempted) | 0 | 4 | — |
| Demo data from earlier prompt (9.7% complete etc.) | REJECTED | illustrations, not measurements | | §36 anti-fabrication |

## Completion gates (G01–G21)
- G01 Discovery: PASS for the 620 entries (identified, ID'd). PARTIAL for the rest of the ecosystem.
- G02–G21: NOT SATISFIED for 585/620 (no spec at all); for the 35 elaborated, only
  self-tested evidence exists → G05 partial, G11 partial (self), G19 NOT (independent), rest unknown.

## Not done / NOT claimed
- No code implemented, no tests executed, nothing committed or pushed.
- No processing of Aetherius-OS requirement corpus, Genesis/Genesis-Model code, IDE-Workspace, MAT, hive-mind.
- No reconciliation of the four requirement universes.
- No external research.
