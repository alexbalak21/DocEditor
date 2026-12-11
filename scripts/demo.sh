#!/usr/bin/env bash
# Run the public demo locally: no login, SQLite, fictional data.   ./scripts/demo.sh  ->  http://localhost:5000
set -e
cd "$(dirname "$0")/../backend"
export DEMO_MODE=1
[ -d ../frontend/dist ] || (cd ../frontend && npm install && npm run build)
flask --app wsgi seed-demo
exec flask --app wsgi run --port "${PORT:-5000}"
