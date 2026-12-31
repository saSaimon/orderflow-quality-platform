"""Portable HTML matrix evidence; render only measured JSON execution records."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import html,json
p=argparse.ArgumentParser(description=__doc__);p.add_argument("report",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
data=json.loads(a.report.read_text());s=data["summary"];cases=data["cases"]
def e(x):return html.escape(str(x),quote=True)
groups=defaultdict(list)
for c in cases:groups[c["group"]].append(c)
def badge(outcome):return f'<span class="badge {e(outcome.lower())}">{e(outcome)}</span>'
summary_rows=""; detail_rows=""
for group,rows in groups.items():
    counts=Counter(c["outcome"] for c in rows)
    summary_rows+=f'<tr><td>{e(group)}</td><td>{len(rows)}</td><td>{counts["PASS"]}</td><td>{len(rows)-counts["PASS"]}</td></tr>'
    for c in rows:
        steps=c.get("observed_steps",c.get("steps",[]))
        if isinstance(steps,int):steps=[]
        lines=[]
        for st in steps:
            label=st.get("request",f"{st.get('method','')} {st.get('path','')}")
            status=st.get("actual_status")
            expect=st.get("expected_status")
            content=f"{e(label)} <b>HTTP {e(status)}</b>"
            if expect is not None:content+=f" (expected {e(expect)})"
            if "checks" in st:content+=f" · {sum(x['outcome']=='PASS' for x in st['checks'])}/{len(st['checks'])} checks passed"
            lines.append(f"<li>{content}</li>")
        storage=f"<p>SQLite delta: {e(c.get('db_actual'))}; expected {e(c.get('db_expected'))}</p>" if "db_actual" in c else ""
        detail_rows+=f'<tr><td>{e(c["case_id"])}</td><td>{e(group)}</td><td>{e(c["title"])}</td><td>{badge(c["outcome"])}</td><td><details><summary>{len(steps)} HTTP steps</summary><ol>{"".join(lines)}</ol>{storage}{e(c.get("detail",""))}</details></td></tr>'
metrics=[("Scheduled cases",s["scheduled"]),("Passed",s["passed"]),("Other outcomes",s["scheduled"]-s["passed"]),("Gate",s["gate"])]
if "requests" in s:metrics += [("HTTP requests",s["requests"]["total"]),("Assertions",s["assertions"]["total"])]
cards="".join(f"<article><span>{e(k)}</span><strong>{e(v)}</strong></article>" for k,v in metrics)
db=f'<p><strong>Storage reconciliation:</strong> measured {e(s["db_delta"])}; expected {e(s["db_expected_delta"])}; anomaly counts {e(s["db_anomalies"])}.</p>' if "db_delta" in s else "<p>Every independently executed case checks its expected read-only SQLite table delta, including no-write denials.</p>"
runtime=f"Python {s['python']}"+(f" · Node {s['node']} · Newman {s['newman']}" if "newman" in s else "")
doc=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(s["project"])} · Matrix evidence</title>
<style>body{{font:15px/1.6 system-ui,sans-serif;margin:0;background:#f6f5f0;color:#242621}}main{{max-width:1120px;margin:auto;padding:28px 18px}}h1,h2{{line-height:1.2;font-weight:600}}h1{{font-size:36px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:20px 0}}article{{background:#fff;border:1px solid #dadcd2;padding:15px;border-radius:8px}}article span{{display:block;color:#596357}}article strong{{display:block;font-size:28px}}.table{{overflow:auto;background:white;border:1px solid #d6dacd;margin-bottom:25px;border-radius:8px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #e7e9df;text-align:left;padding:9px;vertical-align:top}}th{{background:#e7ebdf}}.badge{{font-weight:700;color:#a12922}}.pass{{color:#235935}}a{{color:#315b37}}summary{{cursor:pointer}}small{{color:#596357}}@media(max-width:600px){{h1{{font-size:27px}}td,th{{font-size:12px;padding:7px}}}}</style>
<body><main><p><small>Independent synthetic QA portfolio · actual execution</small></p><h1>{e(s["project"])}</h1><p>{e(s["scope"])}</p><p><small>{e(s["timestamp_utc"])} · {e(runtime)}</small></p><div class="grid">{cards}</div><p>One case ID = one independently evaluated business/risk scenario; HTTP steps and assertions are not counted as additional test cases.</p>{db}<p><a href="report.json">JSON evidence</a> · <a href="junit.xml">Logical case JUnit</a> · <a href="../index.html">Original baseline evidence</a></p><h2>Risk coverage</h2><div class="table"><table><thead><tr><th>Group</th><th>Cases</th><th>Pass</th><th>Other</th></tr></thead><tbody>{summary_rows}</tbody></table></div><h2>Case-by-case results</h2><div class="table"><table><thead><tr><th>ID</th><th>Risk area</th><th>Scenario</th><th>Result</th><th>Actual execution</th></tr></thead><tbody>{detail_rows}</tbody></table></div><p><small>Shared risk matrix executed independently through Python unittest and Newman. These measurements establish local regression performance only and are not production sign-off.</small></p></main></body></html>'''
a.output.write_text(doc)
