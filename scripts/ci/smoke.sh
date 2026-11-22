#!/usr/bin/env bash
set -euo pipefail
: "${1:?Usage: smoke.sh IMAGE}"
container=$(docker create --network none "$1")
cleanup() {
  result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then docker logs "$container" || true; fi
  docker rm -fv "$container" >/dev/null 2>&1 || true
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
docker start "$container" >/dev/null
ready=false
for _attempt in $(seq 1 30); do
  if docker exec "$container" python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" \
    >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 1
done
[ "$ready" = true ] || { echo 'Readiness timeout' >&2; exit 1; }
docker exec -i "$container" python - <<'PY'
import os
import sqlite3
import urllib.request

assert (os.getuid(), os.getgid()) == (99, 100)
def get(path):
    return urllib.request.urlopen('http://127.0.0.1:8000' + path, timeout=3)
with get('/') as response:
    assert 'text/html' in response.headers['Content-Type']
    assert b'/favicon.png' in response.read()
for path, kind, signature in [
    ('/favicon.png', 'image/png', b'\x89PNG\r\n\x1a\n'),
    ('/icon.png', 'image/png', b'\x89PNG\r\n\x1a\n'),
    ('/apple-touch-icon.png', 'image/png', b'\x89PNG\r\n\x1a\n'),
    ('/favicon.ico', 'image/vnd.microsoft.icon', b'\x00\x00\x01\x00'),
]:
    with get(path) as response:
        assert response.headers['Content-Type'] == kind
        assert response.read().startswith(signature)
with sqlite3.connect('/data/delmo.db') as db:
    assert db.execute('SELECT version_num FROM alembic_version').fetchone()
    db.execute('CREATE TABLE ci_persistence (value TEXT)')
    db.execute("INSERT INTO ci_persistence VALUES ('retained')")
PY
# Runtime/base changes also exercise startup against an already migrated database.
docker restart "$container" >/dev/null
ready=false
for _attempt in $(seq 1 30); do
  if docker exec "$container" python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" \
    >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 1
done
[ "$ready" = true ] || { echo 'Restart readiness timeout' >&2; exit 1; }
docker exec "$container" python -c \
  "import sqlite3, ssl, zoneinfo; db=sqlite3.connect('/data/delmo.db'); assert db.execute('SELECT value FROM ci_persistence').fetchone()[0]=='retained'; assert ssl.get_default_verify_paths().cafile; zoneinfo.ZoneInfo('Europe/Madrid')"
