# Round 23 — Operational isolation qualification evidence (QUAL-0001)

**Status: EVIDENCE COLLECTED — PENDING INDEPENDENT REVIEW; NOT OPERATIONALLY APPROVED.**
Collection is self-assessed by the Pi implementation session. Independent verification and
separate owner operational approval are still required. No connected worker is enabled.

## Publication / baseline
- Published trigger commit: `ccd1debdc034d5806a5cc3fa1389c68fd2f4fde4`
- Parent / approved source baseline: `4c3c5632fa0592c8caca3186f5c35150fef6ddbd`
- Trigger manifest: `77a43b5d772237b66dfdff173380eeb5ba3ffc29ae16746d2837f3d00e0ae8e4`
- Baseline publication manifest: `f3c412c763a1018bf7171cce96aa6f3a8a437e6deb83112dca7c00b687bcd138`
- Branch: `foundation-hardening`; `main` unchanged.

## Authorised GitHub Actions run
- Workflow: `isolated-worker-qualification-push`
- Run URL: https://github.com/jayprophit/Pi-Agent/actions/runs/50768991023
- Run ID: `50768991023`; attempt: `1`; event: `push`; head SHA: `ccd1deb…`
- Conclusion: **success**
- Run started `2026-12-21T09:21:55Z`; updated `2026-12-21T09:22:12Z` (17s wall clock)
- Job `qualification-probe` (`156666696922`): started `09:22:02Z`, completed `09:22:12Z` (10s)
- Probe step: `09:22:05Z`–`09:22:09Z` (4s)
- Preflight step passed; checked out exact approved baseline `4c3c5632…` before probe.
- Existing `validate` push run `50768990842`: success.

## Artifact and proof
- Artifact: `qualification-proof-QUAL-0001`, id `17423891958`, size `1053` bytes
- Artifact API digest: `sha256:51c365d0de238c7faa4264ac84830215cdca20b064f4c15e3187275a2946123c`
- Downloaded ZIP SHA-256: `sha256:51c365d0de238c7faa4264ac84830215cdca20b064f4c15e3187275a2946123c`
- Extracted `proof.json` SHA-256: `55accf12860f839efd6ed8ba8391f9f6e7dc17316c2f52f9768fb521c0adaf60`
- Logs ZIP SHA-256: `43fa42cebaaf5edc29f98cecad4ed58de9290bd1537beebdc7882498f93144b1`
- Stored evidence copy: `reports/round23-qualification-proof-QUAL-0001.json`
- Machine-readable summary: `reports/round23-qualification-evidence.json`

Proof fields:
- Schema: `worker-isolation-proof/v2`; mechanism: `github-actions-container`
- Qualification id: `QUAL-0001`; challenge nonce: `qual-yFwjiuQQjHHJa2sO_8IcpTb4`
- Source revision: `4c3c5632fa0592c8caca3186f5c35150fef6ddbd`
- Workflow ref: `.github/workflows/isolated-worker-qualification-push.yml`
- Run id/attempt: `50768991023` / `1`
- Image: `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14`
- Runtime config digest: `sha256:c74ce9867e6041843627a06c80344ac329833dba8a508293087e50cd91245440`
- Probe/policy versions: `iso-probe-1` / `isolation-policy-1`
- Validity: `2026-12-21T09:22:09Z` to `2026-12-22T09:22:09Z`
- Internal evidence digest: `sha256:d19ed3d5bbbcc92fa250229e4703ad8819bdb7790cb582578766fbe3d5faa252`
- `isolation_verified: true`, `simulated: false`, network policy `none`

Isolation probe results (all true):
- `filesystem_confinement: true` — root/workspace read-only; tmpfs writable/cleaned
- `cross_project_isolation: true` — no other-project mount/path present
- `credential_absence: true` — no secret canary env variables present
- `network_restricted: true` — no egress/DNS under `--network none`
- `resource_limits: true` — cgroup memory/PID limits observed
- `process_termination: true` — child process terminated
- `cleanup_verified: true` — temporary cleanup verified

Limitations recorded by proof:
- Finite synthetic probe; does not prove absence of all kernel/container escapes.
- Does not establish safety of arbitrary untrusted code.
- Provider execution evidence and independent review still required.

## Provider evidence binding (retrieved via GitHub API)
- Provider: `github-actions`
- Run: `50768991023`, attempt `1`, conclusion `success`
- Artifact: `17423891958`, digest `sha256:51c365d0…`
- Head SHA: `ccd1debdc034d5806a5cc3fa1389c68fd2f4fde4`
- Workflow: `.github/workflows/isolated-worker-qualification-push.yml`
- The raw proof artifact does not embed `provider_evidence`; the qualification controller
  injects/verifies independently retrieved provider evidence before accepting it into
  `PROOF_PENDING_REVIEW`. Mechanical checks performed: internal proof digest matches, proof v2
  schema/bindings validate against approved config, run/attempt/head/artifact metadata match.
- **Independent reviewer must still verify logs, artifact provenance, source and configuration.**

## Cost / execution
- One standard GitHub-hosted Linux job, ~17s run wall clock, ~10s job, 4s probe; no workload network.
- GitHub billing API returned 404 with current token; no charge record could be retrieved.
- Public-repository standard runners are free per official GitHub billing docs; owner should
  confirm repository billing state. No paid infrastructure provisioned; no provider calls.

## Status and next actions
- **Operational isolation: NOT APPROVED.** Evidence is pending independent review.
- No automatic operational approval; connected workers remain disabled; live providers/`harness_llm`
  and external-project execution remain disabled; Round 24 not started.
- **Retirement batch (prepared, NOT published):** after independent review/owner approval, prepare
  a fresh repo_batch dry-run deleting exactly:
  - `.github/qualification-requests/QUAL-0001.json`
  - `.github/workflows/isolated-worker-qualification-push.yml`
  using `allow_deletions=true` and exact `delete_paths`; wait for explicit owner approval.
