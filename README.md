# Property Dashboard

Leasing pipeline management tool for Chicago rental properties.
Track properties, weekly leasing updates, showings, and applications.

## Features

- Property cards with status pipeline (Execute -> Show -> CMA -> Approval -> Rented)
- Weekly update logging (leads, showings, applications)
- Search and filter by status
- Add/edit properties via modal forms
- Email agent shortcuts
- Dark gold-accent UI, mobile responsive

## Local Development

```bash
pip install -r requirements.txt
python app.py
# Open http://localhost:5000
```

Uses SQLite locally (auto-fallback when DATABASE_URL is not set).

## Deploy to Render

1. Create a new Web Service on Render, connect this GitHub repo
2. Render auto-detects `render.yaml` — it will create:
   - PostgreSQL database (`property-db`)
   - Python web service (`property-dashboard`)
3. The `DATABASE_URL` env var is auto-wired from the database
4. Deploy — the app auto-initializes tables on first request

## Migrating Existing Data

To seed from your local SQLite, export and import to Render PostgreSQL:

```bash
# Export from local SQLite
python -c "
import sqlite3, json
db = sqlite3.connect('properties.db')
db.row_factory = sqlite3.Row
tables = ['properties', 'weekly_updates', 'showings_log', 'applications_log']
for t in tables:
    rows = [dict(r) for r in db.execute(f'SELECT * FROM {t}').fetchall()]
    print(json.dumps({'table': t, 'rows': rows}))
" > seed.json

# Then POST each row to the API on Render
```

## Tech Stack

- Flask 3.0 (Python web framework)
- PostgreSQL (Render) / SQLite (local dev)
- Gunicorn (production WSGI server)
- Vanilla JS + CSS (no frontend dependencies)
