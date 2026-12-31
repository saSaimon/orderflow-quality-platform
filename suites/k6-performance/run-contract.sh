#!/usr/bin/env bash
# Sequential contract coverage with fresh disposable DB and independently reconciled case results.
set -euo pipefail
cd "$(dirname "$0")"
suite="$(pwd)"
repo="$(cd ../.. && pwd)"
port="${ORDERFLOW_K6_CONTRACT_PORT:-8788}"
python="${ORDERFLOW_PYTHON:-python3}"
prefix="${1:-evidence/run-contract}"
if [[ ! "$prefix" =~ ^evidence/[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
  echo "Use a new evidence/ filename prefix without extension." >&2; exit 2
fi
if [ "${ALLOW_SYNTHETIC_WRITES:-}" != "1" ]; then
  echo "Explicit ALLOW_SYNTHETIC_WRITES=1 required (nine fixture-only creations/cancellations)." >&2; exit 2
fi
if [ ! -x ./bin/k6 ]; then echo "Run bash install-k6.sh first." >&2; exit 2; fi
mkdir -p evidence
for suffix in -k6.json -cases.json -cases.csv -db-oracle.json -summary.json; do
  if [ -e "$prefix$suffix" ]; then echo "Refusing to overwrite $prefix$suffix; use a new prefix." >&2; exit 2; fi
done
"$python" -c 'import socket, sys
port=int(sys.argv[1]); assert 1024 <= port <= 65535
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind(("127.0.0.1",port))' "$port"
scratch="$(mktemp -d "${TMPDIR:-/tmp}/orderflow-k6-contract.XXXXXX")"
db="$scratch/fixture.sqlite"
pid=""
cleanup() {
  if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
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
status=0
env -i HOME="$scratch" PATH="/usr/bin:/bin:/usr/sbin:/sbin" NO_PROXY=127.0.0.1 \
  K6_NO_USAGE_REPORT=true BASE_URL="http://127.0.0.1:$port" REPORT_PATH="$prefix-k6.json" \
  ALLOW_SYNTHETIC_WRITES=1 \
  ./bin/k6 run --address 127.0.0.1:0 --no-usage-report --quiet --no-color \
    --log-format raw --log-output "file=$scratch/contract-cases.log" contract-matrix.k6.js || status=$?
# Always reconcile and preserve outcome files, even when k6 gate fails.
"$python" "$suite/collect_contract_evidence.py" --matrix "$suite/contract-cases.json" \
  --log "$scratch/contract-cases.log" --db "$db" --k6-report "$prefix-k6.json" \
  --prefix "$prefix" --k6-exit "$status"
