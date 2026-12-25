# web/ — Aetherius ONE web surface (MVP: read-only router, stdlib)

- `web/app.py` — zero-dependency router over the Mission Control artefacts: `GET /` → `mission.html`, `GET /api/snapshot.json` → `mission.json`, `GET /api/health` → `{status, generated_at, checked_at}`, everything else 404, non-GET 405 (`readOnly: true`). `route()` is pure and tested; `make_handler(state_dir)` adapts it to `http.server` when a real host exists.
- Contract for the production UI: **FastAPI (Python) + React/Vite (TypeScript)** will expose the same routes and consume the same snapshot JSON; built and tested in **GitHub Actions** (containers remote-only — they cannot run on iPadOS). The static page published as the CI `mission-control` artefact stays the fallback.
- Not started automatically: on iPad nothing outside the app can connect; this is for a future remote worker or local demo.
