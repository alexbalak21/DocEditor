#!/usr/bin/env bash
# Full browser E2E against a throwaway MySQL DB (needs MySQL root access, user de/depw, Playwright, built frontend/dist).
set -e
pkill -f "flask --app wsgi" || true; sleep 1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/backend"
mysql -uroot -e "DROP DATABASE IF EXISTS doceditor_e2e; CREATE DATABASE doceditor_e2e CHARACTER SET utf8mb4; GRANT ALL ON doceditor_e2e.* TO 'de'@'localhost'; FLUSH PRIVILEGES;"
export DB_URL='mysql+pymysql://de:depw@localhost/doceditor_e2e?charset=utf8mb4' APP_KEY=$(python3 -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())") SECRET_KEY=e2e-secret-key-0123456789abcdef-long APP_ENV=development MAIL_DRIVER=log APP_URL=http://127.0.0.1:5057 COOKIE_SECURE=false
rm -rf storage/logs/*
python3 -m flask --app wsgi init-db >/dev/null
python3 -m flask --app wsgi create-user --name Tester --email me@test.io --password correct-horse-1 >/dev/null      # first account => admin
python3 -m flask --app wsgi create-user --name Staff --email staff@test.io --password correct-horse-1 >/dev/null   # second => user
(nohup python3 -m flask --app wsgi run --port 5057 >/tmp/flask.log 2>&1 &); sleep 3
cd ../frontend && E2E_URL=http://127.0.0.1:5057 E2E_LOG_DIR="$ROOT/backend/storage/logs" timeout 250 node e2e/run.cjs
pkill -f "flask --app wsgi" || true
