# Selenium Grid · Python UI & API integration

Independent synthetic OrderFlow automation. This suite drives the actual storefront UI through Selenium WebDriver, checks independent HTTP service records, and emits authentic screenshots, DOM, JUnit and JSON evidence. It has **no employer data or proprietary application access**.

## Executed evidence

- **Local Chrome product suite: 7/7 passed**, two actual parallel pytest-xdist workers, Chrome 159.0.8154.113, Python 3.15.3 and Selenium 4.40.0. [JSON summary](evidence/local-chrome/summary.json) · [JUnit](evidence/local-chrome/junit.xml) · [browser capabilities](evidence/local-chrome/browser-sessions.json).
- [Create and API reconciliation screenshot](evidence/local-chrome/test_ui_create_reconciles_with_api_and_relogin.png) · [confirmed cancellation screenshot](evidence/local-chrome/test_cancel_confirmation_dismiss_then_commit.png).
- Initial run had one genuine **test synchronization failure**, not a product defect. The system had created the order but the browser DOM was replacing its rows; the POM was corrected to wait for the new order/success response, requery rows and avoid stale handles. The original failed [summary](evidence/framework-stale-failure/summary.json), [DOM/screenshot](evidence/framework-stale-failure/), and separate [local AI triage draft](evidence/framework-stale-failure/ai-triage.json) are retained.
- A separate opt-in **intentional failure probe** returned one failed test by design; verified real screenshot, DOM and [failure evidence](evidence/diagnostic-probe/). It is excluded from product suite totals. Its [local AI diagnostic](evidence/diagnostic-probe/ai-triage.json) is advisory, not a verdict.

The published machine-readable local artifacts preserve actual case names, counts, outcomes and timings; local home/workspace strings and runner hostname were masked, and ephemeral browser session identifiers omitted. All data in screenshots/DOM is synthetic.

## Coverage

| Scenario | UI action and independent oracle |
|---|---|
| Viewer permission | Orders visible, create/cancel hidden, HTTP write denied, seed unchanged |
| Tenant isolation | Cross-tenant search hidden, HTTP 404, browser account switch |
| Create and relogin | Create actual order; product, customer, amount, status, API and audit event reconcile |
| Cancel confirmation | Dismiss does not write; explicit confirmation changes state; exactly one cancel event |
| Search/status | Expected visible order set and empty results under incompatible filters |
| Pagination | Seven isolated fixture orders, API-derived newest-first ordering, two pages with no overlaps |
| Validation | Out-of-range quantity error; no invalid order persisted |

POM uses stable data-testid locators, explicit condition-based waits, no fixed UI sleeps. Each case owns unique fixture customer IDs; parallel workers share only the synthetic instance, and never cancel seed orders. API-created fixtures are clearly distinguished from UI-triggered writes.

## Run locally

Requires Python 3.14 or 3.15 and installed Chrome (or Firefox). Selenium Manager resolves the matching driver and stores it in the **suite-local ignored virtual environment**. No global package install. Runner starts its own app on assigned loopback port 8771 with a fresh temporary SQLite database; it shuts down only its own process and removes that temporary database.

From repository root:
```bash
ORDERFLOW_WORKERS=2 bash suites/selenium-grid/run.sh
```
For alternative Python: `ORDERFLOW_PYTHON=python3.14`. For a different unused **local** port: `ORDERFLOW_PORT=8775`. Default run evidence is in a new `runs/` directory; choose another with `ORDERFLOW_EVIDENCE_DIR`. The runner rejects non-loopback app targets and existing local apps unless the caller explicitly manages a disposable test instance with `ORDERFLOW_APP_EXTERNAL=1`.

## Real remote Grid in CI

The repository workflow `.github/workflows/orderflow-selenium.yml` starts the official Selenium standalone Chrome and Firefox images, version 4.40.0, as separate Linux runner jobs. Each uses two genuine remote WebDriver sessions via `webdriver.Remote` and pytest-xdist. Linux host networking lets the browser containers access the application bound to the runner's loopback address. The workflow records browser capabilities, Grid logs, JUnit and JSON as artifacts.

The supplied local Mac lacks Docker, so the **local evidence is actual Chrome WebDriver, not remote Grid**. Remote CI results are only confirmed after the corresponding public GitHub Actions jobs finish.

To use an existing local Linux Grid instance (app and Grid must both be reachable from the browser containers):
```bash
ORDERFLOW_GRID_URL=http://127.0.0.1:4444 ORDERFLOW_BROWSER=chrome ORDERFLOW_WORKERS=2 bash suites/selenium-grid/run.sh
```

## Screenshot/DOM failure capture and local AI triage

A diagnostic test intentionally fails on a known seed state. Run it separately; exit code 1 is expected:
```bash
bash suites/selenium-grid/run.sh --diagnostic-probe -m diagnostic
```
The failure retains browser screenshot, DOM and metadata. With a running local Ollama service and installed `qwen2.5:1.5b`:
```bash
python3.15 suites/selenium-grid/triage.py suites/selenium-grid/evidence/framework-stale-failure/failure.json --output /tmp/selenium-ai-triage.json
```
Only synthetic metadata is sent to the local model. The model's suggestions may be incorrect or overcautious; the original pytest verdict, screenshot and DOM are authoritative and unchanged. No retry or AI answer automatically changes the release result.

## Expanded browser contract matrix

244 additional independently identified browser/API risk cases plus seven legacy regressions: **251/251 passed** in actual local headless Chrome using two parallel WebDriver workers (145.08s). Each expanded case has its own browser observation and independent HTTP evidence. The prior hosted 14/14 Grid baseline remains separate; the expanded remote Chrome/Firefox run is not yet verified.

- [Standalone interactive report](evidence/expanded/report.html)
- [Case inventory](case-inventory.json) and [executed case CSV](evidence/expanded/case-results.csv)
- [Strict evidence verification](evidence/expanded/verification.json)
- [JUnit](evidence/expanded/junit.xml) and [summary](evidence/expanded/summary.json)

Run the existing WebDriver entry point; it discovers the expanded matrix by default. The independent verifier checks exact case IDs, result completeness and observations. AI diagnostic advice does not determine pass/fail.
