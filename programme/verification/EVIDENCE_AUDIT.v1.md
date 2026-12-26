# Evidence-integrity audit (static) — programme-wide

Population: 620 requirements · crosswalk sha256 `50ca97b76dd8453fd33713017f6dbac2e4e60a832815174b7899e7c0247afda1`

| Measure | Count |
|---|---:|
| requirements | 620 |
| with_implementation_mapping | 35 |
| with_test_citations | 33 |
| with_acceptance_criteria | 35 |
| without_implementation_mapping | 585 |
| without_test_citation | 587 |
| without_acceptance_criteria | 585 |
| fully_static_clean | 26 |
| static_defect_codes | 5 |
| requirements_with_any_static_defect | 594 |

## Static defect codes

| Code | Requirements | Examples |
|---|---:|---|
| no_test_citation | 587 | INF-004, INF-006, INF-007, INF-009, INF-010, INF-011, INF-012, INF-013 |
| bare_method_test_citation | 16 | INF-047, INF-049, INF-049, INF-049, INF-049, INF-064, INF-067, INF-140 |
| implementation_symbol_missing | 9 | INF-017, INF-017, INF-024, INF-067, INF-067, INF-142, INF-142, INF-147 |
| no_negative_assertions_in_cited_tests | 2 | INF-064, INF-176 |
| implementation_path_missing_or_unparsable | 1 | INF-004 |

Static evidence-binding audit only. A missing citation is not proof of missing functionality; a valid citation is not proof of satisfaction. Dynamic verification is the clean-runner report + reviewer decision.

