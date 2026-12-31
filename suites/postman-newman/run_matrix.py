"""Actual pinned Newman run, grouped by logical case, with final read-only SQLite audit."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
import hashlib
from pathlib import Path
import socket,sqlite3,subprocess,sys,tempfile,time
from urllib.request import urlopen
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
MANIFEST=json.loads((HERE.parent/"api-automation"/"case_matrix.json").read_text())["cases"]
def storage(db):
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as c:
        n={name:c.execute("SELECT count(*) FROM "+name).fetchone()[0] for name in ("orders","events","requests")}
        anomalies={
            "orphan_events":c.execute("SELECT count(*) FROM events e LEFT JOIN orders o ON o.id=e.order_id WHERE o.id IS NULL OR o.tenant<>e.tenant").fetchone()[0],
            "orphan_requests":c.execute("SELECT count(*) FROM requests r LEFT JOIN orders o ON o.id=r.order_id WHERE o.id IS NULL OR o.tenant<>r.tenant").fetchone()[0],
            "incorrect_created_count":c.execute("SELECT count(*) FROM orders o WHERE (SELECT count(*) FROM events e WHERE e.order_id=o.id AND e.event='created')<>1").fetchone()[0],
            "incorrect_cancel_count":c.execute("SELECT count(*) FROM orders o WHERE (SELECT count(*) FROM events e WHERE e.order_id=o.id AND e.event='cancelled')<>CASE WHEN o.status='cancelled' THEN 1 ELSE 0 END").fetchone()[0],
        }
        return n,anomalies

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",type=int,default=8787);p.add_argument("--output",type=Path,default=HERE/"runs/matrix")
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    newman=HERE/"node_modules/newman/bin/newman.js"
    if not newman.exists():raise SystemExit("npm ci --prefix suites/postman-newman")
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(("127.0.0.1",a.port))
    base=f"http://127.0.0.1:{a.port}"
    with tempfile.TemporaryDirectory(prefix="orderflow-matrix-newman-") as tmp,(out/"server.log").open("wb") as log:
        db=Path(tmp)/"fixture.sqlite"
        server=subprocess.Popen([sys.executable,str(ROOT/"app/server.py"),"--port",str(a.port),"--db",str(db)],stdout=log,stderr=log,cwd=ROOT)
        try:
            for _ in range(100):
                if server.poll() is not None:raise RuntimeError("Fixture exited")
                try:
                    with urlopen(base+"/health",timeout=1) as r:
                        if r.status==200:break
                except OSError:pass
                time.sleep(.1)
            else:raise RuntimeError("Fixture readiness timeout")
            before,_=storage(db)
            raw_path=out/"newman-full.json"; raw_path.unlink(missing_ok=True)
            with (out/"newman.log").open("wb") as cli:
                proc=subprocess.run(["node",str(newman),"run",str(HERE/"OrderFlow.matrix.postman_collection.json"),"--env-var","baseUrl="+base,"--reporters","cli,json,junit","--reporter-json-export",str(raw_path),"--reporter-junit-export",str(out/"newman-assertions.xml"),"--timeout-request","15000","--color","off"],cwd=HERE,stdout=cli,stderr=cli)
            raw=json.loads(raw_path.read_text())["run"]
            grouped=defaultdict(list)
            for ex in raw.get("executions",[]):
                name=ex["item"]["name"]; cid=name.split("/")[0]
                checks=[{"name":x.get("assertion"),"outcome":"FAIL" if x.get("error") else "SKIP" if x.get("skipped") else "PASS"} for x in ex.get("assertions",[])]
                response=ex.get("response") or {}
                grouped[cid].append({"request":name,"actual_status":response.get("code"),"elapsed_ms":response.get("responseTime"),"checks":checks})
            cases=[]
            for spec in MANIFEST:
                cid=spec["id"]; steps=grouped.get(cid,[])
                expected=len(spec["steps"])
                expected_names=[f"{cid}/{i:02}" for i in range(1,expected+1)]
                actual_names=[x["request"].split(" ")[0] for x in steps]
                outcome="BLOCKED" if actual_names!=expected_names or any(len(x["checks"])!=3 or x["actual_status"] is None for x in steps) else "FAIL" if any(check["outcome"]!="PASS" for x in steps for check in x["checks"]) else "PASS"
                cases.append(dict(case_id=cid,group=spec["group"],title=spec["title"],expected_steps=expected,actual_steps=len(steps),outcome=outcome,steps=steps))
            after,anomalies=storage(db)
            delta={k:after[k]-before[k] for k in before}
            expected_delta={k:sum(c["db_delta"][k] for c in MANIFEST) for k in before}
            count=Counter(c["outcome"] for c in cases)
            stats=raw["stats"]
            expected_steps=sum(len(c["steps"]) for c in MANIFEST)
            gate=proc.returncode==0 and count["PASS"]==len(MANIFEST) and len(grouped)==len(MANIFEST) and stats["requests"]["total"]==expected_steps and stats["assertions"]["total"]==expected_steps*3 and delta==expected_delta and not any(anomalies.values()) and not raw.get("failures")
            summary={"project":"OrderFlow Newman risk matrix","timestamp_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"scope":"Real local HTTP, independent case folders and final database reconciliation; synthetic fixture only","python":sys.version.split()[0],"node":subprocess.check_output(["node","--version"],text=True).strip(),"newman":json.loads((HERE/"node_modules/newman/package.json").read_text())["version"],"manifest_sha256":hashlib.sha256((HERE.parent/"api-automation"/"case_matrix.json").read_bytes()).hexdigest(),"scheduled":len(MANIFEST),"passed":count["PASS"],"failures":count["FAIL"],"blocked":count["BLOCKED"],"requests":stats["requests"],"assertions":stats["assertions"],"db_delta":delta,"db_expected_delta":expected_delta,"db_anomalies":anomalies,"gate":"PASS" if gate else "BLOCKED"}
            (out/"report.json").write_text(json.dumps({"summary":summary,"cases":cases},indent=2)+"\n")
            suite=ET.Element("testsuite",name="OrderFlow logical Newman cases",tests=str(len(cases)),failures=str(count["FAIL"]),errors=str(count["BLOCKED"]),skipped="0")
            for c in cases:
                node=ET.SubElement(suite,"testcase",classname=c["group"],name=c["case_id"]+" "+c["title"])
                if c["outcome"]!="PASS":ET.SubElement(node,"failure" if c["outcome"]=="FAIL" else "error",message=c["outcome"])
            ET.indent(suite);ET.ElementTree(suite).write(out/"junit.xml",encoding="utf-8",xml_declaration=True)
            print(json.dumps(summary,indent=2));return 0 if gate else 1
        finally:
            if server.poll() is None:
                server.terminate()
                try:server.wait(timeout=5)
                except subprocess.TimeoutExpired:server.kill();server.wait()
if __name__=="__main__":raise SystemExit(main())
