"""Constrained YAML native UI Walker plus Playwright and API reconciliations.
No dynamic code execution or remote test targets; unknown operations/fields fail closed.
"""
from pathlib import Path
import argparse, json, os, re, sys, time, traceback, uuid
from datetime import datetime, timezone
from urllib.parse import urlencode
from xml.etree.ElementTree import Element,SubElement,ElementTree
import yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"appium-selenium"))
from mobile_driver import Mobile, api, BASE, DEVICE
from playwright.sync_api import sync_playwright, expect

FIELDS={
 "sign_in":({"account"},set()),"tap":({"id"},set()),"fill":({"id","text"},set()),
 "hide_keyboard":(set(),set()),"expect_text":({"id","text"},set()),"expect_contains":({"id","text"},set()),
 "expect_absent":({"id"},set()),"capture_created_order":({"var"},set()),"web_login":({"account"},set()),
 "web_status":({"order_id","status"},set()),"api_order":({"account","order_id","expected"},set()),
 "api_http":({"account","path","expected_status"},{"method","body"}),"events":({"account","order_id","expected"},set()),
 "api_search_empty":({"account","search"},set())
}
VAR=re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
ACCOUNTS={"alpha-manager","alpha-viewer","beta-manager","beta-viewer"}
def interpolate(x,variables):
    if isinstance(x,str):
        def repl(m):
            if m.group(1) not in variables:raise ValueError(f"Undefined variable {m.group(1)}")
            return variables[m.group(1)]
        return VAR.sub(repl,x)
    if isinstance(x,list):return [interpolate(i,variables) for i in x]
    if isinstance(x,dict):return {k:interpolate(v,variables) for k,v in x.items()}
    return x

def load_flows(path):
    data=yaml.safe_load(Path(path).read_text())
    if not isinstance(data,dict) or set(data)!={"version","scenarios"} or data["version"]!=1:raise ValueError("Expected version 1 and scenarios")
    if not isinstance(data["scenarios"],list) or not data["scenarios"]:raise ValueError("Non-empty scenario list required")
    ids=set()
    for sc in data["scenarios"]:
        if not isinstance(sc,dict) or set(sc)!={"id","purpose","steps"} or not isinstance(sc["id"],str) or sc["id"] in ids or not re.fullmatch(r"[A-Za-z0-9_-]+",sc["id"]):raise ValueError("Invalid/duplicate scenario")
        ids.add(sc["id"])
        if not isinstance(sc["steps"],list) or not sc["steps"]:raise ValueError("Missing steps")
        available={"run_id":"sample"}
        for raw in sc["steps"]:
            if not isinstance(raw,dict) or raw.get("op") not in FIELDS:raise ValueError("Unknown operation")
            op=raw["op"];required,optional=FIELDS[op];keys=set(raw)-{"op"}
            if not required<=keys or not keys<=required|optional:raise ValueError(f"{op}: invalid fields")
            step=interpolate(raw,available)
            if "account" in step and step["account"] not in ACCOUNTS:raise ValueError("Unknown synthetic account")
            if op=="capture_created_order":
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",step["var"]) or step["var"] in available:raise ValueError("Duplicate/invalid variable")
                available[step["var"]]="ORD-A-DEMO"
            if op=="api_http":
                if not re.fullmatch(r"/api/orders/[A-Za-z0-9-]+(?:/cancel)?",step["path"]):raise ValueError("Unsafe API path")
                if step.get("method","GET") not in ("GET","POST"):raise ValueError("Unsupported API method")
    return data["scenarios"]

class Web:
    def __init__(self):
        self.p=sync_playwright().start()
        binary=os.environ.get("ORDERFLOW_CHROME","/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        kwargs={"headless":True}
        if Path(binary).exists():kwargs["executable_path"]=binary
        self.browser=self.p.chromium.launch(**kwargs)
        self.page=self.browser.new_page(viewport={"width":1280,"height":960})
    def login(self,account):
        self.page.goto(BASE);self.page.get_by_test_id("account").select_option(account)
        self.page.get_by_test_id("login").click()
        expect(self.page.get_by_test_id("identity")).to_contain_text(account)
    def status(self,oid,status):
        self.page.get_by_test_id("order-search").fill(oid)
        self.page.get_by_test_id("apply-filter").click()
        expect(self.page.locator(f'[data-order-id="{oid}"]').get_by_test_id("order-status")).to_have_text(re.compile(status,re.I))
    def close(self):self.browser.close();self.p.stop()

class Walker:
    def __init__(self,mobile,web):
        self.m=mobile;self.w=web
        self.vars={"run_id":uuid.uuid4().hex[:8]}
    def execute(self,raw):
        s=interpolate(raw,self.vars);op=s.pop("op")
        if op=="sign_in":self.m.sign_in(s["account"])
        elif op=="tap":self.m.click(s["id"])
        elif op=="fill":self.m.fill(s["id"],s["text"])
        elif op=="hide_keyboard":self.m.hide_keyboard()
        elif op=="expect_text":self.m.wait_text(s["id"],s["text"])
        elif op=="expect_contains":self.m.wait_text(s["id"],s["text"],partial=True)
        elif op=="expect_absent":self.m.absent(s["id"])
        elif op=="capture_created_order":
            msg=self.m.wait_text("message","Created ",partial=True)
            found=re.fullmatch(r"Created ([A-Za-z0-9-]+)",msg)
            assert found,msg;self.vars[s["var"]]=found.group(1);return {"captured":found.group(1)}
        elif op=="web_login":self.w.login(s["account"])
        elif op=="web_status":self.w.status(s["order_id"],s["status"])
        elif op=="api_order":
            code,body=api(s["account"],"/api/orders/"+s["order_id"]);assert code==200
            for k,v in s["expected"].items():assert body.get(k)==v,f"{k}: expected {v!r}, got {body.get(k)!r}"
            return {"http_status":code,"verified_fields":s["expected"]}
        elif op=="api_http":
            status,_=api(s["account"],s["path"],s.get("method","GET"),s.get("body"));assert status==s["expected_status"];return {"http_status":status}
        elif op=="events":
            code,body=api(s["account"],"/api/orders/"+s["order_id"]+"/events")
            actual=[r["event"] for r in body["items"]];assert code==200 and sorted(actual)==sorted(s["expected"])
            return {"events":actual}
        elif op=="api_search_empty":
            status,body=api(s["account"],"/api/orders?"+urlencode({"search":s["search"]}));assert status==200 and body["total"]==0
            return {"matched_orders":body["total"]}
        else:raise ValueError("Unknown operation")
        return {}

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--flow",default=str(Path(__file__).parent/"flows/cross-surface.yml"));parser.add_argument("--output");parser.add_argument("--lint",action="store_true");args=parser.parse_args()
    flows=load_flows(args.flow)
    if args.lint:print(f"Validated {len(flows)} scenarios and {sum(len(s['steps']) for s in flows)} steps");return 0
    if not args.output:parser.error("--output required for real execution")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False);results=[];m=w=None
    try:
        m=Mobile();w=Web();walker=Walker(m,w)
        for sc in flows:
            r={"case":sc["id"],"purpose":sc["purpose"],"steps":[],"verdict":"PASS"};start=time.monotonic()
            for step in sc["steps"]:
                row={"op":step["op"],"verdict":"PASS"};st=time.monotonic()
                try:row.update(walker.execute(step))
                except Exception as e:
                    r["verdict"]="FAIL";row.update(verdict="FAIL",error=f"{type(e).__name__}: {e}")
                    r["error"]=row["error"]
                row["duration_ms"]=round((time.monotonic()-st)*1000);r["steps"].append(row)
                if row["verdict"]=="FAIL":break
            if r["verdict"]=="FAIL":
                try:m.d.save_screenshot(str(out/(sc["id"]+"-mobile.png")));w.page.screenshot(path=out/(sc["id"]+"-web.png"))
                except Exception:pass
            r["duration_ms"]=round((time.monotonic()-start)*1000);results.append(r)
            print(sc["id"],r["verdict"],len(r["steps"]),r.get("error",""),flush=True)
    except Exception as e:
        print(traceback.format_exc(),file=sys.stderr);results.append({"case":"SETUP","verdict":"BLOCKED","error":f"{type(e).__name__}: {e}"})
    finally:
        for x in (w,m):
            if x:
                try:x.close()
                except Exception:pass
    summary={"project":"Python Walker + native Appium + Playwright Python","scope":"synthetic local OrderFlow execution; declarative YAML, actual Android UI, browser and API checks","timestamp_utc":datetime.now(timezone.utc).isoformat(),"base":BASE,"device":DEVICE,"planned_cases":len(flows),"planned_steps":sum(len(s["steps"]) for s in flows),"executed_steps":sum(len(r.get("steps",[])) for r in results),"passed":sum(r["verdict"]=="PASS" for r in results),"failed":sum(r["verdict"]=="FAIL" for r in results),"blocked":sum(r["verdict"]=="BLOCKED" for r in results),"results":results}
    (out/"report.json").write_text(json.dumps(summary,indent=2)+"\n")
    suite=Element("testsuite",name="YAML-Walker",tests=str(len(results)),failures=str(summary["failed"]),errors=str(summary["blocked"]))
    for r in results:
        case=SubElement(suite,"testcase",name=r["case"],time=str(r.get("duration_ms",0)/1000))
        if r["verdict"]!="PASS":SubElement(case,"failure" if r["verdict"]=="FAIL" else "error",message=r.get("error","")).text=r.get("error","")
    ElementTree(suite).write(out/"junit.xml",encoding="utf-8",xml_declaration=True)
    print(json.dumps({k:v for k,v in summary.items() if k!="results"},indent=2))
    return int(summary["passed"]!=len(flows) or summary["failed"] or summary["blocked"])
if __name__=="__main__":sys.exit(main())
