# Quality strategy — OrderFlow

The application is a fictional, runnable local product. All frameworks exercise the same actual behavior: a browser or Android client sends HTTP requests to a tenant-aware service backed by SQLite. This is independent portfolio work, not an employer product or a reimplementation of any proprietary source.

## Risks and techniques

| Risk | Independent verification |
|---|---|
| Wrong tenant or unauthorized write | Role-based UI, direct unauthorized API calls, foreign order lookup, unchanged permitted records |
| Incorrect pricing or invalid quantity | Browser/manual and automated input checks, API total cents and order record |
| Duplicate writes during retry | Idempotency key replay and conflict, concurrent requests, audit event count and storage oracle |
| Cancellation without approval | Dismiss and confirm through browser/native app, API status and audit history |
| UI and backend disagreement | Stable page objects/accessibility IDs; assert actual response and independently read persisted order |
| Browser or mobile regressions | Playwright Python/TypeScript; Selenium Chrome/Grid; native Appium and Maestro; mobile viewport is separately identified |
| Slow or unreliable service | k6 smoke, baseline, peak, lifecycle and thresholds; only guarded synthetic loopback target |
| False confidence in AI diagnostics | Diagnostic assistant receives synthetic failure evidence. It may advise; deterministic checks own verdict. |

## QA execution matrix

- Each suite has its own dependency installation, fresh fixture database, loopback port and output artifacts.
- Test evidence distinguishes PASS, explicit failure, environment-blocked setup, and intentionally failing diagnostic or mutation experiments.
- Browser projects use stable semantic locators and wait for real completion; no arbitrary sleeps for UI state.
- Native Android clients use accessibility identifiers; cross-surface frameworks reconcile through actual HTTP state and audit history.
- Pipeline gates fail on unexpected test failures. A suite that is configured but has not executed is not described as passing.
- Performance numbers are observations from a small local synthetic workload, not a production load capacity or SLA claim.

## Data ownership

All customer names, product records, account tokens, generated order IDs, API endpoints and reports are part of this synthetic system. No company resources, registered user data, real payment system, or live production service is required.
