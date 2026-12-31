#!/usr/bin/env python3
"""Start actual OrderFlow fixture and execute version-pinned local Newman."""
import argparse
import datetime as dt
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8777)
    p.add_argument("--output",type=Path,default=HERE/"runs"/"latest")
    args=p.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    newman=HERE/"node_modules/newman/bin/newman.js"
    if not newman.is_file():
        raise SystemExit("Run npm ci --prefix suites/postman-newman first.")
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1",args.port))
    base=f"http://127.0.0.1:{args.port}"
    with tempfile.TemporaryDirectory(prefix="orderflow-newman-") as tmp, (output/"server.log").open("wb") as log:
        server=subprocess.Popen([sys.executable,str(ROOT/"app/server.py"),"--port",str(args.port),"--db",str(Path(tmp)/"fixture.sqlite")],cwd=ROOT,stdout=log,stderr=log)
        try:
            for _ in range(100):
                if server.poll() is not None: raise RuntimeError("Fixture exited; inspect server.log")
                try:
                    with urlopen(base+"/health",timeout=1) as h:
                        if h.status==200: break
                except OSError: pass
                time.sleep(.1)
            else: raise RuntimeError("Fixture readiness timeout")
            command=["node",str(newman),"run",str(HERE/"OrderFlow.postman_collection.json"),
                     "--environment",str(HERE/"OrderFlow.local.postman_environment.json"),
                     "--env-var","baseUrl="+base,"--reporters","cli,json,junit","--reporter-json-export",str(output/"newman-full.json"),
                     "--reporter-junit-export",str(output/"junit.xml"),"--timeout-request","15000","--color","off"]
            proc=subprocess.run(command,cwd=HERE)
            raw_path=output/"newman-full.json"
            if not raw_path.exists(): raise RuntimeError("Newman did not emit a report; inspect CLI output")
            raw=json.loads(raw_path.read_text())
            report=raw.get("run",{})
            stats=report.get("stats",{})
            cases=[]
            for ex in report.get("executions",[]):
                assertions=[]
                for a in ex.get("assertions",[]):
                    assertions.append({"name":a.get("assertion"),"outcome":"FAIL" if a.get("error") else ("SKIP" if a.get("skipped") else "PASS")})
                cases.append({"request":ex.get("item",{}).get("name"),"http_status":(ex.get("response") or {}).get("code"),
                              "elapsed_ms":(ex.get("response") or {}).get("responseTime"),"assertions":assertions})
            collection=json.loads((HERE/"OrderFlow.postman_collection.json").read_text())
            expected_requests=len(collection["item"])
            expected_assertions=sum(line.count("pm.test(") for item in collection["item"]
                                    for event in item["event"] if event["listen"]=="test"
                                    for line in event["script"]["exec"])
            request_stats=stats.get("requests",{})
            assert_stats=stats.get("assertions",{})
            gate=proc.returncode==0 and not report.get("failures") and len(cases)==expected_requests \
                 and request_stats.get("total")==expected_requests and request_stats.get("failed")==0 \
                 and request_stats.get("pending")==0 and assert_stats.get("total")==expected_assertions \
                 and assert_stats.get("failed")==0 and assert_stats.get("pending")==0
            summary={"project":"OrderFlow Newman collection regression","timestamp_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
                     "scope":"Actual local HTTP/SQLite synthetic fixture, sequential collection flow; no production claims",
                     "python":sys.version.split()[0],"node":subprocess.check_output(["node","--version"],text=True).strip(),
                     "newman":json.loads((HERE/"node_modules/newman/package.json").read_text())["version"],
                     "expected_requests":expected_requests,"expected_assertions":expected_assertions,
                     "requests":request_stats,"assertions":assert_stats,"iterations":stats.get("iterations",{}),
                     "failure_count":len(report.get("failures",[])),"exit_code":proc.returncode,
                     "gate":"PASS" if gate else "BLOCKED"}
            (output/"report.json").write_text(json.dumps({"summary":summary,"cases":cases},indent=2)+"\n")
            print(json.dumps(summary,indent=2))
            return 0 if gate else (proc.returncode or 1)
        finally:
            if server.poll() is None:
                server.terminate()
                try: server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill(); server.wait()
if __name__=="__main__":
    raise SystemExit(main())
