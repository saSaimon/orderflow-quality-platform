# Playwright Python — OrderFlow

Actual browser tests of the local fictional OrderFlow web/API application. Tests exercise manager/viewer permissions, tenant isolation, UI create/cancel, cancelled-state persistence and events, search/filter recovery, pagination, form validation and corrected retry, and idempotency. Page objects contain **browser actions**; a separate Playwright API request context sets up and verifies backend state. No proprietary data or external app target.

## Run (macOS, Linux)

From this suite directory:
```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Linux or downloaded browser mode:
python -m playwright install chromium
PW_CHANNEL="" python run.py --engine chromium
# macOS installed Google Chrome (no browser download required):
PW_CHANNEL=chrome python run.py --engine chromium
```

Run a single viewport: `python run.py --profile desktop` or `--profile mobile`. For Firefox/WebKit, run `python -m playwright install firefox` or `webkit` and select the corresponding engine. Mobile means **browser viewport/touch emulation**, not a native phone app.

The runner launches a fresh database and a localhost service at port 8772, refuses an occupied port, waits for health, executes tests, and shuts down only its own service. Change port with `--port` if needed. A browser context is created for each test. HTML/JUnit/JSON reports and passed create-order screenshots are saved in `runs/`; failures produce a screenshot and Playwright trace. Use `--out evidence/local-run` to record a deliberate evidence snapshot. Inspect traces using `python -m playwright show-trace <file.zip>`.

`--engine chromium --profile both` exercises 22 cases (11 scenarios × 2 browser contexts). Results are local synthetic observations; CI browser execution is documented separately. No production readiness claim.

## Actual local execution snapshot

[Interactive case report](evidence/public/index.html) · [Machine-readable report](evidence/public/report.json)

Executed on the local synthetic fixture with Playwright 1.66.1: **33 passes, 11 Firefox startup-blocked, zero application assertion failures among executed cases** (44 scheduled, 11 scenarios across each of four browser profiles). Chrome desktop, Chrome mobile browser emulation, and WebKit desktop each passed 11/11. Firefox 162.0.1 downloaded successfully but failed at browser startup with “Could not find profile folder”; the test bodies never ran. Explicit writable temporary and persistent profile probes also failed. The Firefox result is therefore blocked by local environment, not an application defect. The Linux CI job runs Firefox separately on each push.

The public report and screenshot copies are derived from the actual test execution. Raw HTML, JUnit, logs and traces remain in the ignored local evidence run folders; public XML copies retain framework status but replace private machine-specific paths/hostname. The report generator is `publish_evidence.py`.
