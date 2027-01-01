# Actual local execution evidence

Execution date: 2027-01-01 local (UTC+06). Synthetic localhost OrderFlow service only.

- **Web/API smoke:** 2/2 Playwright Chromium cases passed; no mobile coverage claimed.
- **Cross-surface:** 1/1 actual Playwright TypeScript orchestration case passed. Inside this case, **both Maestro 2.14.0 native Android flows passed** on an isolated disposable Android API 36 emulator.
- The identical web-created order is present in all three API state snapshots: processing (created), processing (after mobile dismiss), cancelled (after mobile confirm) with exactly one additional cancelled audit event. Browser screenshot confirms final reconciliation, and native screenshots show actual app UI.
- The XML files are actual JUnit artifacts; the JSON summaries contain actual result counts, timing and state. Report timestamps differ by UTC/local timezone.
- Native flow counts are constituent steps, not extra independent cross-surface Playwright cases.
- GitHub Actions run status is not asserted in local evidence.

All records, IDs and credentials are synthetic. No employer/client material is included. Full run reports are generated in locally ignored `.runs/` with private local filesystem detail; these selected public artifacts omit local environment paths.

## Expanded matrix (UTC 2026-12-31 22:17)

The new [matrix inventory](matrix-inventory.csv) contains 216 unique parameterized cases, 198 requiring a real native emulator and 18 browser/API. The 18 browser/API cases actually ran and passed (see `web-matrix-junit.xml` and `web-matrix-summary.json`). All 198 additional native cases remain NOT_EXECUTED in this local report; prior native smoke evidence above remains unchanged. See `matrix-expansion-summary.json` and [MATRIX.md](../MATRIX.md).

## Hosted failure diagnosis (run 53048245065)

The web job succeeded, native smoke failed before the matrix, and the artifact proves an Android **Pixel Launcher ANR** overlay over the actual OrderFlow login. See `hosted-53048245065-failure.json` and `hosted-53048245065-launcher-anr.png`. This failure is retained; the AOSP/readiness fix requires a new hosted execution to establish success.

## Corrected hosted verification (run 53049213282)

Legacy native 1/1 and expanded native subset 4/4 passed; actual selected IDs are XM-020, XM-091, XM-109, XM-181. The five native Maestro flow JUnit files (XM-109 has two flows) and Playwright JUnit evidence are saved alongside `hosted-53049213282-success.json`. Remaining native matrix cases are not represented as passed.

## Full current-source hosted native matrix (run 53068296701)

All 198 exact cross-surface logical cases passed across 11 isolated AOSP shards. Independently verified all Playwright case IDs and 216 successful native Maestro JUnit attachments (constituent flows, not additional cases). See [raw XML and case reconciliation](hosted-full-53068296701/). The earlier full campaign [53054415080](hosted-full-53054415080/) remains immutable. 18 browser/API cases were executed separately.
