# OrderFlow | k6 quality and performance engineering

A **real k6 load-test harness** against the local synthetic OrderFlow HTTP/SQLite app. It verifies latency, functional contracts, tenant separation, auth boundaries and persisted data, rather than counting a successful status as quality. It intentionally runs **only on a new loopback fixture**; it never sends requests to real customer systems.

## Project architecture

| File | Purpose |
| --- | --- |
| `orderflow.k6.js` | Four isolated workload profiles, typed metrics, expected-status response handling, tenant/data checks, thresholds and structured JSON reports |
| `run-local.sh` | Starts one owned app process and creates a fresh temporary database; stops its process, checks k6 exit code and cleans fixture |
| `verify_db.py` | Independent read-only SQLite reconciliation of original seed rows, order counts, audit events and idempotency rows |
| `install-k6.sh` | SHA-256-pinned official Grafana k6 v1.8.3 installer (inside ignored `bin/`, no global setup) |
| `evidence/` | Actual executed local run JSON and separate database-oracle results |
| `.github/workflows/orderflow-k6.yml` | Ubuntu CI runs independent fresh fixtures and uploads machine-readable evidence |

## Quick start

Prerequisites: Python 3.14+ (tested locally with 3.15.3), curl, shasum, unzip/tar, Bash, macOS ARM/Intel or Linux AMD64/ARM64. No API key, paid subscription, Docker or Python third-party package is needed.

From the project root:

```sh
cd suites/k6-performance
bash install-k6.sh
# choose a new report filename every run
ORDERFLOW_PYTHON=python3.15 bash run-local.sh smoke evidence/run-smoke-01.json
ORDERFLOW_PYTHON=python3.15 bash run-local.sh baseline evidence/run-baseline-01.json
ORDERFLOW_PYTHON=python3.15 bash run-local.sh peak evidence/run-peak-01.json
ALLOW_SYNTHETIC_WRITES=1 ORDERFLOW_PYTHON=python3.15 bash run-local.sh lifecycle evidence/run-lifecycle-01.json
```

Use `ORDERFLOW_PYTHON=python3.14` or omit it when `python3` is an appropriate interpreter. The script refuses a running listener and never attaches to it; use `ORDERFLOW_K6_PORT=8779` if 8778 is already in use. The standalone JS target guard accepts only numeric `http://127.0.0.1:<port>` and rejects redirects. The wrapper drops proxy settings. Do not run on a shared, company, public, or non-synthetic environment. Default test profiles are read-only.

Official distribution and SHA-256 source: [Grafana k6 v1.8.3 release assets](https://github.com/grafana/k6/releases/expanded_assets/v1.8.3).

## Workload rationale

| Profile | Executor | Bounded model | Scope |
| --- | --- | --- | --- |
| smoke | shared iterations | 1 VU / 3 iterations | Verify fixtures, request wiring and assertions before adding load |
| baseline | constant VUs | 3 VUs / 12 s | Small steady-state concurrent read traffic |
| peak | ramping VUs | 1 → 3 → 5 → 0 VUs, 18 s | Validate a bounded step/ramp and recovery under modest contention |
| lifecycle | shared iterations | 1 VU / 2 iterations | **Opt-in** create, replay, key conflict, viewer denial, tenant boundary, cancel, persisted-order and audit reconciliation |

Read journeys pause 1.25 seconds per iteration and issue seven HTTP calls: products, filtered alpha list, beta list, known order, cross-tenant denied order, audit events, unauthorized list. Lifecycle performs only two created orders on its own fresh DB; it is not a throughput test. Setup verifies exact seed fixtures, not just health. Teardown and the separate SQLite oracle assert there are no unexpected writes, tenant leaks, duplicated idempotency entries or audit anomalies.

## Decision gates

- 100% of k6 checks, tenant-integrity and contract-integrity assertions.
- <1% unexpected HTTP failure (expected exact 401/403/404/409 responses not misclassified as server errors, but still checked).
- Aggregate HTTP request p95 <500 ms; alpha list operation p95 <350 ms for read profiles. Each operation is tagged with a stable name; no per-order high-cardinality URL labels.
- Nonzero completed journeys and independent SQLite oracle PASS; a nonzero framework/threshold/DB error causes script exit 1.
- Thresholds are **local lab objectives**, not claimed production SLOs. The bounded dataset has only three original seeded orders, with two additional temporary orders in opt-in lifecycle. There is no representative internet latency, distributed runner, production traffic, duration soak or capacity finding. Repeated runs are not statistically independent capacity studies.

The evidence contains setup and teardown traffic in k6 request/check counts; duration metrics are tool-measured, and timing depends on the local computer. The local profile guard rejects external URLs, but it is not a general sandbox for arbitrary modified code. Never point load tests at resources beyond your authorization.

## Review results

Open [executed results](evidence/RESULTS.md). Raw JSON reports include per-metric thresholds and both p95 and max; the independent oracle reports persisted counts and assertion results. CI configuration is included; do not treat it as a successful hosted run until actual GitHub Actions results are available.

### Negative safety check

```sh
./bin/k6 inspect -e BASE_URL=https://example.com orderflow.k6.js
# Expected: immediate initialization rejection; no HTTP requests.
```

The exact URL above is illustrative; no request is issued.

## Expanded API contract matrix (278 independently identified functional cases)

This is **a separate functional suite executed with k6**, not 278 unique load profiles. The four original load/lifecycle profiles above remain unchanged. The 278 matrix cases use one isolated local app, one sequential VU, and an explicit 100 ms inter-request delay. Each distinct case is a business contract/endpoint/input boundary with its own identifier and expected outcome. Multi-request lifecycle journeys count as one case each, not one case per HTTP request/assertion.

| Category | Unique cases | Coverage |
| --- | ---: | --- |
| Authentication | 32 | Eight missing, malformed, incorrect, unsupported or wrong-tenant header variants against four protected endpoint surfaces |
| Catalog and public health | 5 | Public health and all four role contexts see correct SKU/name/price |
| Visibility | 32 | Each actor × known seed × detail/audit, plus missing orders; exact owner rows or opaque not-found |
| Status filters | 20 | Default, explicit all, processing, shipped, cancelled; all four actor contexts |
| Search | 40 | Product/customer/ID, case folding, whitespace, foreign/missing term, literal wildcard and Unicode search |
| Combined filters | 16 | Matching and contradictory status/search combinations; explicit tenant isolation |
| Pagination | 24 | Limits 1, 2, 50, first/next/empty pages and ordering under each actor |
| Query validation | 26 | Invalid page/limit types, bounds, blank values, invalid status and oversized search in both tenants |
| Create validation | 54 | Missing/invalid SKU, integer quantity boundaries, customer and key boundaries, malformed/non-object/empty JSON across both manager contexts |
| Role denial | 6 | Viewer cannot create or cancel own/foreign processing orders |
| Cancellation validation | 15 | Strict boolean confirmation, foreign/unknown ID and shipped order denial |
| Lifecycle | 8 | Each tenant/SKU pricing and quantity boundaries, canonical replay, conflict, exact state/audit, and same idempotency key isolated per tenant |
| **Total** | **278** | **No case count derived from requests, VUs, repeated runs or assertions** |

### Reproduce

```sh
cd suites/k6-performance
python3.15 generate_contract_matrix.py
# JSON and CSV are versioned test-design artifacts.
ALLOW_SYNTHETIC_WRITES=1 ORDERFLOW_PYTHON=python3.15 bash run-contract.sh evidence/run-contract-01
```

The opt-in runner always creates its own disposable fixture and binds exclusively to numeric loopback port 8788 (override only with `ORDERFLOW_K6_CONTRACT_PORT` if necessary). It refuses a running listener. The negative/input validation cases execute before positive lifecycles; all original seeded orders and events must remain unchanged. Only nine legitimate orders are created and then cancelled in eight bounded lifecycle cases. Same-key replay/conflict, unauthorized and invalid requests must not create extra rows.

### Design and evidence

- [Contract matrix CSV](contract-cases.csv) and [JSON](contract-cases.json): one uniquely labeled case per documented input/outcome, independent seed expectations.
- `generate_contract_matrix.py`: deterministic design generator with duplicate input signature guard and 200–300 case bound.
- `contract-matrix.k6.js`: actual HTTP execution with exact status/body/tenant checks, per-case structured result logs, separate completion and integrity gates. No test external network target.
- `collect_contract_evidence.py`: independently parses exactly one result per matrix ID, recomputes the verdict from assertion booleans, verifies no duplicate/missing/unknown IDs, reconciles k6 checks and request totals including three preflight requests, and uses a read-only SQLite state oracle for original seed rows, all legitimate order/audit/idempotency writes, total counts and absence of unapproved side effects.
- [Case-level results and gate](evidence/CONTRACT-RESULTS.md), [case output CSV](evidence/contract-local-cases.csv), [summary JSON](evidence/contract-local-summary.json), [SQLite oracle JSON](evidence/contract-local-db-oracle.json), [k6 metrics](evidence/contract-local-k6.json).

The original performance evidence ([four local profiles](evidence/RESULTS.md)) stays separate. This matrix intentionally uses sequential bounded execution: no claim of capacity, scalability, concurrency or production quality beyond the tested synthetic contract inputs. A missing fixture, skipped/duplicate case, failed check, mismatched persisted state or threshold failure is a failing gate, not a counted pass.
