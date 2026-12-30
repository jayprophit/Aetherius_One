# Local approval authority boundary

The existing approval inbox protects local publication and tool-action gates.
The owner decision must now be an explicit boolean, not a truthy serialized
string or numeric value. A task-less grant authorizes only a task-less
invocation, never an arbitrary task. Grant usage must be a positive integer,
and a boolean is not a TTL. At the exact expiry instant consumption is
refused. Pending and full inbox listings read the latest atomically committed
snapshot, rather than a manager's construction-time view.

Existing approval records and decisions are preserved. Callers using task-less
grants must continue passing no task; callers wanting a task-scoped grant must
request a new explicit grant for that task. Optional resource, digest and
nonce retain the existing opt-in binding contract; a caller that requires an
exact payload must request the corresponding binding. This is a local
cooperating-process file-store boundary, not a remote identity or tamper-proof
audit authority. It does not establish independent requirements acceptance.

Regression coverage: `harness.tests.test_approval_authority_boundary`.
