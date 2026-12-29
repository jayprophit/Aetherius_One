# Local engineering failure memory

The existing local EngineeringScheduler now retains per-task failure summaries
in its cooperating-writer state transaction. Each summary contains a failure
event count, last classification, attempt and clock time. Summaries survive
restart, bounded operational history truncation and eventual successful retry.
The read API returns detached data. Raw executor detail and result payloads
are not part of the summary. Legacy v2 state with no summaries starts empty,
without converting old history into newly asserted events.

The scheduler classifies unencodable or non-finite results as invalid instead
of leaving a live lease stranded by serialization failure. A malformed result
on the final allowed attempt releases the exact lease as blocked; ordinary
retries preserve backoff. The failure path avoids recursively taking the
scheduler lock if another attempt superseded the current one. Invalid state
counters, retry timestamps, emergency flags and summary records fail closed.

This is partial evidence for original INF-236 ("Failure memory") in a local
injected-executor scheduler. It records observed failure events, not unseen
process deaths, does not provide external retention/search, cross-host
replication, root-cause knowledge synthesis, a live provider or an independent
review. The existing ProgrammeControlStore remains task authority. State
persistence and lease persistence are separate stores; no atomic distributed
transaction or exact crash consistency is claimed.

Tests: `harness.tests.test_scheduler_failure_memory`.
