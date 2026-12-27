# Generated Project Research Manager

This application was generated deterministically from an idea plan by
`harness/application_builder.py` (Stage 78 bounded vertical slice).

- Backend: Python 3 standard library HTTP server + SQLite (`backend/server.py`, `backend/db.py`)
- Frontend: responsive vanilla HTML/CSS/JS (`static/index.html`)
- Data: `data/app.db` (created on start; persists across restarts)

Run:
```
python3 backend/server.py --port 8787
# open http://127.0.0.1:8787
```

## Explicit limitations
- Authentication and public deployment are NOT included. Do not expose publicly.
- Intended for controlled local qualification and source editing.
- No third-party packages or copied proprietary interface/assets.
