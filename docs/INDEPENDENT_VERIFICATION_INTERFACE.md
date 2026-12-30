# Independent verification interface (WP-AONE-VERIFY-001)

**Status:** implemented contract, trusted verifier workflow and prepared INF-616 request; independent execution/acceptance pending workflow dispatch and controller review.

## Reused qualified pattern

Inspected Ergynth Stage 161/162 independent verification, Stage 156 verifier + GitHub OIDC/Sigstore keyless attestation, Stage 157 controller acceptance and the verification-authority/attestation boundary. Aetherius ONE reuses the architecture rather than the repository code:

- trusted workflow source materialized from the default branch, not the candidate branch;
- exact candidate commit/tree, parent/base relation, changed-file allowlist and CI run checked through the GitHub API;
- exact candidate tarball tested in a network-none, read-only Docker container with memory/pids limits and no credentials;
- independent changed-file secret scan;
- bounded evidence result; optional keyless attestation job via `actions/attest-build-provenance@v2`;
- controller acceptance remains a separate step and is never granted automatically.

## Contract

- `harness/independent_verification.py`: strict request/result schemas, duplicate-key refusal, identity separation (`controller_id != verifier_id`), owner authorization prefix, exact binding checks, canonical evidence digest and fail-closed evaluation.
- `tools/aone_independent_verify.py`: verifier implementation. Supports `pre_merge_candidate` and `merged_baseline` modes.
- `.github/workflows/aone-independent-verify.yml`: `workflow_dispatch` with a trusted `request_id`; read-only verifier job plus keyless attestation job.
- `programme/verification/requests/VR-INF-616-0001.json`: authorised bounded candidate request for INF-616 at candidate commit `bb8b1a4e…` (merged baseline), tree `2340e325…`, CI run `52760775149`, allowed files exactly the 10 files from the qualified dependency-evolution merge, tests: migration evolution, migration verification, IDE migration verification.
- `registry/AONE_WORK_PACKAGES.json`: proposed findings AONE-F001..F010 and work packages WP-AONE-VERIFY-001, TRUST-001, REQ-001, IDE-001, FED-001, FULLSTACK-001, UI-001, DEP-002, OPS-001, DEVICE-001, reconciled against existing registries with no ID collisions.

## Qualifying a request

After merge, dispatch `aone-independent-verify` on `main` with `request_id=VR-INF-616-0001`. The verifier emits `aone-independent-verification.json` with bound evidence digest and attestation artifact.

Result evaluation via `harness.independent_verification.evaluate_result(request, result)` returns `eligible_for_independent_acceptance` but always `acceptance_granted: false` and `controller_acceptance_required: true`. Rejections remain durable results with failed check reasons for remediation.

## Boundaries

Ordinary CI success is not independent acceptance. The verifier identity is separate from the controller identity; keyless attestation binds the result to the GitHub workflow identity. Controller acceptance, independent reviewer sign-off and any aggregate requirement acceptance remain explicit later steps. Remote snapshot authenticity, compromised-repository resistance and cryptographic authorisation of the request record remain open under WP-AONE-TRUST-001.
