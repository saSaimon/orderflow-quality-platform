"""Build portable public evidence from actual local JUnit and screenshots.

Only the already-executed result records are read. Source JUnit/runner artifacts
remain unchanged locally; copies redact machine-specific paths/hostname.
"""
import html
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

here=Path(__file__).resolve().parent
evidence=here/"evidence"
public=evidence/"public"
public.mkdir(exist_ok=True)
is_python=here.name=="playwright-python"
suite_name="Playwright Python" if is_python else "Playwright TypeScript"
runs={"local-run":"chromium","firefox-local":"firefox","webkit-local":"webkit"} if is_python else {"local-run":"all-projects"}
rows=[]; images=[]; raw=[]
home=str(Path.home())
def redact(value):
    if not value:return value
    value=value.replace(home,"$HOME")
    return re.sub(r"/(?:private/)?var/folders/[^\s<>\"']+","$TEMP/profile",value)
for run,label in runs.items():
    source=evidence/run
    summary=json.loads((source/"summary.json").read_text())
    raw.append({"run":run,"engine":label,**summary})
    shutil.copyfile(source/"summary.json",public/f"framework-summary-{label}.json")
    root=ET.parse(source/"junit.xml")
    for suite in root.getroot().findall(".//testsuite"):
        engine=label if is_python else suite.get("hostname")
        if is_python:
            suite.set("hostname","local-workstation")
        for case in suite.findall("testcase"):
            name=case.get("name","")
            project=engine
            if is_python:
                profile="mobile" if name.endswith("[mobile]") else "desktop"
                project=f"{engine}-{profile}"
                name=name.rsplit("[",1)[0]
            error=case.find("error"); failure=case.find("failure"); skip=case.find("skipped")
            issue=error if error is not None else failure
            raw_status="ERROR" if error is not None else "FAIL" if failure is not None else "SKIP" if skip is not None else "PASS"
            issue_text=(issue.get("message","")+" "+(issue.text or "")) if issue is not None else ""
            blocked="Could not find profile folder" in issue_text and "launch" in issue_text
            status="BLOCKED_SETUP" if blocked else raw_status
            detail="Official Firefox build failed before browser context creation: Could not find profile folder." if blocked else ("See sanitized framework XML" if issue is not None else "Executed against independent local API and browser fixture")
            rows.append({"project":project,"case":name,"status":status,"framework_status":raw_status,
                         "duration_sec":float(case.get("time","0")),"detail":detail})
    for element in root.iter():
        for k,v in list(element.attrib.items()):element.set(k,redact(v))
        element.text=redact(element.text);element.tail=redact(element.tail)
    root.write(public/f"junit-{label}.xml",encoding="utf-8",xml_declaration=True)
    if is_python:
        for file in source.glob("created-order-*.png"):
            target=f"{label}-{file.name}"
            shutil.copyfile(file,public/target);images.append(target)
    else:
        for file in (source/"artifacts").glob("*/browser-order-created.png"):
            parent=file.parent.name
            project=next((x for x in ["chromium-desktop","chromium-mobile","webkit-desktop","firefox-desktop"] if parent.endswith(x)),None)
            if project:
                target=f"{project}-created-order.png"
                shutil.copyfile(file,public/target);images.append(target)
assert len(rows)==sum(r["total"] for r in raw), "JUnit record count disagrees with execution summaries"
counts=Counter(r["status"] for r in rows)
by_project=defaultdict(Counter)
for row in rows: by_project[row["project"]][row["status"]]+=1
report={"suite":suite_name,"scope":"Fictional OrderFlow loopback service, independent browser/API assessment",
        "browser_versions":{"chromium_channel":"Google Chrome 159.0.8154.113","playwright":"1.66.1","webkit":"27.2","firefox":"162.0.1 (launch blocked locally)"},
        "scheduled":len(rows),"passed":counts["PASS"],"blocked_setup":counts["BLOCKED_SETUP"],
        "failed_checks":counts["FAIL"],"other_errors":counts["ERROR"],"skipped":counts["SKIP"],
        "by_project":{k:dict(v) for k,v in sorted(by_project.items())},"framework_runs":raw,"cases":rows,
        "notes":["Fixture is synthetic and does not represent customer or production testing.",
                 "Browser startup failures are not application assertion failures; no Firefox cases executed.",
                 "Original framework reports remain in the local run folders; public XML is sanitized for machine-specific paths/hostname only.",
                 "Mobile projects use touch and viewport emulation, not a native phone."],
        "screenshots":sorted(images)}
(public/"report.json").write_text(json.dumps(report,indent=2)+"\n")
esc=lambda v:html.escape(str(v),quote=True)
matrix="".join(f'<tr><td>{esc(p)}</td><td>{c["PASS"]}</td><td>{c["BLOCKED_SETUP"]}</td><td>{c["FAIL"]+c["ERROR"]}</td></tr>' for p,c in sorted(by_project.items()))
body="".join(f'<tr data-state="{esc(r["status"])}"><td>{esc(r["project"])}</td><td>{esc(r["case"])}</td><td><span class="status {esc(r["status"].lower())}">{esc(r["status"])}</span></td><td>{r["duration_sec"]:.3f}</td><td>{esc(r["detail"])}</td></tr>' for r in rows)
gallery="".join(f'<figure><a href="{esc(p)}"><img src="{esc(p)}" loading="lazy" alt="Actual synthetic browser screenshot"></a><figcaption>{esc(p.replace("-"," ").removesuffix(".png"))}</figcaption></figure>' for p in sorted(images))
xmls="".join(f'<a href="{esc(p.name)}">{esc(p.stem)}</a>' for p in sorted(public.glob("junit-*.xml")))
template="""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__ execution evidence</title>
<style>:root{font:16px/1.5 system-ui;color:#252b35;background:#f5f3ee}*{box-sizing:border-box}body{margin:0}main{max-width:1160px;margin:auto;padding:32px 20px 56px}h1,h2{font-family:Georgia,serif;font-weight:400}h1{font-size:40px;margin:8px 0 5px}h2{font-size:25px;margin:28px 0 8px}.eyebrow{font-size:13px;color:#9a691e;font-weight:700;text-transform:uppercase;letter-spacing:.08em}.muted{color:#62676b}.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:22px 0}.card,figure{background:white;border:1px solid #e1dac9;border-radius:8px;padding:16px;margin:0}.card b{display:block;font-size:29px;color:#214966}.card span{font-size:13px}.scroll{overflow-x:auto;background:white;border:1px solid #e1dac9;border-radius:8px}table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}th,td{padding:10px 12px;border-bottom:1px solid #ece7dd}th{background:#f0ece3;white-space:nowrap}.status{font-weight:700;font-size:11px;padding:4px 7px;border-radius:4px;white-space:nowrap}.pass{color:#116a37;background:#e2f4e8}.blocked_setup{color:#815b03;background:#fff0bd}.fail,.error{color:#a22b2b;background:#fbe1dc}select{font:inherit;padding:7px;margin:8px 0 12px;border:1px solid #beb7a7;border-radius:4px}.gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}img{width:100%;height:200px;object-fit:contain;object-position:top}figcaption{font-size:13px;color:#575d60}.links{display:flex;flex-wrap:wrap;gap:14px}a{color:#825417}tr[hidden]{display:none}@media(max-width:700px){.cards{grid-template-columns:1fr 1fr}.gallery{grid-template-columns:1fr 1fr}h1{font-size:31px}main{padding:24px 14px}}</style></head>
<body><main><span class="eyebrow">OrderFlow · Actual local execution</span><h1>__TITLE__</h1><p class="muted">Independent fictional orders, isolated database, real browser interactions and independent API assertions.</p>
<div class="cards"><div class="card"><b>__TOTAL__</b><span>Scheduled cases</span></div><div class="card"><b>__PASS__</b><span>Passed</span></div><div class="card"><b>__BLOCKED__</b><span>Browser startup blocked</span></div><div class="card"><b>__FAIL__</b><span>Assertion failures</span></div></div>
<p class="muted">Local Firefox launch failed before test bodies executed. A framework failure/error is classified as infrastructure-blocked only when the real log reports the profile-folder launch error. Chromium and WebKit results are actual application checks; mobile means emulated browser viewport. No customer or production claim.</p>
<h2>Browser project matrix</h2><div class="scroll"><table><thead><tr><th>Project</th><th>Passed</th><th>Blocked</th><th>Other failure/error</th></tr></thead><tbody>__MATRIX__</tbody></table></div>
<h2>Case-level execution</h2><label>Result filter <select id="filter"><option value="all">All cases</option><option value="PASS">Passed</option><option value="BLOCKED_SETUP">Blocked at setup</option><option value="FAIL">Failure</option><option value="ERROR">Other error</option></select></label> <span id="count" aria-live="polite">__TOTAL__ cases</span>
<div class="scroll"><table><thead><tr><th>Browser project</th><th>Scenario</th><th>Outcome</th><th>Seconds</th><th>Evidence note</th></tr></thead><tbody id="cases">__ROWS__</tbody></table></div>
<h2>Browser evidence</h2><div class="gallery">__IMAGES__</div>
<h2>Machine-readable results</h2><div class="links"><a href="report.json">Derived case JSON</a>__XMLS__</div><p class="muted">Derived from the actual local framework reports. Original reports remain with the local run; only path/hostname redactions were applied to public XML copies.</p>
</main><script>const select=document.getElementById('filter'),rows=[...document.querySelectorAll('#cases tr')];select.addEventListener('change',()=>{let n=0;for(const r of rows){r.hidden=select.value!=='all'&&r.dataset.state!==select.value;if(!r.hidden)n++;}document.getElementById('count').textContent=n+' cases';});</script></body></html>"""
for key,val in {"TITLE":esc(suite_name),"TOTAL":len(rows),"PASS":counts["PASS"],"BLOCKED":counts["BLOCKED_SETUP"],"FAIL":counts["FAIL"],"MATRIX":matrix,"ROWS":body,"IMAGES":gallery,"XMLS":xmls}.items():
    template=template.replace(f"__{key}__",str(val))
(public/"index.html").write_text(template)
print(json.dumps({k:v for k,v in report.items() if k not in {"cases","framework_runs"}},indent=2))
