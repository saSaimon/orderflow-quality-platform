# OrderFlow API contract & lifecycle automation

Runnable Python framework with black-box API assertions and a read-only storage oracle using typed HTTP client + unittest. It starts the **actual** local OrderFlow HTTP/SQLite application with an isolated database; no fake request responses. No packages required beyond Python 3.14/3.15. Only loopback HTTP is accepted.

## Run

From repository root:
```bash
python3.15 suites/api-automation/run.py --port 8776 --output suites/api-automation/runs/run-01
```
The runner refuses an occupied port, starts a fresh temporary database, waits for health, generates JSON/JUnit and terminates only its own server. Server logs are kept in ignored run folders. The test case count is determined by the actual run (not predeclared). Exit 1 blocks the gate for any failure, error, skip or missing case record.

## Coverage

- Public health, all protected routes with missing/invalid authentication, catalog and seed contract.
- Tenant isolation (search, list, detail, events, cancellation), RBAC and writes denied to viewers.
- Created order fields, product total calculation, independent read-back and audit event reconciliation.
- Same-key replay and changed-payload conflict, same key in distinct tenants, 8 concurrent same-key requests (exactly one create; seven replay responses; one stored record and event).
- Invalid SKU, quantities, customer and idempotency header; malformed JSON; quantity boundaries; pagination/status/search.
- Explicit cancellation confirmation, shipped/cancelled state transition rejection, cancelled-order persisted state and exact event count.

Assertions are HTTP status + structured body + independent follow-up reads. The final case also reconciles actual orders, idempotency and events tables through a read-only SQLite connection to the runner-owned temporary database. This is a synthetic local fixture, not a production assessment or real customer data. Reported duration is execution time, not a load-testing SLA. See `evidence/` for actual executed report, and `runs/` for new runs.

## Actual local evidence

- Python 3.15.3: [24/24 PASS](evidence/report.json) and [JUnit](evidence/junit.xml).
- Python 3.14.11: [24/24 PASS](evidence/report-python314.json) and [JUnit](evidence/junit-python314.xml).
- [HTML report](evidence/index.html) and [concurrency diagnosis](evidence/diagnostic.md) showing the pre-fix blocked result and final independent reruns.

Generate the HTML view from a real report: `python3.15 suites/api-automation/render_report.py suites/api-automation/evidence/report.json --output suites/api-automation/evidence/index.html`.
