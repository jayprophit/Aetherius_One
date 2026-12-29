# Test evidence record integrity

The local unittest collector and stored-document reader now reject a completed
pass row if it records an adverse callback or subtest with higher severity.
Both require the row to have started and completed and to contain structured
callback/subtest lists. The collector validates reconstructed outcome totals,
unique identities and the actual result-row count rather than trusting summary
counters. A later success callback cannot overwrite earlier adverse evidence.

This closes false-green paths in the local v3.1 structured evidence gate also
consumed by the requirement package validator. The schema is unchanged; a
simulated package fixture now supplies actual lifecycle flags required of rows.
Old decision records and crosswalk citations remain untouched. Incomplete
historical records must not be silently repaired or claimed as new acceptance.
This is consistency checking, not proof that an outside party executed the tests
or that a malicious producer cannot forge an entire internally consistent document.

Regression: `harness.tests.test_evidence_record_integrity`.
