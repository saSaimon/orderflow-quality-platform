"""Independent HTTP client used to reconcile browser actions with service evidence."""
from __future__ import annotations
import json, time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode

class API:
    def __init__(self, base_url, token, observations=None):
        self.base_url=base_url.rstrip("/")
        self.token=token
        self.observations=observations

    def request(self, method, path, data=None, headers=None):
        final={"Authorization":f"Bearer {self.token}","Accept":"application/json"}
        if data is not None: final["Content-Type"]="application/json"
        final.update(headers or {})
        req=Request(self.base_url+path,method=method,headers=final,
                    data=None if data is None else json.dumps(data).encode())
        try:
            with urlopen(req,timeout=5) as response:
                code,body=response.status,json.loads(response.read())
        except HTTPError as response:
            code,body=response.code,json.loads(response.read())
        if self.observations is not None:
            # All request/response fields are fictional; never include headers
            # (such as credential material) in the evidence record.
            observed=body
            if isinstance(body,dict) and "items" in body and "total" in body:
                observed={"total":body["total"],"page":body.get("page"),"limit":body.get("limit"),
                          "order_ids":[x["id"] for x in body["items"]]}
            self.observations.append({"channel":"http","actor":self.token,"method":method,"path":path,
                                      "request":data,"status":code,"response":observed})
        return code,body

    def order(self,order_id):
        return self.request("GET","/api/orders/"+order_id)

    def events(self,order_id):
        return self.request("GET","/api/orders/"+order_id+"/events")

    def orders(self, search="", status=None, limit=10,page=1):
        params={"search":search,"page":page,"limit":limit}
        if status:params["status"]=status
        code,body=self.request("GET","/api/orders?"+urlencode(params))
        assert code==200,(code,body)
        return body

    def create(self,sku,quantity,customer,key):
        return self.request("POST","/api/orders",{"sku":sku,"quantity":quantity,"customer":customer},{"Idempotency-Key":key})

    def cancel(self,order_id):
        return self.request("POST","/api/orders/"+order_id+"/cancel",{"confirmed":True})

    def wait_order(self,customer,timeout=10):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            found=[i for i in self.orders(customer,limit=10)["items"] if i["customer"]==customer]
            if len(found)==1:return found[0]
            if len(found)>1:raise AssertionError(f"Duplicate orders: {found}")
            time.sleep(.1)
        raise AssertionError(f"Order for {customer!r} did not persist")
