# Expanded executable risk matrix

The original smoke tests remain unchanged. This expansion adds **216 unique executable parameterized cases**, not 216 independently written test algorithms. There are 12 distinct workflow risks, each with explicit tenant, product and input variants. Browser/API tests and genuine native cross-surface tests remain separate.

## Coverage

| Workflow | Cases | Distinct risk |
|---|---:|---|
| Web → native dismiss | 18 | Discarded confirmation must not mutate order/audit |
| Web → native cancel | 18 | Exact order cancellation, persisted state, single cancellation event |
| Web → own native viewer, processing | 18 | Own order visible, viewer write denied, no mutation |
| Web → own native viewer, cancelled | 18 | Read-only cancelled status and audit consistency |
| Web → other native manager | 18 | Foreign record invisible; read and cancellation forbidden |
| Web → other native viewer | 18 | Foreign record invisible; viewer write forbidden |
| Native create → web manager cancel → native reload | 18 | Reverse direction: native creation, web cancellation, native reconciliation |
| Native create → web own viewer | 18 | Reverse direction: order details/price visible, viewer cannot write |
| Web cancel → native manager read | 18 | Persisted cancelled status does not expose another cancel action |
| Web invalid → native check | 18 | Zero/11/blank customer rejected; marker and order count unchanged |
| Native invalid → web check | 18 | Same invalid input boundaries, native app validation and independent persisted check |
| Browser/API status-filter projection | 18 | Status filter inclusion/exclusion, totals and audit after cancellation |
| **Total** | **216** | **198 true cross-surface + 18 browser/API** |

The first nine workflows and browser filter cases use 2 tenants × 3 SKU price classes × quantity 1, 2 and 10 (min, non-boundary, max). Invalid submission workflows use 2 tenants × 3 SKUs × three distinct invalid states (zero, 11, blank customer). Tenant roles are deliberately varied by workflow. These are unique combinations, not counted steps, retries, assertions or screenshot artifacts. SKU/quantity combinations exercise persisted pricing and order data plus ability to act across surfaces. Marker fixtures ensure the absence assertion isn't made against an empty/broken list. Native lists are only the latest 10 by app contract; each target/marker is created in that case and is recent. API isolation checks do not depend on what fits on the native viewport.

## Local execution

```bash
cd suites/playwright-maestro
npm ci
npm run typecheck
npm run list:matrix  # discovery, NOT execution evidence
npm run test:matrix-web  # browser/API only; no emulator needed
```

For the cross-surface matrix, use **only a disposable OrderFlow test-owned emulator**, build the synthetic APK and install Maestro as in the main README. The runner refuses physical devices and missing explicit ownership acknowledgement. Select a bounded case group to start:

```bash
ORDERFLOW_ANDROID_SERIAL=emulator-5580 \
ORDERFLOW_DISPOSABLE_EMULATOR=1 \
ORDERFLOW_CASE_FILTER='XM-(020|091|109|181)' \
npm run test:matrix
```

Select individual IDs (`XM-109`) or a small group. The exact inventory is available in `evidence/matrix-inventory.csv`. The `XM-` regex explicitly selects all 198 native cases, serially, and may take a substantial amount of time; run on dedicated test infrastructure. The test runner refuses an unspecified native matrix filter. `ORDERFLOW_CASE_FILTER='WB-001' npm run test:matrix-web` selects one browser case. Each run starts a fresh DB and uses globally unique case IDs/customer markers within that run. Port 8775 is reserved for this suite; an occupied port causes a blocked result rather than interacting with another service.

## Evidence and status

- [`evidence/matrix-expansion-summary.json`](evidence/matrix-expansion-summary.json) captures designed/discovered/actual/not-executed separately.
- [`evidence/web-matrix-junit.xml`](evidence/web-matrix-junit.xml) and [`evidence/web-matrix-summary.json`](evidence/web-matrix-summary.json): **18/18 browser/API tests actually passed** on the local synthetic fixture, browser `chrome`, no native device used.
- The **198 additional native matrix cases were not executed locally**: device/emulator was intentionally not started during this maintenance run. Their automation is wired to executable Maestro YAML; discovery/type-check/YAML parse does not imply native passing. Previous evidence includes one actual native cross-surface smoke journey passing with two Maestro flows, and two actual browser smoke cases. See existing evidence files. Do not combine these as if the whole matrix had been executed.
- Native CI workflow runs the legacy smoke, then a bounded four-case subset by default (`XM-020`, `XM-091`, `XM-109`, `XM-181`). Hosted results depend on successful Android provisioning, and are available only when run artifacts are published. For further groups use the workflow dispatch input.
- `scripts/export-inventory.mjs` verifies unique test IDs and signatures and can export status directly from one or multiple actual Playwright JSON reports (latest report for a case wins). It never assigns PASS without a report result:

```bash
node --experimental-strip-types scripts/export-inventory.mjs \
  .runs/web-matrix-<timestamp>/playwright.json > matrix-status.csv
```

The result per case is one Playwright test case with independently checked UI/API/data/audit evidence, not the number of individual Maestro commands. Overall native matrix execution status remains unverified until native case reports are obtained.

## Corrected hosted run and optional full campaign

[Hosted run 53049213282](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53049213282) passed the legacy native smoke and selected 4/4 expanded native cases (XM-020, XM-091, XM-109, XM-181). See `evidence/hosted-53049213282-success.json` and JUnit XML. Local matrix report remains a historical local-only observation; the remaining 194 native matrix cases are not yet executed in the corrected hosted campaign. See [HOSTED_FULL_MATRIX.md](HOSTED_FULL_MATRIX.md) for the optional manual full execution with strict per-case aggregation.
