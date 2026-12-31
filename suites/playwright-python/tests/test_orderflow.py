"""Contract-driven browser cases. Assertions use a separate HTTP context."""
from urllib.parse import quote
from uuid import uuid4

from playwright.sync_api import expect


def unique(prefix):
    return prefix + "-" + uuid4().hex[:8]


def test_manager_login_seed_order(ui, api_factory):
    ui.login("alpha-manager")
    ui.filter(search="ORD-A-1001")
    expect(ui.row("ORD-A-1001")).to_be_visible()
    expect(ui.row("ORD-A-1001").get_by_test_id("order-status")).to_have_text("shipped", ignore_case=True)
    assert api_factory().order("ORD-A-1001").json()["status"] == "shipped"
    expect(ui.row("ORD-A-1001").get_by_test_id("cancel-order")).not_to_be_visible()


def test_switch_tenant_and_logout(ui, api_factory):
    ui.login("alpha-manager")
    ui.logout()
    ui.login("beta-manager")
    ui.filter(search="ORD-B-1001")
    expect(ui.row("ORD-B-1001")).to_be_visible()
    ui.filter(search="ORD-A-1001")
    expect(ui.by("empty-state")).to_be_visible()
    expect(ui.rows).to_have_count(0)
    assert api_factory("beta-manager").order("ORD-A-1001").status == 404
    ui.logout()
    expect(ui.by("order-table")).not_to_be_visible()


def test_create_order_ui_and_independent_api(ui, api_factory, artifact_dir, profile):
    ui.login("alpha-manager")
    customer = unique("PY-CREATE")
    result = ui.create("LAMP", 2, customer)
    api = api_factory()
    actual = api.order(result["id"]).json()
    assert actual["customer"] == customer
    assert actual["quantity"] == 2
    assert actual["total_cents"] == 5000
    assert actual["status"] == "processing"
    assert [e["event"] for e in api.events(result["id"])] == ["created"]
    expect(ui.row(result["id"]).get_by_test_id("order-customer")).to_have_text(customer)
    expect(ui.row(result["id"]).get_by_test_id("order-status")).to_have_text("processing", ignore_case=True)
    ui.page.screenshot(path=artifact_dir / f"created-order-{profile}.png", full_page=True)


def test_cancel_dismiss_then_confirm_and_event_audit(ui, api_factory):
    api = api_factory()
    created = api.create(customer=unique("PY-CANCEL"))
    assert created.status == 201
    oid = created.json()["id"]
    ui.login("alpha-manager")
    ui.filter(search=oid)
    expect(ui.row(oid)).to_be_visible()
    ui.begin_cancel(oid)
    ui.dismiss_cancel()
    assert api.order(oid).json()["status"] == "processing"
    assert [e["event"] for e in api.events(oid)] == ["created"]
    ui.begin_cancel(oid)
    ui.confirm_cancel(oid)
    assert api.order(oid).json()["status"] == "cancelled"
    assert [e["event"] for e in api.events(oid)] == ["created", "cancelled"]


def test_viewer_cannot_write_ui_or_api(ui, api_factory):
    api = api_factory()
    created = api.create(customer=unique("PY-VIEW"))
    assert created.status == 201
    oid = created.json()["id"]
    ui.login("alpha-viewer")
    ui.filter(search=oid)
    expect(ui.row(oid)).to_be_visible()
    expect(ui.by("create-form")).not_to_be_visible()
    expect(ui.row(oid).get_by_test_id("cancel-order")).not_to_be_visible()
    viewer = api_factory("alpha-viewer")
    assert viewer.create(customer=unique("PY-FORBID")).status == 403
    assert viewer.call("POST", f"/api/orders/{oid}/cancel", data={"confirmed": True}).status == 403
    assert api.order(oid).json()["status"] == "processing"
    assert [e["event"] for e in api.events(oid)] == ["created"]


def test_status_filter_and_combined_search(ui, api_factory):
    api = api_factory()
    prefix = unique("PY-FILTER")
    a = api.create(customer=prefix + "-A")
    b = api.create(customer=prefix + "-B")
    assert a.status == b.status == 201
    oid_a, oid_b = a.json()["id"], b.json()["id"]
    assert api.call("POST", f"/api/orders/{oid_a}/cancel", data={"confirmed": True}).ok
    ui.login("alpha-manager")
    ui.filter(status="processing", search=prefix)
    expect(ui.row(oid_b)).to_be_visible()
    expect(ui.row(oid_a)).to_have_count(0)
    expect(ui.rows).to_have_count(1)
    ui.filter(status="cancelled", search=prefix)
    expect(ui.row(oid_a)).to_be_visible()
    expect(ui.row(oid_b)).to_have_count(0)
    assert api.orders("?status=cancelled&search=" + quote(prefix))["total"] == 1


def test_empty_search_and_recovery(ui):
    ui.login("alpha-manager")
    ui.filter(search=unique("PY-NO-MATCH"))
    expect(ui.by("empty-state")).to_be_visible()
    expect(ui.rows).to_have_count(0)
    ui.filter(search="ORD-A-1001")
    expect(ui.row("ORD-A-1001")).to_be_visible()
    expect(ui.by("empty-state")).not_to_be_visible()


def test_pagination_matches_api_and_no_duplicate_rows(ui, api_factory):
    api = api_factory()
    prefix = unique("PY-PAGE")
    for i in range(7):
        assert api.create(customer=f"{prefix}-{i}").status == 201
    expected_first = [x["id"] for x in api.orders("?search=" + quote(prefix) + "&page=1&limit=5")["items"]]
    expected_second = [x["id"] for x in api.orders("?search=" + quote(prefix) + "&page=2&limit=5")["items"]]
    assert len(expected_first) == 5 and len(expected_second) == 2
    ui.login("alpha-manager")
    ui.filter(search=prefix)
    expect(ui.rows).to_have_count(5)
    assert ui.rows.evaluate_all("(rows) => rows.map(r => r.dataset.orderId)") == expected_first
    ui.next_page()
    expect(ui.rows).to_have_count(2)
    assert ui.rows.evaluate_all("(rows) => rows.map(r => r.dataset.orderId)") == expected_second
    assert not set(expected_first) & set(expected_second)
    ui.previous_page()
    expect(ui.rows).to_have_count(5)
    assert ui.rows.evaluate_all("(rows) => rows.map(r => r.dataset.orderId)") == expected_first


def test_idempotent_api_creation_visible_once_in_ui(ui, api_factory):
    api = api_factory()
    customer, key = unique("PY-IDEM"), uuid4().hex
    first = api.create(customer=customer, key=key)
    repeat = api.create(customer=customer, key=key)
    assert first.status == 201 and repeat.status == 200
    oid = first.json()["id"]
    assert repeat.json()["id"] == oid
    conflict = api.create(customer=customer, quantity=2, key=key)
    assert conflict.status == 409
    ui.login("alpha-manager")
    ui.filter(search=customer)
    expect(ui.rows).to_have_count(1)
    expect(ui.row(oid)).to_be_visible()
    assert [e["event"] for e in api.events(oid)] == ["created"]


def test_illegal_shipped_cancellation_no_ui_control_or_state_change(ui, api_factory):
    api = api_factory()
    ui.login("alpha-manager")
    ui.filter(search="ORD-A-1001")
    expect(ui.row("ORD-A-1001").get_by_test_id("cancel-order")).not_to_be_visible()
    before = api.events("ORD-A-1001")
    assert api.call("POST", "/api/orders/ORD-A-1001/cancel", data={"confirmed": True}).status == 409
    assert api.order("ORD-A-1001").json()["status"] == "shipped"
    assert api.events("ORD-A-1001") == before


def test_invalid_quantity_feedback_and_corrected_browser_creation(ui, api_factory):
    import re
    api = api_factory()
    customer = unique("PY-INVALID")
    ui.login("alpha-manager")
    ui.by("product").select_option("MUG")
    ui.by("customer").fill(customer)
    ui.by("quantity").fill("0")
    with ui.page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/orders")) as pending:
        ui.by("create-order").click()
    assert pending.value.status == 400
    expect(ui.by("message")).to_have_text(re.compile("quantity", re.IGNORECASE))
    assert api.orders("?search=" + quote(customer))["total"] == 0
    order = ui.create("MUG", 2, customer)
    assert api.order(order["id"]).json()["total_cents"] == 3000
    assert [e["event"] for e in api.events(order["id"])] == ["created"]
