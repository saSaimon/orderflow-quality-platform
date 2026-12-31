#!/usr/bin/env bash
# Dedicated hosted/ephemeral emulator must already be running. No external targets.
set -euo pipefail
[[ "$#" -eq 2 ]] || { echo "usage: $0 appium-selenium|playwright-mobile-walker 0..3"; exit 2; }
suite="$1"; shard="$2"
[[ "$suite" == appium-selenium || "$suite" == playwright-mobile-walker ]] || { echo "invalid suite"; exit 2; }
[[ "$shard" =~ ^[0-3]$ ]] || { echo "invalid shard"; exit 2; }
cd "$(dirname "$0")/../.."
ROOT="$PWD"
RUN="${ORDERFLOW_EVIDENCE:-$ROOT/mobile-app/build/full-matrix/$suite-$shard}"
mkdir -p "$RUN"
TMP=$(mktemp -d)
backend="";ap=""
cleanup() {
  if [[ -n "$backend" ]]; then kill "$backend" 2>/dev/null || true; wait "$backend" 2>/dev/null || true; fi
  if [[ -n "$ap" ]]; then kill "$ap" 2>/dev/null || true; wait "$ap" 2>/dev/null || true; fi
  rm -rf "$TMP"
}
trap cleanup EXIT
# Never use an arbitrary physical or real-work device.
expected="${ORDERFLOW_TEST_AVD:-orderflow_synthetic_full_ci}"
device="${ORDERFLOW_DEVICE:-emulator-5554}"
[[ "$device" =~ ^emulator-[0-9]+$ ]] || exit 2
actual="$(adb -s "$device" emu avd name | head -n1 | tr -d '\r')"
[[ "$actual" == "$expected" ]] || { echo "Refusing unexpected AVD"; exit 2; }
export ORDERFLOW_TEST_AVD="$expected" ORDERFLOW_DEVICE="$device"
export ORDERFLOW_BASE=http://127.0.0.1:8774 ORDERFLOW_MOBILE_BASE=http://10.0.2.2:8774 ORDERFLOW_APPIUM=http://127.0.0.1:4725
"${BACKEND_PYTHON:-python3.14}" "$ROOT/app/server.py" --port 8774 --db "$TMP/risk.sqlite" >"$RUN/backend.log" 2>&1 &
backend=$!
cd "$ROOT/suites/appium-selenium"
export APPIUM_HOME="$PWD/.tools/appium-home"
.tools/node_modules/.bin/appium --address 127.0.0.1 --port 4725 >"$RUN/appium.log" 2>&1 &
ap=$!
for _ in $(seq 1 60); do
  curl -fsS http://127.0.0.1:8774/health >/dev/null && curl -fsS http://127.0.0.1:4725/status >/dev/null && break
  sleep 1
done
curl -fsS http://127.0.0.1:8774/health >/dev/null
curl -fsS http://127.0.0.1:4725/status >/dev/null
if [[ "$suite" == appium-selenium ]]; then runner=risk_runner.py; else runner=../playwright-mobile-walker/risk_walker.py; fi
.venv/bin/python "$runner" --selection all --shard-index "$shard" --shard-count 4 --output "$RUN/results"
