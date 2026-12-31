"""Render a self-contained HTML snapshot from an actual suite execution JSON."""
from pathlib import Path
import argparse
import html
import json
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("report",type=Path)
p.add_argument("--output",type=Path,required=True)
a=p.parse_args()
data=json.loads(a.report.read_text())
s=data["summary"]
def e(x): return html.escape(str(x))
if "scheduled" in s:
    metrics=[("Scheduled",s["scheduled"]),("Passed",s["passed"]),("Failures / errors",s["failures"]+s["errors"]),("Release gate",s["gate"])]
    headers="<th>Case</th><th>Result</th><th>ms</th><th>Evidence detail</th>"
    rows="".join(f'<tr><td>{e(c["case"].split(".")[-1].replace("_"," "))}</td><td class="{e(c["outcome"].lower())}">{e(c["outcome"])}</td><td>{e(c["milliseconds"])}</td><td>{e(c["detail"] or "Verified")}</td></tr>' for c in data["cases"])
    runtime=f"Python {s['python']}"
    extra='<p><a href="report-python314.json">Python 3.14 execution</a> · <a href="diagnostic.md">Concurrency diagnosis and rerun</a></p>' if (a.output.parent/"report-python314.json").exists() else ""
else:
    metrics=[("Requests",s["requests"]["total"]),("Assertions",s["assertions"]["total"]),("Failed assertions",s["assertions"]["failed"]),("Release gate",s["gate"])]
    headers="<th>Request</th><th>Actual HTTP</th><th>ms</th><th>Assertions</th>"
    rows=""
    for c in data["cases"]:
        checks="".join(f"<li>{e(x['name'])} — {e(x['outcome'])}</li>" for x in c["assertions"])
        count=sum(x["outcome"]=="PASS" for x in c["assertions"])
        rows+=f'<tr><td>{e(c["request"])}</td><td>{e(c["http_status"])}</td><td>{e(c["elapsed_ms"])}</td><td><details><summary>{count}/{len(c["assertions"])} passed</summary><ul>{checks}</ul></details></td></tr>'
    runtime=f"Newman {s['newman']} · Node {s['node']} · Python {s['python']}"
    extra=""
cards="".join(f"<article><span>{e(label)}</span><strong>{e(value)}</strong></article>" for label,value in metrics)
doc=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(s["project"])} · Execution evidence</title>
<style>body{{font:15px/1.55 system-ui,sans-serif;background:#f6f3e9;color:#25221d;margin:0}}main{{max-width:1100px;margin:auto;padding:28px 18px}}h1{{font:400 38px/1.2 Georgia,serif}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:25px 0}}article{{background:#fff;border:1px solid #ded3bf;border-radius:8px;padding:15px}}article span{{color:#564e41;display:block}}strong{{font:400 32px Georgia,serif;display:block;margin-top:8px}}.table{{overflow:auto;background:white;border:1px solid #ded3bf;border-radius:8px}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #ebe2d4;text-align:left;vertical-align:top}}th{{background:#eee5d4}}td.pass{{color:#235c2b;font-weight:700}}td.fail,td.error{{color:#972e24;font-weight:700}}small{{color:#62594b}}summary{{cursor:pointer}}a{{color:#80530c}}@media(max-width:520px){{h1{{font-size:30px}}td,th{{font-size:12px;padding:8px}}}}</style></head><body><main>
<p><small>Independent OrderFlow QA · actual local fixture execution</small></p><h1>{e(s["project"])}</h1><p>{e(s["scope"])}</p><p><small>{e(s["timestamp_utc"])} · {e(runtime)}</small></p><div class="grid">{cards}</div><p><a href="report.json">Machine-readable JSON</a> · <a href="junit.xml">JUnit XML</a></p>{extra}<div class="table"><table><thead><tr>{headers}</tr></thead><tbody>{rows}</tbody></table></div><p><small>Measured execution on synthetic loopback service only; not a production performance or quality guarantee.</small></p></main></body></html>"""
a.output.write_text(doc)
