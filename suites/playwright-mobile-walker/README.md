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
