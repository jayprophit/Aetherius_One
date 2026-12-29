# Local implementation execution replay

The local bounded implementation executor now maintains one append-only sequence
of intent/result pairs, across cooperating process restarts. Reopening an
unfinished task is read-only; mutation requires the exact cached checkpoint
(task identity/input digest, journal bytes/sequence, tool count and digest of
the progress snapshot). A completed task cannot be reopened or mutated. A stale
competing executor or an uncertain durable intent fails closed; operators must
explicitly reconcile, not blindly repeat an action. The local lock directory is
held across each tool operation or finish; an abandoned lock is not removed
automatically.

`replay_completed_execution(store_dir, task_id)` verifies the exact journal hash
against both published evidence references and the raw result bound by its
output digest, checks task/worker/assignment/base and contiguous intent/result
sequence, and reconstructs only the recorded tool names, outcomes and
observation digests. It invokes no tools, executes no commands, and writes
nothing. No raw source, patch, tool output or credentials are returned. This
is a read-only local historical replay, not a new execution, proof of actual
external side effects, deterministic model re-generation or independent review.
Records preceding the new bound-journal format are preserved but refused for
the stronger replay/recovery contract rather than silently rewritten.

Partial original requirement INF-151 ("Execution replay"), local completed
implementation traces only. Trusted local cooperating writers are assumed;
the local record store is not signed or independently anchored, malicious
filesystem writes are out of scope, and cross-host replay remains unqualified.
No provider or external execution is needed.

Regression: `harness.tests.test_execution_replay`; existing live CLI
`harness.tests.test_stage65_delegation` verifies prepare/validate/apply/finish.
