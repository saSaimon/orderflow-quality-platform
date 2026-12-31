"""Deterministic, reviewed risk matrix shared by HTTP and Newman frameworks."""
import json
from pathlib import Path
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parent
cases=[]
P={"LAMP":("Desk Lamp",2500),"MUG":("Travel Mug",1500),"CABLE":("USB Cable",800)}
def step(method,path,status,token="alpha-manager",body=None,key=None,fields=None,save=None,raw=None,auth=None,exact=None):
    s=dict(method=method,path=path,status=status,token=token)
    for k,v in dict(body=body,key=key,fields=fields,save=save,raw=raw,auth=auth,exact=exact).items():
        if v is not None:s[k]=v
    return s
def get(path, status=200,token="alpha-manager",**kw):return step("GET",path,status,token,**kw)
def post(path,status,body=None,key=None,token="alpha-manager",**kw):return step("POST",path,status,token,body,key,**kw)
def add(group,title,steps,delta=(0,0,0)):
    id=f"OF-{len(cases)+1:03}"
    cases.append(dict(id=id,group=group,title=title,steps=steps,db_delta=dict(zip(("orders","events","requests"),delta))))
def payload(sku="LAMP",quantity=2,customer="Matrix-$case"):
    return dict(sku=sku,quantity=quantity,customer=customer)
def listpath(**q):return "/api/orders?"+urlencode(q)
def created(sku="LAMP",quantity=2,customer="Matrix-$case",token="alpha-manager",key="key-$case",save="oid"):
    tenant=token.split("-")[0]
    return post("/api/orders",201,payload(sku,quantity,customer),key,token,fields=dict(tenant=tenant,sku=sku,quantity=quantity,customer=customer.strip(),product=P[sku][0],total_cents=P[sku][1]*quantity,status="processing"),save={"id":save})
def audit(oid="$oid",tenant="alpha",event=("created",),token="alpha-manager"):
    return get(f"/api/orders/{oid}/events",token=token,exact={"items":[dict(order_id=oid,event=x,tenant=tenant) for x in event]})
def order(oid="$oid",token="alpha-manager",**fields):return get(f"/api/orders/{oid}",token=token,fields={"id":oid,**fields})
def find(customer="Matrix-$case",token="alpha-manager",total=1,status="all"):
    # Keep placeholders literal for later substitution.
    return get(f"/api/orders?search={customer}&status={status}",token=token,fields={"total":total})
# 25: authentication scheme/case and route-specific protection
for token_label,token,auth in [
    ("missing header",None,None),("unknown token","invalid",None),("wrong case","Alpha-manager",None),
    ("wrong scheme",None,"Basic alpha-manager"),("wrong prefix",None,"bearer alpha-manager")]:
    for target,method,path in [("catalog","GET","/api/products"),("list","GET","/api/orders"),("detail","GET","/api/orders/ORD-A-1001"),("audit","GET","/api/orders/ORD-A-1001/events"),("create","POST","/api/orders")]:
        add("Authentication",f"{token_label}: {target} denied",[step(method,path,401,token,body=payload() if method=="POST" else None,key="key-$case" if method=="POST" else None,auth=auth)])
# 24: role and tenant access across independently seeded identities
for tenant,foreign,own,foreignid in [("alpha","beta","ORD-A-1001","ORD-B-1001"),("beta","alpha","ORD-B-1001","ORD-A-1001")]:
    for role in ("manager","viewer"):
        token=f"{tenant}-{role}"
        add("Authorization",f"{token} reads own order",[order(own,token,tenant=tenant)])
        add("Authorization",f"{token} own audit scoped",[audit(own,tenant,token=token)])
        add("Authorization",f"{token} foreign detail hidden",[get("/api/orders/"+foreignid,404,token)])
        add("Authorization",f"{token} foreign events hidden",[get("/api/orders/"+foreignid+"/events",404,token)])
        add("Authorization",f"{token} searches foreign exact ID",[get(listpath(search=foreignid),token=token,fields={"total":0,"items":[]})])
        add("Authorization",f"{token} own list newest-page scoped",[get(listpath(search=f"{tenant.title()} Seed",limit=1),token=token,fields={"total":2 if tenant=="alpha" else 1,"items.0.tenant":tenant})])
    t=tenant+"-viewer"
    add("Authorization",f"{tenant} viewer create forbidden",[post("/api/orders",403,payload(),"key-$case",t)])
    add("Authorization",f"{tenant} viewer cannot cancel own processing seed",[post(f"/api/orders/{'ORD-A-1002' if tenant=='alpha' else 'ORD-B-1001'}/cancel",403,{"confirmed":True},token=t)])
    add("Authorization",f"{tenant} manager cannot cancel foreign order",[post(f"/api/orders/{foreignid}/cancel",404,{"confirmed":True},token=tenant+"-manager")])
# validation with independent exact invalid partitions & no-write DB delta
for value in [-10,-1,0,11,100,1.5,10.1,"1","10","",None,True,False,[],{},[1],{"v":1}]:
    add("Quantity validation",f"quantity rejects {value!r}",[post("/api/orders",400,payload(quantity=value),"key-$case")])
for value in [""," ", "\t","\n", " "*121, "A"*121,"A"*122,None,0,True,[],{},["name"]]:
    add("Customer validation",f"customer rejects {repr(value)[:25]} (length {len(value) if isinstance(value,str) else type(value).__name__})",[post("/api/orders",400,payload(customer=value),"key-$case")])
for value in ["","lamp","Lamp","LAMP "," LAMP","UNKNOWN",None,123,False,[],{},["LAMP"]]:
    add("SKU validation",f"sku rejects {value!r}",[post("/api/orders",400,payload(sku=value),"key-$case")])
for missing in ["sku","quantity","customer"]:
    b=payload();b.pop(missing)
    add("Body validation",f"required {missing} missing",[post("/api/orders",400,b,"key-$case")])
for name,raw in [("empty",""),("truncated","{"),("trailing comma",'{"sku":"LAMP",}'),("array","[]"),("null","null"),("boolean","true"),("number","42"),("string",'"LAMP"'),("invalid token","{bad}"),("two objects","{}{}"),("oversize"," "*65537)]:
    add("Body validation",f"invalid JSON: {name}",[post("/api/orders",400,key="key-$case",raw=raw)])
for name,key in [("missing",None),("empty",""),("whitespace","   "),("129 chars","X"*129),("256 chars","X"*256)]:
    add("Idempotency validation",f"idempotency key {name}",[post("/api/orders",400,payload(),key)])
# valid quantity boundaries on each SKU, tenant and 2 roles via read-back
for tenant in ("alpha","beta"):
    t=tenant+"-manager"; viewer=tenant+"-viewer"
    for sku in P:
        for qty in (1,5,10):
            add("Creation",f"{tenant} {sku} quantity {qty}: total, read, event",[created(sku,qty,token=t),order(token=viewer,sku=sku,quantity=qty,total_cents=P[sku][1]*qty,status="processing",tenant=tenant),audit(tenant=tenant,token=viewer)],(1,1,1))
for label,customer in [("length 1","Z"),("length 120","N"*120),("outer whitespace","  Matrix-$case  "),("Unicode","অর্ডার-$case"),("apostrophe","O'Connor-$case"),("hyphen","Name-$case-tail")]:
    add("Creation",f"customer {label} stored normalized",[created(customer=customer),order(customer=customer.strip()),audit()],(1,1,1))
for label,key in [("length 1","z"),("length 128","K"*128),("trim normalization","  key-$case  ")]:
    add("Creation",f"valid key {label}",[created(key=key),audit()],(1,1,1))
# idempotency: independent changes, replay and cross tenant
for tenant in ("alpha","beta"):
    t=tenant+"-manager"
    for field,value in [("sku","MUG"),("quantity",1),("quantity",10),("customer","Changed-$case")]:
        b=payload();b[field]=value
        add("Idempotency",f"{tenant} changed {field}={value!r} conflicts",[created(token=t),post("/api/orders",409,b,"key-$case",t),order(token=t,sku="LAMP",quantity=2,customer="Matrix-$case"),audit(tenant=tenant,token=t)],(1,1,1))
    for sku in P:
        add("Idempotency",f"{tenant} same {sku} order replay preserves identity",[created(sku=sku,token=t),post("/api/orders",200,payload(sku),"key-$case",t,fields={"id":"$oid","sku":sku,"status":"processing"}),audit(tenant=tenant,token=t),find(token=t)],(1,1,1))
    add("Idempotency",f"{tenant} normalized whitespace replay",[created(token=t),post("/api/orders",200,payload(customer="  Matrix-$case  ")," key-$case ",t,fields={"id":"$oid"}),audit(tenant=tenant,token=t)],(1,1,1))
for sku in P:
    add("Idempotency",f"same key independent across tenants {sku}",[created(sku=sku),created(sku=sku,token="beta-manager",save="other"),audit(),audit("$other","beta",token="beta-manager"),get("/api/orders/$other",404),get("/api/orders/$oid",404,"beta-manager")],(2,2,2))
add("Idempotency","replay cancelled order returns updated current state",[created(),post("/api/orders/$oid/cancel",200,{"confirmed":True},fields={"status":"cancelled"}),post("/api/orders",200,payload(),"key-$case",fields={"id":"$oid","status":"cancelled"}),audit(event=("created","cancelled"))],(1,2,1))
# Confirm exact status and event state for valid/invalid cancellation
for tenant in ("alpha","beta"):
    t=tenant+"-manager"; viewer=tenant+"-viewer"
    for name,value in [("false",False),("null",None),("integer 1",1),("string true","true"),("empty string",""),("list",[]),("object",{})]:
        add("Cancellation",f"{tenant}: confirmation {name} rejected",[created(token=t),post("/api/orders/$oid/cancel",400,{"confirmed":value},token=t),order(token=viewer,status="processing"),audit(tenant=tenant,token=viewer)],(1,1,1))
    add("Cancellation",f"{tenant}: missing confirmation rejected",[created(token=t),post("/api/orders/$oid/cancel",400,{},token=t),order(token=viewer,status="processing"),audit(tenant=tenant,token=viewer)],(1,1,1))
    add("Cancellation",f"{tenant}: malformed cancel body rejected",[created(token=t),post("/api/orders/$oid/cancel",400,raw="{",token=t),order(token=viewer,status="processing"),audit(tenant=tenant,token=viewer)],(1,1,1))
    for sku in P:
        add("Cancellation",f"{tenant} {sku}: cancellation, persisted state, ordered audit",[created(sku=sku,token=t),post("/api/orders/$oid/cancel",200,{"confirmed":True},token=t,fields={"status":"cancelled","id":"$oid"}),order(token=viewer,status="cancelled"),audit(tenant=tenant,event=("created","cancelled"),token=viewer)],(1,2,1))
    add("Cancellation",f"{tenant} double cancel rejects and no duplicate audit",[created(token=t),post("/api/orders/$oid/cancel",200,{"confirmed":True},token=t),post("/api/orders/$oid/cancel",409,{"confirmed":True},token=t),audit(tenant=tenant,event=("created","cancelled"),token=t)],(1,2,1))
    add("Cancellation",f"{tenant} viewer cannot cancel created order",[created(token=t),post("/api/orders/$oid/cancel",403,{"confirmed":True},token=viewer),order(token=t,status="processing"),audit(tenant=tenant,token=t)],(1,1,1))
    add("Cancellation",f"{tenant} missing order cancellation",[post("/api/orders/ORD-NOT-FOUND/cancel",404,{"confirmed":True},token=t)])
add("Cancellation","shipped seed cannot cancel",[post("/api/orders/ORD-A-1001/cancel",409,{"confirmed":True}),order("ORD-A-1001",status="shipped"),audit("ORD-A-1001")])
# filter error / boundaries + seeded search exact oracles
for param,values in [("page",["0","-1","1.5","x",""]),("limit",["0","-1","51","100","1.5","x",""]),("status",["pending","PROCESSING","processing ","deleted","unknown"]),("search",["A"*201,"B"*250])]:
    for value in values:
        add("Query validation",f"invalid {param}={value[:25]!r}",[get(listpath(**{param:value}),400)])
for tenant in ("alpha","beta"):
    token=tenant+"-viewer"; prefix=tenant.title()+" Seed"
    for search in (prefix,prefix.lower(),prefix.upper()," "+prefix+" "):
        add("Search",f"{tenant} search expression {search!r}",[get(listpath(search=search),token=token,fields={"total":2 if tenant=="alpha" else 1,"items.0.tenant":tenant})])
    for state in ("all","processing","shipped","cancelled"):
        n={"all":2 if tenant=="alpha" else 1,"processing":1,"shipped":1 if tenant=="alpha" else 0,"cancelled":0}[state]
        add("Search",f"{tenant} seed filter {state}",[get(listpath(search=prefix,status=state),token=token,fields={"total":n})])
    for limit,page in [(1,1),(1,2),(1,3),(2,1),(50,1),(50,2)]:
        n=2 if tenant=="alpha" else 1
        checks={"total":n,"page":page,"limit":limit}
        if (page-1)*limit>=n:checks["items"]=[]
        else:checks["items.0.id"]="ORD-A-1002" if tenant=="alpha" and page==1 else ("ORD-A-1001" if tenant=="alpha" else "ORD-B-1001")
        add("Pagination",f"{tenant} seed page={page}, limit={limit}",[get(listpath(search=prefix,limit=limit,page=page),token=token,fields=checks)])
# distinct search on product, customer and IDs, SQL metacharacters as ordinary data
for label,q,expected in [("product name","Travel Mug","ORD-A-1002"),("partial product","esk Lam","ORD-A-1001"),("ID exact","ORD-A-1002","ORD-A-1002"),("ID partial","A-1001","ORD-A-1001")]:
    # Match one seed using isolated secondary status/customer logic; previous creation can share product, so verify seed via search ID only or membership.
    add("Search",f"query {label} contains known matching seed",[get(listpath(search=q,limit=50),fields={"items|contains:id":expected})])
for name,q in [("quote","'"),("SQL-looking literal","' OR '1'='1"),("wildcard percent","%"),("underscore","_")]:
    # Quote exists in valid customer fixture; check the more specific quote only against unknown suffix.
    if name=="quote":q="'-never-seeded"
    add("Search",f"{name} is literal, no matching fixture",[get(listpath(search=q),fields={"total":0,"items":[]})])
assert 200<=len(cases)<=300,len(cases)
assert len({c["title"] for c in cases})==len(cases)
out=ROOT/"case_matrix.json"
out.write_text(json.dumps({"version":1,"cases":cases},ensure_ascii=False,indent=2)+"\n")
print(len(cases), "independent logical cases")
