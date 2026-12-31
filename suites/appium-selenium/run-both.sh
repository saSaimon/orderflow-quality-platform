#!/usr/bin/env bash
# The emulator is already started by the caller; only stop the two processes started here.
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"
RUN="${ORDERFLOW_EVIDENCE:-$ROOT/suites/appium-selenium/runs/$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$RUN"
TMP=$(mktemp -d)
"${BACKEND_PYTHON:-python3.14}" app/server.py --port 8774 --db "$TMP/orderflow.sqlite" >"$RUN/backend.log" 2>&1 &
backend=$!
cd suites/appium-selenium
export APPIUM_HOME="$PWD/.tools/appium-home"
.tools/node_modules/.bin/appium --address 127.0.0.1 --port 4725 >"$RUN/appium.log" 2>&1 &
ap=$!
trap 'kill "$backend" "$ap" 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
 if curl -fsS http://127.0.0.1:8774/health >/dev/null && curl -fsS http://127.0.0.1:4725/status >/dev/null; then break; fi
 sleep 1
done
curl -fsS http://127.0.0.1:8774/health >/dev/null
curl -fsS http://127.0.0.1:4725/status >/dev/null
set +e
.venv/bin/python run.py --output "$RUN/appium"; s1=$?
# Separate fresh DB for Walker; its assertions must never depend on Appium test mutations.
kill "$backend" 2>/dev/null || true
wait "$backend" 2>/dev/null || true
cd "$ROOT"
"${BACKEND_PYTHON:-python3.14}" app/server.py --port 8774 --db "$TMP/walker.sqlite" >"$RUN/walker-backend.log" 2>&1 &
backend=$!
for _ in $(seq 1 30); do curl -fsS http://127.0.0.1:8774/health >/dev/null && break; sleep 1; done
cd suites/appium-selenium
.venv/bin/python ../playwright-mobile-walker/walker.py --output "$RUN/walker"; s2=$?
echo "Appium status=$s1 Walker status=$s2; evidence: $RUN"
exit $((s1 || s2))
