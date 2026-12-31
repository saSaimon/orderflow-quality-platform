# Playwright TypeScript + Maestro: cross-platform order integrity

**Independent runnable project** using the shared fictional OrderFlow native Android application and localhost web/API service. Browser and native UI automation are separate drivers, combined into one evidence-driven user journey. No real client apps, accounts, credentials, or data.

## Why this test

A user may create an order on the website then act on it on a mobile app. A superficial “success” toast is not enough: native confirmation must update the *same* order, without duplicate writes or cross-tenant exposure.

| Stage | Driver / independent assertion |
|---|---|
| Create | Playwright Chromium opens web UI, logs in as the fictional manager, submits order; reads response ID and verifies the visible order row |
| Initial oracle | Playwright API request confirms HTTP 200, the actual tenant/customer/SKU/quantity/price/status, and exactly one created audit event. Beta receives 404 for order and audit. |
| Dismiss | Maestro launches the installed native Android APK with a localhost endpoint, finds **that specific order ID**, opens native confirmation, presses Keep order |
| No unintended write | Separate API request confirms processing; audit still contains exactly one created event |
| Confirm | Maestro opens confirmation again and cancels through native UI, asserts unique success message and status |
| Persisted outcome | API confirms cancelled, exactly one created + one cancelled event, and continued tenant isolation |
| Reconcile | Playwright refreshes the browser search and verifies the same order ID is cancelled with no cancel action available |

The cross-surface test runs both native YAML flows and fails if either lacks a real Maestro JUnit report or if independent state/audit checks fail. Tests use a fresh database, fixed loopback port, explicit waits, deterministic assertions and unambiguous synthetic data. Trace and screenshot artifacts capture failure evidence; no AI scoring changes verdicts.

## Run

Requirements: Python 3.15 (or 3.14 via `PYTHON=python3.14`), Node.js ≥22, npm, and Chromium. All dependencies are scoped to this suite. The runner automatically uses installed Google Chrome on macOS; otherwise install Playwright Chromium.

```bash
cd suites/playwright-maestro
npm ci
npx playwright install chromium  # unnecessary if using installed Google Chrome
npm run typecheck
npm run test:web
```

Web-only runs two actual browser/API cases; it **does not** count as mobile coverage. It creates and cancels a new order with independent API audit checks and verifies a viewer's scope. The runner refuses an already occupied port and never points at an external host.

### Android cross-surface (full)

Install Android SDK platform/build tools API 36 and JDK 17. Build the test-only native app from the repo root:

```bash
bash mobile-app/build.sh
```

Install [Maestro CLI](https://docs.maestro.dev/maestro-cli/how-to-install-maestro-cli) version 2.14.0 or a compatible release. To keep the official release entirely in this suite, download it directly (macOS/Linux):

```bash
cd suites/playwright-maestro
mkdir -p .tools
curl -fL https://github.com/mobile-dev-inc/maestro/releases/download/cli-2.14.0/maestro.zip -o .tools/maestro.zip
unzip -q .tools/maestro.zip -d .tools
```

Create and boot a **disposable OrderFlow test-owned Android AVD** (API 26+), using Android Studio or avdmanager. Identify its emulator serial with `adb devices`; don't run on a physical or personal/work emulator. Use the exact serial:

```bash
# Replace emulator-5580 with your explicitly selected disposable test emulator.
ORDERFLOW_ANDROID_SERIAL=emulator-5580 \
ORDERFLOW_DISPOSABLE_EMULATOR=1 \
npm run test:cross
```

The runner validates the emulator, verifies the local APK exists, installs only that APK, checks the synthetic login screen in two consecutive UI snapshots before starting tests (without dismissing ANRs), starts an isolated Python service at 127.0.0.1:8775 with a temporary SQLite database, and invokes Playwright and Maestro. Android's emulator bridge uses `http://10.0.2.2:8775`. Maestro has analytics/update checks disabled, no cloud auth, and an isolated JVM home. The script stops only its own service and removes its own fixture DB. It does not shut down your emulator.

Optional environment: `MAESTRO_BIN`, `ORDERFLOW_ADB`, `ORDERFLOW_CHROME_CHANNEL=chrome` (installed Chrome), `PYTHON`. Full mode is intentionally blocked unless a test-owned emulator is explicitly selected. No test result is fabricated if the emulator is unavailable.

## Expanded regression inventory

See [MATRIX.md](MATRIX.md) for 216 new executable cases (198 native cross-surface and 18 browser/API), case IDs and selective runs, and actual-vs-unexecuted evidence. Browser-only expanded matrix: `npm run test:matrix-web`; native matrix: `npm run test:matrix` with an explicit disposable emulator and `ORDERFLOW_CASE_FILTER`.

## Reports and CI

Each run writes `.runs/<mode>-<timestamp>/`:

- `run-summary.json`: verdict, mode, actual runner stats (PASS/FAIL/BLOCKED), browser and Maestro version
- `playwright-junit.xml`, `playwright.json`, `playwright-html/index.html`
- per-flow Maestro JUnit XML, console logs, screenshots, debug metadata
- JSON attachments at each lifecycle step: actual API order and audit state; saved browser/native screenshots.
- `orderflow-service.log`: isolated service output.

See `evidence/` for redacted, actual checked-in observations. CI workflow `.github/workflows/orderflow-maestro.yml` runs browser smoke and a separate emulator-backed full cross-surface job. CI test reports are uploaded as run artifacts; the workflow's availability is not itself passing evidence. Emulator/device execution is reported separately from browser smoke. Hosted CI uses an AOSP system image to avoid unnecessary Google launcher services. Native readiness artifacts distinguish environmental OS modal blockage from OrderFlow startup failure. See `evidence/hosted-53048245065-failure.json` for the retained earlier failed hosted run.

### Framework references

- [Playwright test runner](https://playwright.dev/docs/intro)
- [Maestro CLI options](https://docs.maestro.dev/maestro-cli/maestro-cli-commands-and-options)
- [Maestro Android launch arguments](https://docs.maestro.dev/reference/commands-available/launchapp)
- [Maestro reports and artifacts](https://docs.maestro.dev/maestro-flows/workspace-management/test-reports-and-artifacts)
