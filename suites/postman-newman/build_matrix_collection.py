"""Compile the shared risk manifest into importable Postman v2.1 cases."""
import json
import re
from pathlib import Path
from urllib.parse import quote
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/"api-automation"/"case_matrix.json"
manifest=json.loads(SOURCE.read_text())["cases"]
items=[]
for case in manifest:
    cid=case["id"]; prefix=cid.replace("-","_")
    def substitute(value):
        if isinstance(value,str):
            value=value.replace("$case",cid)
            return re.sub(r"\$(oid|other)\b",lambda m:"{{"+prefix+"_"+m.group(1)+"}}",value)
        if isinstance(value,dict):return {k:substitute(v) for k,v in value.items()}
        if isinstance(value,list):return [substitute(v) for v in value]
        return value
    requests=[]
    for index,original in enumerate(case["steps"],1):
        s=substitute(original)
        headers=[{"key":"Accept","value":"application/json"}]
        if s.get("token") is not None:headers.append({"key":"Authorization","value":"Bearer "+s["token"]})
        if "auth" in s:headers.append({"key":"Authorization","value":s["auth"]})
        if "key" in s:headers.append({"key":"Idempotency-Key","value":s["key"]})
        req={"method":s["method"],"header":headers,"url":"{{baseUrl}}"+s["path"],"description":case["title"]}
        if "raw" in s or "body" in s:
            headers.append({"key":"Content-Type","value":"application/json"})
            req["body"]={"mode":"raw","raw":s["raw"] if "raw" in s else json.dumps(s["body"],ensure_ascii=False),"options":{"raw":{"language":"json"}}}
        expected=json.dumps({k:s[k] for k in ("status","fields","exact","save") if k in s},ensure_ascii=False)
        js=f'''
const expected = {expected};
const resolved = v => {{
  if (typeof v === "string") return pm.variables.replaceIn(v);
  if (Array.isArray(v)) return v.map(resolved);
  if (v !== null && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k,x]) => [k,resolved(x)]));
  return v;
}};
pm.test("{cid}/{index} HTTP status", () => pm.response.to.have.status(expected.status));
pm.test("{cid}/{index} JSON content type", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));
pm.test("{cid}/{index} contract and evidence", () => {{
  const body = pm.response.json();
  pm.expect(body).to.be.an("object");
  if (expected.status >= 400) pm.expect(body.error).to.be.a("string").and.not.empty;
  for (const [key,value] of Object.entries(expected.fields || {{}})) {{
    if (key.includes("|contains:")) {{
      const [arr,field] = key.split("|contains:");
      pm.expect(body[arr].map(x=>x[field])).to.include(resolved(value));
    }} else {{
      let actual = body;
      for (const segment of key.split(".")) actual = actual[segment];
      pm.expect(actual,key).to.deep.equal(resolved(value));
    }}
  }}
  if ("exact" in expected) pm.expect(body).to.deep.equal(resolved(expected.exact));
  for (const [field,variable] of Object.entries(expected.save || {{}})) {{
    pm.expect(body[field]).to.be.a("string").and.not.empty;
    pm.collectionVariables.set("{prefix}_"+variable,body[field]);
  }}
}});
'''
        requests.append({"name":f"{cid}/{index:02} {s['method']} {s['path'].split('?')[0]}","request":req,
                         "event":[{"listen":"test","script":{"type":"text/javascript","exec":js.strip().splitlines()}}]})
    items.append({"name":f"{cid} · {case['title']}","description":f"{case['group']} — one logical case, {len(requests)} real HTTP step(s).","item":requests})
collection={"info":{"name":"OrderFlow · 249 risk-based logical API cases","schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
                   "description":"Independent fictional local app; each folder is one logical case. Run against a fresh fixture only. No company data."},
            "variable":[{"key":"baseUrl","value":"http://127.0.0.1:8787","type":"string"}],"item":items}
(HERE/"OrderFlow.matrix.postman_collection.json").write_text(json.dumps(collection,ensure_ascii=False,indent=2)+"\n")
print(len(items),"case folders",sum(len(x["item"]) for x in items),"requests")
