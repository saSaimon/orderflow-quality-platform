# OrderFlow Quality Engineering Platform

An independent fictional multi-tenant order management application and reproducible quality-engineering portfolio. A real browser UI, REST API, SQLite state and native Android client (where supported) are shared by separate test frameworks. It does **not** use employer source code, customer data, production endpoints or credentials.

## Application

```bash
python3.15 app/server.py --port 8767 --db /tmp/orderflow-local.sqlite
# Open http://127.0.0.1:8767
```

The service binds to loopback only. The four intentionally synthetic account tokens select tenant and role. Start each suite with a fresh database and its own port. See [application contract](docs/CONTRACT.md) for API and UI test IDs.

- Actual product and order data, role/tenant isolation, search/filter and pagination.
- Create order with total calculation and idempotent API replay.
- Confirm cancellation, check independent persisted state and audit events.
- Negative authorization, invalid input, foreign-tenant requests and cancellation states.

The product has no payment processing, real identities, or external integrations.

## Baseline application contract check

```bash
python3.15 -m unittest discover -s tests -v
```

[Actual baseline execution](evidence/application-contract.txt).

## Framework portfolio

Each framework has its own runnable entry point, scope, evidence and setup in its suite directory. Browser and native mobile tests exercise the actual synthetic application, not mocked verdicts. Grid, device, and external runner status must be read from the corresponding evidence; preparation is not proof of execution. Perf metrics are local synthetic workload observations, not production capacity.

## Safety and reproducibility

- Never point a load or UI write suite at an employer or production URL.
- Use only the fictional local service and disposable fixtures; no real API keys.
- Local-only artifacts, dependency caches, APK builds, and databases are ignored.
- Report failures and blockers rather than claiming unexecuted tests passed.

## Framework projects and expanded test evidence

The [expanded risk matrix](docs/PORTFOLIO_RESULTS.md#expanded-risk-matrix--january-2027) contains 200–300 independently identified logical cases per expanded framework. See execution scope and unexecuted native coverage before interpreting totals.

### Original executed baseline

| Project | Source | Local result snapshot |
|---|---|---|
| Playwright Python | [Suite](suites/playwright-python/) | 33 Chromium/WebKit passes; Firefox 11 launch setup errors |
| Playwright TypeScript | [Suite](suites/playwright-typescript/) | 33 Chromium/WebKit passes; Firefox 11 launch blocked |
| Advanced Selenium Grid & AI | [Suite](suites/selenium-grid/) | 7/7 Chrome product scenarios, two parallel workers; Grid CI configured |
| Appium + Selenium | [Suite](suites/appium-selenium/) | 4/4 native Android, browser and HTTP scenarios |
| Playwright + Mobile Python Walker | [Suite](suites/playwright-mobile-walker/) | 3/3 scenarios, 39/39 steps |
| Playwright TypeScript + Maestro | [Suite](suites/playwright-maestro/) | 1/1 real cross-surface native journey, 2/2 web-only smoke |
| REST API automation | [Suite](suites/api-automation/) | 24/24 on Python 3.14 and 3.15 |
| Postman/Newman | [Suite](suites/postman-newman/) | 39 requests, 117/117 assertions |
| k6 performance | [Suite](suites/k6-performance/) | 631 requests, 1,250/1,250 checks, four local gates |

[Detailed execution summary](docs/PORTFOLIO_RESULTS.md) · [Risk-based test strategy](docs/TEST_STRATEGY.md) · [Portfolio website](https://sasaimon.github.io/automation/)

Each framework has its own run command and evidence; product, automation and infrastructure failures are kept distinct. Hosted CI is separate from local observations.

**Verified hosted execution:** [Playwright Python 44/44](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281945), [Playwright TypeScript 44/44](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281836), [Selenium Grid 14/14](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281917), [API/Newman CI](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281844) and [k6 CI](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045281860) passed. Native baselines also passed in hosted CI: [Appium/Walker 7/7](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045550971) and [Maestro: 1/1 native, 2/2 web](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53045788972). Expanded native cases are distinct.

### Expanded hosted native execution (independent synthetic app)

- [Appium/Selenium and Walker complete AOSP matrix](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53060066849): 219/219 each, same source 0c1ef6d, eight isolated shards. [Raw evidence and verification](evidence/hosted-native-53060066849/). Historical Google APIs launcher failure remains archived separately.
- [Maestro full native matrix](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53054415080): 198/198 actual cross-surface cases, with 216 native JUnit attachments independently reconciled. [Raw evidence](suites/playwright-maestro/evidence/hosted-full-53054415080/). The prior source predates browser race correction. The [current full post-fix campaign](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53068296701) also passed all 198/198 exact native cross-surface cases, independently reconciled against 216 successful native JUnit attachments across 11 hosted AOSP shards. [Current raw evidence](suites/playwright-maestro/evidence/hosted-full-53068296701/). 18 browser/API cases remain separately verified.
