# Evidence-integrity audit (static) — programme-wide

Population: 620 requirements · crosswalk sha256 `11cdad9939ad52a1731dcf2aed2245270bac653fa1b393e27a49429f1aacb22a`

| Measure | Count |
|---|---:|
| requirements | 620 |
| with_implementation_mapping | 40 |
| with_test_citations | 39 |
| with_acceptance_criteria | 35 |
| without_implementation_mapping | 580 |
| without_test_citation | 581 |
| without_acceptance_criteria | 585 |
| fully_static_clean | 28 |
| static_defect_codes | 4 |
| requirements_with_any_static_defect | 592 |

## Static defect codes

| Code | Requirements | Examples |
|---|---:|---|
| no_test_citation | 581 | INF-006, INF-007, INF-009, INF-010, INF-011, INF-012, INF-013, INF-014 |
| bare_method_test_citation | 16 | INF-047, INF-049, INF-049, INF-049, INF-049, INF-064, INF-067, INF-140 |
| implementation_symbol_missing | 9 | INF-017, INF-017, INF-024, INF-067, INF-067, INF-142, INF-142, INF-147 |
| implementation_path_missing_or_unparsable | 1 | INF-004 |

Static evidence-binding audit only. A missing citation is not proof of missing functionality; a valid citation is not proof of satisfaction. Dynamic verification is the clean-runner report + reviewer decision.

