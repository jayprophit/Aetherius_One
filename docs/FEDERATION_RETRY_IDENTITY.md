# Federation retry identity

The ProgrammeControlStore remains the sole owner of task registration, leases,
completion and evidence. A failed or unverified federation result is not
permission to issue a different operation ID. In particular, a proxy or provider
error can arrive after an external mutation or checkpoint was applied.

The scheduler retains the exact logical operation identity on all transport and
reported capability failures. A new identity is allowed only after a
contract-invalid successful envelope for an explicitly read-only capability,
or after a test-execution result explicitly confirms that required isolation or
execution was unavailable, no process executed, no exit status exists, and no
verification occurred. An unknown or malformed mutation result cannot rotate.
Historical nonzero mutation rotations without safe evidence are held rather than
dispatched. A missing or corrupt initialized rotation ledger likewise fails
closed before dispatch; preserve the JSON ledger, initialization marker and
lock. Writes are serialized with the existing POSIX scheduler locking model and
fsynced. Unavailable locking prevents operation identity dispatch.

The federation orchestrator also binds cached results to the exact programme
task, capability, payload, verification criteria and selected peer. It cannot
reuse one task's completed result for a distinct task. Once a dispatch records a
peer, retries retain that peer; a changed endpoint/project requires
reconciliation. An old interrupted mutating dispatch without a bound peer is
not replayed. Read-only historical requests can recover under existing policy.

This is prevention of unsafe new dispatch, not independent proof of the effect.
Use the authenticated Agent-Bridge exact receipt lookup and the system owning
the external effect to reconcile; never clear a hold solely on an error code.
