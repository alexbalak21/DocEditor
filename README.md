# DocEditor backend: Spring Boot 3 / Java 21 / PostgreSQL 16

Phases 1-3 of `Spring_Boot.md`: skeleton, crypto + accounts, documents + catalogues.
Rendering/PDF (phase 4), notes/logs/settings export-import (phase 5) and deployment (phase 7) are **not** included yet.

## Run

```bash
docker compose up -d                                   # PostgreSQL 16 on :5432
java -jar docedit.jar --cmd=generate-key               # prints APP_KEY and APP_SECRET_KEY (back APP_KEY up!)
export APP_KEY=... APP_SECRET_KEY=... APP_URL=http://localhost:8080 COOKIE_SECURE=false
mvn wrapper:wrapper                                    # once: creates ./mvnw
./mvnw verify                                          # unit tests + Testcontainers integration tests (needs Docker)
./mvnw spring-boot:run -Dspring-boot.run.arguments="--cmd=create-user --name=Me --email=me@example.com --password=change-me-please"
./mvnw spring-boot:run                                 # API on http://localhost:8080/api/v1
```
Use the **same `APP_KEY`** as the Flask/PHP app if you want to import its data later.
The Vue app: copy `frontend/dist` into `src/main/resources/static/` (or set `SPA_DIST=file:/path/to/dist/`).

## Status

**Verified in the build sandbox** (no Maven Central there, so the Spring code was *not* compiled):
- `SecretBox` against real Bouncy Castle: decrypts a **PyNaCl/libsodium** envelope, and PyNaCl decrypts the Java output (both directions).
- `Totp` matches the RFC 6238 vectors.
- Every source file parses; remaining javac errors were only the missing Spring/JWT jars.

**Not yet run:** everything that needs Spring + PostgreSQL (`AuthIT`, `NumberingIT`, all controllers). Expect to fix a few compile/runtime slips on the first `./mvnw verify`.

## Implemented

| Area | Done |
|---|---|
| Skeleton | config properties, Flyway `V1__baseline.sql` (full schema), error format, health/capabilities, SPA serving, business log, security headers, cleanup job |
| Crypto | secretbox (XSalsa20-Poly1305) with plaintext passthrough, HMAC/sha256, TOTP |
| Auth | login (throttled, constant-time), cookies `de_access/de_refresh/de_csrf/de_2fa`, device rotation + grace + **theft detection**, fingerprint check, optional IP bind, 20-device cap, CSRF double-submit, refresh/logout/session |
| 2FA | setup/enable/disable, 10 recovery codes (HMAC), atomic replay guard, lockout, session survives enabling |
| Profile | get/update, password change, device list/revoke/revoke-others |
| CLI | `create-user`, `reset-totp`, `hash-password`, `generate-key` |
| Documents | list + filters + paging, `default`, CRUD, duplicate (`-COPY`), convert quote→invoice (422 / 409 `already_converted`), numbering (atomic, `/numbers/next`, `/numbers/peek`) |
| Catalogues | customers (encrypted, blind-index dedupe, auto-upsert on document save), items |

## Deferred (still in the plan)

- Forgot/reset password and the mailer (`/auth/forgot`, `/auth/reset`, `/auth/reset/check`; tables already exist, paths are already whitelisted in the filter)
- Bulk `export`/`import` for documents, customers, items
- Template registry, Jinjava renderer, calculators, `/render`, PDF, email PDF (phase 4)
- Notes, logs endpoints, settings stats/export/import, BLAKE2b encrypted export (phase 5)
- Dockerfile for the app, `DEPLOY.md` (phase 7)

## Assumptions to check against the Flask app

I only had the plan, not the Flask code or the Vue frontend. These JSON shapes are my guesses and must be diffed against recorded Flask responses (the plan's "contract" tests):

- Wrapper keys: `documents`, `document`, `customers`, `customer`, `items`, `item`, `user`, `devices`, `recovery_codes`, `number`; paging via `total/page/per_page`; list sort via `sort` + `dir`.
- Document body: `{type, number, status, date, total, currency, customer:{name,email,phone,address,vat_number,notes}, data:{...}}`. `total` is taken from the client until the calculators exist (phase 4).
- Profile field names: `current_password`, `new_password`, `password`, `code`; session returns `{authenticated, user, device_id, capabilities, csrf}`.
- `GET /auth/session` is public and answers `401 token_expired` when only a refresh cookie exists (so a "remember me" browser refreshes silently).

## Deliberate deviations from the plan

- **JdbcClient + SQL instead of JPA**: simpler for atomic SQL and encrypted columns; same schema.
- **No Spring Security filter chain**: only `spring-security-crypto` (bcrypt). Auth/CSRF are two plain servlet filters, which is what the plan wanted anyway (default CSRF/sessions disabled).
- `documents` search `q` matches the **number only**: customer data is encrypted (plan open question 5). A customer-name search needs a blind-index column.
- Numbers use the `Europe/Paris` day (`APP_TIMEZONE`) rather than UTC, so "today's" counter rolls at local midnight.
- `-COPY` duplicates use `number-COPY`, then `-COPY-2`, … (my reading of "COPY suffix handling").
- Password minimum is 10 characters (the plan only says "min length enforced").
- CSP is a starting point; tune it in phase 6 against the real Vue build and the preview iframe.
