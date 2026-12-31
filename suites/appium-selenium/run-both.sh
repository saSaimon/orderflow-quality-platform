#!/usr/bin/env bash
# Caller owns isolated emulator. Fresh DB per suite; only stop our own processes.
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"
RUN="${ORDERFLOW_EVIDENCE:-$ROOT/suites/appium-selenium/runs/$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$RUN"
TMP=$(mktemp -d)
backend=""; ap=""
cleanup() {
  if [[ -n "$backend" ]]; then kill "$backend" 2>/dev/null || true; wait "$backend" 2>/dev/null || true; fi
  if [[ -n "$ap" ]]; then kill "$ap" 2>/dev/null || true; wait "$ap" 2>/dev/null || true; fi
  rm -rf "$TMP"
}
trap cleanup EXIT
cd suites/appium-selenium
export APPIUM_HOME="$PWD/.tools/appium-home"
.tools/node_modules/.bin/appium --address 127.0.0.1 --port 4725 >"$RUN/appium.log" 2>&1 &
ap=$!
for _ in $(seq 1 60); do curl -fsS http://127.0.0.1:4725/status >/dev/null && break; sleep 1; done
curl -fsS http://127.0.0.1:4725/status >/dev/null
start_backend() {
  if [[ -n "$backend" ]]; then kill "$backend" 2>/dev/null || true; wait "$backend" 2>/dev/null || true; fi
  "${BACKEND_PYTHON:-python3.14}" "$ROOT/app/server.py" --port 8774 --db "$TMP/$1.sqlite" >"$RUN/$1-backend.log" 2>&1 &
  backend=$!
  for _ in $(seq 1 30); do curl -fsS http://127.0.0.1:8774/health >/dev/null && break; sleep 1; done
  curl -fsS http://127.0.0.1:8774/health >/dev/null
}
status=0
start_backend appium
.venv/bin/python run.py --output "$RUN/appium" || status=1
start_backend walker
.venv/bin/python ../playwright-mobile-walker/walker.py --output "$RUN/walker" || status=1
# Risk matrices have 219 logical cases each; CI executes 13 each by default.
# Full execution is explicit (ORDERFLOW_RISK_SELECTION=all) and intended for a long-running isolated lab.
start_backend appium-risk
.venv/bin/python risk_runner.py --selection "${ORDERFLOW_RISK_SELECTION:-ci}" --output "$RUN/appium-risk" || status=1
start_backend walker-risk
.venv/bin/python ../playwright-mobile-walker/risk_walker.py --selection "${ORDERFLOW_RISK_SELECTION:-ci}" --output "$RUN/walker-risk" || status=1
echo "Native test aggregate status=$status; evidence: $RUN"
exit "$status"
