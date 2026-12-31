# Native Appium + Selenium cross-surface QA
Real Python Appium UIAutomator2 sessions on a dedicated Android emulator, Selenium Chrome headless UI checks and independent HTTP reconciliation of the same synthetic tenant/order database.

## Run
1. Build the native APK and start the exclusive OrderFlow emulator following `../../mobile-app/README.md`.
2. Install dependencies locally (no global Appium install). JDK 17, Android SDK/ADB, Node 26, Python 3.14, and Chrome are prerequisites.
```sh
./suites/appium-selenium/install-local.sh
export ORDERFLOW_DEVICE=emulator-5580
export ORDERFLOW_TEST_AVD=orderflow_synthetic_api36
./suites/appium-selenium/run-both.sh
```
The runner checks the AVD name and serial; refuses physical devices and non-local endpoint URLs. The helper starts isolated test backend/SQLite and Appium bound to 127.0.0.1, executes both suites, stops only its managed server and Appium processes. It leaves the caller-owned emulator running. Set ORDERFLOW_CHROME if Chrome is in another location. Selenium Manager supplies compatible driver when needed.

## Coverage and evidence
- MOB-01: real native and web manager login; tenant isolation and cross-tenant HTTP 404.
- MOB-02: native order creation, HTTP field/price verification, cross-tenant isolation and Selenium web reconciliation.
- MOB-03: dismiss/confirm cancellation, actual REST state transition, web status and exact audit event cardinality.
- MOB-04: viewer has no native write controls, forbidden API write and unchanged web status.

Case-level JSON and JUnit XML contain observed status and duration; screenshots on failure remain in ignored local run directories. Do not claim a run passed based on APK build, static checks or CI config. Full backend/driver logs are local only; metadata in public report is synthetic. The initial local run verified one tenant/login case, then the separate emulator disconnected mid-run; this is an infrastructure interruption, not evidence of an application defect. See latest published evidence for any later verified result.

## Verified local result
2026-12-31 UTC / Jan 1, 2027 local: **4/4 actual native Appium + Selenium + REST scenarios passed** on the dedicated Android API 36 emulator, Chromium/Chrome browser and fresh synthetic SQLite database. The second execution found a stale DOM row race in the Selenium test during asynchronous table refresh; explicit fresh-row polling corrected the test, and a third fresh DB execution passed all four cases. See [JSON](evidence/local-report.json) and [JUnit](evidence/local-junit.xml). This is local synthetic evidence, not employer QA, iOS, or additional untested browser/device configurations.
