#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$HERE"
PY="${ORDERFLOW_PYTHON:-python3.15}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
export SE_CACHE_PATH="$HERE/.venv/selenium-cache"
export SE_AVOID_STATS=true
export ORDERFLOW_BROWSER="${ORDERFLOW_BROWSER:-chrome}"
export ORDERFLOW_EVIDENCE_DIR="${ORDERFLOW_EVIDENCE_DIR:-$HERE/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$}"
mkdir -p "$ORDERFLOW_EVIDENCE_DIR"
export ORDERFLOW_EVIDENCE_DIR="$(cd "$ORDERFLOW_EVIDENCE_DIR" && pwd)"
PORT="${ORDERFLOW_PORT:-8771}"
export ORDERFLOW_BASE_URL="${ORDERFLOW_BASE_URL:-http://127.0.0.1:$PORT}"
# Never let this fixture suite write outside a local synthetic instance.
"$PY" -c 'import sys,urllib.parse; p=urllib.parse.urlsplit(sys.argv[1]); assert p.scheme=="http" and p.hostname in ("127.0.0.1","localhost") and p.path in ("","/") and not p.username and not p.password, "OrderFlow test target must be a loopback HTTP service"' "$ORDERFLOW_BASE_URL"
APP_PID=""
TMP=""
cleanup() {
  if [ -n "$APP_PID" ]; then kill "$APP_PID" 2>/dev/null || true; wait "$APP_PID" 2>/dev/null || true; fi
  if [ -n "$TMP" ]; then rm -f "$TMP/orderflow.sqlite" "$TMP/orderflow.sqlite-wal" "$TMP/orderflow.sqlite-shm"; rmdir "$TMP" 2>/dev/null || true; fi
}
trap cleanup EXIT
if [ "${ORDERFLOW_APP_EXTERNAL:-0}" != 1 ]; then
  if curl -fsS --max-time 1 "$ORDERFLOW_BASE_URL/health" >/dev/null 2>&1; then
    echo "Refusing to reuse an existing app at $ORDERFLOW_BASE_URL. Choose a free dedicated port or ORDERFLOW_APP_EXTERNAL=1." >&2
    exit 2
  fi
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/orderflow-selenium.XXXXXX")
  "$PY" "$ROOT/app/server.py" --port "$PORT" --db "$TMP/orderflow.sqlite" >"$ORDERFLOW_EVIDENCE_DIR/app.log" 2>&1 &
  APP_PID=$!
fi
for i in $(seq 1 50); do
  curl -fsS --max-time 1 "$ORDERFLOW_BASE_URL/health" >/dev/null 2>&1 && break
  if [ -n "$APP_PID" ] && ! kill -0 "$APP_PID" 2>/dev/null; then cat "$ORDERFLOW_EVIDENCE_DIR/app.log"; exit 2; fi
  sleep .2
done
curl -fsS --max-time 3 "$ORDERFLOW_BASE_URL/health"
WORKERS="${ORDERFLOW_WORKERS:-1}"
set +e
.venv/bin/python -m pytest -n "$WORKERS" --junitxml="$ORDERFLOW_EVIDENCE_DIR/junit.xml" "$@" | tee "$ORDERFLOW_EVIDENCE_DIR/pytest.log"
RESULT=${PIPESTATUS[0]}
set -e
cat "$ORDERFLOW_EVIDENCE_DIR/summary.json" 2>/dev/null || true
exit "$RESULT"
