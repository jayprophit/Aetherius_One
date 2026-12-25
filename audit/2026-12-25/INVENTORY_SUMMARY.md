# Recursive repository inventory summary

Generated from exact-revision GitHub tree captures and tarball content scanning.

**Scope:** 6 repositories, 20390 tracked files, 5875 directories, 661968166 content bytes.

**Inspection boundary:** every tracked file is content-hashed and has an explicit inspection outcome; text files up to 10MB are scanned heuristically, binaries/oversized payloads are not semantically decoded.

| Repository | Branch | Ref | Files | Dirs | Text | Binary | Tests | Docs | Lines | Placeholder-marked |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Genesis | `consolidation/authorized-2026-12-25` | `5dfa029e3cb54a0e2b6021f905309083a489b8fa` | 307 | 38 | 302 | 5 | 50 | 9 | 49052 | 49 |
| Aetherius_One | `consolidation/pi-agent-into-aetherius-one-2026-12-25` | `f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6` | 690 | 71 | 669 | 21 | 129 | 15 | 177005 | 94 |
| Aetherius-OS | `consolidation/master-integration-2026-12-25` | `537bfd1e93a24241ecba119f36f74d0c486aaf56` | 11093 | 2405 | 10915 | 178 | 579 | 617 | 2909098 | 1209 |
| Agent-Bridge | `main` | `70f2c227aa8d827f29166b0df10affc5b059c1c3` | 800 | 56 | 784 | 16 | 179 | 7 | 440000 | 62 |
| MAT | `main` | `14b01e55fc72d99179de3fd0fb17c56b2d2c891d` | 7261 | 3233 | 7188 | 73 | 65 | 19 | 7201011 | 170 |
| hive-mind-rea-template | `main` | `151e7ef36bcfd7e68533ca43019669e829b4805e` | 239 | 72 | 222 | 17 | 16 | 7 | 39611 | 13 |

## Conflicting architecture statements found

- **Genesis** `README.md`: README claims Genesis-Model supersedes this repository
- **Genesis** `TODO_AI_HANDOFF.md`: README claims Genesis-Model supersedes this repository

## Requirements baseline (existing Aetherius ONE registry)

- Authoritative requirement records: **620**
- Records with implementation evidence fields: **35**
- Independently verified true: **0**
- Research candidates: **280** (all `proposed_research_candidate` = 280)
- Repository inventory records in cross-repo registry: **601**

## Per-repository details

### Genesis

- Repository: `jayprophit/Genesis`
- Branch: `consolidation/authorized-2026-12-25` at `5dfa029e3cb54a0e2b6021f905309083a489b8fa`
- Tree truncated: `False`; tree files: 307; archive files: 307
- Archive SHA-256: `7770bdabf299f4435819cb932060ed3a351ac1272138a5918f83d3451bd8199e`
- Categories: archive_or_data=5, configuration=9, documentation=131, other=23, source=89, test=50
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=5, content_hashed_text_scanned=302
- Dependency manifests (count 2): `migrations/consolidated/genesis-model/pyproject.toml`, `pyproject.toml`
- Duplicate-content groups: 109 (218 files)

### Aetherius_One

- Repository: `jayprophit/Aetherius_One`
- Branch: `consolidation/pi-agent-into-aetherius-one-2026-12-25` at `f0538ab50b7d5d748d119e914a5e2928424fd464a8ef21d0aa98f380454f00d6`
- Tree truncated: `False`; tree files: 690; archive files: 690
- Archive SHA-256: `66f49534d370214306b9d70c79f73f3662f0307985bef3d44b55033fc21bec60`
- Categories: archive_or_data=3, asset=6, configuration=25, documentation=206, other=76, source=245, test=129
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=21, content_hashed_text_scanned=669
- Dependency manifests (count 8): `ide/references/vibe-prototype/aetherius-ide/package.json`, `ide/references/vibe-prototype/aetherius-ide/tsconfig.json`, `ide/references/vibe-prototype/aetherius-ide/vite.config.ts`, `ide/workspace/app/package-lock.json`, `ide/workspace/app/package.json`, `ide/workspace/app/tsconfig.json`, `ide/workspace/app/vite.config.ts`, `pyproject.toml`
- Duplicate-content groups: 35 (73 files)

### Aetherius-OS

- Repository: `jayprophit/Aetherius-OS`
- Branch: `consolidation/master-integration-2026-12-25` at `537bfd1e93a24241ecba119f36f74d0c486aaf56`
- Tree truncated: `False`; tree files: 11093; archive files: 11093
- Archive SHA-256: `29f4e191b210529e18ea1f744e11b24dfcd502d2f70ca61efec0775870e5c492`
- Categories: archive_or_data=6, asset=306, configuration=320, documentation=3506, other=916, source=5460, test=579
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=178, content_hashed_text_scanned=10915
- Dependency manifests (count 312): `apps/Athena/package.json`, `apps/Decentralized Messaging App/package.json`, `apps/LedgerLands/apps/api/Dockerfile`, `apps/LedgerLands/apps/api/package.json`, `apps/LedgerLands/apps/api/tsconfig.json`, `apps/LedgerLands/apps/web/Dockerfile`, `apps/LedgerLands/apps/web/package.json`, `apps/LedgerLands/apps/web/tsconfig.json`, `apps/LedgerLands/apps/web/vite.config.ts`, `apps/LedgerLands/docker-compose.yml`, `apps/LedgerLands/package-lock.json`, `apps/LedgerLands/package.json`, `apps/LedgerLands/packages/aetherius-sdk/package.json`, `apps/LedgerLands/packages/aetherius-sdk/tsconfig.json`, `apps/LedgerLands/packages/auth/package.json`, `apps/LedgerLands/packages/auth/tsconfig.json`, `apps/LedgerLands/packages/blockchain/package.json`, `apps/LedgerLands/packages/blockchain/tsconfig.json`, `apps/LedgerLands/packages/game-ai/package.json`, `apps/LedgerLands/packages/game-ai/tsconfig.json`
- Duplicate-content groups: 1336 (3983 files)

### Agent-Bridge

- Repository: `jayprophit/Agent-Bridge`
- Branch: `main` at `70f2c227aa8d827f29166b0df10affc5b059c1c3`
- Tree truncated: `False`; tree files: 800; archive files: 800
- Archive SHA-256: `9c8954393c686fa085810125dde9c954e730bcd655be4cc68fe69c2ecf5f168d`
- Categories: asset=8, configuration=26, documentation=158, other=79, source=350, test=179
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=16, content_hashed_text_scanned=784
- Dependency manifests (count 1): `pyproject.toml`
- Duplicate-content groups: 5 (14 files)

### MAT

- Repository: `jayprophit/Materials-Atlas-Table-Codex---MAT`
- Branch: `main` at `14b01e55fc72d99179de3fd0fb17c56b2d2c891d`
- Tree truncated: `False`; tree files: 7261; archive files: 7261
- Archive SHA-256: `320d9daafec7f8a1f5ccdca8b91569deed9be4891737f56303ce84f6c8132127`
- Categories: archive_or_data=2, asset=629, configuration=19, documentation=1198, other=5037, source=311, test=65
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=71, content_hashed_oversized_semantic_review_pending=3, content_hashed_text_scanned=7187
- Dependency manifests (count 6): `package-lock.json`, `package.json`, `studio/package-lock.json`, `studio/package.json`, `studio/tsconfig.json`, `studio/vite.config.ts`
- Duplicate-content groups: 9 (2003 files)

### hive-mind-rea-template

- Repository: `jayprophit/hive-mind-rea-template`
- Branch: `main` at `151e7ef36bcfd7e68533ca43019669e829b4805e`
- Tree truncated: `False`; tree files: 239; archive files: 239
- Archive SHA-256: `8992c29960e1646168cfea19431bc52fe69213a0b7caa985dc4e6e8bdf319d5f`
- Categories: archive_or_data=1, configuration=1, documentation=128, other=69, source=24, test=16
- Inspection outcomes: content_hashed_binary_not_semantically_decoded=17, content_hashed_text_scanned=222
- Dependency manifests (count 0): 
- Duplicate-content groups: 1 (10 files)

