# First-party harness — Phase 1 minimum foundation (v0.1 prototype)

**Status:** PROTOTYPE, implemented and tested on the iPad (19 Dec 2026). 22/22 unittest tests pass; an in-process CLI walkthrough completed a task end-to-end. It is **not** an agent runtime yet — it is the durable, evidence-bound core the rest of Aetherius ONE builds on. Pure Python standard library, no subprocesses, no network, no Hermes/Node/desktop dependency. Proves the first half of the independence requirement (state, permissions, checkpoints, evidence, independent verification are ours, not Pi's); model calls come through the gateway extension meanwhile.

## Modules (`harness/`)
| File | Responsibility |
|---|---|
| `store.py` | Atomic JSON state store (temp file + fsync + rename), lock directory, append-only JSONL audit log; rejects path-like/bad keys |
| `policy.py` | Deterministic permission gate evaluated **outside** any model loop. Agents have levels L0–L7; actions need a minimum level; some need owner approval. There is **no function that mutates the policy** and `guard_write()` refuses writes inside the authority plane (`policy/`) — an agent cannot raise its own level. Unknown agent/action = deny. |
| `tasks.py` | Durable task board: states `queued → in_progress → awaiting_evidence → verified` (`failed` can retry); idempotent creation by `client_key`; checkpoints with sequence numbers; `resume()` after disconnect/restart; **evidence-gated completion** (refuses without evidence files; records SHA-256; re-hashes at completion so tampered evidence is detected; repeated `complete()` on a verified task is a no-op — no duplicate side effects); independent `verify()` refuses the author/assignee/coordinator and re-checks hashes; export/import of full task state |
| `providers.py` | Provider-neutral registry + deterministic free-first routing: subscription first (OpenCode Go `deepseek-v4.1-flash` / `deepseek-v4-pro`), then free OpenRouter (`:free`), then local; quota cooldown falls to free only; **a paid provider outside the subscription is never selected** |
| `cli.py` | Command line: init, task-new/list/show/start, ckpt-save/show, complete, fail, verify, policy-check, export/import, route |

## Usage
```
python3 -c "from harness.cli import main; main(['--root','STATE','init'])"
python3 -c "from harness.cli import main; main(['--root','STATE','task-new','Title','--accept','tests pass'])"
python3 -c "from harness.cli import main; main(['--root','STATE','task-start','TASK-0001'])"
python3 -c "from harness.cli import main; main(['--root','STATE','ckpt-save','TASK-0001','{\"step\":1}'])"
python3 -c "from harness.cli import main; main(['--root','STATE','complete','TASK-0001','evidence.txt'])"
python3 -c "from harness.cli import main; main(['--root','STATE','verify','TASK-0001','reviewer','evidence.txt'])"
python3 -c "from harness.cli import main; main(['--root','STATE','policy-check','genesis','spend_money'])"
```
From `harness/__init__.py` docstring: *"python3 -m harness.cli ..."* is the intended form, but **`python3 -m harness.cli` segfaults in this embedded iPad Python** (runpy quirk in the Pi runtime); the in-process `main([...])` invocation above works and was used for the walkthrough. Note for the Android/Termux port: `-m` should work there.

## Test results (actual, 19 Dec 2026, iPad Pro, Pi app)
Command: `cd repo && python3 -W ignore -m unittest discover -s harness/tests -p 'test_*.py'`
```
......................
Ran 22 tests in 0.055s
OK
```
Covering: create/persist/reload · idempotent client_key · transition rules (cannot jump to verified) · completion refused without evidence · missing evidence file refused · SHA-256 recorded on completion · duplicate completion has no second transition in the audit log · tampered evidence detected · independent verifier required (author and coordinator refused; empty evidence refused) · export/import round-trip · checkpoint save/load/resume after simulated app restart · checkpoint sequence increments · store rejects bad keys/paths · policy levels and unknown-agent/action deny · owner approval (`genesis git_push → needs_approval`, `spend_money → deny` at L6, L7 + approval) · authority-plane writes blocked for direct writes **and** evidence paths · policy object exposes no mutator (`check, guard_write, level_of, reload` only) · routing: primary → subscription→free→local, advanced → `deepseek-v4-pro`, free tier skips subscription, quota cooldown drops to free only, paid outside subscription never selected.

**CLI walkthrough (in-process):** init → task-new "Prove harness on iPad" → task-start → ckpt-save {"step":1} → complete with `test-output.txt` → status `verified`, evidence sha256 `0d0e495f…` → policy-check `genesis spend_money` → `verify TASK-0001 reviewer test-output.txt` → `verified_by: reviewer`, hash rechecked; rc 0 for every call.

## Honest limitations / not done yet
- No model call or tool execution inside the harness yet — sub-agents still run via the Pi extension gateway. Wiring the harness to the gateway (HTTP adapter) is the next step, and the independence test (start in Pi → resume in harness) has only been shown at the state layer, not with a live model.
- No UI. No encrypted backup yet (the backup + tested restore task is still open; `task export` gives portable JSON state only).
- `python3 -m harness.cli` segfault noted above.
- Storage is local files; syncing state with Android needs the GitHub/Working Copy path or a later sync module.
- Not independently reviewed yet — only the author ran the tests. Next step per the workflow: the `reviewer` agent reviews `harness/` and tries to fake a completion.


## Live end-to-end loop + backup results (19 Dec 2026)
- `harness_loop` (in `extensions/subagents.ts`) — harness creates/starts the task, records the provider route, saves checkpoints, author model call via gateway, evidence file with SHA-256, reviewer-agent verdict, then `verify()` + `complete()`:
  - Run 1: TASK-0001, route `opencode-go/deepseek-v4.1-flash`, author 589 tokens ($0), reviewer verdict `PASS — 17 × 23 = 391 is arithmetically correct…` (648 tokens), evidence `TASK-0001-output.txt` sha256 `61d31618…`, status **verified**, `verified_by: reviewer`.
  - Run 2 (same `client_key`): `reused_existing: true`, status unchanged verified, evidence hash unchanged, no duplicate transition.
- `harness/vault.py` — RFC 8439 ChaCha20-Poly1305 + scrypt; Poly1305 verified against the RFC test vector; **30/30 tests pass** (8 vault tests). Real state backup: 5 files → 2603 bytes (`90b036d0…`); `verify_archive` OK; tampered archive and wrong passphrase rejected; restore to scratch: 5 files, all hashes match, restored `tasks.json` shows TASK-0001 verified.
- CLI backup commands: `backup ARCHIVE --passphrase …` (or env `HARNESS_BACKUP_KEY`), `verify-backup`, `restore ARCHIVE DEST`.
- Note: reviewer live verdict at `max_tokens: 700` returned empty content (reasoning used 1305 tokens) → judgement calls need ≥1500 tokens; recorded as a failed capability (CAP-AGT-0008) and a TODO retry.


## v0.2 additions (19 Dec 2026) — 56/56 tests OK
| Module | What | Tests |
|---|---|---|
| `decision.py` `evaluate_laya()` | **Laya** — soft-evidence alternative to JEV: all matching rules add weight×confidence per answer; negative weights veto; tie within margin → unknown; confidence = top/positive-sum; returns per-option scores | 6 (`test_laya.py`) |
| `kbindex.py` | Second-brain index: SQLite + FTS5 (pattern reused from hive repo's knowledge.db/build_index/query); `build(root, db)`, `search(db, query, limit)` with snippets via bm25, `stats`; skips binaries/huge files/generated manifest | 3 (`test_p1_modules.py`) |
| `pagination.py` | Browser pagination contract: `Paginator(state_path, item_key)`; `run(fetch_page, max_pages, max_items)` — persists cursor/seen/items every page, stable-ID dedupe, stops on done/cap/error; error receipt recorded, resume from disk without duplicates. **Bug found by tests and fixed:** loop kept fetching after `done` was set | 3 |
| `skills.py` | Agent Skills-compatible SKILL.md discovery + validation: name regex, description required, permissions.json parsed, `unrestricted/all/*` permission rejected; never executes anything | 3 |
Total suite: **Ran 56 tests — OK**. JEV (11) + Laya (6) + vault (8) + harness (22) + p1 modules (9).


## Independent review outcome + fixes (CAP-AGT-0009)
Live `reviewer` agent (Flash, 1900 tokens) returned **VERDICT: INCONCLUSIVE** with findings, which we acted on:
1. **TOCTOU** (tamper after verify then repeat `complete()`): fixed — `complete()` now re-hashes evidence on every call, including already-verified tasks; tampering after verification raises `EvidenceError`. New test.
2. **Nothing gated status on verification**: fixed — `complete()` refuses unless independent `verified_by` is recorded. New test.
3. **Locking/atomicity**: mutating TaskBoard ops now take the lock dir and reload; `JsonStore.write` fsyncs the file and (best-effort) the directory.
4. **Caller-asserted identities**: accepted limitation — identity is caller-asserted in one process; the fix path is signed receipts with Secure Enclave keys (`pi.keys`), queued in TODO.
Suite after fixes: **Ran 58 tests — OK** (harness 24, vault 8, decision 11, Laya 6, p1 9).


## P2 additions (19 Dec 2026) — 61/61 tests OK
- `extensions/receipts.ts` — **signed execution receipts** via Secure Enclave `pi.keys` (P-256, canonical sorted-key JSON, ECDSA-SHA256 DER base64); `receipt_verify` checks with WebCrypto (DER→raw conversion). Live: TASK-0001 receipt signed & verified `{valid:true, signatureValid:true, payloadMatchesCanonical:true}`. Fixes along the way: JSON-string payload param parsed; `crypto.createPublicKey` absent in app runtime → WebCrypto subtle.
- `harness/dashboard.py` — **Mission Control MVP**: `snapshot(repo_root, state_root, usage)` → counts from registries (INF/PAT/CAP statuses), harness task board + audit tail; `render_html` → one self-contained HTML page (no scripts/network); `generate(repo_root, state_root, out_path, usage)` writes HTML + JSON atomically. 3 tests. Real run (3356 bytes): 620 requirements, 90 patents, 30 capability records (tested 22, implemented 2, proposed 3, failed 2, blocked 1), 1 verified task, 11 audit events.


## P2 continued (19 Dec 2026) — 66/66 tests OK
- `harness/jarvis.py` — **JARVIS text command router MVP**: deterministic intent via Laya engine: `status`, `tasks`, `task TASK-0001`, `route [primary|advanced|free]`, `help`; honest `unknown`. **5 tests** (bug caught by tests: regex double-escaping).
- `extensions/mission.ts` — `mission_control` tool: fetches live OpenCode Go usage meters (Keychain secret, never printed), regenerates the dashboard via `python -c` harness.dashboard, writes `.harness-state/dashboard/mission.html` (+ json), and shows it as an in-app panel. **Live:** 3437-byte page, panel shown, usage rolling 4% / weekly 1% / monthly 0% embedded.


## P2 REA / Craft Anything / Approvals MVPs (19 Dec 2026) — 74/74 tests OK
- `harness/rea.py` — **REA workbench MVP**: `inspect(root)` read-only authorised tree walk; `ast` extraction of public functions/classes/docstrings; language inventory; README summary; every finding tagged **VERIFIED / INFERRED / UNKNOWN**; `write_spec` → markdown + JSON (`rea.spec/v1`). Never executes target code. Tests assert the target dir is unchanged.
- `harness/craft.py` — **Craft Anything planner MVP**: `plan_from_spec(board, spec)` creates a parent task + 5 child tasks with acceptance criteria and clean-room rules (original work, licence check, evidence + reviewer verdict), idempotent via client keys.
- `harness/approvals.py` — **Approval inbox MVP**: request (any agent) → owner-only approve/deny → single-use `consume(agent,action,task)`; denied/wrong-action/expired never consume; audit events recorded.


## God's Eye live data (19 Dec 2026) — 77/77 tests OK
- `harness/live.py` — REAL public HTTPS collection (urllib): OpenCode Go model list, OpenRouter model list, GitHub user. Each source records http_status, ms, ok; counts extracted (models / free_models / deepseek / public_repos); errors recorded, never faked. Offline tests use a mock fetcher (labelled as tests).
- Dashboard gained a **Live public sources** table + optional `live` snapshot; `mission_control` now fetches usage meters **and** live sources on every run (panel reflects that moment).
- Live values seen: Go 38 models (deepseek-v4.1-flash, deepseek-v4-pro, deepseek-v4.1-flash-fast) · OpenRouter 479 models, **14 `:free`** · GitHub `jayprophit` **614** public repos · usage rolling 5% / weekly 2% / monthly 1%.
- What is NOT live by design: registry counts and the harness task board are local files (the source of truth); sample/test figures in docs are labelled historical (Hive report counts, toy accuracy figures); offline selftests use a mocked transport and state so.


## Harness-native provider HTTP adapter (19 Dec 2026) — 92/92 tests OK
`harness/llm.py` — stdlib urllib chat/route_and_call with the same policy as the gateway (Go Flash primary, V4 Pro advanced, OpenRouter :free only, quota→free-only fallback, never paid). Keys are handed to the Python process by `extensions/harness_bridge.ts` (`harness_llm` tool) through a **0600 temp file removed in `finally`** — never in argv, logs or output. **Live:** tier=advanced → `opencode-go / deepseek-v4-pro`, answer `HARNESS-LIVE-OK 31,37,41`, 333 tokens, cost $0, `billing_source: go`, allowance 0.00142296. The harness now makes its own model calls (the Pi extension gateway is optional). Also added CLI `kb-build` / `kb-search`.


## Final P1 pass (19 Dec 2026) — 93/93 tests OK
- `research.py` accepts **owner-supplied URLs** (`urls=[...]`) and skips search entirely (asserted by test) — research works with no Brave key; note header records the source. Brave remains a drop-in `search_fn`.
- CI workflow now generates the **Mission Control artefact** (`dist/mission.html`) and uploads it as `mission-control`.
- `harness_loop` auto-attaches a **Secure Enclave signed receipt** on every verified completion: live TASK-0002 (hexagon task) → author Flash 299 tok $0, reviewer PASS 323 tok, evidence `6b7a52e8…`, status verified, receipt signed at `.harness-state/receipts/TASK-0002.json`.


## research_run tool live (19 Dec 2026)
`extensions/research_tool.ts` — `research_run {topic, urls?, max_sources?, make_task?}`: runs `harness/research.py` via `python3 -c` (payload in 0600 temp file, deleted in finally; Brave used only if `BRAVE_API_KEY` set). Live: 2 owner URLs → robots respected → HTTP 200 (20,769 + 2,655 chars) → note `second-brain/notes/research/opencode-go-endpoint-reference-for-pi-agent-gate-20261219.md` → harness **TASK-0003** queued with acceptance criteria; injection markers none.

## Web surface MVP + SSRF fix (19 Dec 2026) — 98/98 tests OK
- `web/app.py` — read-only base router: `GET /` mission.html · `/api/snapshot.json` · `/api/health`; non-GET 405 (`readOnly`), missing snapshot 503; `make_handler(state_dir)` for a future host. 3 tests. The FastAPI + React/Vite build (Actions, containers remote-only) reuses these routes + the snapshot JSON.
- Reviewer pass #3 (710 tokens, $0) → INCONCLUSIVE with one important finding: **SSRF** — web.fetch_text could fetch metadata/private addresses. **Fixed:** `host_blocked()` refuses localhost/.local/.internal/metadata hostnames and all non-global/private/loopback/link-local/unspecified literal IPs before any opener runs; the default opener additionally requires every DNS answer to be global. New tests confirm `169.254.169.254`, `127.0.0.1`, `10.x`, `192.168.x`, `[::1]`, `0.0.0.0`, `metadata.google.internal`, `foo.local` are blocked and **never reach the opener**. Other reviewer notes kept as documented limits (simple robots parser; approvals/audit integrity leans on signed receipts).

## TASK-0003 verified — reviewer loop in action (19 Dec 2026)
Three reviewer FAIL verdicts drove real fixes to `research.py`: (1) per-source `fetched_at`; (2) `<url> — VERIFIED (fetched HTTP 200 at <ts>, …)` on one bullet per source; (3) prose excerpt heuristic; (4) search-provider snippets no longer stored (candidate URL only — Brave-ToS compliant). Acceptance criterion "note contains reviewer verdict" was circular and amended: reviewer judges criteria 1–2; the `verify()` record is criterion 3. Final verdict **PASS** (V4 Pro, 2474 tok, $0). TASK-0003: events 4, `verified_by: reviewer`, evidence sha256 `e15077b3…`, status **verified**. Two empty reviewer responses (Flash, 1600/2600 cap) recorded as honest incidents. Secure Enclave receipt for TASK-0003 failed at signing time with `OSStatus -25308` (errSecInteractionNotAllowed — device locked/background) → pending; auto-receipts from `harness_loop` (TASK-0002) are unaffected.
