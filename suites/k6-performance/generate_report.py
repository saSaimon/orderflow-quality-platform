"""Human-readable evidence from actual k6 summaries and separate database oracles."""
from html import escape
import json
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parent / "evidence"
PROFILES = ("smoke", "baseline", "peak", "lifecycle")
rows = []
for profile in PROFILES:
    report = json.loads((EVIDENCE / f"{profile}-local.json").read_text())
    oracle = json.loads((EVIDENCE / f"{profile}-local-db-oracle.json").read_text())
    assert report["profile"] == oracle["profile"] == profile
    metrics = report["metrics"]
    rows.append({
        "profile": profile,
        "gate": report["gate"],
        "dbOracle": oracle["gate"],
        "dbAssertions": len(oracle["checkedAssertions"]),
        **metrics,
        "timestampUtc": oracle["timestampUtc"],
    })
environment = json.loads((EVIDENCE / "environment.json").read_text())
totals = {
    "requests": sum(r["requests"] for r in rows),
    "iterations": sum(r["iterations"] for r in rows),
    "checksPassed": sum(r["checksPassed"] for r in rows),
    "checksFailed": sum(r["checksFailed"] for r in rows),
    "oracleAssertions": sum(r["dbAssertions"] for r in rows),
    "passingProfiles": sum(r["gate"] == r["dbOracle"] == "PASS" for r in rows),
}
scope = "Fresh local synthetic fixtures; no production capacity or SLA claim."
(EVIDENCE / "summary.json").write_text(json.dumps({
    "scope": scope, "environment": environment, "profiles": rows, "totals": totals,
}, indent=2) + "\n")
header = """# Local executed k6 evidence

**Scope:** Fresh local synthetic fixtures, each starting with three seeded orders. No production capacity, SLA or load-distribution claim. Local timings are sample observations; parallel unrelated local workload can influence them.

| Profile | HTTP requests | Iterations | Checks passed/total | HTTP p95 (ms) | Unexpected HTTP errors | Tenant integrity | DB oracle | Gate |
|---|---:|---:|---:|---:|---:|---:|---|---|
"""
table = "\n".join(
    f"| [{r['profile']}]({r['profile']}-local.json) | {r['requests']} | {r['iterations']} | "
    f"{r['checksPassed']}/{r['checksPassed']+r['checksFailed']} | {r['p95Ms']:.2f} | "
    f"{100*r['unexpectedHttpFailureRate']:.2f}% | {100*r['tenantIntegrityRate']:.0f}% | "
    f"[{r['dbOracle']}]({r['profile']}-local-db-oracle.json) ({r['dbAssertions']} assertions) | {r['gate']} |"
    for r in rows
)
extra = f"""

**Aggregate across four independent fixtures:** {totals['requests']} HTTP requests, {totals['iterations']} iterations, {totals['checksPassed']}/{totals['checksPassed']+totals['checksFailed']} checks, {totals['passingProfiles']}/4 gates passed and {totals['oracleAssertions']} independent SQLite assertions. We do not average percentiles across different profile samples. Request counts include setup and teardown. Expected 401/403/404/409 rejections are exact-status contract checks, not unexpected HTTP failures.

**Environment:** {environment['platform']} {environment['architecture']}; Python {environment['python']}; {environment['k6']}. See [environment metadata](environment.json).

This documentation reflects actual local reports. The CI workflow is supplied for reproducibility; hosted status must be verified separately.
"""
(EVIDENCE / "RESULTS.md").write_text(header + table + extra + "\n")
def esc(x):
    return escape(str(x), quote=True)
table_rows = "".join(
    f'<tr><th scope="row">{esc(r["profile"])}</th><td>{r["requests"]}</td><td>{r["iterations"]}</td>'
    f'<td>{r["checksPassed"]}/{r["checksPassed"]+r["checksFailed"]}</td><td>{r["p95Ms"]:.2f}</td>'
    f'<td>{100*r["unexpectedHttpFailureRate"]:.2f}%</td><td>{100*r["tenantIntegrityRate"]:.0f}%</td>'
    f'<td>{esc(r["dbOracle"])}</td><td>{esc(r["gate"])}</td>'
    f'<td><a href="{r["profile"]}-local.json">k6 JSON</a> · <a href="{r["profile"]}-local-db-oracle.json">DB oracle</a></td></tr>'
    for r in rows
)
html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OrderFlow • Executed K6 Performance Evidence</title>
<style>
body{{margin:0;background:#f8f7f4;color:#202226;font:16px system-ui,sans-serif}}main{{max-width:1100px;margin:auto;padding:32px 20px}}h1{{font-size:clamp(25px,4vw,42px);margin-bottom:5px}}.scope{{color:#555;max-width:720px}}.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:28px 0}}.tile{{background:white;border:1px solid #d9d4cd;padding:16px;border-radius:9px}}.tile b{{font-size:26px;display:block;color:#18543d}}table{{border-collapse:collapse;width:100%;font-size:14px;background:white}}th,td{{padding:11px;text-align:left;border-bottom:1px solid #ddd;white-space:nowrap}}th{{font-weight:600}}thead{{background:#e3e9e3}}.table{{overflow:auto}}a{{color:#145d49}}code{{overflow-wrap:anywhere}}footer{{margin-top:24px;color:#555;font-size:14px}}
</style><main>
<p>ORDERFLOW / K6 / EXECUTION RECORD</p><h1>Local performance & contract gates</h1>
<p class="scope">{esc(scope)} Bounded read-only workloads and a separate opt-in lifecycle run. These are measured samples, not a benchmark of production scalability.</p>
<div class="tiles">
<div class="tile"><b>{totals['requests']}</b>HTTP requests</div>
<div class="tile"><b>{totals['iterations']}</b>Iterations</div>
<div class="tile"><b>{totals['checksPassed']}/{totals['checksPassed']+totals['checksFailed']}</b>Checks passed</div>
<div class="tile"><b>{totals['passingProfiles']}/4</b>Profile + SQLite gates</div>
</div>
<div class="table"><table><thead><tr><th>Profile</th><th>Requests</th><th>Iterations</th><th>Checks</th><th>p95 ms</th><th>Unexpected HTTP errors</th><th>Tenant integrity</th><th>DB oracle</th><th>Gate</th><th>Evidence</th></tr></thead>
<tbody>{table_rows}</tbody></table></div>
<p>Separate SQLite oracle: {totals['oracleAssertions']} assertions across all profiles. Request counts include setup and teardown. Expected denial statuses are explicitly verified.</p>
<footer>{esc(environment['platform'])} {esc(environment['architecture'])} · Python {esc(environment['python'])} · {esc(environment['k6'])}<br><a href="summary.json">Machine-readable summary</a> · <a href="environment.json">Environment metadata</a></footer>
</main></html>"""
(EVIDENCE / "index.html").write_text(html)
print(f"Evidence records generated: {totals}")
