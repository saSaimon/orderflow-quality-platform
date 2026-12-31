"""220 independently reported logical browser cases, grouped by risk and fixture parameters."""
import json
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4
import pytest
from playwright.sync_api import expect

CASES = json.loads(Path(__file__).with_name("risk_cases.json").read_text())
PRICE = {"LAMP": 2500, "MUG": 1500, "CABLE": 800}
NAMES = {"LAMP": "Desk Lamp", "MUG": "Travel Mug", "CABLE": "USB Cable"}

def unique(prefix):
    return prefix + "-" + uuid4().hex[:10]

def query(api, **kwargs):
    return api.orders("?" + urlencode(kwargs))

def seed(api, customer, sku="LAMP", qty=1):
    response = api.create(customer=customer,sku=sku,quantity=qty)
    assert response.status == 201, response.text()
    return response.json()

def audit(api, oid, expected):
    assert [e["event"] for e in api.events(oid)] == expected

def assert_row(ui, order):
    row = ui.row(order["id"])
    expect(row).to_be_visible()
    for field, value in [("product",order["product"]),("customer",order["customer"]),
                         ("total",f'{order["total_cents"]/100:.2f}'),("status",order["status"])]:
        expect(row.get_by_test_id("order-"+field)).to_have_text(value)

def assert_ids(ui, ids):
    expect(ui.rows).to_have_count(len(ids))
    for i, oid in enumerate(ids):
        expect(ui.rows.nth(i)).to_have_attribute("data-order-id", oid)

def submit_invalid(ui, sku, qty, customer):
    ui.by("product").select_option(sku)
    ui.by("quantity").fill(str(qty))
    ui.by("customer").fill(customer)
    with ui.page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/orders")) as pending:
        ui.by("create-order").click()
    assert pending.value.status == 400
    expect(ui.by("message")).to_contain_text("Valid product")
    assert "id" not in pending.value.json()

def do_cancel(api, oid, expected=200):
    response=api.call("POST",f"/api/orders/{oid}/cancel",data={"confirmed":True})
    assert response.status == expected, response.text()

@pytest.mark.parametrize("case", CASES, ids=[f'{c["id"]}-{c["category"]}' for c in CASES])
def test_risk_case(case, ui, api_factory):
    p=case["parameters"]; category=case["category"]; tenant=p["tenant"]
    other="beta" if tenant=="alpha" else "alpha"
    manager=api_factory(tenant+"-manager")
    api=api_factory(tenant+"-"+p.get("role","manager"))
    foreign=api_factory(other+"-manager")
    sku=p.get("sku","LAMP")
    tag=unique(case["id"])
    if category=="create-quantity":
        qty=p["qty"]; ui.login(tenant+"-manager")
        order=ui.create(sku,qty,tag)
        stored=manager.order(order["id"]).json()
        assert stored==order
        assert (stored["tenant"],stored["sku"],stored["quantity"],stored["total_cents"],stored["customer"],stored["status"])==(tenant,sku,qty,PRICE[sku]*qty,tag,"processing")
        assert_row(ui,stored); audit(manager,order["id"],["created"])
        assert foreign.order(order["id"]).status==404
    elif category=="invalid-quantity":
        ui.login(tenant+"-manager")
        submit_invalid(ui,sku,p["qty"],tag)
        assert query(manager,search=tag)["total"]==0
        fixed=ui.create(sku,1,tag)
        stored=manager.order(fixed["id"]).json()
        assert stored["quantity"]==1 and stored["total_cents"]==PRICE[sku]
        assert query(manager,search=tag)["total"]==1
        audit(manager,fixed["id"],["created"]); assert_row(ui,stored)
    elif category=="customer-validation":
        ui.login(tenant+"-manager")
        kind=p["kind"]
        values={"one-character":"Z","max-120":(tag+"A"*120)[:120],"trim-spaces":"  "+tag+"  ","unicode":tag+" বাংলা é","blank":"","spaces-only":"   "}
        customer=values[kind]
        if kind in ("blank","spaces-only"):
            submit_invalid(ui,sku,"1",customer)
            assert manager.call("POST","/api/orders",data={"sku":sku,"quantity":1,"customer":customer},key=uuid4().hex).status==400
            fixed=ui.create(sku,1,tag)
            assert query(manager,search=tag)["total"]==1
            audit(manager,fixed["id"],["created"])
        else:
            order=ui.create(sku,1,customer)
            stored=manager.order(order["id"]).json()
            assert stored["customer"]==customer.strip() and stored["total_cents"]==PRICE[sku]
            assert_row(ui,stored);audit(manager,order["id"],["created"])
    elif category=="search":
        customer=tag+"-MixedCase"
        order=seed(manager,customer)
        oid=order["id"]
        # Foreign record shares customer string but may never appear.
        hidden=seed(foreign,customer)
        kind=p["kind"]
        search={"customer-exact":customer,"customer-partial":tag,"customer-upcase":customer.upper(),
                "customer-lowcase":customer.lower(),"customer-trimmed":"  "+customer+"  ",
                "id-exact":oid,"id-partial":oid[6:],"no-match":tag+"-Absent"}[kind]
        ui.login(tenant+"-"+p["role"])
        ui.filter(search=search)
        expected=[] if kind=="no-match" else [oid]
        assert_ids(ui,expected);assert query(api,search=search)["total"]==len(expected)
        assert api.order(hidden["id"]).status==404
        if expected: assert_row(ui,order)
        else: expect(ui.by("empty-state")).to_be_visible()
    elif category=="role-state":
        order=seed(manager,tag,sku); oid=order["id"]
        if p["state"]=="cancelled": do_cancel(manager,oid)
        stored=manager.order(oid).json()
        ui.login(tenant+"-"+p["role"]);ui.filter(search=oid)
        assert_row(ui,stored)
        control=ui.row(oid).get_by_test_id("cancel-order")
        if p["role"]=="viewer":
            expect(ui.by("create-form")).not_to_be_visible();expect(control).not_to_be_visible()
            # Viewer cannot write regardless of current state.
            assert api.create(customer=tag+"-denied",sku=sku).status==403
            do_cancel(api,oid,403)
        elif p["state"]=="processing":
            expect(ui.by("create-form")).to_be_visible();expect(control).to_be_visible()
        else:
            expect(control).not_to_be_visible();do_cancel(api,oid,409)
        assert foreign.order(oid).status==404
        assert foreign.call("GET",f"/api/orders/{oid}/events").status==404
        assert manager.order(oid).json()["status"]==p["state"]
        audit(manager,oid,["created"]+(["cancelled"] if p["state"]=="cancelled" else []))
    elif category=="cancel-lifecycle":
        order=seed(manager,tag,sku);oid=order["id"]
        ui.login(tenant+"-manager");ui.filter(search=oid)
        ui.begin_cancel(oid);kind=p["kind"]
        if kind=="dismiss-confirm":
            ui.dismiss_cancel();assert manager.order(oid).json()["status"]=="processing";audit(manager,oid,["created"])
            ui.begin_cancel(oid)
        elif kind=="filter-abandons":
            ui.filter(search=oid);expect(ui.by("confirm-cancel")).not_to_be_visible()
            assert manager.order(oid).json()["status"]=="processing";audit(manager,oid,["created"])
            ui.begin_cancel(oid)
        elif kind=="logout-abandons":
            ui.logout();ui.login(tenant+"-manager");ui.filter(search=oid)
            expect(ui.by("confirm-cancel")).not_to_be_visible()
            assert manager.order(oid).json()["status"]=="processing";audit(manager,oid,["created"])
            ui.begin_cancel(oid)
        ui.confirm_cancel(oid)
        stored=manager.order(oid).json();assert stored["status"]=="cancelled"
        assert_row(ui,stored);audit(manager,oid,["created","cancelled"])
        expect(ui.row(oid).get_by_test_id("cancel-order")).not_to_be_visible()
        do_cancel(manager,oid,409)
    elif category=="pagination":
        count=p["count"];ids=[]
        for i in range(count): ids.append(seed(manager,f"{tag}-{i}")["id"])
        # Verify UI exposes exactly the independently known newest-first IDs.
        ids.reverse();pages=[ids[i:i+5] for i in range(0,count,5)] or [[]]
        ui.login(tenant+"-"+p["role"]);ui.filter(search=tag)
        for index,wanted in enumerate(pages,1):
            assert_ids(ui,wanted)
            backend=query(api,search=tag,page=index,limit=5)
            assert backend["total"]==count and [o["id"] for o in backend["items"]]==wanted
            expect(ui.by("page-label")).to_have_text(f"Page {index} of {len(pages)} ({count} orders)")
            if index==1: expect(ui.by("previous-page")).to_be_disabled()
            if index<len(pages): ui.next_page()
            else: expect(ui.by("next-page")).to_be_disabled()
        if len(pages)>1:
            ui.previous_page();assert_ids(ui,pages[-2])
    elif category=="idempotency":
        key=uuid4().hex
        first=manager.create(customer=tag,sku=sku,key=key);assert first.status==201
        order=first.json();oid=order["id"]
        kind=p["kind"]
        if kind=="replay":
            reply=manager.create(customer=tag,sku=sku,key=key)
            assert reply.status==200 and reply.json()==order
        elif kind=="payload-conflict":
            assert manager.create(customer=tag,sku=sku,quantity=2,key=key).status==409
        else:
            reply=foreign.create(customer=tag,sku=sku,key=key)
            assert reply.status==201 and reply.json()["id"]!=oid
            assert manager.order(reply.json()["id"]).status==404
            audit(foreign,reply.json()["id"],["created"])
        ui.login(tenant+"-manager");ui.filter(search=tag)
        assert_ids(ui,[oid]);assert query(manager,search=tag)["total"]==1
        assert_row(ui,order);audit(manager,oid,["created"])
    else: raise AssertionError(f"Unsupported category {category}")
