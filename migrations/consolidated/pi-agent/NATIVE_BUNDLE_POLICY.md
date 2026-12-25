# Native Git bundle preservation policy

- Each source repository is cloned with native `git clone --mirror`.
- A full `--all` bundle is created at a durable path and uploaded as a GitHub Actions artifact with 90-day retention.
- The verification report binds bundle SHA-256, exact default HEAD ref/SHA, approved revision presence/reachability, exact reference inventory, exact reachable object identity/path set, object type map, LFS/submodule inspection, and fail-closed command execution.
- A separate clean CI job downloads the retained bundle artifact and restores/verifies it without access to the original repository.
- Authentication uses a temporary `GIT_ASKPASS` environment helper; tokens are never embedded in URLs or command arguments and error messages are sanitized.
- For long-term archive beyond GitHub artifact retention, retained bundles must be copied to an owner-controlled durable archive (object storage or encrypted offline media) with the published SHA-256 digests.
