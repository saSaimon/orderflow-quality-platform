"""Render actual executed per-case Selenium evidence as a standalone review page."""
from __future__ import annotations
import argparse,csv,json
from collections import Counter,defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def render(source,output):
    results=json.loads((source/"case-results.json").read_text())
    summary=json.loads((source/"summary.json").read_text())
    counts=Counter(c["verdict"] for c in results["cases"])
    cats=defaultdict(Counter)
    for c in results["cases"]:cats[c["case"]["group"]][c["verdict"]]+=1
    assert len(results["cases"])==results["unique_catalog_cases"]==len({c["case"]["id"] for c in results["cases"]})
    assert sum(counts.values())==results["unique_catalog_cases"]
    csvpath=output.with_name("case-results.csv")
    output.parent.mkdir(parents=True,exist_ok=True)
    with csvpath.open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,lineterminator="\n",fieldnames=["case_id","category","actor","inputs","expected_contract","risk","verdict","seconds","browser_observations","http_observations"])
        writer.writeheader()
        for r in results["cases"]:
            c=r["case"]
            writer.writerow({"case_id":c["id"],"category":c["group"],"actor":c["actor"],"inputs":json.dumps(c["inputs"],ensure_ascii=False),
                "expected_contract":c["expected"],"risk":c["risk"],"verdict":r["verdict"],"seconds":r["seconds"],
                "browser_observations":sum(x.get("channel")=="browser" for x in r["observations"]),
                "http_observations":sum(x.get("channel")=="http" for x in r["observations"])})
    data={"cases":results["cases"],"summary":{k:summary.get(k) for k in ("execution","browser","elapsed_seconds","counts","expanded_catalog_counts","expanded_catalog_unique_executed")},
          "catalog":results["unique_catalog_cases"],"category_counts":{k:dict(v) for k,v in sorted(cats.items())}}
    # Data includes synthetic markup strings deliberately tested for text rendering.
    # Escape '<' in script-data JSON, then create DOM via textContent only.
    encoded=json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    html="""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>OrderFlow – Selenium case evidence</title><style>
    *{box-sizing:border-box}body{margin:0;background:#f5f2ed;color:#26231f;font:15px/1.55 system-ui,-apple-system,sans-serif}
    main{max-width:1220px;margin:auto;padding:36px 24px}h1,h2{font-family:Georgia,serif;line-height:1.15;font-weight:500}h1{font-size:40px;margin:9px 0 12px}h2{font-size:27px;margin:34px 0 12px}p{margin:8px 0}.eyebrow{font-size:12px;letter-spacing:.12em;color:#805818;text-transform:uppercase;font-weight:700}.intro{max-width:850px;color:#554f46}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-top:22px}.stat{padding:16px;background:#fff;border:1px solid #ded7ca;border-radius:9px}.stat strong{display:block;font:35px Georgia,serif;margin:6px 0}.stat span,.note{font-size:13px;color:#655e54}.tablewrap{overflow-x:auto;background:white;border:1px solid #ded7ca;border-radius:8px}table{border-collapse:collapse;text-align:left;width:100%;font-size:13px}td,th{padding:10px 13px;border-bottom:1px solid #e8e4da;vertical-align:top}th{font-size:12px;background:#ede7dd;text-transform:uppercase;letter-spacing:.04em}.pass{color:#236335;background:#e0f1e6}.fail{color:#952f18;background:#f9e2da}.skip{color:#62572e;background:#f5ebc9}.pill{font-size:12px;font-weight:700;padding:3px 8px;border-radius:4px;display:inline-block}details summary{cursor:pointer;color:#805818;font-weight:650}details pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f7f5ef;padding:10px;max-height:410px;overflow:auto;font-size:11px}label{display:flex;flex-direction:column;gap:3px;font-size:13px;font-weight:600}.filters{display:flex;flex-wrap:wrap;gap:12px;margin:12px 0}select,input{padding:8px;border:1px solid #c6beaf;border-radius:5px;background:white;font:inherit}input{min-width:200px}.category-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}.category{padding:9px 11px;border:1px solid #ded7ca;background:white;border-radius:6px;display:flex;justify-content:space-between;gap:10px;font-size:13px}.category b{color:#236335;white-space:nowrap}footer{margin-top:38px;border-top:1px solid #d0c8b9;padding:16px 0;color:#5e584b;font-size:13px}.links{display:flex;gap:18px;flex-wrap:wrap;margin:15px 0}.links a{color:#78521a}td:first-child{white-space:nowrap;font-weight:650}@media(max-width:600px){main{padding:22px 12px}h1{font-size:32px}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}td,th{padding:8px}}
    </style></head><body><main>
    <div class="eyebrow">Independent synthetic quality engineering · Actual browser observations</div>
    <h1>OrderFlow / Selenium case evidence</h1><p class="intro">Unique logical browser scenarios, each linked to an explicit risk and expected contract, with browser interactions and independently observed HTTP responses. Browser repetition and assertion counts do not inflate the catalog.</p>
    <div id="stats" class="stats"></div>
    <div class="links"><a href="summary.json">Run summary (JSON)</a><a href="case-results.json">Case traces (JSON)</a><a href="case-results.csv">Case index (CSV)</a><a href="junit.xml">JUnit execution</a></div>
    <h2>Coverage by category</h2><p class="note">Counts are one logical case per explicit identifier.</p><div id="categories" class="category-grid"></div>
    <h2>Explore individual test evidence</h2>
    <div class="filters"><label>Search ID, risk or expected behavior<input id="q" type="search"></label><label>Category<select id="group"><option value="">All categories</option></select></label><label>Verdict<select id="verdict"><option value="">All verdicts</option><option>PASSED</option><option>FAILED</option><option>SKIPPED</option></select></label></div>
    <p id="shown" class="note" aria-live="polite"></p><div class="tablewrap"><table><thead><tr><th>Case ID</th><th>Category</th><th>Actor</th><th>Risk</th><th>Result</th><th>Evidence</th></tr></thead><tbody id="rows"></tbody></table></div>
    <footer>All data and account identifiers are fictional local fixtures. The execution counts shown apply to this specific run; historical separate browser/Grid runs are not merged. No employer code, production credentials, customer data or SLA measurements.</footer></main>
    <script id="data" type="application/json">__DATA__</script><script>
    const data=JSON.parse(document.querySelector("#data").textContent);
    const create=(tag,text,cls)=>{let e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
    const stats=document.querySelector("#stats");
    function stat(label,value,note){const div=create("div",undefined,"stat");div.append(create("div",label),create("strong",value),create("span",note));stats.append(div)}
    stat("Expanded logical cases",String(data.catalog),"unique ID count");
    stat("Passed expanded",String(data.summary.expanded_catalog_counts.PASSED),"actual browser and HTTP");
    stat("Failed expanded",String(data.summary.expanded_catalog_counts.FAILED),"no assertion overrides");
    stat("Legacy regression",String(data.summary.counts.PASSED-data.summary.expanded_catalog_counts.PASSED),"separate supplemental count");
    const groups=document.querySelector("#categories"),group=document.querySelector("#group");
    for(const [cat,counts] of Object.entries(data.category_counts)){let d=create("div",undefined,"category");let count=Object.values(counts).reduce((a,b)=>a+b,0);d.append(create("span",cat),create("b",String(counts.PASSED||0)+"/"+count));groups.append(d);const opt=create("option",cat);group.append(opt)}
    const tbody=document.querySelector("#rows"),q=document.querySelector("#q"),verdict=document.querySelector("#verdict");
    function filter(){let match=data.cases.filter(r=>{let c=r.case;return (!group.value||group.value===c.group)&&(!verdict.value||verdict.value===r.verdict)&&(!q.value||[c.id,c.group,c.risk,c.expected,c.actor,JSON.stringify(c.inputs)].join(" ").toLowerCase().includes(q.value.toLowerCase()))});
    tbody.replaceChildren();for(const r of match){const c=r.case,t=create("tr");for(let txt of [c.id,c.group,c.actor,c.risk])t.append(create("td",txt));
    const v=create("td"),pill=create("span",r.verdict,"pill "+(r.verdict==="PASSED"?"pass":r.verdict==="FAILED"?"fail":"skip"));v.append(pill);t.append(v);
    const ev=create("td"),det=create("details"),s=create("summary",r.observations.length+" observed steps");det.append(s);
    det.addEventListener("toggle",()=>{if(det.open&&!det.querySelector("pre"))det.append(create("pre",JSON.stringify({expected:c.expected,inputs:c.inputs,actual_observations:r.observations,error:r.error},null,2)))});
    ev.append(det);t.append(ev);tbody.append(t)}
    document.querySelector("#shown").textContent=match.length+" / "+data.cases.length+" unique catalog cases";}
    q.addEventListener("input",filter);group.addEventListener("change",filter);verdict.addEventListener("change",filter);filter();
    </script></body></html>"""
    output.write_text(html.replace("__DATA__",encoded),encoding="utf-8")
    print(f"Rendered {len(results['cases'])} observed cases -> {output}")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,default=ROOT/"evidence"/"expanded")
    parser.add_argument("--output",type=Path,default=ROOT/"evidence"/"expanded"/"report.html")
    args=parser.parse_args();render(args.evidence,args.output)
