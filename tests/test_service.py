"""Fast integration tests for the actual app HTTP entry point, independent of UI suites."""
import concurrent.futures
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from app.server import Handler,init_db,OrderFlowServer

class ServiceContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="orderflow-contract-")
        cls.db=Path(cls.tmp.name)/"fixture.sqlite";init_db(cls.db)
        cls.server=OrderFlowServer(("127.0.0.1",0),Handler)
        cls.server.db=cls.db;cls.server.quiet=True
        cls.worker=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.worker.start()
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.worker.join(timeout=5);cls.server.server_close();cls.tmp.cleanup()
    def call(self,path,token=None,data=None,key=None):
        h={}
        if token:h["Authorization"]="Bearer "+token
        if key:h["Idempotency-Key"]=key
        if data is not None:h["Content-Type"]="application/json"
        req=Request(self.base+path,headers=h,data=json.dumps(data).encode() if data is not None else None)
        try:
            with urlopen(req,timeout=10) as r:return r.status,json.loads(r.read())
        except HTTPError as e:
            with e:return e.code,json.loads(e.read())
    def test_health(self):self.assertEqual(self.call("/health"),(200,{"status":"ok"}))
    def test_auth(self):self.assertEqual(self.call("/api/orders")[0],401)
    def test_seed_and_tenant(self):
        status,result=self.call("/api/orders","alpha-viewer");self.assertEqual(status,200);self.assertTrue(all(x["tenant"]=="alpha" for x in result["items"]))
        self.assertEqual(self.call("/api/orders/ORD-B-1001","alpha-manager")[0],404)
    def test_roles(self):
        self.assertEqual(self.call("/api/orders","alpha-viewer",{"sku":"LAMP","quantity":1,"customer":"Denied"},"contract-denied")[0],403)
    def test_validation(self):
        self.assertEqual(self.call("/api/orders","alpha-manager",{"sku":"LAMP","quantity":0,"customer":"Invalid"},"contract-invalid")[0],400)
        self.assertEqual(self.call("/api/orders?page=0","alpha-manager")[0],400)
    def test_parallel_idempotency(self):
        payload={"sku":"LAMP","quantity":2,"customer":"Contract concurrent"}
        key="contract-concurrent"
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            replies=list(pool.map(lambda _:self.call("/api/orders","alpha-manager",payload,key),range(4)))
        self.assertEqual(sorted(r[0] for r in replies),[200,200,200,201])
        self.assertEqual(len({r[1]["id"] for r in replies}),1)
        oid=replies[0][1]["id"];self.assertEqual(replies[0][1]["total_cents"],5000)
        self.assertEqual(self.call(f"/api/orders/{oid}/events","alpha-manager")[1]["items"],[{"order_id":oid,"event":"created","tenant":"alpha"}])
        self.assertEqual(self.call("/api/orders","alpha-manager",dict(payload,quantity=3),key)[0],409)
    def test_cancellation_audit(self):
        p={"sku":"CABLE","quantity":1,"customer":"Contract cancellation"}
        status,o=self.call("/api/orders","beta-manager",p,"contract-cancel");self.assertEqual(status,201)
        oid=o["id"];self.assertEqual(self.call(f"/api/orders/{oid}/cancel","beta-manager",{"confirmed":False})[0],400)
        c,updated=self.call(f"/api/orders/{oid}/cancel","beta-manager",{"confirmed":True});self.assertEqual((c,updated["status"]),(200,"cancelled"))
        self.assertEqual([x["event"] for x in self.call(f"/api/orders/{oid}/events","beta-manager")[1]["items"]],["created","cancelled"])
        self.assertEqual(self.call(f"/api/orders/{oid}/cancel","beta-manager",{"confirmed":True})[0],409)
    def test_browser_entrypoint(self):
        with urlopen(self.base+"/",timeout=10) as r:
            html=r.read().decode();self.assertEqual(r.status,200);self.assertIn('data-testid="order-table"',html);self.assertIn('src="/app.js"',html)
        with urlopen(self.base+"/app.js",timeout=10) as r: self.assertIn(b"/api/orders",r.read())

if __name__=="__main__":unittest.main()
