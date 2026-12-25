# QUAL-0002 preparation (not created, not triggered)

Independent review (Kai/ChatGPT) confirmed QUAL-0001 is genuine restricted synthetic execution
evidence but identified blocking source defects ISO-017..ISO-020. QUAL-0001 is retained immutable
historical evidence and must not be rerun or have its validity extended.

A fresh qualification (QUAL-0002) is required for any future operational approval, after the
correction commit is published and independently reviewed.

## Planned QUAL-0002 binding
- New one-use challenge nonce (pre-generated): `qual-GM1lMQP3u4P3x-gFgAHy_r2I` (bound in `.github/qualification-requests/QUAL-0002.json`)
- Source revision: the published correction commit containing worker-isolation-proof/v3,
  corrected QualificationController and authoritative dispatch enforcement (exact SHA to be
  recorded after publication).
- Qualification workflow file: `.github/workflows/isolated-worker-qualification-push.yml`
  (workflow file blob SHA bound in request `workflow_file_blob_sha` and
  `publication_blob_shas`).
- Operational workflow contract: `.github/workflows/isolated-worker.yml` (inputs reconciled with
  `GitHubActionsAdapter`; workflow_dispatch default-branch restriction still applies and main is
  not modified).
- Proof schema: `worker-isolation-proof/v3` distinguishing source_revision, trigger_commit,
  workflow_commit, workflow_file_blob_sha, workflow_run_head_sha and provider evidence
  (artifact ZIP SHA-256, extracted proof file SHA-256, workflow blob SHA, run id/attempt, head SHA).
- One-shot protection: request file absent at parent, exact approved publication changed-file
  scope and blob digests, run_attempt=1 (re-runs rejected), concurrency group, retirement via
  separately approved deletion batch.

## Preparation helper
`harness.worker_qualification.prepare_push_qualification_request(...)` builds the request only
after the correction commit is published; it does not trigger anything. A fresh repo_batch dry-run
and explicit owner approval are required before publishing QUAL-0002.

## Retirement of QUAL-0001 trigger
Separate deletion batch (after approval) must delete:
- `.github/qualification-requests/QUAL-0001.json`
- `.github/workflows/isolated-worker-qualification-push.yml`
using `allow_deletions=true` and exact `delete_paths`. No deletion has been performed.


## Prepared QUAL-0002 batch status
`.github/qualification-requests/QUAL-0002.json` and the updated
`.github/workflows/isolated-worker-qualification-push.yml` are prepared on top of correction
commit `6c45487d656d6bc329c79ede94afd1b22c8b325d`. Source revision is the correction commit; trigger
commit is the publication commit containing the request/workflow. Publication of this batch
triggers exactly one QUAL-0002 run (one-shot, run_attempt=1, exact approved scope/blob bindings).
Not published/triggered; requires explicit owner approval for both publication and execution.


## Final preflight binding checks
- `bind_push_qualification_request(request)` validates exact nonce/config/digest and creates the
  durable QUAL-0002 CANDIDATE record; `request_authorisation`/`authorise` then consume owner
  approval via the Approvals inbox; `mark_push_qualification_dispatched(commit, manifest)` requires
  QUALIFICATION_AUTHORISED and transitions to QUALIFICATION_RUNNING before evidence ingestion.
- `ingest_proof` now requires supplied proof object == JSON parsed from verified downloaded proof
  bytes; mismatch is rejected even with independently valid digests.
- Workflow contains no config-digest constant; config digest is recomputed from request fields and
  the actual workflow git blob (no circular self-reference).
- Exact 10-file publication scope verified; unauthorised extra changed files rejected.


## Execution outcome (self-assessed; independent review recorded)
- QUAL-0002 was published in commit `8e57cce5c0fd1ad8ff463339b5ec8af6d068f778` and executed in
  GitHub Actions run `50782047807` attempt 1 (success, artifact `17427829983`).
- Genuine evidence was ingested through actual `QualificationController.ingest_proof` to
  `PROOF_PENDING_REVIEW`; independent reviewer Kai/ChatGPT verdict
  **PASS_WITH_NON_BLOCKING_FINDINGS** was recorded through the controller → durable state
  `QUALIFIED`.
- Operational approval request **APR-6427385a** is pending owner; operational status remains
  `approved: false`. Proof validity remains `2026-12-21T10:38:04Z` → `2026-12-22T10:38:04Z`
  (not extended or rewritten).
- See `docs/ROUND23_QUALIFICATION_EVIDENCE_QUAL-0002.md` and
  `docs/ROUND23_WORKER_ROUNDTRIP_PLAN.md`.
