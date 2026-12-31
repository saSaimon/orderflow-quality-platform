# OrderFlow Postman & Newman API automation

Versioned Postman v2.1 collections execute the real local OrderFlow HTTP/SQLite application, using response IDs, exact state, negative paths, authorization rules and audit reconciliation. Newman 6.2.3 is installed only in its project directory with the checked-in package lock. This is a Postman collection flow, not a paid visual Postman Flows workspace.

## Run the complete risk matrix

From repository root:

```bash
npm ci --prefix suites/postman-newman
python3.15 suites/postman-newman/run_matrix.py --port 8787 --output suites/postman-newman/runs/matrix
python3.15 suites/api-automation/render_matrix_report.py suites/postman-newman/runs/matrix/report.json --output suites/postman-newman/runs/matrix/index.html
```

The runner creates an isolated disposable database, waits for health and invokes the actual Newman CLI. The report groups actual executions by unique case ID, validates every expected request step and assertion, and reconciles final DB row deltas and audit/request integrity. Missing execution/assertion evidence is blocked, not passed. Raw CLI and assertion-level reports are kept in ignored run folders; the logical JUnit and compact JSON expose all individual case results.

## Import and understand

Import [OrderFlow.matrix.postman_collection.json](OrderFlow.matrix.postman_collection.json) into Postman. Each folder is one independently identified scenario; request steps and assertions are not separate test cases. The default baseUrl is loopback port 8787. Start the local app with a **fresh** database before running the complete collection in order. The CLI runner handles that automatically; never point the collection at external or production services.

The [shared 249-case manifest](../api-automation/case_matrix.json) is produced deterministically from documented risk categories: authentication/tenant isolation, SKU/customer/quantity/body/key boundaries, order creation, key conflict/replay, cancellation, audit, search/filter and pagination. This is the same risk catalogue executed independently in two different frameworks, not 498 separate scenarios. Collection generation:

```bash
python3.15 suites/api-automation/build_matrix.py
python3.15 suites/postman-newman/build_matrix_collection.py
```

## Actual expanded results

Newman 6.2.3 / Node v26.15.0 on the local synthetic app:

- **249/249 logical cases passed**, 0 failures, 0 blocked.
- 450 real HTTP requests and 1,350 assertions passed. These counts are not test case counts.
- Database changes exactly matched expectations: 78 orders, 87 audit events, 78 idempotency records; 0 detected orphan records or duplicate/missing required audit events.
- [Case-level HTML](evidence/matrix/index.html) · [JSON](evidence/matrix/report.json) · [logical-case JUnit](evidence/matrix/junit.xml).

## Original sequential flow

The original 39-request collection remains separately available with its local environment and GUID-scoped flow variables.

```bash
python3.15 suites/postman-newman/run.py --port 8787 --output suites/postman-newman/runs/baseline
```

The separate original run had **39 HTTP requests, 117 assertion passes**, not 39 independent business cases: [JSON](evidence/report.json), [JUnit](evidence/junit.xml), [HTML](evidence/index.html).

All headers/tokens are fictional, scoped to loopback, and results describe the included local fixture only.
