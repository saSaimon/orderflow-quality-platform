"""Execute a scoped selection of the data-driven matrix against actual native UI, API and browser.
Selection is bounded by default. A case is not PASS merely because its generator/lint succeeded.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlencode
from uuid import uuid4
from xml.etree.ElementTree import Element, SubElement, ElementTree
from risk_matrix import catalogue, validate, PRODUCTS
from risk_shards import select as select_shard, digest
from native_readiness import create_ready_mobile, has_launcher_anr
from mobile_driver import Mobile, SeleniumWeb, api, BASE, DEVICE
from selenium.webdriver.common.by import By
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import StaleElementReferenceException, NoSuchElementException

HERE = Path(__file__).resolve().parent

class SeleniumAdapter:
    def __init__(self):
        self.driver=SeleniumWeb()
        self.d=self.driver.d
    def login(self,account):self.driver.login(account)
    def status(self,oid,status):assert self.driver.status(oid,status)==status
    def absent(self,oid):
        field=self.driver.find("order-search");field.clear();field.send_keys(oid)
        self.driver.find("apply-filter").click()
        def empty(d):
            return any(e.is_displayed() for e in d.find_elements(By.CSS_SELECTOR,'[data-testid="empty-state"]')) and not d.find_elements(By.CSS_SELECTOR,f'[data-order-id="{oid}"]')
        WebDriverWait(self.d,15).until(empty)
    def cancel(self,oid):
        row=self.d.find_element(By.CSS_SELECTOR,f'[data-order-id="{oid}"]')
        row.find_element(By.CSS_SELECTOR,'[data-testid="cancel-order"]').click()
        self.driver.find("confirm-cancel").click()
        self.status(oid,"cancelled")
    def controls(self,oid,manager):
        self.status(oid,"processing")
        assert any(e.is_displayed() for e in self.d.find_elements(By.CSS_SELECTOR,'[data-testid="create-form"]'))==manager
        assert any(e.is_displayed() for e in self.d.find_elements(By.CSS_SELECTOR,f'[data-order-id="{oid}"] [data-testid="cancel-order"]'))==manager
    def no_cancel(self,oid):
        assert not any(e.is_displayed() for e in self.d.find_elements(By.CSS_SELECTOR,f'[data-order-id="{oid}"] [data-testid="cancel-order"]'))
    def logout(self):
        self.driver.find("logout").click();self.driver.find("login")
        assert not any(e.is_displayed() for e in self.d.find_elements(By.CSS_SELECTOR,'[data-testid="identity"]'))
    def screenshot(self,path):self.d.save_screenshot(str(path))
    def close(self):self.driver.close()

class RiskCase:
    def __init__(self,mobile,web,row):
        self.m=mobile;self.w=web;self.row=row;self.p=row["parameters"];self.steps=[]
        self.tenant=self.p["tenant"];self.manager=self.tenant+"-manager"
        self.other="beta" if self.tenant=="alpha" else "alpha"
        self.marker=uuid4().hex[:12]
    def check(self,label,fn):
        t=time.monotonic()
        try:
            result=fn()
            self.steps.append(dict(check=label,verdict="PASS",duration_ms=round((time.monotonic()-t)*1000)))
            return result
        except Exception as e:
            self.steps.append(dict(check=label,verdict="FAIL",duration_ms=round((time.monotonic()-t)*1000),error=f"{type(e).__name__}: {e}"))
            raise
    def http(self,account,path,expected,method="GET",body=None,key=None):
        def do():
            status,result=api(account,path,method,body,key)
            assert status==expected,(status,expected,result)
            return result
        return self.check(f"{method} {path} -> {expected} as {account}",do)
    def event(self,oid,events,account=None):
        result=self.http(account or self.manager,"/api/orders/"+oid+"/events",200)
        assert [x["event"] for x in result["items"]]==events, result
    def order(self,oid,expected,account=None):
        result=self.http(account or self.manager,"/api/orders/"+oid,200)
        for k,v in expected.items():assert result[k]==v,(k,result[k],v)
        return result
    def fixture(self,account=None,sku="LAMP",qty=1,customer=None,key=None):
        account=account or self.manager
        customer=customer or ("Fixture-"+self.marker)
        data=dict(sku=sku,quantity=qty,customer=customer)
        return self.http(account,"/api/orders",201,"POST",data,key or uuid4().hex)["id"]
    def total(self,account=None):
        return self.http(account or self.manager,"/api/orders?limit=1",200)["total"]
    def native_login(self,account):
        self.check("Native account identity "+account,lambda:self.m.sign_in(account))
    def web_login(self,account):
        self.check("Web account identity "+account,lambda:self.w.login(account))
    def native_status(self,oid,status):
        def observe():
            aid="status-"+oid
            # The shipped seed can be below the first visible native row. Search only
            # within the actual Orders ScrollView, never arbitrary screen coordinates.
            if oid=="ORD-A-1001" and not self.m.text_once(aid):
                self.m.d.find_element(AppiumBy.ANDROID_UIAUTOMATOR,
                    'new UiScrollable(new UiSelector().scrollable(true)).scrollIntoView(new UiSelector().description("'+aid+'"))')
            return self.m.wait_text(aid,status)
        self.check("Native state "+status,observe)
    def web_status(self,oid,status):
        self.check("Web state "+status,lambda:self.w.status(oid,status))
    def fill(self,aid,value):
        if str(value):
            self.m.fill(aid,value)
        else:self.m.find(aid).clear()
    def visible(self,oid,status,account=None):
        account=account or self.manager
        self.native_login(account);self.native_status(oid,status)
        self.web_login(account);self.web_status(oid,status)
    def create(self):
        sku=self.p.get("sku","LAMP");qty=self.p.get("quantity",1)
        cust=self.p.get("customer","Native-"+self.marker)
        self.native_login(self.manager)
        oid=self.check("Create via native form",lambda:self.m.create(sku,qty,cust))
        self.native_status(oid,"processing")
        self.order(oid,dict(customer=cust.strip(),sku=sku,quantity=qty,total_cents=PRODUCTS[sku]*qty,status="processing",tenant=self.tenant))
        self.http(self.other+"-manager","/api/orders/"+oid,404)
        self.event(oid,["created"])
        self.web_login(self.manager);self.web_status(oid,"processing")
    def invalid_native(self):
        fixture=self.fixture()
        before=self.total()
        self.native_login(self.manager);self.native_status(fixture,"processing")
        self.m.click("product-LAMP");self.fill("quantity",self.p.get("quantity",1))
        self.fill("customer",self.p.get("customer","Invalid-"+self.marker));self.m.hide_keyboard()
        self.check("Submit invalid native input",lambda:self.m.click("create-order"))
        self.check("Native validation error",lambda:self.m.wait_text("message","Error:",partial=True))
        assert self.total()==before
        self.order(fixture,{"status":"processing"});self.event(fixture,["created"])
        self.web_login(self.manager);self.web_status(fixture,"processing")
    def lifecycle(self):
        oid=self.fixture(sku=self.p["sku"]);action=self.p["action"]
        self.visible(oid,"processing")
        if action=="dismiss":
            self.check("Dismiss native confirmation",lambda:self.m.cancel(oid,False))
            self.native_status(oid,"processing");self.web_status(oid,"processing")
            self.order(oid,{"status":"processing"});self.event(oid,["created"]);return
        if action=="unconfirmed-api":
            self.http(self.manager,"/api/orders/"+oid+"/cancel",400,"POST",{"confirmed":False})
            self.native_status(oid,"processing");self.web_status(oid,"processing")
            self.order(oid,{"status":"processing"});self.event(oid,["created"]);return
        if action in ("confirm","repeat"):
            self.check("Confirm native cancellation",lambda:self.m.cancel(oid))
        elif action=="web-to-native":
            self.check("Confirm web cancellation",lambda:self.w.cancel(oid));self.m.click("refresh")
        elif action=="api-to-native":
            self.http(self.manager,"/api/orders/"+oid+"/cancel",200,"POST",{"confirmed":True});self.m.click("refresh")
        else:raise ValueError(action)
        self.native_status(oid,"cancelled");self.web_status(oid,"cancelled")
        self.order(oid,{"status":"cancelled"});self.event(oid,["created","cancelled"])
        self.m.absent("cancel-"+oid)
        if action=="repeat":
            self.http(self.manager,"/api/orders/"+oid+"/cancel",409,"POST",{"confirmed":True})
            self.event(oid,["created","cancelled"])
    def access(self):
        account=self.tenant+"-"+self.p["role"];is_manager=self.p["role"]=="manager"
        own=self.fixture();foreign=self.fixture(self.other+"-manager");action=self.p["action"]
        self.visible(own,"processing",account);self.order(own,{"tenant":self.tenant},account)
        if action=="own-read":self.event(own,["created"],account)
        elif action=="foreign-read":self.http(account,"/api/orders/"+foreign,404)
        elif action=="foreign-events":self.http(account,"/api/orders/"+foreign+"/events",404)
        elif action=="foreign-cancel":
            self.http(account,"/api/orders/"+foreign+"/cancel",404 if is_manager else 403,"POST",{"confirmed":True})
            self.order(foreign,{"status":"processing"},self.other+"-manager")
            self.event(foreign,["created"],self.other+"-manager")
        elif action=="foreign-hidden":
            self.m.absent("order-"+foreign);self.w.absent(foreign)
        elif action=="role-controls":
            if is_manager:
                self.m.find("create-order");self.m.find("cancel-"+own)
            else:
                self.m.absent("create-order");self.m.absent("cancel-"+own)
            self.w.controls(own,is_manager)
        elif action=="logout":
            self.m.click("logout");self.m.find("login");self.m.absent("identity");self.m.absent("order-"+own);self.w.logout()
        elif action=="account-switch":
            self.visible(foreign,"processing",self.other+"-viewer")
            self.m.absent("order-"+own);self.w.absent(own)
        else:raise ValueError(action)
    def api_invalid(self):
        fixture=self.fixture();before=self.total()
        label=self.p["label"];field=self.p["field"];value=self.p["value"]
        payload=dict(sku="LAMP",quantity=1,customer="Bad-"+self.marker)
        key=uuid4().hex
        if field=="key":key=value
        elif label.startswith("missing-"):payload.pop(field)
        else:payload[field]=value
        self.http(self.manager,"/api/orders",400,"POST",payload,key)
        assert self.total()==before
        self.visible(fixture,"processing")
        self.order(fixture,{"status":"processing"});self.event(fixture,["created"])
    def idempotency(self):
        action=self.p["action"];key=uuid4().hex
        payload=dict(sku="LAMP",quantity=2,customer="Replay-"+self.marker)
        oid=self.fixture(sku="LAMP",qty=2,customer=payload["customer"],key=key)
        before=self.total()
        if action=="replay":
            result=self.http(self.manager,"/api/orders",200,"POST",payload,key);assert result["id"]==oid
        elif action=="viewer-write":
            self.http(self.tenant+"-viewer","/api/orders",403,"POST",payload,uuid4().hex)
        elif action=="cross-tenant-key":
            result=self.http(self.other+"-manager","/api/orders",201,"POST",payload,key);assert result["id"]!=oid
            self.http(self.manager,"/api/orders/"+result["id"],404)
            self.event(result["id"],["created"],self.other+"-manager")
            self.visible(result["id"],"processing",self.other+"-manager")
        else:
            changed=dict(payload);changed[{"conflict-qty":"quantity","conflict-sku":"sku","conflict-customer":"customer"}[action]]={"conflict-qty":3,"conflict-sku":"MUG","conflict-customer":"Changed-"+self.marker}[action]
            self.http(self.manager,"/api/orders",409,"POST",changed,key)
        assert self.total()==before
        self.order(oid,{"quantity":2,"sku":"LAMP","customer":payload["customer"],"status":"processing"})
        self.event(oid,["created"]);self.visible(oid,"processing")
    def guards(self):
        action=self.p["action"]
        oid="ORD-A-1001" if action=="shipped-read-only" else self.fixture()
        status="shipped" if action=="shipped-read-only" else "processing"
        if action=="cancelled-no-control":
            self.http(self.manager,"/api/orders/"+oid+"/cancel",200,"POST",{"confirmed":True});status="cancelled"
        self.visible(oid,status,self.tenant+"-viewer" if action=="viewer-cancel" else self.manager)
        if action in ("cancelled-no-control","shipped-read-only"):
            self.m.absent("cancel-"+oid);self.w.no_cancel(oid)
            self.http(self.manager,"/api/orders/"+oid+"/cancel",409,"POST",{"confirmed":True})
        elif action=="viewer-cancel":
            self.m.absent("cancel-"+oid);self.w.controls(oid,False)
            self.http(self.tenant+"-viewer","/api/orders/"+oid+"/cancel",403,"POST",{"confirmed":True})
        else:
            self.http(self.manager,"/api/orders/"+oid+"/cancel",400,"POST",{} if action=="missing-confirmation" else {"confirmed":False})
        self.order(oid,{"status":status});self.event(oid,["created","cancelled"] if status=="cancelled" else ["created"])
        self.native_status(oid,status);self.web_status(oid,status)
    def run(self):
        handlers={"valid-create":self.create,"native-valid-customer":self.create,
                  "native-invalid-quantity":self.invalid_native,"native-invalid-customer":self.invalid_native,
                  "lifecycle":self.lifecycle,"access":self.access,"api-invalid":self.api_invalid,
                  "idempotency":self.idempotency,"state-guards":self.guards}
        handlers[self.row["group"]]()

def run_matrix(rows,web_factory,folder,argv=None):
    p=argparse.ArgumentParser();p.add_argument("--selection",choices=("ci","all"),default="ci")
    p.add_argument("--case",action="append");p.add_argument("--group",action="append")
    p.add_argument("--output");p.add_argument("--lint",action="store_true")
    p.add_argument("--shard-index",type=int);p.add_argument("--shard-count",type=int);args=p.parse_args(argv)
    validate(rows)
    if args.shard_index is not None or args.shard_count is not None:
        if args.case or args.group or args.selection!="all" or args.shard_index is None or args.shard_count is None:
            p.error("Sharding requires --selection all --shard-index 0..3 --shard-count 4, without case/group filters")
        try:selected=select_shard(rows,args.shard_index,args.shard_count)
        except ValueError as exc:p.error(str(exc))
    elif args.case:
        invalid=set(args.case)-{r["id"] for r in rows}
        if invalid:p.error(f"Unknown IDs: {sorted(invalid)}")
        selected=[r for r in rows if r["id"] in args.case]
    elif args.group:
        invalid=set(args.group)-{r["group"] for r in rows}
        if invalid:p.error(f"Unknown groups: {sorted(invalid)}")
        selected=[r for r in rows if r["group"] in args.group]
    else:selected=[r for r in rows if args.selection=="all" or r["smoke"]]
    # Seed shipped order must execute before mutations fill the mobile's top-10 view.
    selected.sort(key=lambda r:(r["parameters"].get("action")!="shipped-read-only",r["id"]))
    if args.lint:
        print(f"Validated {len(rows)} logical scenarios; selected {len(selected)}; native/browser NOT run")
        return 0
    if not args.output:p.error("--output required")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False);m=w=None;results=[];setup_error=None;readiness=None
    try:
        m,readiness=create_ready_mobile(Mobile,out);w=web_factory()
        for row in selected:
            case=RiskCase(m,w,row);result={**row};started=time.monotonic()
            try:case.run();result["verdict"]="PASS"
            except Exception as exc:
                err=f"{type(exc).__name__}: {exc}".split("\nStacktrace:")[0]
                infrastructure=any(x in err.lower() for x in ("device offline","socket hang up","instrumentation process","invalid session id","connection refused"))
                # A product TimeoutException stays FAIL unless an exact external system modal is observed.
                if "timeoutexception" in err.lower():
                    try:
                        if has_launcher_anr(m):
                            infrastructure=True
                            err+="; observed external Android Pixel Launcher ANR covering synthetic app"
                    except Exception:pass
                result.update(verdict="BLOCKED" if infrastructure else "FAIL",error=err)
                try:m.d.save_screenshot(str(out/(row["id"]+"-native.png")));w.screenshot(out/(row["id"]+"-web.png"))
                except Exception:pass
            result["checks"]=case.steps;result["duration_ms"]=round((time.monotonic()-started)*1000);results.append(result)
            print(row["id"],result["verdict"],row["title"],flush=True)
            if result["verdict"]=="BLOCKED":break
    except Exception as exc:
        setup_error=f"{type(exc).__name__}: {exc}";print("Setup blocked: "+setup_error,file=sys.stderr)
    finally:
        for driver in (w,m):
            if driver:
                try:driver.close()
                except Exception:pass
    executed={r["id"] for r in results}
    remaining=[{**r,"verdict":"NOT_EXECUTED"} for r in rows if r["id"] not in executed]
    report={"suite":folder.name,"timestamp_utc":datetime.now(timezone.utc).isoformat(),"base":BASE,"device":DEVICE,
            "designed":len(rows),"selected":len(selected),"selected_ids":[r["id"] for r in selected],
            "manifest_sha256":digest(rows),"shard_index":args.shard_index,"shard_count":args.shard_count,"attempted":len(results),
            "passed":sum(r["verdict"]=="PASS" for r in results),"failed":sum(r["verdict"]=="FAIL" for r in results),
            "blocked":sum(r["verdict"]=="BLOCKED" for r in results),"not_executed":len(remaining),
            "selected_not_executed":len(selected)-len(results),"setup_error":setup_error,"native_readiness":readiness,"results":results+remaining}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    suite=Element("testsuite",name=folder.name,tests=str(len(results)),failures=str(report["failed"]),errors=str(report["blocked"]))
    for r in results:
        node=SubElement(suite,"testcase",name=r["id"],time=str(r["duration_ms"]/1000))
        if r["verdict"]!="PASS":SubElement(node,"failure" if r["verdict"]=="FAIL" else "error",message=r.get("error",""))
    if setup_error:
        suite.set("tests",str(len(results)+1));suite.set("errors",str(report["blocked"]+1))
        SubElement(SubElement(suite,"testcase",name="SETUP"),"error",message=setup_error)
    ElementTree(suite).write(out/"junit.xml",encoding="utf-8",xml_declaration=True)
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
    return int(report["passed"]!=len(selected))
if __name__=="__main__":
    sys.exit(run_matrix(json.loads((HERE/"risk-manifest.json").read_text()),SeleniumAdapter,HERE))
