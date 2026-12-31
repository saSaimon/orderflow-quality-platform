"""Export real local expanded run evidence. Does not alter initial proof or raw results."""
import csv
import html
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter

here=Path(__file__).resolve().parent
source=here/'runs/risk-expanded-chromium'
public=here/'evidence/expanded'
public.mkdir(parents=True,exist_ok=True)
manifest=json.loads((here/'tests/risk_cases.json').read_text())
by_id={c['id']:c for c in manifest}
assert len(manifest)==len(by_id)==220
assert len({(c['category'],json.dumps(c['parameters'],sort_keys=True)) for c in manifest})==220
summary=json.loads((source/'summary.json').read_text())
tree=ET.parse(source/'junit.xml')
home=str(Path.home())
def red(value):
    if value is None:return None
    return re.sub(r'/(?:private/)?var/folders/[^\s<>"\']+','$TEMP/profile',value.replace(home,'$HOME'))
for element in tree.iter():
    if element.tag=='testsuite' and element.get('hostname'):element.set('hostname','local-workstation')
    for k,v in list(element.attrib.items()):element.set(k,red(v))
    element.text=red(element.text);element.tail=red(element.tail)
tree.write(public/'junit-chromium-desktop.xml',encoding='utf-8',xml_declaration=True)
rows=[]
found=set()
for case in tree.getroot().findall('.//testcase'):
    name=case.get('name','')
    match=re.search(r'OF-\d{3}',name)
    cid=match.group() if match else None
    if cid:
        assert cid in by_id and cid not in found
        found.add(cid)
    risk=by_id[cid] if cid else {'category':'original-regression','parameters':{}}
    status='FAILED' if case.find('failure') is not None else 'ERROR' if case.find('error') is not None else 'SKIPPED' if case.find('skipped') is not None else 'PASSED'
    rows.append({'case_id':cid or name,'category':risk['category'],'parameters':risk['parameters'],'framework_name':name,
                 'status':status,'duration_seconds':float(case.get('time','0'))})
assert len(rows)==summary['total']==231 and len(found)==220
counts=Counter(r['status'] for r in rows)
assert counts['PASSED']==summary['passed']
categories={}
for r in rows:
    categories.setdefault(r['category'],Counter())[r['status']]+=1
report={'suite':summary['suite'],'run':'Expanded risk matrix; fresh isolated synthetic local fixture',
        'logical_inventory':231,'expanded_logical_cases':220,'original_logical_cases':11,
        'browser_execution_scope':'Chromium desktop only; not an expanded cross-browser result',
        'scheduled':len(rows),'executed':len(rows)-counts['SKIPPED'],'passed':counts['PASSED'],'failed':counts['FAILED'],'errors':counts['ERROR'],'skipped':counts['SKIPPED'],
        'other_expanded_browser_profiles_not_run':['chromium-mobile','firefox-desktop','webkit-desktop'],
        'not_run_browser_executions':231*3,'by_category':{k:dict(v) for k,v in categories.items()},
        'framework_summary':summary,'cases':rows}
(public/'report.json').write_text(json.dumps(report,indent=2)+'\n')
shutil.copyfile(source/'summary.json',public/'framework-summary.json')
with (public/'case-results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    fields=['case_id','category','parameters','framework_name','status','duration_seconds']
    writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
    for r in rows:writer.writerow({**r,'parameters':json.dumps(r['parameters'],ensure_ascii=False)})
esc=lambda v:html.escape(str(v),quote=True)
category_rows=''.join(f'<tr><td>{esc(k)}</td><td>{sum(v.values())}</td><td>{v["PASSED"]}</td><td>{v["FAILED"]+v["ERROR"]}</td><td>{v["SKIPPED"]}</td></tr>' for k,v in categories.items())
case_rows=''.join(f'<tr><td>{esc(r["case_id"])}</td><td>{esc(r["category"])}</td><td>{esc(", ".join(f"{k}: {v}" for k,v in r["parameters"].items()))}</td><td>{esc(r["status"])}</td><td>{r["duration_seconds"]:.3f}</td></tr>' for r in rows)
(public/'index.html').write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(report['suite'])} expanded evidence</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f5f5f4;color:#212b35}}main{{max-width:1000px;margin:auto;padding:24px}}h1{{font-size:2rem}}.summary{{background:white;border:1px solid #ddd;padding:16px;border-radius:6px}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px;background:white}}th,td{{text-align:left;padding:8px;border-bottom:1px solid #ddd}}th{{background:#e5e7eb}}a{{color:#235787}}</style>
<main><h1>{esc(report['suite'])}: expanded risk coverage</h1><p>Actual local Chromium desktop execution on a synthetic isolated fixture. Original cross-browser proof preserved separately. No production or employer data.</p>
<div class="summary"><strong>{report['passed']} passed / {report['scheduled']} scheduled</strong><br>{report['failed']} failed, {report['errors']} errors, {report['skipped']} skipped. 220 new logical cases + 11 original. Mobile, Firefox and WebKit expanded executions not run here ({report['not_run_browser_executions']} additional browser-profile executions). These are not additional logical cases.</div>
<h2>Risk categories</h2><div class="scroll"><table><thead><tr><th>Category</th><th>Scheduled</th><th>Passed</th><th>Failure/error</th><th>Skipped</th></tr></thead><tbody>{category_rows}</tbody></table></div>
<h2>Evidence downloads</h2><p><a href="report.json">JSON results</a> · <a href="case-results.csv">Case CSV</a> · <a href="junit-chromium-desktop.xml">Sanitized original JUnit</a> · <a href="framework-summary.json">Framework summary</a></p>
<p>Only machine-specific path/hostname redactions were made; raw runner files are preserved locally.</p>
<h2>Case-level results</h2><div class="scroll"><table><thead><tr><th>Case ID</th><th>Category</th><th>Parameters</th><th>Outcome</th><th>Seconds</th></tr></thead><tbody>{case_rows}</tbody></table></div></main></html>""")
print(json.dumps({k:v for k,v in report.items() if k!='cases'},indent=2))
