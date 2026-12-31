"""Local backend projection for the expanded matrix. No native or browser assertions are run.
Tests API-only portions of specific scenarios independently in a fresh loopback service.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4
from risk_matrix import catalogue, validate

ROOT=Path(__file__).resolve().parents[2]
class ContractProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        cls.base=f"http://127.0.0.1:{port}"
        cls.process=subprocess.Popen([sys.executable,str(ROOT/"app/server.py"),"--port",str(port),"--db",str(Path(cls.tmp.name)/"risk.sqlite"),"--quiet"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                with urllib.request.urlopen(cls.base+"/health",timeout=0.2) as r:
                    if r.status==200:return
            except OSError:time.sleep(.05)
        cls.process.terminate();cls.process.wait(timeout=5);cls.tmp.cleanup();raise RuntimeError("Synthetic backend did not start")
    @classmethod
    def tearDownClass(cls):
        cls.process.terminate();cls.process.wait(timeout=5);cls.tmp.cleanup()
    def request(self,account,path,method="GET",body=None,key=None):
        header={"Authorization":"Bearer "+account,"Content-Type":"application/json"}
        if key is not None:header["Idempotency-Key"]=key
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=header,method=method)
        try:
            with urllib.request.urlopen(req,timeout=3) as r:return r.status,json.load(r)
        except urllib.error.HTTPError as e:
            with e:return e.code,json.load(e)
    def test_unique_and_reproducible(self):
        a=validate(catalogue("AS-RISK"));w=validate(catalogue("PW-RISK"))
        self.assertEqual([{k:v for k,v in r.items() if k!="id"} for r in a],[{k:v for k,v in r.items() if k!="id"} for r in w])
        self.assertEqual(len(a),219)
        self.assertEqual(sum(x["smoke"] for x in a),13)
    def test_all_valid_quantity_and_price_projections(self):
        rows=[r for r in catalogue("AS-RISK") if r["group"]=="valid-create"]
        self.assertEqual(len(rows),60)
        for r in rows:
            with self.subTest(case=r["id"]):
                p=r["parameters"];customer="Projection-"+uuid4().hex;account=p["tenant"]+"-manager"
                code,result=self.request(account,"/api/orders","POST",{"sku":p["sku"],"quantity":p["quantity"],"customer":customer},uuid4().hex)
                self.assertEqual(code,201);self.assertEqual(result["quantity"],p["quantity"]);self.assertEqual(result["total_cents"],p["total_cents"])
                self.assertEqual(result["status"],"processing");self.assertEqual(result["tenant"],p["tenant"])
                oid=result["id"];self.assertEqual(self.request(account,"/api/orders/"+oid)[1],result)
                self.assertEqual(self.request(("beta" if p["tenant"]=="alpha" else "alpha")+"-manager","/api/orders/"+oid)[0],404)
    def test_direct_api_invalid_projections(self):
        rows=[r for r in catalogue("AS-RISK") if r["group"]=="api-invalid"]
        self.assertEqual(len(rows),44)
        for r in rows:
            with self.subTest(case=r["id"]):
                p=r["parameters"];account=p["tenant"]+"-manager";before=self.request(account,"/api/orders?limit=1")[1]["total"]
                payload=dict(sku="LAMP",quantity=1,customer="Rejected-"+uuid4().hex);key=uuid4().hex
                if p["field"]=="key":key=p["value"]
                elif p["label"].startswith("missing-"):payload.pop(p["field"])
                else:payload[p["field"]]=p["value"]
                self.assertEqual(self.request(account,"/api/orders","POST",payload,key)[0],400)
                self.assertEqual(self.request(account,"/api/orders?limit=1")[1]["total"],before)
    def test_customer_normalization_projections(self):
        rows=[r for r in catalogue("AS-RISK") if r["group"]=="native-valid-customer"]
        self.assertEqual(len(rows),10)
        for r in rows:
            with self.subTest(case=r["id"]):
                p=r["parameters"];code,result=self.request(p["tenant"]+"-manager","/api/orders","POST",{"sku":"LAMP","quantity":1,"customer":p["customer"]},uuid4().hex)
                self.assertEqual(code,201);self.assertEqual(result["customer"],p["customer"].strip())
if __name__=="__main__":unittest.main(verbosity=2)
