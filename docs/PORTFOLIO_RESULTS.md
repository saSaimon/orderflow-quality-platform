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

The Mac Firefox setup issue did not reproduce in hosted Linux CI. The original local reports are preserved. Native hosted environment setup is distinct from successful local emulator runs.
