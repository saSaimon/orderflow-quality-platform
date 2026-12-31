# Local executed k6 evidence

**Scope:** Fresh local synthetic fixtures, each starting with three seeded orders. No production capacity, SLA or load-distribution claim. Local timings are sample observations; parallel unrelated local workload can influence them.

| Profile | HTTP requests | Iterations | Checks passed/total | HTTP p95 (ms) | Unexpected HTTP errors | Tenant integrity | DB oracle | Gate |
|---|---:|---:|---:|---:|---:|---:|---|---|
| [smoke](smoke-local.json) | 26 | 3 | 49/49 | 1.52 | 0.00% | 100% | [PASS](smoke-local-db-oracle.json) (6 assertions) | PASS |
| [baseline](baseline-local.json) | 215 | 30 | 427/427 | 3.16 | 0.00% | 100% | [PASS](baseline-local-db-oracle.json) (6 assertions) | PASS |
| [peak](peak-local.json) | 369 | 52 | 735/735 | 0.65 | 0.00% | 100% | [PASS](peak-local-db-oracle.json) (6 assertions) | PASS |
| [lifecycle](lifecycle-local.json) | 21 | 2 | 39/39 | 0.55 | 0.00% | 100% | [PASS](lifecycle-local-db-oracle.json) (8 assertions) | PASS |

**Aggregate across four independent fixtures:** 631 HTTP requests, 87 iterations, 1250/1250 checks, 4/4 gates passed and 26 independent SQLite assertions. We do not average percentiles across different profile samples. Request counts include setup and teardown. Expected 401/403/404/409 rejections are exact-status contract checks, not unexpected HTTP failures.

**Environment:** Darwin arm64; Python 3.15.3; k6 v1.8.3 (commit/58bbfd8e48, go1.26.11, darwin/arm64). See [environment metadata](environment.json).

This documentation reflects actual local reports. The CI workflow is supplied for reproducibility; hosted status must be verified separately.
