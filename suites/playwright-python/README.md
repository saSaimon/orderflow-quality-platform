# Playwright Python — OrderFlow

Actual browser tests of the local fictional OrderFlow web/API application. Tests exercise manager/viewer permissions, tenant isolation, UI create/cancel, cancelled-state persistence and events, search/filter recovery, pagination, form validation and corrected retry, and idempotency. Page objects contain **browser actions**; a separate Playwright API request context sets up and verifies backend state. No proprietary data or external app target.

## Run (macOS, Linux)

From this suite directory:
```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Linux or downloaded browser mode:
python -m playwright install chromium
PW_CHANNEL="" python run.py --engine chromium
# macOS installed Google Chrome (no browser download required):
PW_CHANNEL=chrome python run.py --engine chromium
```

Run a single viewport: `python run.py --profile desktop` or `--profile mobile`. For Firefox/WebKit, run `python -m playwright install firefox` or `webkit` and select the corresponding engine. Mobile means **browser viewport/touch emulation**, not a native phone app.

The runner launches a fresh database and a localhost service at port 8772, refuses an occupied port, waits for health, executes tests, and shuts down only its own service. Change port with `--port` if needed. A browser context is created for each test. HTML/JUnit/JSON reports and passed create-order screenshots are saved in `runs/`; failures produce a screenshot and Playwright trace. Use `--out evidence/local-run` to record a deliberate evidence snapshot. Inspect traces using `python -m playwright show-trace <file.zip>`.

`--engine chromium --profile both` exercises 462 browser executions (231 logical scenarios × 2 browser profiles). Results are local synthetic observations; CI browser execution is documented separately. No production readiness claim.

## Original 11-case execution snapshot (preserved baseline)

[Interactive case report](evidence/public/index.html) · [Machine-readable report](evidence/public/report.json)

Executed on the local synthetic fixture with Playwright 1.66.1: **33 passes, 11 Firefox startup-blocked, zero application assertion failures among executed cases** (44 scheduled, 11 scenarios across each of four browser profiles). Chrome desktop, Chrome mobile browser emulation, and WebKit desktop each passed 11/11. Firefox 162.0.1 downloaded successfully but failed at browser startup with “Could not find profile folder”; the test bodies never ran. Explicit writable temporary and persistent profile probes also failed. The Firefox result is therefore blocked by local environment, not an application defect. The original [hosted Linux run](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281945) independently passed all 44 browser executions, including Firefox. This is historical evidence for the original eleven-case inventory, not expanded-suite results.

The public report and screenshot copies are derived from the actual test execution. Raw HTML, JUnit, logs and traces remain in the ignored local evidence run folders; public XML copies retain framework status but replace private machine-specific paths/hostname. The report generator is `publish_evidence.py`.

## Expanded risk matrix (231 logical scenarios)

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
# Bounded expanded smoke or full single-worker Chromium:
.venv/bin/python run.py --port 8782 --profile desktop --case-filter 'OF-001 or OF-090 or OF-159' --out runs/risk-smoke
.venv/bin/python run.py --port 8782 --profile desktop --out runs/risk-expanded-chromium
```

## Expanded local execution evidence

[Expanded Chromium desktop report](evidence/expanded/index.html) · [Case CSV](evidence/expanded/case-results.csv) · [JUnit](evidence/expanded/junit-chromium-desktop.xml). These are separate from the original baseline. Recreate from an actual full run using `python publish_expanded_evidence.py`. Expanded cross-browser executions are only claimed after CI completes.
