"""Export actual pre-fix failure and focused post-fix evidence; original raw reports remain ignored."""
import json,base64,html,re,shutil,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
here=Path(__file__).resolve().parent
dest=here/'evidence/race-regression';dest.mkdir(parents=True,exist_ok=True)
def specs(s):
    yield from s.get('specs',[])
    for child in s.get('suites',[]):yield from specs(child)
def redact(v):
    if v is None:return None
    return re.sub(r'/(?:private/)?var/folders/[^\s<>"\']+','$TEMP/profile',v.replace(str(Path.home()),'$HOME'))
records={}
for label,relative in [('before','runs/race-before-fix'),('fixed','runs/race-final-fix')]:
    run=here/relative;summary=json.loads((run/'summary.json').read_text());data=json.loads((run/'playwright.json').read_text())
    cases=[]
    for top in data['suites']:
        for spec in specs(top):
            result=spec['tests'][0]['results'][0];case={'name':spec['title'],'status':result['status'],'duration_ms':result['duration'],'observations':{},'screenshots':[]}
            for a in result.get('attachments',[]):
                if a['name'].endswith('-observation') and 'body' in a:
                    case['observations']=json.loads(base64.b64decode(a['body']))
                if a['name'].startswith('MQ-') and a.get('path'):
                    name=label+'-'+a['name']+'.png'
                    shutil.copyfile(a['path'],dest/name);case['screenshots'].append(name)
            cases.append(case)
    assert len(cases)==summary['total']
    records[label]={'summary':summary,'cases':cases}
    tree=ET.parse(run/'junit.xml')
    for e in tree.iter():
        if e.tag=='testsuite' and e.get('hostname'):e.set('hostname','local-workstation')
        for k,v in list(e.attrib.items()):e.set(k,redact(v))
        e.text=redact(e.text);e.tail=redact(e.tail)
    tree.write(dest/f'{label}-junit.xml',encoding='utf-8',xml_declaration=True)
assert records['before']['summary']['failed']==2 and records['fixed']['summary']['passed']==11
full={}
for label,run in [('typescript',here/'runs/race-full-regression'),('python',here.parent/'playwright-python/runs/race-full-regression')]:
    if not (run/'summary.json').exists():continue
    summary=json.loads((run/'summary.json').read_text())
    tree=ET.parse(run/'junit.xml')
    assert len(tree.getroot().findall('.//testcase'))==summary['total']
    for e in tree.iter():
        if e.tag=='testsuite' and e.get('hostname'):e.set('hostname','local-workstation')
        for k,v in list(e.attrib.items()):e.set(k,redact(v))
        e.text=redact(e.text);e.tail=redact(e.tail)
    tree.write(dest/f'full-{label}-junit.xml',encoding='utf-8',xml_declaration=True)
    shutil.copyfile(run/'summary.json',dest/f'full-{label}-summary.json')
    full[label]=summary
source_root=here.parents[1]
report={'scope':'Independent fictional OrderFlow local browser regression, not real tenant or production testing',
        'source_provenance':{'before_commit':'95d1256d3ef45ee3d9cd69887957814257dc9a73',
          'fixed_run':'Local uncommitted patch on that base; no hosted CI result claimed.',
          'fixed_file_sha256':{str(p.relative_to(source_root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [source_root/'app/app.js',source_root/'app/index.html',here/'tests/race-regressions.spec.ts']}},
        'full_post_fix_regressions':full,'before':records['before'],'fixed':records['fixed'],
        'method':'Playwright route.fetch obtains actual isolated API response; deferred release controls deterministic delivery order. Two frames after body completion permit render. Stale-error cases deliberately inject synthetic 503.',
        'patch':'Immutable session generation and list generation gate all success/error/finalization paths; explicit list loading/error state; stale mutation UI results ignored without pretending persisted writes were reversed.'}
(dest/'report.json').write_text(json.dumps(report,indent=2)+'\n')
esc=lambda v:html.escape(str(v),quote=True)
body='<h2>Full post-fix desktop regressions</h2>'+''.join(f'<p>{esc(lang)}: {summary["passed"]}/{summary["total"]} passed; <a href="full-{lang}-junit.xml">JUnit</a> · <a href="full-{lang}-summary.json">Summary</a></p>' for lang,summary in full.items())
for label in ['before','fixed']:
    group=records[label]
    body+=f'<h2>{esc(label.title())} — {group["summary"]["passed"]} passed, {group["summary"]["failed"]} failed</h2>'
    body+='<table><thead><tr><th>Scenario</th><th>Framework status</th><th>Actual observation</th></tr></thead><tbody>'
    for case in group['cases']:
        body+=f'<tr><td>{esc(case["name"])}</td><td>{esc(case["status"])}</td><td><code>{esc(json.dumps(case["observations"],ensure_ascii=False))}</code></td></tr>'
    body+='</tbody></table><div class="gallery">'
    for case in group['cases']:
        body+=''.join(f'<figure><a href="{esc(f)}"><img alt="Actual synthetic browser observation" src="{esc(f)}"></a><figcaption>{esc(f)}</figcaption></figure>' for f in case['screenshots'])
    body+='</div>'
(dest/'index.html').write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OrderFlow response race regression proof</title>
<style>body{{font:16px/1.55 system-ui;color:#253448;background:#f4f5f7;margin:0}}main{{max-width:1100px;margin:auto;padding:24px}}h1{{font-size:32px}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}th,td{{text-align:left;padding:10px;border-bottom:1px solid #dce3eb;overflow-wrap:anywhere}}th{{background:#e7edf3}}.gallery{{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}}figure{{margin:10px 0;background:white;padding:10px}}img{{width:100%;object-fit:contain}}code{{font-size:12px}}@media(max-width:650px){{.gallery{{grid-template-columns:1fr}}}}</style>
<main><h1>OrderFlow stale response regression</h1><p>Two independently reproduced test failures on the unpatched fictional browser app. Both corrected in a focused 11-scenario actual Chromium regression run. No production/customer-data or security-hardening claim.</p><p>{esc(report['method'])}</p><p><a href="report.json">Raw observation-derived JSON</a> · <a href="before-junit.xml">Pre-fix sanitized JUnit (2 failures)</a> · <a href="fixed-junit.xml">Post-fix sanitized JUnit (11 passes)</a></p>{body}</main></html>''')
print(json.dumps({k:v['summary'] for k,v in records.items()},indent=2))
