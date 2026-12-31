# OrderFlow API contract & lifecycle automation

A runnable Python framework with typed HTTP client, unittest, and independent read-only SQLite reconciliation. It starts the real local OrderFlow HTTP/SQLite application with a fresh database, rather than faking responses. No third-party Python packages or external services are required.

## Run the expanded matrix

From the repository root:

```bash
python3.15 suites/api-automation/run.py --port 8786 --output suites/api-automation/runs/matrix
python3.15 suites/api-automation/render_matrix_report.py suites/api-automation/runs/matrix/report.json --output suites/api-automation/runs/matrix/index.html
```

The runner rejects an occupied port, creates a disposable isolated DB, waits for HTTP health, and stops only its own server. An exit code of 1 blocks the gate if any case fails, errors, skips or does not execute. JSON contains each case ID, title, risk area, measured HTTP status for each actual step and expected/actual database row changes. JUnit contains one test case per logical scenario.

## Case design

**249 independently scheduled, executable case IDs** in [case_matrix.json](case_matrix.json). The same reviewed risk model is separately executed by the Postman/Newman framework; these are not 498 distinct business scenarios. HTTP calls, assertions and repeated runtime runs do not inflate case counts.

| Risk group | Logical cases |
| --- | ---: |
| Authentication | 25 |
| Authorization / tenant isolation | 30 |
| Quantity validation | 17 |
| Customer validation | 13 |
| SKU validation | 12 |
| Invalid/missing body | 14 |
| Invalid idempotency key | 5 |
| Valid order creation and boundaries | 27 |
| Replay, conflict, key tenancy | 20 |
| Cancellation and audit | 31 |
| Query validation | 19 |
| Search | 24 |
| Pagination | 12 |
| **Total** | **249** |

Each multi-step scenario uses real order IDs from the create response where applicable. Positive paths check exact totals, state, authorized read-back and events. Negative paths verify response errors and no unintended order/event/request changes through per-case DB deltas. Expected fixtures, risk partitions and explicit assertions are declared in [build_matrix.py](build_matrix.py); the manifest is not an execution log. Deterministic regeneration:

```bash
python3.15 suites/api-automation/build_matrix.py
python3.15 suites/postman-newman/build_matrix_collection.py
```

## Actual expanded execution evidence

- Python 3.15.3: **249/249 PASS**, [interactive HTML](evidence/matrix/index.html), [JSON](evidence/matrix/report.json), [logical JUnit](evidence/matrix/junit.xml).
- Python 3.14.11: **249/249 PASS**, [JSON](evidence/matrix/report-python314.json), [logical JUnit](evidence/matrix/junit-python314.xml).

## Original baseline and concurrency diagnosis

The original 24-case contract suite remains separately executable:

```bash
python3.15 suites/api-automation/run.py --suite baseline --port 8786 --output suites/api-automation/runs/baseline
```

Original evidence: [Python 3.15.3 24/24](evidence/report.json), [Python 3.14.11 24/24](evidence/report-python314.json), [HTML](evidence/index.html), [concurrency diagnosis](evidence/diagnostic.md). Its 8-thread same-key race verifies exactly one create, seven replays and one audit event. Original cases overlap with portions of the matrix and must not be added to the expanded case count as new risk coverage.

All results apply to the included fictional local fixture only. No employer data, real credentials, external network or production performance claims.
