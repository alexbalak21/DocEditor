# Deploying on shared hosting (cPanel “Setup Python App” / Passenger)

You need: Python 3.10+ app support, MySQL/MariaDB, HTTPS. **No Node, no Docker, no root.**

1. **Database** — create a MySQL database + user in cPanel. Either keep the PHP app's data (copy it, see README) or run `init-db` (step 6).
2. **Upload** the project (the prebuilt `frontend/dist` is included; rebuild locally with `npm run build` if you change the UI). Keep `backend/` **outside** the public web root if you can.
3. **Setup Python App** (cPanel): Python version 3.10+, application root = `…/docedit/backend`, application URL = your domain, startup file `passenger_wsgi.py`, entry point `application`. Flask serves the SPA from `../frontend/dist`, so one app serves everything.
4. **Install packages** with the “Run pip install” button / the virtualenv command cPanel shows: `pip install -r requirements.txt`.
5. **Environment** — in the same screen add variables (or create `backend/.env` from `.env.example`): `APP_ENV=production`, `APP_URL=https://your-domain`, `SECRET_KEY`, `APP_KEY`, `DB_URL=mysql+pymysql://USER:PASS@localhost/DBNAME?charset=utf8mb4`, `MAIL_DRIVER=smtp` + `MAIL_*`, `COOKIE_SECURE=auto`, `TRUSTED_PROXY=true` (shared hosts sit behind a proxy).
6. **Initialise**: in the cPanel terminal (activate the venv first): `flask --app wsgi init-db` (empty DB only) then `flask --app wsgi create-user`.
7. **Restart** the app and open the domain. Check `curl https://your-domain/api/v1/health` → `{"ok":true}` and that `https://your-domain/.env` is 404 (it must not be inside the web root).
8. **PDF** — server-side PDF uses headless Chromium through Playwright. `pip install -r requirements.txt` installs the Python package; then download the browser once, in the same virtualenv: `playwright install chromium` (on a bare Linux VPS use `playwright install --with-deps chromium`, which also installs the system libraries and fonts; it needs root/sudo). If Chromium runs as root or inside Docker, set `PDF_NO_SANDBOX=true`. Restart the app and open Settings: it says whether PDF is available (the check is cached for ~60 s). Shared hosts that cannot run Chromium still work for everything else: use the browser's Print → Save as PDF, or set `PDF_ENABLED=false`. Tip: set `PLAYWRIGHT_BROWSERS_PATH` to a writable, persistent folder if the default `~/.cache/ms-playwright` is not kept between deploys.
9. **Backups** — dump the DB **and** keep `APP_KEY` safe: `mysqldump --single-transaction -u USER -p DB | gzip > backup.sql.gz`. Settings → Export (encrypted) gives an app-level backup too.
10. **Logs** — Logs page, or `backend/storage/logs/` (must be writable).

## Any other host (VPS)
`gunicorn -w 3 -b 127.0.0.1:8000 wsgi:app` behind nginx (`proxy_pass`, set `X-Forwarded-For/Proto`, `TRUSTED_PROXY=true`). nginx may serve `frontend/dist` directly with `try_files $uri /index.html` and proxy only `/api/`.

## Updating
Pull new code → `pip install -r requirements.txt` → restart the app. There is no migration tool: schema changes ship as SQL in release notes (`schema.sql` is the current full schema).

### Generate Keys :
python -c "import os, base64, secrets; print(f'SECRET_KEY={secrets.token_urlsafe(48)}\nAPP_KEY={base64.b64encode(os.urandom(32)).decode()}')"
