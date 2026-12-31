# Playwright TypeScript — OrderFlow

An independent browser automation project that runs against the same actual local OrderFlow service as the Python project. TypeScript page objects, scenario fixtures, concurrent workers, separate API setup/oracle, isolated contexts, lifecycle validation, tenant and role boundaries, filters, idempotency, pagination, and invalid-action/form correction coverage. All order and customer values are synthetic.

## Run

From this suite folder:
```sh
npm ci
npm run typecheck
# macOS: official installed Chrome is used if available
npm test
# Linux or bundled browser mode:
npx playwright install chromium
PW_CHANNEL="" npm test
```

Default: Chromium desktop and Pixel 7-sized browser emulation (22 cases, two projects). Device emulation is **not Android native automation**. Configure an unused port and specific projects:
```sh
npm test -- --port 8773 --projects chromium-desktop,chromium-mobile --out evidence/local-run
npx playwright install firefox webkit
PW_CHANNEL="" npm test -- --projects firefox-desktop,webkit-desktop
```

The launcher starts a fresh disposable SQLite database, verifies service health, refuses a port already in use, and stops only its own service. Report artifacts under `runs/` include HTML, JUnit XML, complete Playwright JSON, summary JSON, attached synthetic UI screenshots and traces/screenshots on failure. Use `npx playwright show-report <output>/html` and `npx playwright show-trace <trace.zip>` for inspection. Change the output name for separate evidence snapshots. No production target or client source.

The browser suites verify application behavior and the related API state, not merely successful browser clicks. The outcome applies only to the local synthetic fixture and tested browser profiles.

## Actual local execution snapshot

[Interactive case report](evidence/public/index.html) · [Machine-readable report](evidence/public/report.json)

Executed on the local synthetic fixture with Playwright 1.66.1: **33 passes, 11 Firefox startup-blocked, zero application assertion failures among executed cases** (44 scheduled, 11 scenarios across each of four browser profiles). Chrome desktop, Chrome mobile browser emulation, and WebKit desktop each passed 11/11. Firefox 162.0.1 downloaded successfully but failed at browser startup with “Could not find profile folder”; the test bodies never ran. Explicit writable temporary and persistent profile probes also failed. The Firefox result is therefore blocked by local environment, not an application defect. The Linux CI job runs Firefox separately on each push.

The public report and screenshot copies are derived from the actual test execution. Raw HTML, JUnit, logs and traces remain in the ignored local evidence run folders; public XML copies retain framework status but replace private machine-specific paths/hostname. The report generator is `publish_evidence.py`.
