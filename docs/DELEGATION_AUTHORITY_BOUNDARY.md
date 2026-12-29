# Local bounded delegation authority

`harness.delegation.DelegationRuntime` coordinates at most two specialist
proposals on behalf of one persistent lead. It does not create live agents,
grant new credentials, execute a provider on its own, or accept requirements.
The caller supplies the normalized task and an injected transport.

## Changes and enforced scope

- A child must share the parent's repository, exact base revision, provider,
  lead and batch; its declared permissions and canonical logical paths cannot
  exceed the parent's explicitly declared permissions/path boundary. The
  child retry ceiling and bounded timeout cannot exceed the parent's
  declarations. Token allocation sums are capped by the parent. This is a
  declaration check, not real provider usage or wall-time enforcement.
- A v2 immutable plan binds the normalized parent input digest and all exact
  normalized child assignments. Repeating the identical plan is read-only;
  replacing a stored assignment is refused. For callers that prepare a plan
  separately, `save_plan(plan, parent_task=...)` requires the exact original
  parent; prefer `delegate(parent, children)`.
- Per-parent state changes use the existing local JSON transaction boundary,
  reloading under a cooperating filesystem-directory lock. Global assignment
  reservations also prevent two cooperating delegations from dispatching the
  same WorkerResultStore task ID under different parent/input authority.
- A durable claim is committed before invoking an injected transport, with no
  storage lock held during the call. A second dispatch for an unresolved
  claim is refused. If a correctly bound worker result was already persisted
  before interruption, a repeated call reconciles that result without another
  transport invocation. If no durable result exists, the claim remains
  unresolved: inspect and reconcile externally rather than guessing that an
  earlier attempt did nothing.
- Integration requires the original parent input and exact durable child
  task/worker/parent/batch/repository/revision/provider/model/input/output
  bindings and the exact public receipt digest, so changing the deliverable
  metadata without changing the raw output is still detected. Every child must
  have a published validated result; declared
  changed files must be inside its logical scope and not conflict. The
  integrated record carries the plan and child digests and still expressly
  requires independent review; auto-merge is false.

## Compatibility and limitations

Existing v1 delegation files are preserved, not silently migrated or reset:
their records lack the original exact parent/claim binding. An operator must
retain the old state and independently reconcile it before assigning new
work; do not delete/re-dispatch unresolved assignments blindly. No live
operational migration has been made here.

These are local trusted-directory/cooperating-writer controls, not protection
against a party rewriting the filesystem, an external lock-independent
worker, or a malicious provider. Logical canonical paths are not OS sandbox
or case-insensitive filesystem enforcement. The transport's external
side effects, credentials, provider quotas, actual runtime budgets and
independent review are outside this qualification.

## Evidence

`harness/tests/test_delegation_authority_boundary.py` uses disposable local
stores and fixture transports. It exercises cross-repository/revision and
permission/path/budget widening, immutable replay, parent and rejected-child
result binding, same- and cross-process claims, distinct parent/task-ID
conflicts, concurrent sibling completion, exact recovery after interruption,
changed-file scope, altered public result metadata and malformed/legacy state. The existing Stage 65
integration tests remain, including direct-state corruption as a negative
control that fails integration. All evidence is synthetic local execution.

This is supplementary scoped implementation evidence relevant to **INF-002
Multi-agent teams**. That original recovered requirement already has partial
evidence; its immutable baseline row, prior decisions, and the deterministic
overlay are not rewritten. No new original ID is claimed mapped, independently
accepted, or functionally complete by this change.
