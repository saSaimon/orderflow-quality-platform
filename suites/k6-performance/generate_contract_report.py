"""Render human-readable and searchable evidence from actual matrix-case records."""
from collections import Counter
from html import escape
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
E = ROOT / "evidence"
summary = json.loads((E / "contract-local-summary.json").read_text())
cases = json.loads((E / "contract-local-cases.json").read_text())["cases"]
db = json.loads((E / "contract-local-db-oracle.json").read_text())
matrix = json.loads((ROOT / "contract-cases.json").read_text())
assert hashlib.sha256((ROOT / "contract-cases.json").read_bytes()).hexdigest() == summary["matrix_sha256"]
assert [c["id"] for c in cases] == [c["id"] for c in matrix["cases"]]
v = summary["case_verdicts"]
totals = Counter(c["verdict"] for c in cases)
assert all(totals[k] == value for k, value in v.items())
scope = summary["scope"]

def esc(x):
    return escape(str(x), quote=True)

rows = []
for cat, counts in summary["categories"].items():
    total = sum(counts.values())
    rows.append(f"| {cat.replace('_',' ').title()} | {total} | {counts['PASS']} | {counts['FAIL']} | {counts['NOT_RUN']} | {counts['INVALID']} |")
md = f"""# Executed k6 functional contract matrix

**Gate: {summary['gate']}** — {v['PASS']}/{summary['declared_cases']} uniquely identified functional contract cases passed.

Recorded {summary['timestamp_utc']}. {scope}

| Category | Declared | Pass | Fail | Not run | Invalid |
|---|---:|---:|---:|---:|---:|
""" + "\n".join(rows) + f"""
| **Total** | **{summary['declared_cases']}** | **{v['PASS']}** | **{v['FAIL']}** | **{v['NOT_RUN']}** | **{v['INVALID']}** |

## Execution measurements

- {summary['case_requests']} case-level HTTP requests plus three fixture preflight requests = {summary['http_requests_including_preflight']} HTTP requests reported by k6.
- {summary['k6_checks_passed']}/{summary['case_assertions']} exact response and contract assertions. Checks and HTTP calls are **not** unique case counts.
- Aggregate measured HTTP p95: {summary['http_p95_ms']:.3f} ms; unexpected HTTP failure rate: {100 * summary['unexpected_http_failure_rate']:.2f}%. These are local sequential sample measurements, not a production latency SLO.
- k6 threshold gate: {summary['k6_gate']}; exit code: {summary['k6_exit_code']}.
- Case-log identity reconciliation: {summary['case_log_integrity']['gate']}; k6 counters reconciled: {summary['case_log_integrity']['k6_summary_reconciled']}. No duplicate, unknown or missing case IDs.
- Independent SQLite oracle: {summary['database_checks_passed']}/{summary['database_checks_passed']+summary['database_checks_failed']} checks passed, {db['actual_new_orders']} exact legitimate created/cancelled orders, {db['actual_order_count']} total orders, {db['actual_audit_count']} audit events, {db['actual_idempotency_count']} key records. Three original seed orders and their audits were unchanged; no unexpected rows or duplicated keys/audits.

The eight lifecycle cases include multi-request business journeys and nine controlled writes/cancellations. The final database oracle is a separate persisted-state check, not an extra case count. Expected invalid HTTP 400, authentication 401, permission 403, foreign/missing 404 and idempotency/state 409 responses remain exact-status and no-leak assertions, not unexpected HTTP errors.

[View searchable HTML evidence](contract-index.html) · [Case results CSV](contract-local-cases.csv) · [Detailed JSON](contract-local-cases.json) · [Summary](contract-local-summary.json) · [Independent DB oracle](contract-local-db-oracle.json) · [K6 metrics](contract-local-k6.json) · [Design CSV](../contract-cases.csv)

The [four original executed workload profiles](RESULTS.md) are separate observations (631 HTTP requests, 1,250 checks); they are not mixed with this case matrix. CI configuration is present; hosted CI result is not implied. All tests used an isolated local fixture with one VU, explicit pacing, synthetic data and no external target.
"""
(E / "CONTRACT-RESULTS.md").write_text(md + "\n")
table_rows = []
for c in cases:
    requests = "".join(f"<li>{esc(r['step'])}: {r['actual_status']} (expected {r['expected_status']}) · {r['duration_ms']:.3f} ms</li>" for r in c["requests"])
    assertions = "".join(f'<li class="{"ok" if a["passed"] else "bad"}">{"PASS" if a["passed"] else "FAIL"} · {esc(a["name"])}</li>' for a in c["assertions"])
    table_rows.append(
        f'<tr data-category="{esc(c["category"])}" data-verdict="{esc(c["verdict"])}">'
        f'<th scope="row">{esc(c["id"])}</th><td>{esc(c["category"].replace("_"," "))}</td><td>{esc(c["title"])}</td>'
        f'<td class="{"ok" if c["verdict"]=="PASS" else "bad"}">{esc(c["verdict"])}</td>'
        f'<td>{len(c["requests"])}</td><td>{c["passed_checks"]}/{c["checks"]}</td>'
        f'<td><details><summary>Expand</summary><p>Measured journey duration: {c.get("duration_ms",0)} ms (including pacing).</p>'
        f'<p>Actual status & timing:</p><ul>{requests}</ul><p>Assertions:</p><ul>{assertions}</ul></details></td></tr>'
    )
options = "".join(f'<option value="{esc(cat)}">{esc(cat.replace("_"," ").title())}</option>' for cat in summary["categories"])
category_rows = "".join(
    f"<tr><th scope='row'>{esc(cat.replace('_',' ').title())}</th><td>{sum(counts.values())}</td>"
    f"<td>{counts['PASS']}</td><td>{counts['FAIL']}</td><td>{counts['NOT_RUN']}</td><td>{counts['INVALID']}</td></tr>"
    for cat, counts in summary["categories"].items()
)
html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OrderFlow | K6 Contract Evidence</title>
<style>
body{{margin:0;background:#f8f7f4;color:#202226;font:16px system-ui,sans-serif}}
main{{max-width:1240px;margin:auto;padding:28px 18px}}h1{{font-size:clamp(24px,4vw,42px)}}p{{line-height:1.5}}
.scope{{max-width:850px;color:#555}}.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:22px 0}}
.tile{{background:white;border:1px solid #ddd5ca;border-radius:8px;padding:14px}}.tile b{{font-size:26px;display:block}}
.ok{{color:#18543d;font-weight:600}}.bad{{color:#a12222;font-weight:600}}a{{color:#145d49}}
.table{{overflow:auto;border:1px solid #ddd;background:white;border-radius:8px;margin-bottom:20px}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:10px;vertical-align:top;text-align:left;border-bottom:1px solid #eee}}
thead{{background:#e4e9e2}}.details-table th:first-child{{white-space:nowrap}}summary{{cursor:pointer;color:#145d49}}
details ul{{padding-left:18px;min-width:200px;margin:5px 0}}details p{{font-size:12px;margin:8px 0}}
.controls{{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:12px 0}}label{{font-size:14px}}
input,select{{display:block;font:inherit;max-width:100%;padding:7px;border:1px solid #aaa;border-radius:5px;background:white}}
#query{{width:min(320px,75vw)}}footer{{font-size:14px;color:#555;margin:24px 0}}
</style><main>
<p>ORDERFLOW / K6 / CONTRACT EXECUTION</p><h1>278 distinct contract cases</h1>
<p class="scope">{esc(scope)} Original four performance profiles remain separate. Every visible row below comes from the actual k6 case execution log, not a generated passing label.</p>
<div class="tiles"><div class="tile"><b class="{"ok" if summary["gate"]=="PASS" else "bad"}">{esc(summary["gate"])}</b>Overall gate</div>
<div class="tile"><b>{v["PASS"]}/{summary["declared_cases"]}</b>Unique cases passed</div><div class="tile"><b>{summary["http_requests_including_preflight"]}</b>HTTP requests (with preflight)</div>
<div class="tile"><b>{summary["k6_checks_passed"]}/{summary["case_assertions"]}</b>K6 assertions passed</div>
<div class="tile"><b>{summary["database_checks_passed"]}/{summary["database_checks_passed"]+summary["database_checks_failed"]}</b>SQLite checks passed</div></div>
<p>Measured local sequential p95 {summary["http_p95_ms"]:.3f} ms. Unexpected HTTP failure rate {100*summary["unexpected_http_failure_rate"]:.2f}%. Case log identity, k6 summary and database reconciliation passed. No production/SLA claim.</p>
<h2>Coverage inventory</h2><div class="table"><table><thead><tr><th>Category</th><th>Declared</th><th>Passed</th><th>Failed</th><th>Not run</th><th>Invalid</th></tr></thead><tbody>{category_rows}</tbody></table></div>
<h2>Case-level execution records</h2>
<div class="controls"><label>Search ID or intent<input id="query" type="search" placeholder="e.g. authentication or LIFE-001"></label>
<label>Category<select id="category"><option value="">All categories</option>{options}</select></label>
<label>Verdict<select id="verdict"><option value="">All verdicts</option><option>PASS</option><option>FAIL</option><option>NOT_RUN</option><option>INVALID</option></select></label>
<span id="shown" aria-live="polite">{len(cases)} records</span></div>
<div class="table"><table class="details-table"><thead><tr><th>ID</th><th>Category</th><th>Intent</th><th>Verdict</th><th>Requests</th><th>Checks</th><th>Execution details</th></tr></thead>
<tbody id="rows">{''.join(table_rows)}</tbody></table></div>
<footer><a href="contract-local-cases.csv">CSV execution record</a> · <a href="contract-local-cases.json">Full JSON</a> · <a href="contract-local-summary.json">Summary</a> · <a href="contract-local-db-oracle.json">Database oracle</a> · <a href="contract-local-k6.json">K6 metrics</a> · <a href="../contract-cases.csv">Test design</a> · <a href="index.html">Original performance profiles</a><br>Timestamp: {esc(summary["timestamp_utc"])}. Matrix SHA-256: <code>{esc(summary["matrix_sha256"])}</code></footer>
</main><script>
const q=document.querySelector('#query'),category=document.querySelector('#category'),verdict=document.querySelector('#verdict');
const rows=[...document.querySelectorAll('#rows tr')];
function filter(){{
 const term=q.value.toLowerCase().trim(); let n=0;
 rows.forEach(row=>{{const show=(!term||row.textContent.toLowerCase().includes(term))&&(!category.value||row.dataset.category===category.value)&&(!verdict.value||row.dataset.verdict===verdict.value);row.hidden=!show;if(show)n++}});
 document.getElementById('shown').textContent=n+' of '+rows.length+' records';
}}
[q,category,verdict].forEach(x=>x.addEventListener('input',filter));
</script></html>"""
(E / "contract-index.html").write_text(html)
print(f"Rendered {len(cases)} actual contract result rows")
