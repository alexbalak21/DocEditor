# DocEditor — public demo mode (portfolio)

A read-friendly build of the app: **no login, fictional data, SQLite, nothing sensitive**. Visitors can create, edit,
duplicate and delete documents, use the live A4 preview, download PDFs and import/export JSON.

## What demo mode changes (`DEMO_MODE=1`)
| Area | Behaviour |
|---|---|
| Login | Skipped — everybody is the seeded *Demo User*. `/login` redirects to the app. |
| Database | SQLite file `backend/storage/demo.db` (no MySQL needed). Set `DB_URL` to use MySQL instead. |
| Data | 12 documents (all 5 types, all statuses), 6 customers, 12 items, 2 notes — all fictional (`example` domains, zero IBAN). |
| Reset | Data is re-seeded every `DEMO_RESET_MINUTES` (default 60, `0` = never), lazily on the first request after the delay. `flask --app wsgi seed-demo` resets by hand. |
| Disabled | Profile, password, 2FA, forgot/reset, login, settings import, "Email PDF". They answer 403 `demo_disabled`. |
| Limits | Max `DEMO_MAX_ROWS` (300) rows per table, 2 MB request bodies. |
| UI | A small "Live demo · fictional data · resets every 1 h" badge; Profile and Sign-out menu items hidden. |
| Keys | No `SECRET_KEY` / `APP_KEY` needed (a public key is used — the data is fake). |

## Run locally
```bash
cd backend && pip install -r requirements.txt
cd ../frontend && npm install && npm run build      # once
cd .. && ./scripts/demo.sh                          # http://localhost:5000
```

## Deploy (any host that runs a Python web app)
```bash
pip install -r backend/requirements.txt gunicorn
cd backend && DEMO_MODE=1 gunicorn -w 1 -b 0.0.0.0:$PORT wsgi:app      # keep ONE worker: SQLite + in-process reset timer
```
* Commit `backend/static` (or build it in CI) — Flask serves it, no Node needed at runtime.
* Render / Railway / Fly.io / PythonAnywhere / a VPS all work. On hosts with an ephemeral disk the demo simply
  re-seeds at each start, which is fine.
* PDF needs WeasyPrint's system libraries (Pango). Without them the PDF button reports "not available" and Print still works.
* Put it behind HTTPS (the platform usually does) — nothing else to configure.

## Tests / screenshots
`cd frontend && DEMO_URL=http://localhost:5058 node e2e/demo.cjs` runs an 11-check browser smoke test of the demo and
regenerates the portfolio screenshots in `docs/screenshots/`. Start the server first:
`cd backend && DEMO_MODE=1 flask --app wsgi run --port 5058`.
