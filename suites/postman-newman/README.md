# Postman collection & Newman CLI regression

A versioned Postman v2.1 collection drives a **real** loopback OrderFlow API and disposable SQLite database. This is a portable multi-request Postman collection flow (not a paid visual Postman Flows workspace). It transfers response variables, checks negative paths, independently verifies records and reconciles audit events. The package-lock.json pins Newman and transitive dependencies.

## Run with CLI and regenerate
From repository root:
```bash
npm ci --prefix suites/postman-newman
python3.15 suites/postman-newman/run.py --port 8777 --output suites/postman-newman/runs/run-01
```
The runner checks the port, starts only its own fixture, waits for HTTP health, launches the local Newman executable, saves CLI JSON and JUnit, and terminates its server. Exit status is a release gate; a partial/no-assertion execution cannot pass. The concise report.json preserves actual response status, elapsed duration and assertion outcomes without publishing raw request data.

Import the collection and local environment into Postman if you prefer the UI. Start the local application with a fresh DB on port 8777, select the local environment, run the collection **from the beginning in order**. The health pre-request generates a unique GUID for each flow; order ID and snapshot are taken from the actual create response. Do not run this collection against real services.

To regenerate the checked-in JSON files:
```bash
python3.15 suites/postman-newman/build_collection.py
```

## Flow

Health + GUID-scoped test data → authentication/RBAC + catalog → create and capture response → independent GET → replay + conflicting key → list and event reconciliation → tenant/viewer denial → invalid payloads with no persisted writes → pagination setup and assert no gaps/duplicates → confirmed cancellation → independent state and events → verify filters.

The included environment values are **fictional local fixtures**, not actual authentication credentials. Run reports are synthetic tests against the included app and should not be presented as production results or latency SLAs.

## Actual local evidence

Newman 6.2.3 on Node v26.15.0: 39/39 requests executed and 117/117 assertions passed, no failures. [JSON report](evidence/report.json) · [JUnit](evidence/junit.xml) · [HTML report](evidence/index.html). HTTP failure statuses here are intentional contract checks; assertion outcomes determine the verdict.

Generate the HTML view from a real report: `python3.15 suites/postman-newman/render_report.py suites/postman-newman/evidence/report.json --output suites/postman-newman/evidence/index.html`.
