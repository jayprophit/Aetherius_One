# Permanent Universal Cross-Repository Synchronisation, Implementation and Publication Policy

Authoritative registry: `registry/CROSS_REPO_PROGRAMME.json` (`POL-XREPO-0001`).

Status: owner-directed standing policy. Applies to all existing, historical, current and future ecosystem repositories and engineering information.

Mandatory cycle:

`DISCOVER → RECOVER → REGISTER → DEDUPLICATE → MAP → SPECIFY → IMPLEMENT → CONNECT → TEST → QUALIFY → COMMIT → PUSH → REMOTE READBACK → INDEPENDENT REVIEW → CHECKPOINT → ADVANCE → REPEAT`

Publication requires local/staged/committed verification, remote push confirmation, exact remote commit retrieval, remote-only readback, artifact completeness/digests, CI results and separation of implementing-agent evidence from independent acceptance. Reports must contain repository, branch, requirements, source revision, evidence revision, dependencies, push confirmation, verified readback, CI status, independent-review status and remaining work.

No future information is claimed recovered or published without an actual recorded operation. Cross-repository inventory, historical recovery and integration qualification remain explicit tracked limitations until evidenced.

## Owner-original source development extension (`POL-XREPO-0001-OWNER-SOURCE`)

Owner-original source repositories are the primary development destinations. Third-party repositories, forks and external resources are supporting inputs only. Repository classifications are recorded from GitHub metadata (owner, fork, parent/source, default branch, archived, licence, visibility) in `registry/CROSS_REPO_PROGRAMME.json`; fork ownership alone does not establish original IP. Discovered forks are recorded in `registry/THIRD_PARTY_PROVENANCE.json` with upstream identity, licence obligations, maintenance strategy and no claimed imports.

Permitted third-party mechanisms: research, dependency, adapter, plugin, SDK/API integration, vendoring, selective migration, porting, refactoring, reimplementation, authorised reverse engineering, consolidation, model/dataset/knowledge ingestion and upstream contribution, subject to licence, attribution, security and owner authorisation.
