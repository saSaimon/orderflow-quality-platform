# Executed k6 functional contract matrix

**Gate: PASS** — 278/278 uniquely identified functional contract cases passed.

Recorded 2026-12-31T22:19:46.619951+00:00. Sequential data-driven functional contract cases executed by k6 on one fresh synthetic loopback fixture; not load-test scenario count or production capacity.

| Category | Declared | Pass | Fail | Not run | Invalid |
|---|---:|---:|---:|---:|---:|
| Authentication | 32 | 32 | 0 | 0 | 0 |
| Catalog | 5 | 5 | 0 | 0 | 0 |
| Visibility | 32 | 32 | 0 | 0 | 0 |
| Status Filter | 20 | 20 | 0 | 0 | 0 |
| Search | 40 | 40 | 0 | 0 | 0 |
| Combined Filter | 16 | 16 | 0 | 0 | 0 |
| Pagination | 24 | 24 | 0 | 0 | 0 |
| Query Validation | 26 | 26 | 0 | 0 | 0 |
| Create Validation | 54 | 54 | 0 | 0 | 0 |
| Role Denial | 6 | 6 | 0 | 0 | 0 |
| Cancel Validation | 15 | 15 | 0 | 0 | 0 |
| Lifecycle | 8 | 8 | 0 | 0 | 0 |
| **Total** | **278** | **278** | **0** | **0** | **0** |

## Execution measurements

- 338 case-level HTTP requests plus three fixture preflight requests = 341 HTTP requests reported by k6.
- 1115/1115 exact response and contract assertions. Checks and HTTP calls are **not** unique case counts.
- Aggregate measured HTTP p95: 3.122 ms; unexpected HTTP failure rate: 0.00%. These are local sequential sample measurements, not a production latency SLO.
- k6 threshold gate: PASS; exit code: 0.
- Case-log identity reconciliation: PASS; k6 counters reconciled: True. No duplicate, unknown or missing case IDs.
- Independent SQLite oracle: 48/48 checks passed, 9 exact legitimate created/cancelled orders, 12 total orders, 21 audit events, 9 key records. Three original seed orders and their audits were unchanged; no unexpected rows or duplicated keys/audits.

The eight lifecycle cases include multi-request business journeys and nine controlled writes/cancellations. The final database oracle is a separate persisted-state check, not an extra case count. Expected invalid HTTP 400, authentication 401, permission 403, foreign/missing 404 and idempotency/state 409 responses remain exact-status and no-leak assertions, not unexpected HTTP errors.

[View searchable HTML evidence](contract-index.html) · [Case results CSV](contract-local-cases.csv) · [Detailed JSON](contract-local-cases.json) · [Summary](contract-local-summary.json) · [Independent DB oracle](contract-local-db-oracle.json) · [K6 metrics](contract-local-k6.json) · [Design CSV](../contract-cases.csv)

The [four original executed workload profiles](RESULTS.md) are separate observations (631 HTTP requests, 1,250 checks); they are not mixed with this case matrix. CI configuration is present; hosted CI result is not implied. All tests used an isolated local fixture with one VU, explicit pacing, synthetic data and no external target.
