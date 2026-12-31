"""OrderFlow: independent synthetic multi-tenant fulfillment app (loopback only)."""
import argparse
import json
import sqlite3
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote

PRODUCTS = {
    "LAMP": {"sku": "LAMP", "name": "Desk Lamp", "price_cents": 2500},
    "MUG": {"sku": "MUG", "name": "Travel Mug", "price_cents": 1500},
    "CABLE": {"sku": "CABLE", "name": "USB Cable", "price_cents": 800},
}
TOKENS = {f"{t}-{r}": (t,r) for t in ("alpha", "beta") for r in ("manager", "viewer")}
STATES = {"processing","shipped","cancelled"}
ROOT = Path(__file__).resolve().parent

@contextmanager
def connect(db):
    conn = sqlite3.connect(db, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def init_db(db):
    db.parent.mkdir(parents=True, exist_ok=True)
    with connect(db) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS orders(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
          tenant TEXT NOT NULL, customer TEXT NOT NULL, sku TEXT NOT NULL,
          product TEXT NOT NULL, quantity INTEGER NOT NULL,
          total_cents INTEGER NOT NULL, status TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS order_tenant_idx ON orders(tenant,seq);
        CREATE TABLE IF NOT EXISTS events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT REFERENCES orders(id),
          tenant TEXT NOT NULL, event TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS requests(
          tenant TEXT NOT NULL, key TEXT NOT NULL, payload TEXT NOT NULL,
          order_id TEXT REFERENCES orders(id), PRIMARY KEY(tenant,key));
        """)
        seeds = [
            ("ORD-A-1001","alpha","Alpha Seed Shipped","LAMP",1,"shipped"),
            ("ORD-A-1002","alpha","Alpha Seed Processing","MUG",2,"processing"),
            ("ORD-B-1001","beta","Beta Seed Processing","CABLE",1,"processing"),
        ]
        for oid,tenant,customer,sku,qty,status in seeds:
            p=PRODUCTS[sku]
            cur=c.execute("INSERT OR IGNORE INTO orders(id,tenant,customer,sku,product,quantity,total_cents,status) VALUES (?,?,?,?,?,?,?,?)",
                (oid,tenant,customer,sku,p["name"],qty,p["price_cents"]*qty,status))
            if cur.rowcount:c.execute("INSERT INTO events(order_id,tenant,event) VALUES (?,?,?)", (oid,tenant,"created"))

def order_json(row):
    return {k:row[k] for k in ("id","tenant","customer","sku","product","quantity","total_cents","status")}

class BadRequest(Exception):
    pass

class OrderFlowServer(ThreadingHTTPServer):
    # Explicit queue policy across supported Python versions.
    request_queue_size = 128

class Handler(BaseHTTPRequestHandler):
    server_version = "OrderFlow/1.0"
    def log_message(self,format,*args):
        if not self.server.quiet: super().log_message(format,*args)
    def send_json(self, code, data):
        encoded=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(encoded)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(encoded)
    def err(self,code,error):
        self.send_json(code,{"error":error})
    def token(self):
        value=self.headers.get("Authorization","")
        return TOKENS.get(value[7:]) if value.startswith("Bearer ") else None
    def body(self):
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 65536: raise ValueError()
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict): raise ValueError()
            return data
        except (ValueError,UnicodeDecodeError,TypeError):
            raise BadRequest("Invalid JSON request body")
    def do_GET(self):
        self.handle_route("GET")
    def do_POST(self):
        self.handle_route("POST")
    def handle_route(self,method):
        parsed=urlsplit(self.path);path=unquote(parsed.path)
        try:
            self.dispatch(method,path,parse_qs(parsed.query,keep_blank_values=True))
        except BadRequest as exc: self.err(400,str(exc))
        except (BrokenPipeError,ConnectionResetError):pass
        except sqlite3.Error:
            self.err(503,"Fixture storage temporarily unavailable")
    def dispatch(self,method,path,query):
        if method=="GET" and path=="/health":return self.send_json(200,{"status":"ok"})
        if method=="GET" and path in ("/","/index.html","/app.js","/style.css"):
            file=ROOT/("index.html" if path in ("/","/index.html") else path[1:])
            data=file.read_bytes();kind={"html":"text/html","js":"text/javascript","css":"text/css"}[file.suffix[1:]]
            self.send_response(200);self.send_header("Content-Type",kind+"; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(data);return
        if not path.startswith("/api/"):return self.err(404,"Not found")
        identity=self.token()
        if not identity:return self.err(401,"Authentication required")
        tenant,role=identity
        if method=="POST" and role!="manager":return self.err(403,"Manager role required")
        if method=="GET" and path=="/api/products":return self.send_json(200,{"items":list(PRODUCTS.values())})
        with connect(self.server.db) as c:
            if path=="/api/orders":
                if method=="GET":return self.list_orders(c,tenant,query)
                if method=="POST":return self.create_order(c,tenant)
            if path.startswith("/api/orders/"):
                parts=path.removeprefix("/api/orders/").split("/")
                oid=parts[0]
                if len(parts)==1 and method=="GET":
                    row=c.execute("SELECT * FROM orders WHERE tenant=? AND id=?",(tenant,oid)).fetchone()
                    return self.send_json(200,order_json(row)) if row else self.err(404,"Order not found")
                if len(parts)==2 and parts[1]=="events" and method=="GET":
                    row=c.execute("SELECT 1 FROM orders WHERE tenant=? AND id=?",(tenant,oid)).fetchone()
                    if not row:return self.err(404,"Order not found")
                    events=[dict(x) for x in c.execute("SELECT order_id,event,tenant FROM events WHERE tenant=? AND order_id=? ORDER BY seq",(tenant,oid))]
                    return self.send_json(200,{"items":events})
                if len(parts)==2 and parts[1]=="cancel" and method=="POST":return self.cancel(c,tenant,oid)
        return self.err(404,"Not found")
    def list_orders(self,c,tenant,query):
        try:
            page=int(query.get("page",["1"])[0]);limit=int(query.get("limit",["10"])[0])
            if page<1 or not 1<=limit<=50:raise ValueError()
        except ValueError:raise BadRequest("Invalid page or limit")
        status=query.get("status",["all"])[0];search=query.get("search",[""])[0].strip()
        if status not in STATES|{"","all"}:raise BadRequest("Invalid status")
        if len(search)>200:raise BadRequest("Search too long")
        where=["tenant=?"];params=[tenant]
        if status in STATES:where.append("status=?");params.append(status)
        if search:
            where.append("(instr(lower(product),lower(?))>0 OR instr(lower(customer),lower(?))>0 OR instr(lower(id),lower(?))>0)")
            params.extend([search]*3)
        predicate=" AND ".join(where)
        total=c.execute("SELECT COUNT(*) AS n FROM orders WHERE "+predicate,params).fetchone()["n"]
        rows=c.execute("SELECT * FROM orders WHERE "+predicate+" ORDER BY seq DESC LIMIT ? OFFSET ?",params+[limit,(page-1)*limit])
        return self.send_json(200,{"items":[order_json(row) for row in rows],"total":total,"page":page,"limit":limit})
    def create_order(self,c,tenant):
        data=self.body();sku=data.get("sku");qty=data.get("quantity");customer=data.get("customer");key=self.headers.get("Idempotency-Key","").strip()
        if not isinstance(sku,str) or sku not in PRODUCTS or type(qty) is not int or not 1<=qty<=10 or not isinstance(customer,str) or not 1<=len(customer.strip())<=120 or not 1<=len(key)<=128:
            raise BadRequest("Valid product, quantity (1–10), customer and Idempotency-Key required")
        customer=customer.strip();payload=json.dumps({"sku":sku,"quantity":qty,"customer":customer},sort_keys=True)
        c.execute("BEGIN IMMEDIATE")
        request=c.execute("SELECT payload,order_id FROM requests WHERE tenant=? AND key=?",(tenant,key)).fetchone()
        if request:
            if request["payload"]!=payload:return self.err(409,"Idempotency key conflict")
            row=c.execute("SELECT * FROM orders WHERE id=?",(request["order_id"],)).fetchone();c.commit()
            return self.send_json(200,order_json(row))
        p=PRODUCTS[sku];oid=f"ORD-{tenant[0].upper()}-{uuid.uuid4().hex[:12].upper()}"
        c.execute("INSERT INTO orders(id,tenant,customer,sku,product,quantity,total_cents,status) VALUES(?,?,?,?,?,?,?,?)",(oid,tenant,customer,sku,p["name"],qty,p["price_cents"]*qty,"processing"))
        c.execute("INSERT INTO events(order_id,tenant,event) VALUES(?,?,?)",(oid,tenant,"created"))
        c.execute("INSERT INTO requests(tenant,key,payload,order_id) VALUES(?,?,?,?)",(tenant,key,payload,oid))
        row=c.execute("SELECT * FROM orders WHERE id=?",(oid,)).fetchone();c.commit()
        return self.send_json(201,order_json(row))
    def cancel(self,c,tenant,oid):
        data=self.body()
        if data.get("confirmed") is not True:raise BadRequest("Confirmation required")
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM orders WHERE tenant=? AND id=?",(tenant,oid)).fetchone()
        if not row:return self.err(404,"Order not found")
        if row["status"]!="processing":return self.err(409,"Only processing orders may be cancelled")
        c.execute("UPDATE orders SET status='cancelled' WHERE id=? AND tenant=?",(oid,tenant))
        c.execute("INSERT INTO events(order_id,tenant,event) VALUES(?,?,?)",(oid,tenant,"cancelled"))
        row=c.execute("SELECT * FROM orders WHERE id=?",(oid,)).fetchone();c.commit()
        return self.send_json(200,order_json(row))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8767);p.add_argument("--db",type=Path,required=True);p.add_argument("--quiet",action="store_true")
    args=p.parse_args();init_db(args.db);server=OrderFlowServer(("127.0.0.1",args.port),Handler)
    server.db=args.db;server.quiet=args.quiet
    print(f"OrderFlow synthetic service ready at http://127.0.0.1:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
