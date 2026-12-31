#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Hosted CI owns exactly one explicitly provisioned disposable emulator.
SERIAL="$(adb devices | awk '$1 ~ /^emulator-[0-9]+$/ && $2 == "device" { print $1 }')"
if [ "$(printf '%s\n' "$SERIAL" | grep -c '^emulator-[0-9]\+$')" -ne 1 ]; then
  echo "Expected one isolated hosted Android emulator" >&2; exit 2
fi
ORDERFLOW_ANDROID_SERIAL="$SERIAL" ORDERFLOW_DISPOSABLE_EMULATOR=1 npm run test:cross

# Bounded matrix slice follows the established cross-surface smoke on the same CI-owned emulator.
ORDERFLOW_ANDROID_SERIAL="$SERIAL" ORDERFLOW_DISPOSABLE_EMULATOR=1 \
ORDERFLOW_CASE_FILTER="${ORDERFLOW_HOSTED_MATRIX_FILTER:-XM-(020|091|109|181)}" npm run test:matrix
