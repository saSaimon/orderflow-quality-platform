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

## Expanded executable risk catalogue (219 logical cases)

`risk-manifest.json` is a deterministic scenario inventory; `risk_matrix.py` generates it and the independently executable Playwright/Walker YAML catalogue. No case is inflated by counting individual assertions, browser/device permutations, or repetitions. Exhaustive combinations of the finite quantity domain, three product prices, and two authorization tenants are intentionally tested as actual distinct records. Direct API invalid JSON inputs are distinct from native-form validation because the mobile numeric keyboard cannot express them.

| Group | Cases |
|---|---:|
| Valid order creation / exact quantity × SKU × tenant pricing | 60 |
| Native invalid quantity | 10 |
| Native invalid customer | 6 |
| Native valid customer normalization/boundaries | 10 |
| Cancellation confirmation, dismissal, replay and surface reconciliation | 36 |
| Identity, roles, tenant isolation, session/account switching | 32 |
| Direct API input-validation bypass cases | 44 |
| Idempotency, collisions and viewer write denial | 12 |
| State guards and immutable audit | 9 |
| **Total** | **219** |

Run from repository root with previously provisioned suite-local dependencies:

```bash
# No Android or browser execution: validate deterministic matrix and selection.
suites/appium-selenium/.venv/bin/python suites/appium-selenium/risk_matrix.py
suites/appium-selenium/.venv/bin/python suites/appium-selenium/risk_runner.py --lint --selection all
# Actual local HTTP/SQLite projections, not native/browser runs.
suites/appium-selenium/.venv/bin/python suites/appium-selenium/test_risk_matrix.py
# Start only the dedicated synthetic emulator and use the existing isolated run script.
# Executes original 4+3 scenarios and 13 targeted new cases for each project.
suites/appium-selenium/run-both.sh
# Explicit long-running run for both complete catalogues (fresh DB per suite).
ORDERFLOW_RISK_SELECTION=all suites/appium-selenium/run-both.sh
# With dedicated backend/Appium/emulator already running, execute chosen Appium cases.
suites/appium-selenium/.venv/bin/python suites/appium-selenium/risk_runner.py --case AS-RISK-001 --output /tmp/orderflow-appium-example
```

`--group` selects named risk families; `--case` can be repeated for IDs. With no selection flags, the bounded 13-case CI subset is run. A complete matrix may take a long time; the CI intentionally does **not** imply that all 219 cases ran. The risk runner uses a dedicated real native UIAutomator session, Selenium Chromium and direct API/audit reconciliation. Web controls and native accessibility IDs must remain consistent with the app contract. The shipped seed check executes first to avoid the native top-10 list boundary. Each mutating scenario creates unique synthetic fixtures; suites never depend on each other's writes. The actual run writes JSON, JUnit and screenshots for failures. JSON explicitly includes NOT_EXECUTED for all unattempted inventory entries, and setup errors are separate. JUnit records only attempted cases plus any setup error.

**Evidence boundary:** original local Appium/Selenium smoke remains 4/4 actual pass (see `evidence/local-report.json`). Expanded matrix was added afterward: 219 designed/runnable logical cases, 13 selected in CI, 0 expanded full native/browser cases executed locally as of the expansion. A fresh local backend projection independently passed 114 data-driven checks (60 valid price/quantity, 44 rejected inputs, 10 customer normalizations). That is **API-only partial evidence, not a full cross-surface run**. Runtime UI/browser claims require actual report artifacts. No existing or personal emulator was restarted for the expansion.

### Manual hosted full-matrix workflow

For a complete run without using the Mac's emulator, use GitHub Actions → **Native Android full risk matrix (manual shards)** → **Run workflow**. This uses eight independent standard Linux hosted jobs, four per suite, maximum parallelism two and a 60-minute timeout per shard. Each shard has a distinct 54/55-case ID set, fresh synthetic DB and dedicated disposable AVD. Original automatic push CI remains the bounded 13-case selection per suite.

```bash
# Owner-authorized manual dispatch, after review/publish:
gh workflow run orderflow-native-full-matrix.yml --repo saSaimon/orderflow-quality-platform --ref main
# Inspect the run, then download its evidence by verified run ID:
gh run download <run-id> --repo saSaimon/orderflow-quality-platform --pattern 'risk-*' --dir shard-artifacts
gh run download <run-id> --repo saSaimon/orderflow-quality-platform --name full-native-risk-aggregate --dir full-risk-aggregate
# Reconcile independently (same commit as the workflow run):
python3 suites/appium-selenium/risk_shards.py --output shard-plan.json
python3 suites/appium-selenium/aggregate_risk_shards.py --artifacts shard-artifacts --output reconciled
```

Aggregate validates suite/shard metadata, manifest digest, exact selected IDs, no duplicate or off-shard executed IDs, observed verdicts and summary arithmetic. It emits per-suite PASS/FAIL/NOT_RUN totals and exact case IDs; BLOCKED is included in NOT_RUN and tracked separately as an infrastructure attempt. Missing artifacts or failed setups remain NOT_RUN and fail the complete-pass gate. The aggregate is produced even for partial or failed shards where the workflow remains able to run. Case-ID partitioning and aggregation unit fixtures were locally validated; no full hosted execution is implied by that validation.

**Complete AOSP hosted rerun:** [53060066849](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53060066849) 219/219 exact case IDs and 219/219 actual JUnit pass; four isolated shards on source 0c1ef6d. [Aggregate + raw shard proof](../../evidence/hosted-native-53060066849/).
