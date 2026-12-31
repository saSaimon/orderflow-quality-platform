"""Risk-oriented HTTP/browser integration scenarios on a real synthetic application."""
from uuid import uuid4
import pytest
from api_client import API
from pages.orderflow import testid as selector

def unique(label):return f"selenium-{label}-{uuid4().hex[:12]}"

def test_role_viewer_cannot_write(page, base_url):
    view=API(base_url,"alpha-viewer")
    page.login("alpha-viewer")
    page.search("ORD-A-1002",expected_ids=["ORD-A-1002"])
    assert page.value("ORD-A-1002","order-status").casefold()=="processing"
    assert not page.shown("create-form")
    assert not any(x.is_displayed() for x in page.row("ORD-A-1002").find_elements(*selector("cancel-order")))
    code,_=view.cancel("ORD-A-1002");assert code==403
    code,order=view.order("ORD-A-1002");assert code==200 and order["status"]=="processing"
    page.logout()

def test_tenant_isolation_and_switch(page, alpha_api, beta_api):
    page.login("alpha-manager")
    page.search("ORD-A-1002",expected_ids=["ORD-A-1002"])
    page.search("ORD-B-1001",empty=True)
    assert alpha_api.order("ORD-B-1001")[0]==404
    page.logout().login("beta-manager")
    page.search("ORD-B-1001",expected_ids=["ORD-B-1001"])
    page.search("ORD-A-1002",empty=True)
    assert beta_api.order("ORD-A-1002")[0]==404

def test_ui_create_reconciles_with_api_and_relogin(page,alpha_api):
    customer=unique("create")
    page.login("alpha-manager")
    page.submit_order("LAMP",2,customer)
    order=alpha_api.wait_order(customer)
    assert (order["quantity"],order["total_cents"],order["status"],order["sku"],order["tenant"])==(2,5000,"processing","LAMP","alpha")
    page.wait.until(lambda d:order["id"] in page.visible("message").text)
    page.row(order["id"])
    page.search(customer,expected_ids=[order["id"]])
    assert page.value(order["id"],"order-product").casefold()=="desk lamp"
    assert page.value(order["id"],"order-customer")==customer
    assert page.total_cents(page.value(order["id"],"order-total"))==5000
    code,events=alpha_api.events(order["id"])
    assert code==200 and [e["event"] for e in events["items"]]==["created"]
    page.logout().login("alpha-manager")
    page.search(customer,expected_ids=[order["id"]])

def test_cancel_confirmation_dismiss_then_commit(page,alpha_api):
    customer=unique("cancel")
    code,order=alpha_api.create("MUG",1,customer,unique("key"))
    assert code==201
    oid=order["id"]
    page.login("alpha-manager")
    page.search(customer,expected_ids=[oid])
    page.open_cancel(oid);page.dismiss_cancel()
    assert alpha_api.order(oid)[1]["status"]=="processing"
    assert len(alpha_api.events(oid)[1]["items"])==1
    page.open_cancel(oid);page.confirm_cancel();page.wait_status(oid,"cancelled")
    status,stored=alpha_api.order(oid)
    assert status==200 and stored["status"]=="cancelled"
    status,events=alpha_api.events(oid);assert status==200
    assert [e["event"] for e in events["items"]]==["created","cancelled"]
    assert [e["order_id"] for e in events["items"]]==[oid,oid]
    page.search(customer,status="processing",empty=True)
    page.search(customer,status="cancelled",expected_ids=[oid])
    assert not any(x.is_displayed() for x in page.row(oid).find_elements(*selector("cancel-order")))

def test_status_and_search_filters(page):
    page.login("alpha-manager")
    page.search("ORD-A-1001",status="shipped",expected_ids=["ORD-A-1001"])
    page.search("ORD-A-1001",status="processing",empty=True)
    page.search("ORD-A-1002",status="processing",expected_ids=["ORD-A-1002"])
    assert page.value("ORD-A-1002","order-product").casefold()=="travel mug"

def test_pagination_matches_api_order_set(page,alpha_api):
    prefix=unique("page")
    created=[]
    for i in range(7):
        code,order=alpha_api.create("CABLE",i+1,prefix+f"-{i}",unique("key"))
        assert code==201
        created.append(order["id"])
    wanted=set(created)
    ordered=alpha_api.orders(prefix,limit=10)
    assert ordered["total"]==7 and {i["id"] for i in ordered["items"]}==wanted
    first=[i["id"] for i in ordered["items"][:5]]
    second=[i["id"] for i in ordered["items"][5:]]
    page.login("alpha-manager")
    page.search(prefix,expected_ids=first)
    assert page.ids()==first
    page.next_page(second);assert page.ids()==second
    page.previous_page(first);assert page.ids()==first

def test_invalid_quantity_has_no_persisted_order(page,alpha_api):
    customer=unique("invalid")
    page.login("alpha-manager")
    page.submit_order("LAMP",11,customer)
    # Form explicitly permits validation by API; check the actual returned
    # error before reading persisted state, not the stale "Signed in" message.
    page.wait.until(lambda d:"quantity" in page.visible("message").text.casefold())
    assert alpha_api.orders(customer,limit=10)["total"]==0

@pytest.mark.diagnostic
def test_intentional_failure_probe(page):
    page.login("alpha-manager")
    page.search("ORD-A-1002",expected_ids=["ORD-A-1002"])
    assert page.value("ORD-A-1002","order-status")=="intentionally-wrong", "Intentional diagnostics capture probe; not a product defect"
