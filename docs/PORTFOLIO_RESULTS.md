# Executed portfolio evidence — local snapshot

All suites below use the actual independently developed OrderFlow HTTP/SQLite application, not employer systems or mock verdicts. Local runs use disposable fictional fixtures.

| Independent framework | Executed local evidence | Scope / caveat |
|---|---|---|
| Playwright Python | 33 scenario executions passed | 22 Chromium (desktop and mobile viewport) + 11 WebKit desktop; 11 Firefox setup errors (browser profile launch, no product assertions executed) |
| Playwright TypeScript | 33 scenario executions passed | 22 Chromium (desktop and mobile viewport) + 11 WebKit desktop; 11 Firefox environment-blocked |
| Selenium Grid + AI diagnostics | 7/7 product scenarios passed | Real local Chrome, two parallel WebDriver workers; remote Chrome/Firefox Grid configured for CI, not yet locally executed. Initial DOM race and deliberate diagnostic probe separately preserved. |
| Appium + Selenium | 4/4 scenarios passed | Real isolated Android API 36 emulator, Chrome Selenium and independent HTTP state |
| Playwright + Mobile Python Walker | 3/3 scenarios; 39/39 steps | Actual native Android Appium, Playwright Chrome and HTTP assertions |
| Playwright TypeScript + Maestro | 1/1 full cross-surface journey passed | Actual Chrome, native Android Maestro, independent API and audit verification; separate 2/2 web-only smoke |
| REST API automation | 24/24 on Python 3.14 and 24/24 on Python 3.15 | Includes eight concurrent idempotency requests and storage oracle; initial Python 3.14 socket backlog finding reproduced, fixed and retested |
| Postman + Newman | 39 requests; 117/117 assertions passed | Actual sequential collection flow, variables, status, roles, validation and lifecycle audit |
| k6 performance | 631 requests; 1,250/1,250 checks passed | Four guarded local profiles, zero unexpected HTTP errors; 26 independent SQLite assertions. Local workload only, not production capacity. |

Application integration baseline: 8/8 on each of Python 3.14 and 3.15.

See each suite README and evidence directory for reproducible commands and exact test records. Hosted CI must be checked separately; no hosted result is claimed by this local snapshot.

## Verified hosted CI (first public commit)

| Workflow | Observed GitHub-hosted result |
|---|---|
| [Playwright Python](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281945) | **44/44 passed**: Chromium 22, Firefox 11, WebKit 11. |
| [Playwright TypeScript](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281836) | **44/44 passed**: Chromium 22, Firefox 11, WebKit 11. |
| [Selenium Grid](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281917) | **14/14 passed**: real remote Chrome 7 and Firefox 7, two parallel workers in each browser job. |
| [API & Newman](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281844) | Workflow passed. |
| [k6](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281860) | Workflow passed; local profile measurements remain a separate snapshot. |
| [Application contract](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281929) | Both Python matrix jobs passed. |
| [Native Appium/Walker initial run](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281850) | Hosted runner lacked sdkmanager before test execution; SDK setup added for rerun. Actual local native tests passed above. |
| [Maestro initial run](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281830) | Hosted web job passed; native job blocked before execution because sdkmanager was absent. SDK setup added for rerun. Actual local native journey passed above. |

**Hosted native reruns (verified):** [Appium/Selenium and Walker](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045550971) passed actual emulator execution (4/4 + 3/3). [Maestro](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045788972) passed one actual web-to-native persisted-state journey and two web smoke cases. The earlier SDK failures are historical, not current blockers. These runs predate the expanded risk matrices.

The Mac Firefox setup issue did not reproduce in hosted Linux CI. The original local reports are preserved. Native hosted environment setup is distinct from successful local emulator runs.

## Expanded risk matrix — January 2027

This second snapshot separates independently identifiable logical cases from browser permutations, assertions, and test-design-only coverage. All executed reports use a clean synthetic local fixture. Shared business scenarios are exercised through different framework adapters; they are not additive as globally distinct risks.

| Framework | Expanded logical cases | Actual new evidence | Scope |
|---|---:|---|---|
| Playwright Python | 231 | [231/231 passed](../suites/playwright-python/evidence/expanded/index.html) | Local Chromium desktop; 220 additional cases plus 11 original. Expanded hosted browser matrix pending. |
| Playwright TypeScript | 231 | [231/231 passed](../suites/playwright-typescript/evidence/expanded/index.html) | Local Chromium desktop, 2 workers; strict typecheck. Expanded hosted browser matrix pending. |
| Selenium Grid + AI diagnostics | 251 | 251/251 passed ([expanded evidence](../suites/selenium-grid/evidence/expanded/)) | Two local Chrome workers, 244 new IDs plus 7 legacy cases; expanded hosted Grid pending. |
| REST API automation | 249 | [249/249 passed](../suites/api-automation/evidence/matrix/index.html) | Each of Python 3.14 and 3.15; independent SQLite reconciliation. |
| Postman/Newman | 249 | [249/249 passed](../suites/postman-newman/evidence/matrix/index.html) | 450 HTTP steps, 1,350 assertions, reconciled stored state. |
| Appium + Selenium | 219 | [114 API projections passed](../suites/appium-selenium/evidence/expanded-validation.json) | 219 expanded native/browser journeys defined and runnable; none executed yet. Prior 4 native cases passed separately. |
| Playwright + Mobile Walker | 219 | [114 API projections passed](../suites/playwright-mobile-walker/evidence/expanded-validation.json) | Same underlying risk scenarios independently adapted; no expanded native results yet. Prior 3 native cases passed separately. |
| Playwright + Maestro | 216 | [18/18 browser/API cases passed](../suites/playwright-maestro/evidence/matrix-expansion-summary.json) | 198 native cross-surface cases discovered, not yet executed; prior 1 native journey preserved. |
| k6 functional contract matrix | 278 | [278/278 passed](../suites/k6-performance/evidence/contract-index.html) | 341 requests, 1,115 checks, 48 DB checks; 4 distinct load profiles separately documented, not 278 load profiles. |

A passing local result is not production capacity or certification. For native suites, a backend projection is not a native device test. Review the per-case report and the specific run before making a release decision.

## Hosted expanded execution — first expanded commit `3783ba8`

- [Playwright Python](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048244969): 924/924 actual executions across Chromium desktop/mobile (462), Firefox (231) and WebKit (231), representing 231 logical cases.
- [Playwright TypeScript](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048245007): 924/924 actual executions across the same four browser projects; 231 logical cases.
- [API and Newman](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048245015): 249/249 actual cases passed in each framework's hosted job.
- [k6](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048245048): 278/278 sequential functional contract cases passed in hosted CI, distinct from four previous load profiles.
- [Native Appium and Walker](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048245029): 13/13 selected expanded mixed native/browser/API cases passed per suite; 206 of 219 expanded cases in each remain unexecuted on device. Earlier native baseline and local API projections are separate.
- [Maestro](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048245065): web job passed; the native legacy smoke genuinely failed before the expanded matrix reached execution. [Evidence](../suites/playwright-maestro/evidence/hosted-53048245065-failure.json) establishes an Android Pixel Launcher ANR obscured the app. A lean AOSP image and explicit login-readiness gate are configured, pending hosted rerun. No false pass or automatic retry.

- [Selenium expanded Grid](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53048244939): 502/502 real remote browser executions (251 Chrome and 251 Firefox); both jobs verified exact 244 expanded IDs and seven legacy regressions with browser/HTTP observations.
- [Corrected Maestro run](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53049213282): actual native legacy 1/1 and four selected expanded native cases passed, along with 18/18 expanded browser/API and 2/2 legacy web smoke. 194 expanded native cases remain unexecuted. Earlier Pixel Launcher ANR diagnosis remains preserved.
- [Full Appium/Walker matrix](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53049470830): manual execution of eight isolated standard runner shards is underway. The 438 logical cases are scheduled, not yet a verified pass count. Aggregate reports must reconcile exact IDs before updating these claims.

### Full hosted native campaign — first attempt

[Original full matrix run 53049470830](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53049470830) is completed with overall failure (not a release pass). [Actual aggregate](../suites/appium-selenium/evidence/hosted-full-53049470830/aggregate.md) reconciled all 438 scheduled IDs, zero integrity errors. Appium + Selenium: 219/219 passed. Playwright + Mobile Walker: 110 passed, 54 marked failed by source runner, 55 NOT_RUN after an ADB device-offline setup error. Shard 3 investigation is pending; no unobserved cases are credited, and source FAIL verdicts are preserved. The scopes mix native/browser/API tests, not 438 physical-device-only runs. Earlier native subset reports remain separate.

[Full Maestro native matrix](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53054415080) is dispatched against isolated AOSP emulators, 198 planned native IDs. Await strict aggregate for actual verdicts.

### Walker focused retest and cross-run coverage

[Targeted AOSP retest 53054817666](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53054817666) completed with 109/109 selected cases passed, zero failed/not-run within its selected scope. [Reconciliation](../suites/playwright-mobile-walker/evidence/hosted-full-53054817666/reconciliation.json) verifies the same manifest SHA and exact 109 previously nonpassing IDs, disjoint from the original 110 passes. Thus 219/219 unique Walker IDs have an observed passing result across the two recorded runs; not a single full clean run, nor same-environment full pass. The original 54 source FAIL and 55 NOT_RUN are not overwritten. Representative ANR screenshots and diagnosis are retained.

### Real exploratory findings and focused UI correction

Independent [manual QA sample](https://github.com/saSaimon/manual-qa-work-sample) observed 30 of 42 designed cases on source commit `95d1256d3ef45ee3d9cd69887957814257dc9a73`: 28 PASS, two genuine stale-response UI FAIL, 12 NOT_RUN. MQ-034 delayed an Alpha list response under subsequent Beta identity; independent Beta direct read returned 404, indicating stale client display rather than API authorization bypass. MQ-035 delayed processing response overwrote newer shipped filter results. Both independently reproduced with actual browser observations before fix. The scoped UI correction captures immutable session/list request generations, clears stale list state and suppresses stale response/error/mutation updates. [Before-and-after race regression evidence](../suites/playwright-typescript/evidence/race-regression/index.html) includes two original failures, 11/11 targeted post-fix browser passes, exact screenshots and JUnit, full post-fix local Chromium TypeScript 242/242 and Python 231/231 passes. Earlier expanded hosted and native runs reflect their documented immutable source commits. Hosted post-fix regression is separate and pending. These are synthetic demo findings, not a real employer or production vulnerability.
