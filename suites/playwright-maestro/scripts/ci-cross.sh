#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Hosted CI owns exactly one explicitly provisioned disposable emulator.
SERIAL="$(adb devices | awk '$1 ~ /^emulator-[0-9]+$/ && $2 == "device" { print $1 }')"
if [ "$(printf '%s\n' "$SERIAL" | grep -c '^emulator-[0-9]\+$')" -ne 1 ]; then
  echo "Expected one isolated hosted Android emulator" >&2; exit 2
fi
ORDERFLOW_ANDROID_SERIAL="$SERIAL" ORDERFLOW_DISPOSABLE_EMULATOR=1 npm run test:cross
