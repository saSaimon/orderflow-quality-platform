# Playwright TypeScript — OrderFlow

An independent browser automation project that runs against the same actual local OrderFlow service as the Python project. TypeScript page objects, scenario fixtures, concurrent workers, separate API setup/oracle, isolated contexts, lifecycle validation, tenant and role boundaries, filters, idempotency, pagination, and invalid-action/form correction coverage. All order and customer values are synthetic.

## Run

From this suite folder:
```sh
npm ci
npm run typecheck
# macOS: official installed Chrome is used if available
npm test
# Linux or bundled browser mode:
npx playwright install chromium
PW_CHANNEL="" npm test
```

Default: Chromium desktop and Pixel 7-sized browser emulation (484 browser executions, 242 current logical scenarios across two projects). Device emulation is **not Android native automation**. Configure an unused port and specific projects:
```sh
npm test -- --port 8773 --projects chromium-desktop,chromium-mobile --out evidence/local-run
npx playwright install firefox webkit
PW_CHANNEL="" npm test -- --projects firefox-desktop,webkit-desktop
```

The launcher starts a fresh disposable SQLite database, verifies service health, refuses a port already in use, and stops only its own service. Report artifacts under `runs/` include HTML, JUnit XML, complete Playwright JSON, summary JSON, attached synthetic UI screenshots and traces/screenshots on failure. Use `npx playwright show-report <output>/html` and `npx playwright show-trace <trace.zip>` for inspection. Change the output name for separate evidence snapshots. No production target or client source.

The browser suites verify application behavior and the related API state, not merely successful browser clicks. The outcome applies only to the local synthetic fixture and tested browser profiles.

## Original 11-case execution snapshot (preserved baseline)

[Interactive case report](evidence/public/index.html) · [Machine-readable report](evidence/public/report.json)

Executed on the local synthetic fixture with Playwright 1.66.1: **33 passes, 11 Firefox startup-blocked, zero application assertion failures among executed cases** (44 scheduled, 11 scenarios across each of four browser profiles). Chrome desktop, Chrome mobile browser emulation, and WebKit desktop each passed 11/11. Firefox 162.0.1 downloaded successfully but failed at browser startup with “Could not find profile folder”; the test bodies never ran. Explicit writable temporary and persistent profile probes also failed. The Firefox result is therefore blocked by local environment, not an application defect. The original [hosted Linux run](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281836) independently passed all 44 browser executions, including Firefox. This is historical evidence for the original eleven-case inventory, not expanded-suite results.

The public report and screenshot copies are derived from the actual test execution. Raw HTML, JUnit, logs and traces remain in the ignored local evidence run folders; public XML copies retain framework status but replace private machine-specific paths/hostname. The report generator is `publish_evidence.py`.

## Original expanded risk matrix (231 logical scenarios; historical snapshot)

The original eleven independently named regression scenarios remain in the
suite. The new `tests/risk_cases.json` is the explicit 220-case contract
inventory, using stable `OF-001`–`OF-220` identifiers. Both language
implementations cover the same business risks independently; they are not 440
different product behaviors. Browser/project repeats are separate executions,
not additional logical cases.

| Risk category | Logical cases | Scope |
| --- | ---: | --- |
| Create/quantity | 60 | Complete finite 1–10 integer domain × 3 catalog SKUs × 2 tenants; totals, audit, persisted data, foreign visibility |
| Invalid quantity | 30 | Empty, negative, zero, fractional, above max × SKU and tenant; rejected write + corrected retry |
| Customer validation | 12 | Minimum and maximum length, trimmed, Unicode, missing/whitespace only × tenant |
| Search | 32 | Exact/partial customer and ID, case, trim, absence × role and tenant; foreign records excluded |
| Role/state | 24 | Manager/viewer × processing/cancelled × product × tenant; controls and API authorization |
| Cancellation lifecycle | 24 | Confirm, dismiss, filter/navigation and logout abandonment × product and tenant; exact state and audit |
| Pagination | 20 | Zero, one, one full page, first overflow, third page × role and tenant; exact independent ordering |
| Idempotency | 18 | Replay, conflicting payload, other-tenant key reuse × SKU and tenant; one order/event per key and tenant |
| **Expanded total** | **220** | Actual browser actions and API-backed checks |
| **Original regressions** | **11** | Existing separately named scenarios remain |
| **Total logical inventory** | **231** | Browser dimensions are not multiplied into this number |

Python and TypeScript each use per-test browser contexts and unique synthetic
fixture IDs. The runner starts and owns a new isolated loopback service and
database per invocation; no employer/customer data or external service is used.
Negative cases are judged by concrete error status and no unintended record,
not by matching a generic warning alone. Local Chromium uses actual Chrome;
mobile is viewport/touch emulation. GitHub Actions executes all four browser
profiles (Chromium desktop/mobile, Firefox desktop, WebKit desktop). The older
44-execution hosted proof and local evidence are preserved separately from
expanded-suite results.

```sh
# Bounded expanded smoke or full desktop Chromium, maximum 2 workers:
npm test -- --port 8783 --projects chromium-desktop --case-filter 'OF-(001|090|159)' --out runs/risk-smoke
npm test -- --port 8783 --projects chromium-desktop --out runs/risk-expanded-chromium
```

## Expanded local execution evidence

[Expanded Chromium desktop report](evidence/expanded/index.html) · [Case CSV](evidence/expanded/case-results.csv) · [JUnit](evidence/expanded/junit-chromium-desktop.xml). These are separate from the original baseline. Recreate from an actual full run using `python publish_expanded_evidence.py`. Expanded cross-browser executions are only claimed after CI completes.

## Deterministic asynchronous response regression (MQ-034 / MQ-035)

Manual exploration independently found two real defects in the fictional local
app: a delayed Alpha response rendered Alpha rows under Beta identity, and an
earlier processing result replaced the shipped result without changing the
selected filter. The automation suite reproduced both on the unpatched app.
Original 231-case evidence above remains historical. The current suite has
**242 logical cases** (231 prior cases + 11 focused network-ordering regressions).

[Actual before/after report](evidence/race-regression/index.html) ·
[Observation JSON](evidence/race-regression/report.json) ·
[Before-fix JUnit](evidence/race-regression/before-junit.xml) ·
[Fixed JUnit](evidence/race-regression/fixed-junit.xml).

The independent Playwright route harness fetches real loopback API responses,
then holds them until the newer browser action completes. Synthetic failures
are injected only in dedicated error cases. The initial run preserved
2/2 failed scenarios and actual before/after screenshots; the fixed focused
run passed 11/11, including stale errors, logout and same-account re-login,
loading/empty/error distinction, delayed create/cancel results, preserving
an applied filter, and active loading ownership. Mutation assertions verify
persisted Alpha state independently while Beta presentation remains isolated.

```sh
npm test -- --port 8783 --projects chromium-desktop --case-filter 'MQ-034|MQ-035|RACE-' --out runs/race-final-fix
```

The historical unpatched screenshots and raw logs are retained separately;
`publish_race_evidence.py` reproduces the portable sanitized report only when
those original raw runs are available. The fix concerns local UI response
ordering, not a claim of production tenant-security validation. Current full
suite evidence is distinct from the original 231-case snapshot.
