#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# This entry point is for provisioned hosted runners only. Local native uses the explicit normal runner.
if [[ "${GITHUB_ACTIONS:-}" != true || ! "${ORDERFLOW_SHARD_ID:-}" =~ ^[0-9]{2}$ ]]; then
  echo 'Hosted full-shard execution requires a named shard on GitHub Actions' >&2; exit 2
fi
OUT=".runs/full-shard-evidence"
mkdir -p "$OUT"
node --experimental-strip-types scripts/full-matrix-plan.mjs --shard "$ORDERFLOW_SHARD_ID" > "$OUT/expected-shard.json"
FILTER="$(node --experimental-strip-types scripts/full-matrix-plan.mjs --filter "$ORDERFLOW_SHARD_ID")"
SERIAL="$(adb devices | awk '$1 ~ /^emulator-[0-9]+$/ && $2 == "device" { print $1 }')"
rc=0
if [[ ! "$SERIAL" =~ ^emulator-[0-9]+$ ]]; then
  echo 'Expected exactly one hosted disposable emulator' >&2
  rc=2
else
  ORDERFLOW_ANDROID_SERIAL="$SERIAL" ORDERFLOW_DISPOSABLE_EMULATOR=1 \
  ORDERFLOW_CASE_FILTER="$FILTER" ORDERFLOW_MATRIX_GLOBAL_TIMEOUT_MS=1200000 npm run test:matrix || rc=$?
fi
# No retries. Always produce a shard report from actual runner evidence, including blocked/missing cases.
shopt -s nullglob
runs=(.runs/cross-matrix-*)
RUN=''
if [[ ${#runs[@]} -eq 1 ]]; then RUN="${runs[0]}"; else
  echo "Expected exactly one native run directory, found ${#runs[@]}" >&2; rc=2
fi
report_rc=0
node --experimental-strip-types scripts/full-matrix-results.mjs shard "$ORDERFLOW_SHARD_ID" "$RUN" "$OUT" || report_rc=$?
if [[ "$rc" -ne 0 ]]; then exit "$rc"; fi
exit "$report_rc"
