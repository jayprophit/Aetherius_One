# Evidence-integrity audit (static) — programme-wide

Population: 620 requirements · crosswalk sha256 `d7d3286bcd7a759694597cf1a7d68791dcac084fbee8358eb7d0537356c36f52`

| Measure | Count |
|---|---:|
| requirements | 620 |
| with_implementation_mapping | 44 |
| with_test_citations | 43 |
| with_acceptance_criteria | 44 |
| without_implementation_mapping | 576 |
| without_test_citation | 577 |
| without_acceptance_criteria | 576 |
| fully_static_clean | 37 |
| static_defect_codes | 4 |
| requirements_with_any_static_defect | 583 |

## Static defect codes

| Code | Requirements | Examples |
|---|---:|---|
| no_test_citation | 577 | INF-006, INF-007, INF-009, INF-010, INF-011, INF-012, INF-013, INF-014 |
| bare_method_test_citation | 16 | INF-047, INF-049, INF-049, INF-049, INF-049, INF-064, INF-067, INF-140 |
| implementation_symbol_missing | 9 | INF-017, INF-017, INF-024, INF-067, INF-067, INF-142, INF-142, INF-147 |
| implementation_path_missing_or_unparsable | 1 | INF-004 |

Static evidence-binding audit only. A missing citation is not proof of missing functionality; a valid citation is not proof of satisfaction. Dynamic verification is the clean-runner report + reviewer decision.

