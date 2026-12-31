"""244 uniquely identified browser-visible risk scenarios; each parameter
executes actual Selenium interactions and relevant independent HTTP assertions.
"""
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from uuid import uuid4
import pytest
from api_client import API
from case_catalog import (
    PRODUCTS, PRICE, CUSTOMER, INVALID_QTY, INVALID_FORM, ROLE, FOREIGN, SWITCH,
    SESSION, SEARCH, PRODUCT_SEARCH, SEARCH_LIMIT, PAGINATION, PAGE_RESET,
    CANCEL, DISMISS, PENDING, CONFIRM_BAD, REPEAT_CANCEL, IDEMP_REPLAY,
    IDEMP_CONFLICT, IDEMP_EXTRA,
)
from pages.orderflow import testid as select

def params(cases): return [pytest.param(c,id=c.id) for c in cases]
def tag(label="case"): return f"sel-{label}-{uuid4().hex[:12]}"
def tenant(actor): return actor.split("-")[0]
def manager(actor): return f"{tenant(actor)}-manager"
def ui_api(page,actor): return API(page.base_url,actor,observations=page.observations)
def manager_api(page,actor): return ui_api(page,manager(actor))
def own_seed(actor): return "ORD-A-1002" if tenant(actor)=="alpha" else "ORD-B-1001"
def other(actor): return "beta-manager" if tenant(actor)=="alpha" else "alpha-manager"

def make_order(api, sku="LAMP", quantity=1, customer=None):
    customer=customer or tag("fixture")
    code,order=api.create(sku,quantity,customer,tag("key"))
    assert code==201,(code,order)
    return order

def fixture_state(page,actor,state,sku="LAMP"):
    api=manager_api(page,actor)
    if state=="shipped":
        assert tenant(actor)=="alpha","Only alpha has a shipped seed fixture"
        return api.order("ORD-A-1001")[1]
    order=make_order(api,sku)
    if state=="cancelled":
        code,order=api.cancel(order["id"]);assert code==200
    return order

def check_events(api,order_id,expected):
    code,body=api.events(order_id);assert code==200,(code,body)
    assert [x["event"] for x in body["items"]]==expected
    assert all(x["order_id"]==order_id and x["tenant"]==tenant(api.token) for x in body["items"])

def check_row(page,order):
    oid=order["id"]
    assert page.raw_value(oid,"order-id")==oid
    assert page.raw_value(oid,"order-product")==order["product"]
    assert page.raw_value(oid,"order-customer")==order["customer"]
    assert page.value(oid,"order-status").casefold()==order["status"]
    assert page.total_cents(page.value(oid,"order-total"))==order["total_cents"]
    page.record("row-reconciliation",order_id=oid,customer=page.raw_value(oid,"order-customer"),
                product=page.raw_value(oid,"order-product"),status=page.value(oid,"order-status"),
                total_cents=page.total_cents(page.value(oid,"order-total")),expected_api=order)

def created_ui(page,api,sku,qty,customer,lookup=None):
    before=page.render_revision()
    old=page.visible("message").text
    page.submit_order(sku,qty,customer)
    page.wait.until(lambda d:page.visible("message").text.startswith("Order created: ") and page.visible("message").text!=old)
    oid=page.visible("message").text.split("Order created: ",1)[1].strip()
    page.wait_render(before)
    page.record("created-message",message=page.visible("message").text,order_id=oid)
    code,order=api.order(oid);assert code==200,(code,order)
    if lookup is not None:
        assert order["customer"]==lookup
        # Unique exact payload, not just a matching substring or reused seed.
        found=[x for x in api.orders(lookup,limit=50)["items"] if x["customer"]==lookup]
        assert found and oid in {x["id"] for x in found}
    return order

def all_api(api,search="",status=None):
    result=[];p=1
    while True:
        current=api.orders(search,status,limit=50,page=p)
        result.extend(current["items"])
        if len(current["items"])<50 or p*50>=current["total"]:return result
        p+=1
        assert p<100,"Bounded local browser fixture read"

def page_label(page,current,total):
    expected=f"Page {current} of {max(1,ceil(total/5))} ({total} orders)"
    assert page.visible("page-label").text==expected
    assert page.button_enabled("previous-page")== (current>1)
    assert page.button_enabled("next-page")== (current*5<total)
    page.record("pagination-controls",label=page.visible("page-label").text,
                previous_enabled=page.button_enabled("previous-page"),next_enabled=page.button_enabled("next-page"))

@pytest.mark.parametrize("case",params(PRICE))
def test_price_quantity_tenant_matrix(page,case):
    i=case.inputs; api=ui_api(page,case.actor)
    customer=tag("price")
    page.login(case.actor)
    order=created_ui(page,api,i["sku"],i["quantity"],customer,customer)
    assert (order["sku"],order["quantity"],order["total_cents"],order["tenant"],order["status"])==(
        i["sku"],i["quantity"],i["total_cents"],i["tenant"],"processing")
    assert order["product"]==PRODUCTS[i["sku"]][0]
    page.search(order["id"],expected_ids=[order["id"]]);check_row(page,order)
    check_events(api,order["id"],["created"])
    assert ui_api(page,other(case.actor)).order(order["id"])[0]==404

@pytest.mark.parametrize("case",params(CUSTOMER))
def test_customer_boundary_and_literal_roundtrip(page,case):
    i=case.inputs; api=ui_api(page,case.actor); marker=tag("customer")
    mode=i["mode"]
    if mode in ("single","literal"):text=i["value"]
    elif mode=="length":text=(marker+"x"*i["value"])[:i["value"]]
    else:text=i["value"].format(m=marker)
    expected=text[:120].strip()
    page.login(case.actor)
    order=created_ui(page,api,i["sku"],1,text,expected)
    assert order["customer"]==expected
    assert order["quantity"]==1 and order["total_cents"]==PRODUCTS[i["sku"]][1]
    page.search(order["id"],expected_ids=[order["id"]]);check_row(page,order)
    if case.id.endswith("MARKUP"):
        assert not page.row(order["id"]).find_element(*select("order-customer")).find_elements("css selector","b")
    check_events(api,order["id"],["created"])

@pytest.mark.parametrize("case",params(INVALID_QTY))
def test_invalid_browser_quantity_rejected(page,case):
    i=case.inputs; customer=tag("invalid-quantity");api=ui_api(page,case.actor)
    page.login(case.actor);page.submit_order(i["sku"],i["quantity_input"],customer)
    page.wait.until(lambda d:"quantity" in page.visible("message").text.casefold())
    assert api.orders(customer,limit=10)["total"]==0
    assert page.visible("customer").get_property("value")==customer
    page.search(customer,empty=True)

@pytest.mark.parametrize("case",params(INVALID_FORM))
def test_required_fields_rejected(page,case):
    i=case.inputs;api=ui_api(page,case.actor)
    page.login(case.actor);page.submit_order("LAMP",i["quantity"],i["customer"])
    page.wait.until(lambda d:"quantity" in page.visible("message").text.casefold() and "customer" in page.visible("message").text.casefold())
    # A rejected anonymous/blank form cannot be correlated by an order ID.
    # Check its real service error and scan stored fixture rows for invalid blank
    # customers or invalid quantities; do not assert a global count under concurrent writes.
    assert all(str(x["customer"]).strip() and type(x["quantity"]) is int and 1<=x["quantity"]<=10 for x in all_api(api))
    assert not page.visible("message").text.startswith("Order created:")

@pytest.mark.parametrize("case",params(ROLE))
def test_own_order_role_and_lifecycle_visibility(page,case):
    state=case.inputs["state"];order=fixture_state(page,case.actor,state)
    api=ui_api(page,case.actor);page.login(case.actor);page.search(order["id"],expected_ids=[order["id"]])
    check_row(page,order)
    is_manager=case.actor.endswith("-manager")
    assert page.shown("create-form")==is_manager
    assert page.cancel_visible(order["id"])==(is_manager and state=="processing")
    check_events(api,order["id"],["created","cancelled"] if state=="cancelled" else ["created"])

@pytest.mark.parametrize("case",params(FOREIGN))
def test_foreign_lifecycle_data_unavailable(page,case):
    target=fixture_state(page,other(case.actor),case.inputs["foreign_state"])
    api=ui_api(page,case.actor);page.login(case.actor)
    page.search(target["id"],empty=True)
    page.search(target["customer"],empty=True)
    assert api.order(target["id"])[0]==404
    assert api.events(target["id"])[0]==404

@pytest.mark.parametrize("case",params(SWITCH))
def test_switch_resets_role_filter_and_tenant_context(page,case):
    first=case.actor;second=case.inputs["next_actor"];original=fixture_state(page,first,"processing")
    page.login(first);page.search(original["id"],status="processing",expected_ids=[original["id"]])
    page.logout()
    assert page.shown("login") and not page.shown("identity") and not page.shown("order-table") and not page.rows()
    page.login(second)
    assert page.visible("identity").text==second
    assert page.visible("order-filter").get_property("value")=="all"
    assert page.visible("order-search").get_property("value")==""
    assert page.shown("create-form")==second.endswith("-manager")
    api=ui_api(page,second)
    if tenant(first)==tenant(second):
        page.search(original["id"],expected_ids=[original["id"]]);assert api.order(original["id"])[0]==200
    else:
        page.search(original["id"],empty=True);assert api.order(original["id"])[0]==404
    page.search(own_seed(second),expected_ids=[own_seed(second)])

@pytest.mark.parametrize("case",params(SESSION))
def test_browser_reload_requires_new_session(page,case):
    order=fixture_state(page,case.actor,"processing")
    page.login(case.actor);page.search(order["id"],expected_ids=[order["id"]])
    page.reload()
    assert page.shown("login") and not page.shown("identity") and not page.shown("order-table") and not page.rows()
    page.login(case.actor);page.search(order["id"],expected_ids=[order["id"]]);check_row(page,order)

@pytest.mark.parametrize("case",params(SEARCH))
def test_isolated_search_literal_and_transformations(page,case):
    i=case.inputs;mode=i["mode"];marker=tag("search")
    # Deliberately controlled distractor makes negative membership meaningful.
    api=manager_api(page,case.actor)
    if mode=="suffix":target_name=i["value"]+" "+marker
    elif mode=="inner":target_name="before "+marker+" "+i["value"]+" after"
    elif mode=="pattern":target_name=marker+i["value"]
    else:target_name=marker+" "+i["value"]
    target=make_order(api,i["fixture_sku"],1,target_name)
    distractor=make_order(api,"CABLE",1,marker+" distractor")
    if mode=="prefix":query=marker+" prefix"
    elif mode=="suffix":query=i["value"][-7:]+" "+marker
    elif mode=="inner":query=marker+" Alpha scope"
    elif mode=="upper":query=target_name.upper()
    elif mode=="lower":query=target_name.lower()
    elif mode=="trim":query="  "+target_name+"  "
    elif mode=="id":query=target["id"]
    elif mode=="id_case":query=target["id"].lower()
    elif mode=="id_suffix":query=target["id"][-9:]
    elif mode=="multiple":query=marker
    elif mode=="missing":query=marker+" nonexistent"
    else:query=target["customer"]
    wanted=[] if mode=="missing" else [distractor["id"],target["id"]] if mode=="multiple" else [target["id"]]
    page.login(case.actor)
    read=ui_api(page,case.actor);actual=read.orders(query,limit=10)
    assert actual["total"]==len(wanted) and [x["id"] for x in actual["items"]]==wanted
    if wanted:
        page.search(query,expected_ids=wanted)
        assert page.ids()==wanted
        for order in (target,distractor):
            if order["id"] in wanted:check_row(page,order)
    else:page.search(query,empty=True)

@pytest.mark.parametrize("case",params(PRODUCT_SEARCH))
def test_product_search_status_and_scope_invariants(page,case):
    i=case.inputs;api=manager_api(page,case.actor)
    order=fixture_state(page,case.actor,i["state"] if i["state"]!="all" else "processing",i["sku"])
    page.login(case.actor);page.search(i["query"],status=i["state"])
    assert page.rows(),"Expected a matching product fixture"
    # Product-name queries can match parallel workers' newly created orders.
    # Never make a fragile global-order assertion; check every actually rendered
    # row against independent current details and literal match/status/tenant.
    read=ui_api(page,case.actor);needle=i["query"].strip().casefold()
    assert any(x["id"]==order["id"] for x in all_api(read,i["query"],i["state"]))
    for oid in page.ids():
        code,o=read.order(oid);assert code==200 and o["tenant"]==tenant(case.actor)
        assert i["state"]=="all" or o["status"]==i["state"]
        assert any(needle in str(o[k]).casefold() for k in ("id","product","customer"))
        check_row(page,o)

@pytest.mark.parametrize("case",params(SEARCH_LIMIT))
def test_search_length_boundary(page,case):
    i=case.inputs;query="Q"*i["length"]+" "*i["padding"]
    page.login(case.actor)
    if i["valid"]:
        page.search(query,empty=True)
        assert ui_api(page,case.actor).orders(query,limit=10)["total"]==0
    else:
        page.fill("order-search",query);page.click("apply-filter")
        page.wait.until(lambda d:"search too long" in page.visible("message").text.casefold())
        from urllib.parse import urlencode
        assert ui_api(page,case.actor).request("GET","/api/orders?"+urlencode({"search":query}))[0]==400

@pytest.mark.parametrize("case",params(PAGINATION))
def test_pagination_exact_boundaries_and_order(page,case):
    n=case.inputs["count"];prefix=tag("pagination")
    api=manager_api(page,case.actor)
    created=[make_order(api,tuple(PRODUCTS)[idx%3],(idx%10)+1,f"{prefix}-{idx:02}") for idx in range(n)]
    expected=[x["id"] for x in reversed(created)]
    read=ui_api(page,case.actor);actual=all_api(read,prefix)
    assert [x["id"] for x in actual]==expected
    page.login(case.actor)
    if n==0:
        page.search(prefix,empty=True);page_label(page,1,0);return
    slices=[expected[i:i+5] for i in range(0,n,5)]
    page.search(prefix,expected_ids=slices[0]);page_label(page,1,n)
    assert page.ids()==slices[0]
    visited=list(page.ids())
    for idx,ids in enumerate(slices[1:],2):
        page.next_page(ids);assert page.ids()==ids
        page_label(page,idx,n);visited.extend(page.ids())
    assert visited==expected and len(visited)==len(set(visited))
    for idx in range(len(slices)-2,-1,-1):
        page.previous_page(slices[idx]);assert page.ids()==slices[idx];page_label(page,idx+1,n)

@pytest.mark.parametrize("case",params(PAGE_RESET))
def test_filter_change_resets_pagination(page,case):
    i=case.inputs;prefix=tag("page-reset")
    setup=manager_api(page,case.actor);records=[]
    for idx in range(i["processing"]+i["cancelled"]):
        o=make_order(setup,"MUG",1,f"{prefix}-{idx:02}")
        if idx>=i["processing"]:
            code,o=setup.cancel(o["id"]);assert code==200
        records.append(o)
    expected=[x["id"] for x in reversed(records)]
    filtered=[x["id"] for x in reversed(records) if x["status"]==i["status"]]
    page.login(case.actor);page.search(prefix,expected_ids=expected[:5]);page_label(page,1,len(expected))
    page.next_page(expected[5:10]);page_label(page,2,len(expected))
    page.search(prefix,status=i["status"],expected_ids=filtered[:5])
    assert page.ids()==filtered[:5] and page.visible("order-search").get_property("value")==prefix
    page_label(page,1,len(filtered))
    assert [x["id"] for x in all_api(ui_api(page,case.actor),prefix,i["status"])]==filtered
    if len(filtered)>5:
        page.next_page(filtered[5:10]);page_label(page,2,len(filtered))
    page.search(prefix,status="all",expected_ids=expected[:5]);page_label(page,1,len(expected))

@pytest.mark.parametrize("case",params(CANCEL))
def test_confirm_cancel_persists_once(page,case):
    i=case.inputs;api=ui_api(page,case.actor)
    order=make_order(api,i["sku"],i["quantity"],tag("confirm"))
    oid=order["id"];page.login(case.actor);page.search(oid,expected_ids=[oid]);check_row(page,order)
    assert page.cancel_visible(oid);page.open_cancel(oid)
    before=page.render_revision();page.confirm_cancel();page.wait_render(before);page.wait_status(oid,"cancelled")
    code,persisted=api.order(oid);assert code==200 and persisted["status"]=="cancelled"
    assert persisted["total_cents"]==order["total_cents"] and persisted["quantity"]==order["quantity"]
    check_events(api,oid,["created","cancelled"])
    page.search(oid,status="processing",empty=True)
    page.search(oid,status="cancelled",expected_ids=[oid]);check_row(page,persisted)
    assert not page.cancel_visible(oid)

@pytest.mark.parametrize("case",params(DISMISS))
def test_dismiss_never_commits_even_reopen(page,case):
    api=ui_api(page,case.actor);order=make_order(api,case.inputs["sku"],1,tag("dismiss"))
    oid=order["id"];page.login(case.actor);page.search(oid,expected_ids=[oid])
    for _ in range(2):
        page.open_cancel(oid);page.dismiss_cancel()
        assert not page.shown("confirm-cancel") and page.cancel_visible(oid)
        assert api.order(oid)[1]["status"]=="processing"
        check_events(api,oid,["created"])
    check_row(page,order)

@pytest.mark.parametrize("case",params(PENDING))
def test_pending_cancel_invalidated_by_filter_or_logout(page,case):
    api=ui_api(page,case.actor);order=make_order(api,"LAMP",1,tag("pending"))
    oid=order["id"];page.login(case.actor);page.search(oid,expected_ids=[oid]);page.open_cancel(oid)
    if case.inputs["transition"]=="filter":
        page.search(oid,status="processing",expected_ids=[oid])
    else:
        page.logout();assert not page.shown("confirm-cancel");page.login(case.actor)
        page.search(oid,expected_ids=[oid])
    assert not page.shown("confirm-cancel")
    assert api.order(oid)[1]["status"]=="processing";check_events(api,oid,["created"])
    assert page.cancel_visible(oid)

@pytest.mark.parametrize("case",params(CONFIRM_BAD))
def test_confirmation_protocol_rejection_reconciled_in_ui(page,case):
    api=ui_api(page,case.actor);order=make_order(api,"MUG",1,tag("bad-confirm"))
    oid=order["id"];page.login(case.actor);page.search(oid,expected_ids=[oid])
    code,body=api.request("POST",f"/api/orders/{oid}/cancel",case.inputs["body"])
    assert code==400 and "confirmation" in body["error"].casefold()
    page.search(oid,expected_ids=[oid]);check_row(page,order)
    assert page.cancel_visible(oid) and api.order(oid)[1]["status"]=="processing"
    check_events(api,oid,["created"])

@pytest.mark.parametrize("case",params(REPEAT_CANCEL))
def test_repeat_cancel_after_browser_confirmation(page,case):
    api=ui_api(page,case.actor);order=make_order(api,case.inputs["sku"],1,tag("repeat-cancel"))
    oid=order["id"];page.login(case.actor);page.search(oid,expected_ids=[oid]);page.open_cancel(oid)
    before=page.render_revision();page.confirm_cancel();page.wait_render(before)
    page.wait_status(oid,"cancelled")
    code,body=api.cancel(oid);assert code==409 and "processing" in body["error"].casefold()
    page.search(oid,status="cancelled",expected_ids=[oid])
    assert not page.cancel_visible(oid) and api.order(oid)[1]["status"]=="cancelled"
    check_events(api,oid,["created","cancelled"])

@pytest.mark.parametrize("case",params(IDEMP_REPLAY))
def test_same_key_replay_one_order_visible(page,case):
    api=ui_api(page,case.actor);key=tag("key");customer=tag("idempotency")
    first,original=api.create(case.inputs["sku"],2,customer,key)
    second,replayed=api.create(case.inputs["sku"],2,customer,key)
    assert first==201 and second==200 and original==replayed
    oid=original["id"];page.login(case.actor);page.search(customer,expected_ids=[oid]);check_row(page,original)
    assert api.orders(customer,limit=10)["total"]==1;check_events(api,oid,["created"])

@pytest.mark.parametrize("case",params(IDEMP_CONFLICT))
def test_changed_payload_conflict_preserves_original(page,case):
    api=ui_api(page,case.actor);key=tag("key");prefix=tag("conflict")
    sku,qty,customer="LAMP",2,prefix+" original"
    first,original=api.create(sku,qty,customer,key);assert first==201
    field=case.inputs["field"]
    if field=="sku":sku="MUG"
    elif field=="quantity":qty=3
    elif field=="customer":customer=prefix+" changed"
    code,body=api.create(sku,qty,customer,key);assert code==409 and "conflict" in body["error"].casefold()
    oid=original["id"];page.login(case.actor);page.search(prefix,expected_ids=[oid]);check_row(page,original)
    assert api.orders(prefix,limit=10)["total"]==1 and api.order(oid)[1]==original
    check_events(api,oid,["created"])

@pytest.mark.parametrize("case",params(IDEMP_EXTRA))
def test_extended_idempotency_state_semantics(page,case):
    kind=case.inputs["kind"];api=ui_api(page,case.actor);key=tag("key");customer=tag("idempotency-extra")
    if kind=="fresh":
        page.login(case.actor)
        first=created_ui(page,api,"CABLE",2,customer,customer)
        second=created_ui(page,api,"CABLE",2,customer,customer)
        assert first["id"]!=second["id"]
        page.search(customer,expected_ids=[second["id"],first["id"]])
        assert page.ids()==[second["id"],first["id"]]
        assert api.orders(customer,limit=10)["total"]==2
        check_row(page,first);check_row(page,second)
        for order in (first,second):check_events(api,order["id"],["created"])
        return
    if kind=="tenant":
        first,original=api.create("LAMP",1,customer,key);assert first==201
        foreign=ui_api(page,other(case.actor));second,independent=foreign.create("LAMP",1,customer,key)
        assert second==201 and original["id"]!=independent["id"]
        page.login(case.actor);page.search(customer,expected_ids=[original["id"]]);check_row(page,original)
        page.logout().login(other(case.actor));page.search(customer,expected_ids=[independent["id"]]);check_row(page,independent)
        assert api.order(independent["id"])[0]==404 and foreign.order(original["id"])[0]==404
        check_events(api,original["id"],["created"]);check_events(foreign,independent["id"],["created"])
        return
    if kind=="concurrent":
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:api.create("LAMP",1,customer,key),range(2)))
        assert sorted(code for code,_ in results)==[200,201]
        assert results[0][1]==results[1][1];original=results[0][1]
    else:
        first,original=api.create("LAMP",1,customer,key);assert first==201
        next_key=" "+key+" " if kind=="key_trim" else key
        next_customer="  "+customer+"  " if kind=="customer_trim" else customer
        second,replay=api.create("LAMP",1,next_customer,next_key)
        assert second==200 and original==replay
    oid=original["id"];page.login(case.actor);page.search(customer,expected_ids=[oid]);check_row(page,original)
    assert api.orders(customer,limit=10)["total"]==1;check_events(api,oid,["created"])
