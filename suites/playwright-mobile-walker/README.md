# Declarative Python Walker + native Android + Playwright Python
An original clean-room YAML step interpreter inspired by common data-driven mobile QA patterns. It uses native Appium accessibility IDs, actual Playwright browser interactions and independent local API assertions rather than replaying a stored verdict. No company source, private app or real data is included.

`flows/cross-surface.yml` defines the three scenarios and 39 executable steps: native create and cancel (including dismiss), API field/audit and web reconciliation; beta tenant viewer denial; invalid quantity rejected without creating a record. YAML is parsed with `safe_load`, validated against an explicit operation/field allowlist and resolved through named variable capture and interpolation. Unknown steps, duplicate variables, unsupported methods and non-synthetic accounts fail closed.

## Lint and run
```sh
./suites/appium-selenium/install-local.sh
suites/appium-selenium/.venv/bin/python suites/playwright-mobile-walker/walker.py --lint
./suites/appium-selenium/run-both.sh
```
See mobile-app README for the dedicated emulator and build. To run this suite alone, keep test-only backend and isolated Appium server on ports 8774/4725, then run
```sh
suites/appium-selenium/.venv/bin/python suites/playwright-mobile-walker/walker.py --output suites/playwright-mobile-walker/runs/unique-run
```
Reports JSON + JUnit XML include per-step outcomes and independent observations. Failure screenshots are generated locally. A successful YAML lint is explicitly not a native or cross-surface execution.

## Verified local result
2026-12-31 UTC / Jan 1, 2027 local: **3/3 scenarios, all 39 of 39 executable YAML steps passed** on the dedicated API 36 Android emulator, local Appium/UIAutomator2, Playwright Chrome and actual local backend. See [JSON report](evidence/local-report.json) and [JUnit](evidence/local-junit.xml). This is independent synthetic local evidence, not employer QA or device/browsers beyond this tested configuration.

## Expanded risk matrix: 219 declarative logical scenarios

The original hand-authored `flows/cross-surface.yml` is still the three-flow native/Web/API smoke proof. The new `flows/risk-matrix.yml` provides a deterministic high-level YAML catalogue of 219 executable risk scenarios with explicit IDs, title, risk, parameters, layer and targeted CI membership. `risk_walker.py` loads only the fixed generated catalogue (rejecting unknown or mutated YAML), delegates native and API contract assertions to the shared risk runner, and uses its own **Playwright Python** browser adapter for web verification, cancellation, role controls, session logout, and empty search checks. This intentionally shares the synthetic contract data and native fixture plumbing with the Appium/Selenium project; browser engines, report IDs, YAML parser and suite execution are separate.

Scope is 60 valid quantity/product/tenant creations; 26 native validation/normalization cases; 36 cancel/lifecycle; 32 access/role/tenant; 44 API invalid; 12 idempotency; 9 state guards. Total **219 unique logical cases**, not steps or browser permutations. See `risk-manifest.json` for filterable IDs.

```bash
# Repository root; no emulator required for the following lints.
suites/appium-selenium/.venv/bin/python suites/appium-selenium/risk_matrix.py
suites/appium-selenium/.venv/bin/python suites/playwright-mobile-walker/risk_walker.py --lint --selection all
# Once dedicated local emulator and suite-local drivers are ready:
suites/appium-selenium/run-both.sh
# With isolated backend/Appium/emulator already running, target specific YAML cases:
suites/appium-selenium/.venv/bin/python suites/playwright-mobile-walker/risk_walker.py --case PW-RISK-001 --output /tmp/orderflow-walker-example
```

Defaults to the bounded 13-case CI selection; explicit `--selection all` or repeatable `--case` / `--group` are available. Isolated execution writes JUnit, JSON with attempted and unexecuted cases, and failure screenshots. This is not a claim of 219 passing tests.

**Evidence boundary:** original local native/Playwright Walker proof remains 3/3 actual scenario passes (39/39 steps, see `evidence/local-report.json`). Expanded 219-case YAML catalogue passed static validation; 0 expanded full native/browser runs locally at the time of expansion. The shared local backend projection passed 114 complete API-only data checks, but those are not Playwright or native passes. The hosted CI subset and subsequent full isolated runs must produce real evidence before counting additional cross-surface cases.

### Manual hosted full-matrix run

The shared **Native Android full risk matrix (manual shards)** GitHub workflow executes this suite's 219 PW-RISK IDs in four disjoint 54/55-case standard hosted Linux jobs, separate from the four Appium/Selenium jobs. Max parallelism is two overall; fresh synthetic database and disposable AVD per shard. Automatic push CI stays bounded at 13 selected cases. See [Appium/Selenium manual workflow instructions](../appium-selenium/README.md#manual-hosted-full-matrix-workflow) for dispatch/download/reconciliation commands. No full-matrix pass is inferred from shard lints, setup, selected IDs or missing artifacts.

### Hosted full matrix infrastructure diagnosis and targeted retest

[Original run 53049470830](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53049470830): Walker 110 PASS, 54 FAIL, 55 NOT_RUN. All four Appium/Selenium shards passed (219/219). Original Walker shard 1 never entered a case because ADB went offline during Appium setup; shard 3's 54 recorded failures were identical native account identity timeouts. First and last failure screenshots show an unrelated **Pixel Launcher isn't responding** modal blocking the synthetic application's login page. These source verdicts remain unchanged; no case is retroactively converted to PASS. See [diagnosis and original screenshots](evidence/hosted-full-53049470830/diagnosis.json).

Manual **Walker targeted infrastructure retest (109 cases)** uses the same unchanged case manifest IDs in shards 1 and 3, but a lean AOSP API34/default emulator image (APK minSDK 26), stable ADB/boot/package-manager and native login readiness checks. The driver fails closed if the exact launcher ANR is observed, saves evidence, and does **not** dismiss system or product dialogs. ADB offline during Appium session setup may be retried only once before any logical case executes. Other errors remain unchanged. A targeted run's aggregate is separate: 109 selected, 329 not selected; it never declares a complete 438-case pass or combines results across commits/environments automatically.

```bash
gh workflow run orderflow-native-walker-retest.yml --repo saSaimon/orderflow-quality-platform --ref main
# After verified run completion:
gh run download <run-id> --repo saSaimon/orderflow-quality-platform --name walker-targeted-retest-aggregate --dir walker-retest-evidence
```

[Actual targeted retest 53054817666](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53054817666) passed 109/109 selected cases. The original 110 passes and exact 109 targeted passes reconcile the 219 distinct IDs observed passing across both environments; not a single full clean run. See [case reconciliation](evidence/hosted-full-53054817666/reconciliation.json).

**Complete single-campaign AOSP rerun:** [53060066849](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53060066849) 219/219 on the same source and lean AOSP 34 image family in four independent shards. This is no longer merely a cross-run reconciliation. Original 110 PASS/54 FAIL/55 NOT_RUN and the 109 targeted retest remain unchanged. [Verified aggregate and raw reports](../../evidence/hosted-native-53060066849/).
