# KAI-CONTROL-20261222-01 — cooperative continuous-controller control boundaries

- Baseline: 6001ad16ff3e76cfaf6bb71f2345a143bfc3827a; source branch foundation-hardening at c7bc0e0a8c52419664319c9b029fb1081cc24ff8, plus the verified README reconciliation.
- Requirement relevance: INF-067 (stop controls), INF-142 (execution checkpointing), INF-147 (concurrency management). This is candidate partial evidence, not a new canonical mapping or independent completion.
- Reproduced three targeted failures: a separate-instance pause was ignored, a stop issued inside a package allowed a second dispatch, and a second runner was admitted while a runner lock existed.
- Correction: reload durable state at package boundaries, lock control-document mutations, preserve the latest control flags and checkpoint history, use a separate exclusive runner lock, and fail closed on malformed state. Stop remains latched when resume clears pause.
- Validation: targeted unittest discovery ran 7 tests, all passed; Python syntax and focused secret scan passed. Tests used exact-revision source dependencies and deterministic mocked work-package callbacks with actual local JSON storage and checkpoint operations. Full-suite CI still must be verified for this revision.
- Limitations: this is cooperative boundary enforcement, not real-time cancellation or a guarantee of atomic dispatch authorization across processes. A stale runner lock requires explicit operator recovery. Independent review, live worker tests, and integration acceptance are outstanding. No new paid resources or live model calls.
- Rollback: revert the review-branch commit. No schema migration, release, deployment, or protected/default-branch modification.
