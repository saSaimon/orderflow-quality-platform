"""Independent API oracle/setup. Tokens and data are deliberately fictional."""
from uuid import uuid4


class OrdersAPI:
    def __init__(self, request, base, token="alpha-manager"):
        self.request = request
        self.base = base
        self.headers = {"Authorization": f"Bearer {token}"}

    def call(self, method, path, *, data=None, key=None):
        headers = dict(self.headers)
        if key is not None:
            headers["Idempotency-Key"] = key
        kwargs = {"headers": headers}
        if data is not None:
            kwargs["data"] = data
        return self.request.fetch(self.base + path, method=method, **kwargs)

    def create(self, *, sku="LAMP", quantity=1, customer=None, key=None):
        customer = customer or "PW-" + uuid4().hex[:10]
        return self.call("POST", "/api/orders", data={"sku": sku, "quantity": quantity, "customer": customer},
                         key=key or uuid4().hex)

    def order(self, order_id):
        return self.call("GET", f"/api/orders/{order_id}")

    def events(self, order_id):
        response = self.call("GET", f"/api/orders/{order_id}/events")
        assert response.ok, response.text()
        return response.json()["items"]

    def orders(self, query=""):
        response = self.call("GET", "/api/orders" + query)
        assert response.ok, response.text()
        return response.json()
