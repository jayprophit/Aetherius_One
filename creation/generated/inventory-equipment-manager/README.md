# Generated Inventory & Equipment Manager

Generated from an idea plan by `harness/inventory_builder.py` (Stage 79),
reusing shared generation primitives from `harness/generation_primitives.py`.

- Backend: Python stdlib HTTP + SQLite (`backend/server.py`, `backend/db.py`)
- Frontend: responsive vanilla HTML/CSS/JS (`static/index.html`)
- Data: `data/app.db`; stock movements are transactional and negative stock is refused.

Run:
```
python3 backend/server.py --port 8788
# open http://127.0.0.1:8788
```

Authentication/RBAC/session cookie/CSRF/ownership scoping are included. Public
deployment remains refused until security review/staging/approval/cost gates pass.
Bounded local/controlled qualification; not a production inventory ERP.
