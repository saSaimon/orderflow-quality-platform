"""Typed HTTP client restricted to the fictional loopback OrderFlow fixture."""
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json
import time

@dataclass(frozen=True, slots=True)
class Response:
    status: int
    body: Any
    elapsed_ms: float
    content_type: str

class OrderFlowClient:
    def __init__(self, base_url: str, token: str | None = "alpha-manager"):
        target = urlsplit(base_url)
        if target.scheme != "http" or target.hostname not in {"localhost", "127.0.0.1"} or target.username or target.password:
            raise ValueError("Only the local OrderFlow fixture is permitted")
        self.base_url = base_url.rstrip("/")
        self.token = token

    def request(self, method: str, path: str, *, data: Any = None,
                raw: bytes | None = None, headers: Mapping[str, str] | None = None,
                query: Mapping[str, str | int] | None = None) -> Response:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("API path must be relative to loopback fixture")
        url = self.base_url + path
        if query:
            url += "?" + urlencode(query)
        outgoing = {"Accept": "application/json"}
        if self.token is not None:
            outgoing["Authorization"] = f"Bearer {self.token}"
        if headers:
            outgoing.update(headers)
        payload = raw if raw is not None else (json.dumps(data).encode("utf-8") if data is not None else None)
        if payload is not None:
            outgoing["Content-Type"] = "application/json"
        req = Request(url, data=payload, headers=outgoing, method=method)
        start = time.perf_counter()
        try:
            response = urlopen(req, timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            body = response.read()
            elapsed = (time.perf_counter() - start) * 1000
            try:
                parsed = json.loads(body)
            except (json.JSONDecodeError, UnicodeDecodeError):
                parsed = body.decode("utf-8", errors="replace")
            return Response(response.status, parsed, round(elapsed, 3), response.headers.get("Content-Type", ""))

    def health(self) -> Response:
        return self.request("GET", "/health")

    def products(self) -> Response:
        return self.request("GET", "/api/products")

    def list_orders(self, **query: str | int) -> Response:
        return self.request("GET", "/api/orders", query=query)

    def order(self, order_id: str) -> Response:
        return self.request("GET", f"/api/orders/{order_id}")

    def create(self, *, sku: str, quantity: Any, customer: str, key: str | None) -> Response:
        headers = {"Idempotency-Key": key} if key is not None else {}
        return self.request("POST", "/api/orders", data={"sku": sku, "quantity": quantity, "customer": customer}, headers=headers)

    def cancel(self, order_id: str, confirmed: Any = True) -> Response:
        return self.request("POST", f"/api/orders/{order_id}/cancel", data={"confirmed": confirmed})

    def events(self, order_id: str) -> Response:
        return self.request("GET", f"/api/orders/{order_id}/events")
