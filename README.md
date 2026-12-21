# DocEditor — Flask + MySQL + Vue 3 + Tailwind

A rebuild of the PHP invoice / quote / proforma / credit-note / delivery-note editor with the **same features** and a **database that is compatible with the PHP app** (same tables, same encryption format, same bcrypt hashes).

```
backend/   Flask 3 API (/api/v1) · SQLAlchemy · PyJWT · PyNaCl · Jinja2 sandbox · WeasyPrint (optional)
frontend/  Vue 3 · Vite · Pinia · Vue Router · Tailwind · vitest · Playwright-style E2E script
frontend/dist/  prebuilt SPA (Flask serves it, so shared hosting needs no Node)
```

## Feature parity checklist

| Feature | Where |
|---|---|
| Login only (no registration), throttling 5/email+IP, 20/IP per 15 min | `services/accounts.py`, `api/auth.py` |
| **JWT auth**: short-lived access JWT + rotating per-device refresh token, HttpOnly cookies, CSRF header | `auth.py` |
| Remembered devices (browser/OS/IP), rotation + grace window + **theft detection**, list / revoke / revoke others | `auth.py`, Profile page |
| TOTP authenticator 2FA, replay protection, lockout, 10 recovery codes | `totp.py`, `accounts.py` |
| Forgot / reset password by email link (15 min, single use, throttled, notices) | `accounts.py`, `ForgotView`, `ResetView` |
| Documents: list, filters (type/status/dd/mm/yyyy range + presets, remembered), search number/customer | `DocumentsView` |
| Editor: manifest-driven form, **live A4 preview** (server-rendered), autosave after 8 s, status, leave guard | `EditorView`, `components/form/` |
| Numbering `PREFIX-YYYYMMDD-N`, atomic (`LAST_INSERT_ID`) | `services/data.py` |
| Duplicate (`-COPY`), convert quote→invoice (409 `already_converted`) | `services/data.py` |
| Customers + items catalogues, pickers, **create-new inside the pickers** (new), auto-upsert of customers | `Pickers.vue` |
| JSON: Model JSON, import/export/paste (AI-friendly), bulk import/export (idempotent, batches) | `utils/json.js`, `BulkIO.vue` |
| Five templates (folders with `manifest.json`), add a folder = add a template | `backend/templates/` |
| Encryption at rest (libsodium secretbox, PHP-compatible) | `crypto.py` |
| Settings: stats, full export (plain / **encrypted with passphrase**), import | `SettingsView` |
| Notes (text + pasted images), Logs (file + DB), Documentation page | `NotesView`, `LogsView`, `DocsView` |
| **Roles:** one **admin**, one **user** (checked server-side on every request) | `auth.admin_required`, `UserMenu.vue` |
| **New:** server-side PDF (WeasyPrint) + **email the PDF** | `GET /documents/:id/pdf`, `POST /documents/:id/email` |

## Quick start (development)

```bash
# backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # + WeasyPrint if you want PDF
cp .env.example .env                       # fill DB_URL, SECRET_KEY, APP_KEY
flask --app wsgi generate-key              # paste the output as APP_KEY
flask --app wsgi init-db                   # empty database only
flask --app wsgi create-user
flask --app wsgi run --port 5000

# frontend (hot reload, proxies /api to Flask)
cd ../frontend && npm install && npm run dev      # http://localhost:5173
npm run build                                     # -> frontend/dist (Flask serves it)
```

### Reusing the PHP app's database
Point `DB_URL` at a **copy** of the PHP database and set `APP_KEY` to the **same** key. Do not run `init-db`. Existing users sign in with their old password (`$2y$` hashes), encrypted rows decrypt unchanged, and PHP-made recovery codes / TOTP secrets keep working. The obsolete `two_factor_codes` table is simply unused. Both apps share `document_numbers`; test on a copy, never on production.

## Configuration (`backend/.env`)
See `.env.example`. Notable: `APP_URL` (public URL, used in reset emails), `SECRET_KEY` (signs JWTs — rotating it signs everybody out), `APP_KEY` (**back it up**: without it the data is unreadable), `MAIL_DRIVER=log|smtp`, `REMEMBER_DAYS`, `SESSION_HOURS`, `REMEMBER_BIND_IP`, `TRUSTED_PROXY`, `COOKIE_SECURE`, `PDF_ENABLED`.

## Roles (admin / user)
Accounts are created from the command line (there is no registration and no user-management screen):
```bash
flask --app wsgi create-user --name "Owner" --email owner@example.com            # the very first account becomes admin
flask --app wsgi create-user --name "Staff" --email staff@example.com            # every later account defaults to user
flask --app wsgi create-user ... --role admin|user                              # or choose explicitly
flask --app wsgi set-role staff@example.com admin                               # change a role (the last admin cannot be demoted)
```
| | User | Admin |
|---|:--:|:--:|
| Create / edit / duplicate / convert documents, print, PDF, email PDF, live preview | ✅ | ✅ |
| Customers & items: create / edit | ✅ | ✅ |
| Delete a document | own **drafts** only | ✅ any |
| Delete customers / items | ❌ | ✅ |
| Notes, own profile, password, 2FA, devices | ✅ | ✅ |
| **Settings** (stats, import / export JSON per list, full & encrypted export, backup import) and **Logs** | ❌ (403, menu hidden) | ✅ |

## Administration (Admin menu)
Admins no longer need the command line for day-to-day account work. **User menu → Users**:

| Action | What it does |
|---|---|
| **New user** | *Invitation link* (default): random password + single-use link valid 48 h; emailed when SMTP is configured, otherwise shown to you once to pass on. Or *set the password yourself* (typed or generated, shown once). |
| **Edit** | Name, email, role. Changing role or email signs the person out. |
| **Reset password** | Email a link / just show the link / set a new password now. Their old password dies and every session ends immediately. The password is never written to the logs. |
| **Disable / Enable** | Suspends the account at once (sign-in, sessions and remembered devices); documents stay. Safer than deleting. |
| **Delete** | Permanent; optionally hands their documents to another active user. |
| **Sessions & devices · Sign out everywhere** | See where they are signed in; end one device or all. |
| **Reset two-step verification** | For a lost phone **and** lost recovery codes. |
| **Clear sign-in lockout** | Lifts the throttle after too many wrong passwords. |

Guard rails: you cannot disable or delete yourself, and the **last active administrator** can never be demoted, disabled or deleted. Every admin action is written to the Logs (`admin.*` events).

**Settings** (admin) now also holds: **System status** (database, `APP_URL`, email, PDF, writable folders, a *send test email* button and a *clean up* action), **Document numbering** (see and raise the per-day counters, never below the highest number already used) and a **complete backup**: the *encrypted* export can include user accounts (bcrypt hashes, never 2FA secrets) and users' notes; import skips what exists and restores missing accounts (they must set up 2FA again). The readable plain export never contains accounts. **Notes from users** and **Logs** are in the menu; plain users can write notes but no longer read other people's.

CLI extras: `flask --app wsgi reset-password you@example.com` (locked-out administrator), `reset-totp`, `set-role`.
**Upgrading:** run `mysql -u USER -p DBNAME < backend/migrations/002_admin.sql` once (adds `users.disabled_at`).

The role is read from the database on every request, so a demotion applies immediately, and it cannot be changed from the API.
**Upgrading an existing database:** run `mysql -u USER -p DBNAME < backend/migrations/001_roles.sql` once; every account that already exists becomes an admin.

## Auth design
* `de_access` — HS256 JWT, 15 min, claims `sub`, `did` (device), `av` (auth_version). HttpOnly, SameSite=Lax, path `/api`.
* `de_refresh` — `selector.validator`; DB stores only `sha256(validator)` in `auth_devices`. Rotated at least hourly; the previous value stays valid for a 60 s grace window; replaying a rotated-out value later revokes the device (copied cookie). Browser family + OS must match. Without “keep me signed in” it lasts `SESSION_HOURS`.
* `de_csrf` — readable by JS and echoed as `X-CSRF-Token` on every non-GET request (double submit).
* Every request re-checks that the device row exists and `auth_version` matches, so **revoking a device or changing the password takes effect immediately**.
* The SPA transparently calls `POST /auth/refresh` when it gets `token_expired`, then retries.

## API (`/api/v1`, JSON, errors `{ok:false,error,code,details}`)
Auth: `POST /auth/login | /auth/2fa/verify | /auth/refresh | /auth/logout | /auth/forgot | /auth/reset`, `GET /auth/session`, `GET /auth/reset/check`.
Profile: `GET|PUT /profile`, `PUT /profile/password`, `DELETE /profile/devices/:id`, `POST /profile/devices/revoke-others`, `POST /profile/2fa/setup|enable|disable|recovery-codes`.
Documents: `GET /documents`, `GET /documents/default`, `GET /documents/export`, `POST /documents/import` (≤200), `GET|PUT|DELETE /documents/:id`, `POST /documents`, `POST /documents/:id/duplicate|convert`, `GET /documents/:id/render|pdf`, `POST /documents/:id/email`, `POST /render`.
Numbers: `POST /numbers/next`, `GET /numbers/peek`. Templates: `GET /templates[/:id]`.
Customers / items: `GET|POST /customers`, `GET|PUT|DELETE /customers/:id`, `GET /customers/export`, `POST /customers/import` (≤500); same for `/items`.
Other: `GET|POST /notes`, `DELETE /notes/:id`, `GET /logs`, `GET /logs/download`, `GET /settings/stats`, `POST /settings/export[/encrypted]`, `POST /settings/import`, `GET /capabilities`, `GET /health`.

## Templates
`backend/templates/<id>/manifest.json` (prefix, statuses, `features`, `defaults`, form section labels) + optional `template.html` (Jinja, sandboxed + autoescaped) and `style.css`. Shared layout: `templates/_base/`. Add a folder → it appears in the chooser, numbering and editor with no code change. The form is generated from a field registry (`components/form/fields.js`) filtered by the manifest's `features`.

## Tests
```bash
cd backend && pytest                       # 91 tests, needs a MySQL/MariaDB test DB (see tests/conftest.py)
cd frontend && npm test                    # vitest: calculators, money, dates, JSON helpers
npm run e2e                                # real Chromium: login, editor, pickers, convert, JSON, 2FA, reset…
```
Backend tests include PHP interoperability (PHP-encrypted data decrypts here and vice-versa; a PHP `password_hash` logs in; the PHP-readable encrypted export) when `php` is installed, numbering under 8 concurrent threads, token theft detection, replay and lockout, XSS and Jinja-injection checks.

## Differences from the PHP app
* REST verbs (`PUT`/`DELETE`), `POST /numbers/next`; the SPA replaces server-rendered pages.
* One renderer for preview, print and PDF (the PHP app had two).
* Sessions are JWT cookies instead of PHP sessions.
* Added: create-new inside pickers, PDF download, email PDF.
* Not carried over: the one-off `002_sqlite_to_mysql_import.php` migration and `encrypt_existing.php` (run the PHP one first if needed).

See `DEPLOY.md` for shared hosting.
