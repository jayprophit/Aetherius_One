# Read-only project assessment — pi-agent-round9

Generated 2026-12-20T12:31:19Z · digest `sha256:3c3aa85de8ed1fa3658ff5be10ed78b61f0d67979aabff85a7cd4d72136abb73`

## Overview (static)
- Files: 119 · bytes: 1400045 · Python modules: 55 · tests detected: 205 · requirement lines: 100
- Languages: Python 55, Markdown 43, YAML 7, TypeScript 7, JSON 5
- Frameworks/deps manifests: none

## Gaps (prioritised backlog)
- **ASB-001** [P1] requirements registries present (INF 628, CAP 61, PAT 91) but no requirement-to-test crosswalk is recorded (static-observation)
- **ASB-002** [P1] 60 TODO/FIXME markers (static-observation)
- **ASB-003** [P0] 1 security concerns (static) (static-observation)

## Security concerns (static, redacted)
- `harness/tests/test_round9.py` — possible hardcoded credential (redacted)

## Tests inventory
- test files: 22 · test functions: 205
- `harness/tests/test_dashboard.py` (3 functions)
- `harness/tests/test_decision.py` (11 functions)
- `harness/tests/test_hardening2.py` (12 functions)
- `harness/tests/test_harness.py` (24 functions)
- `harness/tests/test_jarvis.py` (5 functions)
- `harness/tests/test_laya.py` (6 functions)
- `harness/tests/test_live.py` (3 functions)
- `harness/tests/test_llm.py` (5 functions)
- `harness/tests/test_p1_modules.py` (9 functions)
- `harness/tests/test_p2_modules.py` (8 functions)
- `harness/tests/test_research.py` (3 functions)
- `harness/tests/test_round3.py` (13 functions)
- `harness/tests/test_round4.py` (11 functions)
- `harness/tests/test_round5.py` (11 functions)
- `harness/tests/test_round6.py` (10 functions)
- `harness/tests/test_round7.py` (25 functions)
- `harness/tests/test_round8.py` (15 functions)
- `harness/tests/test_round9.py` (8 functions)
- `harness/tests/test_search.py` (5 functions)
- `harness/tests/test_vault.py` (8 functions)
- `harness/tests/test_web.py` (7 functions)
- `harness/tests/test_webapp.py` (3 functions)

## Skipped / rejected
- none

## Requires runtime verification
- Test pass/fail status, dependency installation, performance, runtime behaviour and integration were NOT executed.
