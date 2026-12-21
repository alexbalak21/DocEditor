# Deploying on shared hosting (cPanel “Setup Python App” / Passenger)

You need: Python 3.10+ app support, MySQL/MariaDB, HTTPS. **No Node, no Docker, no root.**

1. **Database** — create a MySQL database + user in cPanel. Either keep the PHP app's data (copy it, see README) or run `init-db` (step 6).
2. **Upload** the project (the prebuilt `frontend/dist` is included; rebuild locally with `npm run build` if you change the UI). Keep `backend/` **outside** the public web root if you can.
3. **Setup Python App** (cPanel): Python version 3.10+, application root = `…/docedit/backend`, application URL = your domain, startup file `passenger_wsgi.py`, entry point `application`. Flask serves the SPA from `../frontend/dist`, so one app serves everything.
4. **Install packages** with the “Run pip install” button / the virtualenv command cPanel shows: `pip install -r requirements.txt`.
5. **Environment** — in the same screen add variables (or create `backend/.env` from `.env.example`): `APP_ENV=production`, `APP_URL=https://your-domain`, `SECRET_KEY`, `APP_KEY`, `DB_URL=mysql+pymysql://USER:PASS@localhost/DBNAME?charset=utf8mb4`, `MAIL_DRIVER=smtp` + `MAIL_*`, `COOKIE_SECURE=auto`, `TRUSTED_PROXY=true` (shared hosts sit behind a proxy).
6. **Initialise**: in the cPanel terminal (activate the venv first): `flask --app wsgi init-db` (empty DB only) then `flask --app wsgi create-user`.
7. **Restart** the app and open the domain. Check `curl https://your-domain/api/v1/health` → `{"ok":true}` and that `https://your-domain/.env` is 404 (it must not be inside the web root).
8. **PDF** — WeasyPrint needs Pango/Cairo system libraries that many shared hosts lack. Try `pip install weasyprint` and open Settings: it says whether PDF is available. If not, everything else works and you use the browser's Print → Save as PDF. (Host-neutral alternatives: a VPS with `apt install libpango-1.0-0 libpangoft2-1.0-0`, or run the app in any Docker/VPS.)
9. **Backups** — dump the DB **and** keep `APP_KEY` safe: `mysqldump --single-transaction -u USER -p DB | gzip > backup.sql.gz`. Settings → Export (encrypted) gives an app-level backup too.
10. **Logs** — Logs page, or `backend/storage/logs/` (must be writable).

## Any other host (VPS)
`gunicorn -w 3 -b 127.0.0.1:8000 wsgi:app` behind nginx (`proxy_pass`, set `X-Forwarded-For/Proto`, `TRUSTED_PROXY=true`). nginx may serve `frontend/dist` directly with `try_files $uri /index.html` and proxy only `/api/`.

## Updating
Upgrading from a version without roles? Run `backend/migrations/001_roles.sql` once (it makes all existing accounts admins), then create the plain account with `flask --app wsgi create-user ...`.

Pull new code → `pip install -r requirements.txt` → restart the app. There is no migration tool: schema changes ship as SQL in release notes (`schema.sql` is the current full schema).

**Upgrading to the admin user-management release:** run `backend/migrations/002_admin.sql` once (adds `users.disabled_at`), redeploy, rebuild `frontend/dist`. Set `APP_URL` and SMTP in `.env` so invitation emails work; check **Settings → System status**.
