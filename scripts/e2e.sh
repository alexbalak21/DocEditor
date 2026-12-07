#!/usr/bin/env bash
# Browser E2E against a throwaway DB. Needs MySQL (user de/depw), Playwright, and a built frontend/dist.
set -e
cd "$(dirname "$0")/../backend"
export DB_URL="mysql+pymysql://de:depw@localhost/doceditor_e2e?charset=utf8mb4" APP_ENV=testing SECRET_KEY=e2e-secret APP_KEY=$(flask --app wsgi generate-key | tail -1) MAIL_DRIVER=log COOKIE_SECURE=false
mysql -u de -pdepw -e "DROP DATABASE IF EXISTS doceditor_e2e; CREATE DATABASE doceditor_e2e CHARACTER SET utf8mb4"
flask --app wsgi init-db
flask --app wsgi create-user --email me@test.io --password correct-horse-1 --name Me 2>/dev/null || true
flask --app wsgi run --port 5057 & PID=$!
trap "kill $PID" EXIT; sleep 2
E2E_URL=http://localhost:5057 E2E_EMAIL=me@test.io E2E_PASSWORD=correct-horse-1 E2E_LOG_DIR=storage/logs node ../frontend/e2e/run.cjs
