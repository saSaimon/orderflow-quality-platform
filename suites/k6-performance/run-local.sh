#!/usr/bin/env bash
# Fresh loopback-only fixture owned by this invocation. Never touch another process.
set -euo pipefail
cd "$(dirname "$0")"
suite="$(pwd)"
repo="$(cd ../.. && pwd)"
profile="${1:-smoke}"
report="${2:-evidence/latest.json}"
port="${ORDERFLOW_K6_PORT:-8778}"
python="${ORDERFLOW_PYTHON:-python3}"
case "$profile" in smoke|baseline|peak|lifecycle) ;; *) echo "Invalid profile" >&2; exit 2;; esac
if [[ ! "$report" =~ ^evidence/[a-zA-Z0-9][a-zA-Z0-9._-]*\.json$ ]]; then echo "Invalid report path" >&2; exit 2; fi
if [ "$profile" = lifecycle ] && [ "${ALLOW_SYNTHETIC_WRITES:-}" != "1" ]; then
  echo "Lifecycle requires ALLOW_SYNTHETIC_WRITES=1 (only a fresh synthetic fixture will be mutated)." >&2; exit 2
fi
if [ ! -x ./bin/k6 ]; then echo "Run bash install-k6.sh first." >&2; exit 2; fi
mkdir -p evidence
db_report="${report%.json}-db-oracle.json"
if [ -e "$report" ] || [ -e "$db_report" ]; then echo "Refusing to overwrite existing evidence; choose a new filename." >&2; exit 2; fi
# Refuse to attach to an unrelated existing service.
"$python" -c 'import socket, sys
port=int(sys.argv[1]); assert 1024 <= port <= 65535
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",port))' "$port"
scratch="$(mktemp -d "${TMPDIR:-/tmp}/orderflow-k6.XXXXXX")"
db="$scratch/fixture.sqlite"
pid=""
cleanup() {
  if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  # Remove only the newly allocated dedicated directory.
  rm -rf "$scratch"
}
trap cleanup EXIT
"$python" "$repo/app/server.py" --port "$port" --db "$db" --quiet > "$scratch/server.log" 2>&1 &
pid=$!
ready=0
for _ in $(seq 1 40); do
  if ! kill -0 "$pid" 2>/dev/null; then cat "$scratch/server.log" >&2; exit 1; fi
  if curl -sf --noproxy '*' --max-time 1 "http://127.0.0.1:$port/health" >/dev/null; then ready=1; break; fi
  sleep .25
done
if [ "$ready" != 1 ]; then cat "$scratch/server.log" >&2; exit 1; fi
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export NO_PROXY=127.0.0.1 no_proxy=127.0.0.1
# Isolate k6 from inherited cloud/output settings, home configuration and proxies.
status=0
env -i HOME="$scratch" PATH="/usr/bin:/bin:/usr/sbin:/sbin" NO_PROXY=127.0.0.1 \
  K6_NO_USAGE_REPORT=true BASE_URL="http://127.0.0.1:$port" PROFILE="$profile" \
  REPORT_PATH="$report" ALLOW_SYNTHETIC_WRITES="${ALLOW_SYNTHETIC_WRITES:-}" \
  ./bin/k6 run --address 127.0.0.1:0 --no-usage-report --quiet --no-color orderflow.k6.js || status=$?
oracle_status=0
"$python" "$suite/verify_db.py" --db "$db" --profile "$profile" --out "$db_report" || oracle_status=$?
if [ "$status" -ne 0 ] || [ "$oracle_status" -ne 0 ]; then exit 1; fi
"$python" -c 'import json,sys
j=json.load(open(sys.argv[1])); print("Final performance gate:",j["gate"]); sys.exit(j["gate"]!="PASS")' "$report"
