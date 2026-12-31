"""Execute four independent contract checks through real Appium & Selenium browsers."""
import argparse,json,sys,time,traceback,uuid
from pathlib import Path
from datetime import datetime,timezone
from xml.etree.ElementTree import Element,SubElement,ElementTree
from mobile_driver import Mobile,SeleniumWeb,api,BASE,DEVICE

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",required=True);args=p.parse_args()
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    results=[];mobile=web=None;context={}
    def emit(name,fn):
        t=time.monotonic();r={"case":name}
        try: r.update(fn() or {});r["verdict"]="PASS"
        except Exception as e:
            err=f"{type(e).__name__}: {e}".split("\nStacktrace:")[0].split("\nStacktrace")[0];r.update(verdict="BLOCKED" if any(t in err.lower() for t in ("socket hang up","instrumentation process","device offline","prerequisite lifecycle")) else "FAIL",error=err)
            if mobile:
                try:mobile.d.save_screenshot(str(out/(name+".png")))
                except Exception:pass
            if web:
                try:web.d.save_screenshot(str(out/(name+"-web.png")))
                except Exception:pass
        r["duration_ms"]=round((time.monotonic()-t)*1000);results.append(r);print(r,flush=True)
    try:
        mobile=Mobile();web=SeleniumWeb()
        def tenant():
            mobile.sign_in("alpha-manager")
            assert mobile.order_status("ORD-A-1002")=="processing"
            mobile.absent("order-ORD-B-1001")
            web.login("alpha-manager")
            assert web.status("ORD-A-1002","processing")=="processing"
            assert api("alpha-manager","/api/orders/ORD-B-1001")[0]==404
            return {"order":"ORD-A-1002","web_status":"processing","foreign_http":404}
        emit("MOB-01-tenant-login",tenant)
        def create():
            mobile.sign_in("alpha-manager");customer="Mobile Appium "+uuid.uuid4().hex[:7]
            oid=mobile.create("LAMP",2,customer);context["id"]=oid
            assert mobile.order_status(oid)=="processing"
            status,body=api("alpha-manager","/api/orders/"+oid)
            assert status==200 and body["customer"]==customer and body["quantity"]==2 and body["total_cents"]==5000 and body["status"]=="processing"
            assert api("beta-manager","/api/orders/"+oid)[0]==404
            web.login("alpha-manager");assert web.status(oid,"processing")=="processing"
            return {"order_id":oid,"mobile_status":"processing","web_status":"processing","total_cents":5000,"cross_tenant_http":404}
        emit("MOB-02-create-mobile-web",create)
        def cancel():
            oid=context.get("id");assert oid,"Prerequisite lifecycle create did not produce an order"
            mobile.cancel(oid,confirm=False)
            assert api("alpha-manager","/api/orders/"+oid)[1]["status"]=="processing"
            mobile.cancel(oid)
            assert mobile.order_status(oid)=="cancelled"
            assert api("alpha-manager","/api/orders/"+oid)[1]["status"]=="cancelled"
            assert web.status(oid,"cancelled")=="cancelled"
            status,audit=api("alpha-manager","/api/orders/"+oid+"/events")
            assert status==200 and sorted(x["event"] for x in audit["items"])==["cancelled","created"]
            return {"order_id":oid,"dismiss_status":"processing","web_status":"cancelled","events":[x["event"] for x in audit["items"]]}
        emit("MOB-03-confirmed-cancel",cancel)
        def viewer():
            mobile.sign_in("alpha-viewer")
            assert mobile.order_status("ORD-A-1002")=="processing"
            mobile.absent("create-order");mobile.absent("cancel-ORD-A-1002")
            status,_=api("alpha-viewer","/api/orders/ORD-A-1002/cancel","POST",{"confirmed":True})
            assert status==403
            assert api("alpha-manager","/api/orders/ORD-A-1002")[1]["status"]=="processing"
            web.login("alpha-viewer");assert web.status("ORD-A-1002","processing")=="processing"
            return {"viewer_write_http":403,"order_status":"processing"}
        emit("MOB-04-viewer-role",viewer)
    except Exception as e:
        results.append({"case":"SETUP","verdict":"BLOCKED","error":f"{type(e).__name__}: {e}"})
        print(traceback.format_exc(),file=sys.stderr)
    finally:
        for driver in (web,mobile):
            if driver:
                try:driver.close()
                except Exception:pass
    summary={"project":"Appium native Android + Selenium web","scope":"isolated local synthetic OrderFlow HTTP/SQLite application","timestamp_utc":datetime.now(timezone.utc).isoformat(),"base":BASE,"device":DEVICE,"passed":sum(x["verdict"]=="PASS" for x in results),"failed":sum(x["verdict"]=="FAIL" for x in results),"blocked":sum(x["verdict"]=="BLOCKED" for x in results),"results":results}
    (out/"report.json").write_text(json.dumps(summary,indent=2)+"\n")
    suite=Element("testsuite",name="Appium-Selenium",tests=str(len(results)),failures=str(summary["failed"]),errors=str(summary["blocked"]))
    for r in results:
        case=SubElement(suite,"testcase",name=r["case"],time=str(r.get("duration_ms",0)/1000))
        if r["verdict"]!="PASS":SubElement(case,"failure" if r["verdict"]=="FAIL" else "error",message=r.get("error","")).text=r.get("error","")
    ElementTree(suite).write(out/"junit.xml",encoding="utf-8",xml_declaration=True)
    print(json.dumps(summary,indent=2))
    return int(summary["passed"]!=4 or summary["failed"] or summary["blocked"])
if __name__=="__main__":sys.exit(main())
