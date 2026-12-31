"""Generate the versioned import-ready Postman collection & environment."""
from pathlib import Path
import json
BASE = Path(__file__).resolve().parent
items = []

def script(lines, listen="test"):
    return {"listen":listen,"script":{"type":"text/javascript","exec":lines.strip().splitlines()}}

def req(name, method, path, expected, checks="", *, token="alphaToken", body=None, key=None, pre=None):
    headers = [{"key":"Accept","value":"application/json"}]
    if token is not None:
        headers.append({"key":"Authorization","value":"Bearer {{"+token+"}}"})
    if key is not None:
        headers.append({"key":"Idempotency-Key","value":key})
    request={"method":method,"header":headers,"url":"{{baseUrl}}"+path,
             "description":"Synthetic loopback fixture, expected HTTP "+str(expected)}
    if body is not None:
        headers.append({"key":"Content-Type","value":"application/json"})
        request["body"]={"mode":"raw","raw":body,"options":{"raw":{"language":"json"}}}
    default=f'''
pm.test("HTTP {expected}", () => pm.response.to.have.status({expected}));
pm.test("JSON response", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));
const body = pm.response.json();
'''
    if expected>=400:
        default+='pm.test("Structured error", () => pm.expect(body.error).to.be.a("string").and.not.empty);\n'
    events=[script(default+checks)]
    if pre: events.insert(0,script(pre,"prerequest"))
    items.append({"name":name,"request":request,"event":events})

def payload(sku="LAMP",qty=2,customer="{{flowCustomer}}"):
    return json.dumps({"sku":sku,"quantity":qty,"customer":customer},ensure_ascii=False)

req("01 • Health and initialize flow","GET","/health",200,'pm.test("Service healthy", () => pm.expect(body.status).to.eql("ok"));',
    token=None,pre='''
const nonce = pm.variables.replaceIn("{{$guid}}");
pm.environment.set("runId", nonce);
pm.environment.set("flowCustomer", "Collection-" + nonce);
pm.environment.set("flowKey", "flow-" + nonce);
pm.environment.unset("flowOrderId");
pm.environment.unset("firstPageIds");
pm.environment.unset("paginationIds");
''')
req("02 • Missing authentication","GET","/api/orders",401,token=None)
req("03 • Invalid authentication","GET","/api/orders",401,token="invalidToken")
req("04 • Product catalog","GET","/api/products",200,'''
pm.test("Exact catalog SKU, product and cents", () => {
  const p = Object.fromEntries(body.items.map(x => [x.sku,[x.name,x.price_cents]]));
  pm.expect(p).to.deep.equal({LAMP:["Desk Lamp",2500],MUG:["Travel Mug",1500],CABLE:["USB Cable",800]});
});
''')
req("05 • Viewer can list tenant orders","GET","/api/orders",200,
    'pm.test("Viewer results scoped to alpha", () => { pm.expect(body.items.length).to.be.above(0); body.items.forEach(x => pm.expect(x.tenant).to.eql("alpha")); });',
    token="viewerToken")
req("06 • Viewer write denied","POST","/api/orders",403,token="viewerToken",body=payload(),key="viewer-{{flowKey}}")
req("07 • Alpha seed and shipped status","GET","/api/orders/ORD-A-1001",200,'''
pm.test("Seed order detail", () => { pm.expect(body.id).to.eql("ORD-A-1001"); pm.expect(body.status).to.eql("shipped"); pm.expect(body.tenant).to.eql("alpha"); pm.expect(body.total_cents).to.eql(2500); });
''')
req("08 • Tenant isolation: beta cannot read seed","GET","/api/orders/ORD-A-1001",404,token="betaToken")
req("09 • Create real order and capture ID","POST","/api/orders",201,'''
pm.test("Create body reflects product, tenant, customer and total", () => {
  pm.expect(body.id).to.be.a("string").and.not.empty;
  pm.expect(body.tenant).to.eql("alpha");
  pm.expect(body.sku).to.eql("LAMP"); pm.expect(body.product).to.eql("Desk Lamp");
  pm.expect(body.customer).to.eql(pm.environment.get("flowCustomer"));
  pm.expect(body.quantity).to.eql(2); pm.expect(body.total_cents).to.eql(5000);
  pm.expect(body.status).to.eql("processing");
});
if (pm.response.code === 201 && typeof body.id==="string") {
  pm.environment.set("flowOrderId", body.id);
  pm.environment.set("flowOrderSnapshot", JSON.stringify(body));
}
''',body=payload(),key="{{flowKey}}")
req("10 • Read persisted order independently","GET","/api/orders/{{flowOrderId}}",200,
    'pm.test("Read-back equals created snapshot", () => pm.expect(body).to.deep.equal(JSON.parse(pm.environment.get("flowOrderSnapshot"))));')
req("11 • Same-key replay returns original order","POST","/api/orders",200,
    'pm.test("Replay same ID and body", () => pm.expect(body).to.deep.equal(JSON.parse(pm.environment.get("flowOrderSnapshot"))));',body=payload(),key="{{flowKey}}")
req("12 • Changed payload with same key conflicts","POST","/api/orders",409,body=payload("MUG",3),key="{{flowKey}}")
req("13 • Search confirms one stored order","GET","/api/orders?search={{flowCustomer}}&status=processing&page=1&limit=5",200,'''
pm.test("One matching persisted order, not a duplicate", () => { pm.expect(body.total).to.eql(1); pm.expect(body.items.length).to.eql(1); pm.expect(body.items[0].id).to.eql(pm.environment.get("flowOrderId")); });
''')
req("14 • Creation audit reconciliation","GET","/api/orders/{{flowOrderId}}/events",200,'''
pm.test("Exactly one create event", () => { pm.expect(body.items.length).to.eql(1); pm.expect(body.items[0]).to.include({order_id:pm.environment.get("flowOrderId"),event:"created",tenant:"alpha"}); });
''')
req("15 • Tenant isolation: detail","GET","/api/orders/{{flowOrderId}}",404,token="betaToken")
req("16 • Tenant isolation: search","GET","/api/orders?search={{flowCustomer}}",200,
    'pm.test("No foreign data", () => { pm.expect(body.total).to.eql(0); pm.expect(body.items).to.deep.equal([]); });',token="betaToken")
req("17 • Tenant isolation: cancellation","POST","/api/orders/{{flowOrderId}}/cancel",404,token="betaToken",body='{"confirmed":true}')
req("18 • Tenant isolation: audit events","GET","/api/orders/{{flowOrderId}}/events",404,token="betaToken")
req("19 • Viewer cannot cancel","POST","/api/orders/{{flowOrderId}}/cancel",403,token="viewerToken",body='{"confirmed":true}')
req("20 • Explicit confirmation required","POST","/api/orders/{{flowOrderId}}/cancel",400,body='{"confirmed":false}')
req("21 • Denied writes leave persisted status unchanged","GET","/api/orders/{{flowOrderId}}",200,
    'pm.test("Status remains processing", () => pm.expect(body.status).to.eql("processing"));')
req("22 • Invalid SKU","POST","/api/orders",400,body=payload("BAD",2,"Invalid-{{runId}}"),key="badsku-{{flowKey}}")
req("23 • Invalid quantity (zero)","POST","/api/orders",400,body=payload("LAMP",0,"Invalid-{{runId}}"),key="badqty-{{flowKey}}")
req("24 • Missing idempotency header","POST","/api/orders",400,body=payload("LAMP",2,"Invalid-{{runId}}"))
req("25 • Invalid JSON rejected","POST","/api/orders",400,body="{malformed",key="badjson-{{flowKey}}")
req("26 • Invalid writes create no rows","GET","/api/orders?search=Invalid-{{runId}}",200,
    'pm.test("No invalid orders persisted", () => { pm.expect(body.total).to.eql(0); pm.expect(body.items).to.deep.equal([]); });')
for i in range(1,4):
    req(f"{26+i} • Create pagination fixture {i}","POST","/api/orders",201,'''
pm.test("Pagination record created", () => { pm.expect(body.status).to.eql("processing"); pm.expect(body.tenant).to.eql("alpha"); });
if (pm.response.code === 201) {
  const ids = JSON.parse(pm.environment.get("paginationIds") || "[]");
  ids.push(body.id); pm.environment.set("paginationIds", JSON.stringify(ids));
}
''',body=payload("MUG",1,f"Page-{{{{runId}}}}-{i}"),key=f"page-{i}-{{{{flowKey}}}}")
req("30 • Search and pagination page one","GET","/api/orders?search=Page-{{runId}}&status=processing&page=1&limit=2",200,'''
pm.test("First page metadata and two results", () => { pm.expect(body.page).to.eql(1); pm.expect(body.limit).to.eql(2); pm.expect(body.total).to.eql(3); pm.expect(body.items.length).to.eql(2); body.items.forEach(x => pm.expect(x.status).to.eql("processing")); });
pm.environment.set("firstPageIds", JSON.stringify(body.items.map(x=>x.id)));
''')
req("31 • Search and pagination page two","GET","/api/orders?search=Page-{{runId}}&status=processing&page=2&limit=2",200,'''
pm.test("No overlap, complete created set", () => { pm.expect(body.page).to.eql(2); pm.expect(body.limit).to.eql(2); pm.expect(body.total).to.eql(3); pm.expect(body.items.length).to.eql(1); const all=JSON.parse(pm.environment.get("firstPageIds")).concat(body.items.map(x=>x.id)); pm.expect(new Set(all).size).to.eql(3); pm.expect(all.sort()).to.deep.equal(JSON.parse(pm.environment.get("paginationIds")).sort()); });
''')
req("32 • Invalid page rejected","GET","/api/orders?page=0&limit=5",400)
req("33 • Shipped order cannot be cancelled","POST","/api/orders/ORD-A-1001/cancel",409,body='{"confirmed":true}')
req("34 • Confirm cancellation","POST","/api/orders/{{flowOrderId}}/cancel",200,'''
pm.test("Cancellation responds with new state", () => { pm.expect(body.id).to.eql(pm.environment.get("flowOrderId")); pm.expect(body.status).to.eql("cancelled"); });
''',body='{"confirmed":true}')
req("35 • Reconcile cancelled state in independent read","GET","/api/orders/{{flowOrderId}}",200,
    'pm.test("Stored state cancelled", () => { pm.expect(body.status).to.eql("cancelled"); pm.expect(body.total_cents).to.eql(5000); });')
req("36 • Second cancellation conflicts","POST","/api/orders/{{flowOrderId}}/cancel",409,body='{"confirmed":true}')
req("37 • Audit reconciles one create and one cancel","GET","/api/orders/{{flowOrderId}}/events",200,'''
pm.test("Exactly two actual writes and matching tenant", () => {
  pm.expect(body.items.length).to.eql(2);
  pm.expect(body.items.map(x=>x.event).sort()).to.deep.equal(["cancelled","created"]);
  body.items.forEach(x=>pm.expect(x).to.include({order_id:pm.environment.get("flowOrderId"),tenant:"alpha"}));
});
''')
req("38 • Cancelled filter includes the record","GET","/api/orders?search={{flowCustomer}}&status=cancelled",200,
    'pm.test("Exactly one cancelled match", () => { pm.expect(body.total).to.eql(1); pm.expect(body.items[0].status).to.eql("cancelled"); });')
req("39 • Processing filter excludes cancelled record","GET","/api/orders?search={{flowCustomer}}&status=processing",200,
    'pm.test("No processing match", () => { pm.expect(body.total).to.eql(0); pm.expect(body.items).to.deep.equal([]); });')

collection = {
    "info":{"name":"OrderFlow | REST lifecycle & contract regression","description":"Independent synthetic API project. Runs a real loopback HTTP/SQLite service. A GUID-scoped lifecycle chain asserts the wire contract, independent state reads and audit events. No client credentials or data. Use only the included scratch fixture.",
            "schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "event":[script(r'''
const target = pm.environment.get("baseUrl");
if (!/^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/.test(target || "")) {
  if (pm.execution && typeof pm.execution.skipRequest === "function") pm.execution.skipRequest();
  throw new Error("OrderFlow regression is restricted to the isolated loopback fixture.");
}
''',"prerequest")],
    "item":items}
environment = {
    "name":"OrderFlow local fixture", "values":[{"key":k,"value":v,"type":"default","enabled":True} for k,v in [
        ("baseUrl","http://127.0.0.1:8777"),("alphaToken","alpha-manager"),("viewerToken","alpha-viewer"),
        ("betaToken","beta-manager"),("invalidToken","invalid-fictional-token")]],
    "_postman_variable_scope":"environment"}
for file,obj in (("OrderFlow.postman_collection.json",collection),("OrderFlow.local.postman_environment.json",environment)):
    (BASE/file).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
print(f"Generated {len(items)} collection requests.")
