# Optional full native matrix: manual GitHub Actions

The normal push/PR workflow is unchanged: 2 original web smoke tests, 18 expanded browser/API tests, one original native cross-surface journey, and four selected native matrix cases. The full 198-case native campaign is a separate manually initiated workflow and is not automatically run on every commit.

## Preconditions and execution

First verify the normal hosted Maestro smoke and bounded subset are passing. A manual full run explicitly requires `confirm_full=true`. This workflow must be present on the default branch before dispatch.

```bash
gh workflow run orderflow-maestro-full-matrix.yml -R saSaimon/orderflow-quality-platform -f confirm_full=true
```

This runs 11 disjoint shards, exactly 18 native cases each, in ascending ID order. Maximum concurrent shards: 2; each new hosted runner provisions a fresh dedicated AOSP API34 disposable Android AVD and isolated database. Each shard runs Playwright with a 20-minute global test limit and has a 35-minute job cap, with no retries or fail-fast cancellation. The campaign can take about an hour or more given current native timing. Readiness gate and real Maestro scripts are identical to bounded native CI. No work/personal emulator is used.

| Shard | Exact case interval | Workflow |
|---|---|---|
| 01 | XM-001–018 | Native dismiss |
| 02 | XM-019–036 | Native cancel |
| 03 | XM-037–054 | Own native viewer: processing |
| 04 | XM-055–072 | Own native viewer: cancelled |
| 05 | XM-073–090 | Other native manager |
| 06 | XM-091–108 | Other native viewer |
| 07 | XM-109–126 | Native create, web cancel and native reconcile |
| 08 | XM-127–144 | Native create, web viewer |
| 09 | XM-145–162 | Web cancel, native manager |
| 10 | XM-163–180 | Web invalid creation, native check |
| 11 | XM-181–198 | Native invalid creation, web check |

`full-matrix-plan.mjs` derives these exact IDs from the generated inventory and rejects a changed inventory, duplicate or missing ID, or a workflow not aligned to its shard. The actual Playwright list filter for every shard was verified locally: all 198 unique IDs selected once, without executing native tests.

## Evidence and verdict

Each shard artifact includes compact `shard-report.json` with exact planned IDs, actual case status, reason and expected Maestro JUnit files, plus Playwright JUnit XML and startup readiness summary, screenshot/hierarchy/log when available. The aggregate job downloads these independent shard artifacts and emits:

- `full-matrix-summary.json`: 198 per-case rows, totals, shard count, integrity failures and overall verdict.
- `full-matrix-results.csv`: spreadsheet-friendly PASS/FAIL/NOT_RUN outcomes.

A PASS requires one actual non-retried Playwright pass, exactly the expected one or two *named* native Maestro JUnit attachments, and genuine non-failing JUnit testcase content. Failed, interrupted or evidence-deficient attempted tests are FAIL. Skipped and unrecorded cases are NOT_RUN. Missing shard artifacts produce 18 NOT_RUN rows each and an integrity error. Duplicate, unexpected, wrong-shard and missing case records fail the full gate. An unavailable emulator/failed setup cannot create passing cases. Aggregate job succeeds only when all 198 expected IDs pass and evidence/inventory checks are satisfied. The separately verified browser suite is not included in the native count.

The scripts are unit-tested using artificial result fixtures, clearly separate from real execution evidence. In addition, the actual corrected hosted four-case native result was parsed: four PASS and 194 NOT_RUN, correctly failing a full-matrix completion gate. Unit fixtures do not constitute native execution.

Until the optional full workflow is actually dispatched and finished, the existing verified evidence remains the selected four native cases plus legacy native journey; the remaining 194 native matrix IDs are not yet executed in the corrected hosted campaign.

## Executed full matrix

[Hosted campaign 53054415080](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53054415080) completed 198/198 cross-case passes across eleven shards. [Exact aggregate, verification and 216 genuine native JUnit attachments](evidence/hosted-full-53054415080/). Immutable source bfa9b297 precedes correction of two web races; a distinct [post-fix campaign](https://github.com/saSaimon/orderflow-quality-platform/actions/runs/53068296701) is scheduled independently. Earlier selected-only note above is historical.
