#!/bin/sh
set -eu

if [ "${1:-}" = "--local-demo" ]; then
  cd -- "$(dirname -- "$0")/.."
  runtime="$HOME/.local/share/bayan-rag"
  database="$runtime/playground-postgres"
  api_pid=
  started_db=

  if pg_ctl -D "$database" status >/dev/null 2>&1 &&
    curl -fsS --max-time 2 http://127.0.0.1:8001/health 2>/dev/null | grep -q '"db":"ok"' &&
    curl -fsS --max-time 2 http://127.0.0.1:5173/api/health 2>/dev/null | grep -q '"db":"ok"'; then
    printf '%s\n' 'http://127.0.0.1:5173/login'
    exit 0
  fi

  if [ ! -x front-end/node_modules/.bin/vite ]; then
    npm --prefix front-end ci --no-audit --no-fund
  fi

  cleanup() {
    if [ -n "$api_pid" ]; then
      kill "$api_pid" 2>/dev/null || true
      wait "$api_pid" 2>/dev/null || true
    fi
    if [ -n "$started_db" ]; then
      pg_ctl -D "$database" -m fast -w stop
    fi
  }
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  if ! pg_ctl -D "$database" status >/dev/null 2>&1; then
    pg_ctl -D "$database" -l "$runtime/playground-postgres.log" \
      -o "-h 127.0.0.1 -p 55440 -k ''" -w start
    started_db=1
  fi

  cd back-end
  "$runtime/venv/bin/python" - <<'PY' &
import os
import sys
from pathlib import Path

from sqlalchemy.engine import URL

playground = Path(".local/playground")
url = URL.create(
    "postgresql+psycopg",
    username="bayan_playground",
    password=(playground / "database.password").read_text().strip(),
    host="127.0.0.1",
    port=55440,
    database="postgres",
)
os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
os.environ["STORAGE_ROOT"] = str(playground / "originals")
os.execv(sys.executable, [
    sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory",
    "--host", "127.0.0.1", "--port", "8001", "--workers", "1", "--no-access-log",
])
PY
  api_pid=$!

  attempts=20
  while [ "$attempts" -gt 0 ]; do
    kill -0 "$api_pid" 2>/dev/null || exit 1
    if curl -fsS http://127.0.0.1:8001/health 2>/dev/null | grep -q '"db":"ok"'; then
      break
    fi
    attempts=$((attempts - 1))
    sleep 1
  done
  curl -fsS http://127.0.0.1:8001/health | grep -q '"db":"ok"' || exit 1

  cd ../front-end
  BAYAN_API_PROXY_TARGET=http://127.0.0.1:8001 npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
  exit
fi

# Apply migrations before exposing the API.
python -m alembic upgrade head
exec "$@"
