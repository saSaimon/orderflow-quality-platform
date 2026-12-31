#!/usr/bin/env python3
"""Start an isolated fixture, execute unittest suite and emit genuine evidence."""
import argparse
import datetime as dt
import json
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from client import OrderFlowClient

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cases = {}
        self.started = {}
    def startTest(self, test):
        self.started[test.id()] = time.perf_counter()
        super().startTest(test)
    def record(self, test, outcome, detail=""):
        old = self.cases.get(test.id())
        if old and old["outcome"] in {"FAIL", "ERROR"}:
            outcome = "ERROR" if "ERROR" in {old["outcome"], outcome} else "FAIL"
            detail = "; ".join(x for x in (old["detail"], detail) if x)
        self.cases[test.id()] = {"case": test.id(), "outcome": outcome, "milliseconds": round((time.perf_counter()-self.started[test.id()])*1000,3), "detail":detail}
        if hasattr(test,"observed"):
            self.cases[test.id()].update(observed_steps=test.observed,db_actual=test.db_actual)
    def addSuccess(self, test):
        self.record(test, "PASS")
        super().addSuccess(test)
    def addFailure(self, test, err):
        self.record(test, "FAIL", self._exc_info_to_string(err, test).splitlines()[-1])
        super().addFailure(test, err)
    def addError(self, test, err):
        self.record(test, "ERROR", self._exc_info_to_string(err, test).splitlines()[-1])
        super().addError(test, err)
    def addSkip(self, test, reason):
        self.record(test, "SKIP", reason)
        super().addSkip(test, reason)
    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.record(test, "FAIL", str(subtest) + ": " + str(err[1]))
        super().addSubTest(test, subtest, err)

def junit(path, cases, summary):
    suite = ET.Element("testsuite", {"name": "OrderFlow API contract", "tests": str(summary["scheduled"]),
                                     "failures": str(summary["failures"]), "errors": str(summary["errors"]), "skipped": str(summary["skipped"]),
                                     "time": str(round(sum(c["milliseconds"] for c in cases)/1000,3))})
    for c in cases:
        node = ET.SubElement(suite, "testcase", {"classname": c["case"].rsplit(".",1)[0], "name": c["case"].rsplit(".",1)[-1], "time": str(c["milliseconds"]/1000)})
        if c["outcome"] != "PASS":
            ET.SubElement(node, {"FAIL":"failure","ERROR":"error","SKIP":"skipped"}[c["outcome"]], {"message":c["detail"]})
    ET.indent(suite)
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8786)
    p.add_argument("--suite",choices=("matrix","baseline"),default="matrix")
    p.add_argument("--output", type=Path, default=HERE/"runs"/"latest")
    args = p.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1", args.port))  # fail rather than test someone else's server
    with tempfile.TemporaryDirectory(prefix="orderflow-api-") as tmp, (output/"server.log").open("wb") as log:
        db = Path(tmp)/"fixture.sqlite"
        cmd = [sys.executable, str(ROOT/"app/server.py"), "--port", str(args.port), "--db", str(db)]
        server = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=log)
        base = f"http://127.0.0.1:{args.port}"
        try:
            health = OrderFlowClient(base, None)
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Fixture exited before health check. See server.log")
                try:
                    if health.health().status == 200:
                        break
                except OSError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError("Fixture health timeout")
            os.environ["ORDERFLOW_BASE_URL"] = base
            os.environ["ORDERFLOW_DB_PATH"] = str(db)
            suite = unittest.defaultTestLoader.discover(str(HERE/"tests"), pattern="test_matrix.py" if args.suite=="matrix" else "test_contract.py")
            result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
            cases = list(result.cases.values())
            if args.suite=="matrix":
                manifest=json.loads((HERE/"case_matrix.json").read_text())["cases"]
                by_name={"test_"+x["id"].replace("-","_"):x for x in manifest}
                for row in cases:
                    spec=by_name[row["case"].rsplit(".",1)[-1]]
                    row.update(case_id=spec["id"],group=spec["group"],title=spec["title"],steps=len(spec["steps"]),db_expected=spec["db_delta"])
            gate = (args.suite!="matrix" or result.testsRun==len(manifest)) and result.wasSuccessful() and len(cases)==result.testsRun and all(c["outcome"]=="PASS" for c in cases)
            summary = {"project":"OrderFlow API contract","timestamp_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
                       "python":sys.version.split()[0],"scope":"Real HTTP and read-only SQLite reconciliation per matrix case; synthetic test data only" if args.suite=="matrix" else "Original HTTP + storage oracle regression",
                       "suite":args.suite,"manifest_sha256":hashlib.sha256((HERE/"case_matrix.json").read_bytes()).hexdigest() if args.suite=="matrix" else None,"scheduled":result.testsRun,"passed":sum(c["outcome"]=="PASS" for c in cases),
                       "failures":sum(c["outcome"]=="FAIL" for c in cases),"errors":sum(c["outcome"]=="ERROR" for c in cases),"skipped":sum(c["outcome"]=="SKIP" for c in cases),"gate":"PASS" if gate else "BLOCKED"}
            (output/"report.json").write_text(json.dumps({"summary":summary,"cases":cases},indent=2)+"\n")
            junit(output/"junit.xml",cases,summary)
            print(json.dumps(summary,indent=2))
            return 0 if gate else 1
        finally:
            if server.poll() is None:
                server.terminate()
                try: server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
if __name__ == "__main__":
    raise SystemExit(main())
