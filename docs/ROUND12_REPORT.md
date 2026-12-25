# Round 12 report — internal self-review and iPad app contract fixes

Starting revision: `ca00cfac336e97a42fde4350914e038162f5bea9`. This is an **internal self-review by the implementer**, not independent review. Round 11 CI/GitGuardian results were not confirmed by me at the time of writing and are not claimed. Work remains Pi-assisted in the ordinary Pi session.

## Findings from reviewing Round 10–11 code

1. **App selection payload bug (fixed):** `project.select` returned only `{selected: "<id>"}`, while the app treated the value as a project object and rendered `PROJ-… · undefined` for status/verification. `harness/iface.py:_op_proj_select` now returns `{selected, project}`.
2. **App did not restore the saved selection on open (fixed):** the page now calls `project.selected` on load; the extension handles it and updates the selector and detail line from the authoritative project record.
3. **Start/Cancel buttons shown for every task (fixed):** Start is now rendered only for `queued` tasks and Cancel only for `queued`/`in_progress`; verified/stale tasks are display-only rather than offering transitions the board would reject.
4. **Interface documentation lagged (fixed):** `docs/IFACE.md` now lists the Round 10–12 app operations, allowed surface and response shapes.
5. **App op surface verified narrow (test added):** only project list/select/selected and task list/create/start/cancel are accepted; no budget, provider, publish, patch, workflow or project-update operation is exposed.

## What was verified here
- Extended `extensions/aetherius_app.ts` and installed copy are byte-identical (MD5 `7fb5c1978dd4216441c8daf506e20d48`); session extension `aetherius_app` reloaded successfully with no tools.
- **213/213 Python tests passed, 0 skipped** (211 preserved + 2 new in `harness/tests/test_round12.py`).
- Not verified: actual UI tap-through inside the native app sheet, and CI/GitGuardian for this commit at report time.

## Residual risks / next steps
- `callIface` assumes the extension process cwd is the session workspace containing `repo/` and that `python3` is invocable via `pi.exec`; the app compiled and its page loads, but end-to-end UI messaging has not been exercised by an automated test.
- P0 backlog items PI-001 (cross-runtime reservation protocol), PI-002 (isolated worker), PI-003 (Secure Enclave owner auth) remain proposed/owner-approval pending. No live provider calls or external-project execution.
- Independent review (Kai or another separately authenticated reviewer) is still required before any status is promoted beyond self-tested.
