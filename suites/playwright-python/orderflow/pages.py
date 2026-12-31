"""UI page objects. All actions go via the real browser; locators are contractual IDs."""
from playwright.sync_api import Page, expect


class OrderPage:
    def __init__(self, page: Page, base: str):
        self.page, self.base = page, base

    def by(self, name):
        return self.page.get_by_test_id(name)

    @property
    def rows(self):
        return self.by("order-row")

    def row(self, order_id):
        return self.page.locator(f'[data-testid="order-row"][data-order-id="{order_id}"]')

    def open(self):
        self.page.goto(self.base)
        expect(self.page).to_have_title("OrderFlow QA Platform")
        expect(self.by("login")).to_be_visible()

    def _wait_orders(self, action):
        with self.page.expect_response(lambda r: "/api/orders" in r.url and r.request.method == "GET") as response:
            action()
        assert response.value.ok, f"Order list returned {response.value.status}"

    def login(self, token):
        self.open()
        self.by("account").select_option(token)
        self._wait_orders(lambda: self.by("login").click())
        expect(self.by("identity")).to_contain_text(token)
        expect(self.by("order-table")).to_be_visible()

    def logout(self):
        self.by("logout").click()
        expect(self.by("login")).to_be_visible()

    def filter(self, *, status="all", search=""):
        self.by("order-filter").select_option(status)
        self.by("order-search").fill(search)
        self._wait_orders(lambda: self.by("apply-filter").click())

    def next_page(self):
        self._wait_orders(lambda: self.by("next-page").click())

    def previous_page(self):
        self._wait_orders(lambda: self.by("previous-page").click())

    def create(self, sku, qty, customer):
        self.by("product").select_option(sku)
        self.by("quantity").fill(str(qty))
        self.by("customer").fill(customer)
        with self.page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/orders")) as response:
            self.by("create-order").click()
        assert response.value.status == 201, response.value.text()
        created = response.value.json()
        expect(self.row(created["id"])).to_be_visible()
        return created

    def begin_cancel(self, order_id):
        self.row(order_id).get_by_test_id("cancel-order").click()
        expect(self.by("confirm-cancel")).to_be_visible()

    def dismiss_cancel(self):
        self.by("dismiss-cancel").click()
        expect(self.by("confirm-cancel")).not_to_be_visible()

    def confirm_cancel(self, order_id):
        with self.page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith(f"/api/orders/{order_id}/cancel")) as response:
            self.by("confirm-cancel").click()
        assert response.value.status == 200, response.value.text()
        expect(self.row(order_id).get_by_test_id("order-status")).to_have_text("cancelled", ignore_case=True)
        return response.value.json()
