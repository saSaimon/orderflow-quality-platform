"""Real HTTP tests against a disposable fixture; no mocked application calls."""
import concurrent.futures
import os
from pathlib import Path
import sqlite3
import threading
import unittest
import uuid
from client import OrderFlowClient, Response

ORDER_KEYS = {"id", "tenant", "customer", "sku", "product", "quantity", "total_cents", "status"}

class TestContract(unittest.TestCase):
    def setUp(self):
        base = os.environ["ORDERFLOW_BASE_URL"]
        self.alpha = OrderFlowClient(base)
        self.beta = OrderFlowClient(base, "beta-manager")
        self.viewer = OrderFlowClient(base, "alpha-viewer")
        self.unauth = OrderFlowClient(base, None)
        self.invalid = OrderFlowClient(base, "invalid-test-token")
        self.unique = "QA-" + uuid.uuid4().hex[:12]

    def ok(self, response: Response, status: int = 200):
        self.assertEqual(response.status, status, response.body)
        self.assertIn("application/json", response.content_type)
        return response.body

    def error(self, response: Response, status: int):
        body = self.ok(response, status)
        self.assertIsInstance(body, dict)
        self.assertIsInstance(body.get("error"), str)
        self.assertTrue(body["error"].strip())

    def new_order(self, client=None, *, sku="LAMP", qty=2, customer=None, key=None):
        c = client or self.alpha
        obj = self.ok(c.create(sku=sku, quantity=qty, customer=customer or self.unique, key=key or self.unique), 201)
        self.assertTrue(ORDER_KEYS.issubset(obj))
        self.assertEqual(obj["status"], "processing")
        return obj

    def assert_events(self, client, order_id, event_types):
        events = self.ok(client.events(order_id))["items"]
        self.assertCountEqual([e["event"] for e in events], event_types)
        self.assertTrue(all(e["order_id"] == order_id for e in events))
        expected_tenant = client.token.split("-")[0]
        self.assertTrue(all(e["tenant"] == expected_tenant for e in events))
        return events

    def test_01_health(self):
        self.assertEqual(self.ok(self.unauth.health())["status"], "ok")

    def test_02_missing_and_invalid_auth(self):
        for client in (self.unauth, self.invalid):
            for response in (client.products(), client.list_orders(), client.order("ORD-A-1001"),
                             client.events("ORD-A-1001"), client.create(sku="LAMP", quantity=1, customer=self.unique, key=self.unique)):
                with self.subTest(client=client.token, status=response.status):
                    self.error(response, 401)

    def test_03_product_catalog(self):
        items = self.ok(self.alpha.products())["items"]
        self.assertEqual({p["sku"]: (p["name"], p["price_cents"]) for p in items},
                         {"LAMP": ("Desk Lamp", 2500), "MUG": ("Travel Mug", 1500), "CABLE": ("USB Cable", 800)})

    def test_04_seeded_order_detail(self):
        for client, order_id, sku, qty, status, cents in (
            (self.alpha, "ORD-A-1001", "LAMP", 1, "shipped", 2500),
            (self.alpha, "ORD-A-1002", "MUG", 2, "processing", 3000),
            (self.beta, "ORD-B-1001", "CABLE", 1, "processing", 800),
        ):
            obj = self.ok(client.order(order_id))
            self.assertTrue(ORDER_KEYS.issubset(obj))
            self.assertEqual((obj["id"], obj["sku"], obj["quantity"], obj["status"], obj["total_cents"]),
                             (order_id, sku, qty, status, cents))

    def test_05_viewer_read_and_create_forbidden(self):
        item = self.new_order()
        self.assertEqual(self.ok(self.viewer.order(item["id"])), item)
        before = self.ok(self.alpha.list_orders(search=self.unique))["total"]
        self.error(self.viewer.create(sku="MUG", quantity=1, customer=self.unique, key=self.unique + "-viewer"), 403)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], before)

    def test_06_viewer_cancel_does_not_write(self):
        created = self.new_order()
        self.error(self.viewer.cancel(created["id"]), 403)
        self.assertEqual(self.ok(self.alpha.order(created["id"]))["status"], "processing")
        self.assert_events(self.alpha, created["id"], ["created"])

    def test_07_tenant_list_and_search_isolation(self):
        item = self.new_order()
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 1)
        self.assertEqual(self.ok(self.beta.list_orders(search=self.unique))["items"], [])
        for client, tenant in [(self.alpha, "alpha"), (self.beta, "beta")]:
            records = self.ok(client.list_orders(limit=10))["items"]
            self.assertTrue(records)
            self.assertTrue(all(x["tenant"] == tenant for x in records))

    def test_08_tenant_detail_events_and_cancel_isolation(self):
        item = self.new_order()
        for response in (self.beta.order(item["id"]), self.beta.events(item["id"]),
                         self.beta.cancel(item["id"])):
            self.error(response, 404)
        self.assertEqual(self.ok(self.alpha.order(item["id"]))["status"], "processing")
        self.assert_events(self.alpha, item["id"], ["created"])

    def test_09_unknown_order_is_404(self):
        for response in (self.alpha.order("ORD-MISSING-" + self.unique),
                         self.alpha.events("ORD-MISSING-" + self.unique),
                         self.alpha.cancel("ORD-MISSING-" + self.unique)):
            self.error(response, 404)

    def test_10_create_and_persisted_totals(self):
        item = self.new_order(sku="CABLE", qty=3)
        self.assertEqual((item["tenant"], item["product"], item["quantity"], item["total_cents"]),
                         ("alpha", "USB Cable", 3, 2400))
        self.assertEqual(self.ok(self.alpha.order(item["id"])), item)
        self.assert_events(self.alpha, item["id"], ["created"])

    def test_11_idempotent_replay_creates_one_event(self):
        item = self.new_order()
        replay = self.ok(self.alpha.create(sku="LAMP", quantity=2, customer=self.unique, key=self.unique))
        self.assertEqual(replay, item)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 1)
        self.assert_events(self.alpha, item["id"], ["created"])

    def test_12_changed_idempotency_payload_conflict(self):
        item = self.new_order()
        self.error(self.alpha.create(sku="MUG", quantity=3, customer=self.unique, key=self.unique), 409)
        self.assertEqual(self.ok(self.alpha.order(item["id"])), item)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 1)
        self.assert_events(self.alpha, item["id"], ["created"])

    def test_13_idempotency_key_is_tenant_scoped(self):
        a = self.new_order()
        b = self.new_order(self.beta)
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(b["tenant"], "beta")
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 1)
        self.assertEqual(self.ok(self.beta.list_orders(search=self.unique))["total"], 1)

    def test_14_invalid_payloads_no_order(self):
        for sku, qty in [("UNKNOWN", 1), ("LAMP", 0), ("LAMP", 11), ("LAMP", 1.5), ("LAMP", "2"), ("LAMP", True)]:
            with self.subTest(sku=sku, qty=qty):
                self.error(self.alpha.create(sku=sku, quantity=qty, customer=self.unique, key=uuid.uuid4().hex), 400)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 0)

    def test_15_invalid_customer_or_missing_key(self):
        for customer in ("", "   ", "a" * 2048):
            with self.subTest(customer=customer[:20]):
                self.error(self.alpha.create(sku="LAMP", quantity=1, customer=customer, key=uuid.uuid4().hex), 400)
        self.error(self.alpha.create(sku="LAMP", quantity=1, customer=self.unique, key=None), 400)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 0)

    def test_16_malformed_json(self):
        response = self.alpha.request("POST", "/api/orders", raw=b"{this is invalid JSON",
                                      headers={"Idempotency-Key": self.unique})
        self.error(response, 400)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 0)

    def test_17_quantity_boundaries(self):
        for qty in (1, 10):
            obj = self.new_order(qty=qty, key=self.unique + str(qty))
            self.assertEqual(obj["total_cents"], qty * 2500)

    def test_18_invalid_query_contract(self):
        for query in ({"status": "BOGUS"}, {"page": 0}, {"page": "bad"}, {"limit": 0}, {"limit": "bad"}):
            with self.subTest(query=query):
                self.error(self.alpha.list_orders(**query), 400)

    def test_19_search_pagination_filter(self):
        created_ids = []
        for i in range(6):
            created_ids.append(self.new_order(customer=self.unique + "-" + str(i), key=self.unique + "-" + str(i))["id"])
        a = self.ok(self.alpha.list_orders(search=self.unique, status="processing", page=1, limit=3))
        b = self.ok(self.alpha.list_orders(search=self.unique, status="processing", page=2, limit=3))
        self.assertEqual((a["page"], b["page"], a["limit"], b["limit"], a["total"], b["total"]), (1, 2, 3, 3, 6, 6))
        left = [o["id"] for o in a["items"]]
        right = [o["id"] for o in b["items"]]
        self.assertFalse(set(left) & set(right))
        self.assertCountEqual(left + right, created_ids)
        self.assertTrue(all(o["status"] == "processing" for o in a["items"] + b["items"]))
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique, status="shipped"))["total"], 0)

    def test_20_cancel_requires_explicit_confirm(self):
        item = self.new_order()
        self.error(self.alpha.cancel(item["id"], False), 400)
        self.error(self.alpha.request("POST", f"/api/orders/{item['id']}/cancel", data={}), 400)
        self.assertEqual(self.ok(self.alpha.order(item["id"]))["status"], "processing")
        self.assert_events(self.alpha, item["id"], ["created"])

    def test_21_shipped_order_cannot_cancel(self):
        before = self.ok(self.alpha.order("ORD-A-1001"))
        self.error(self.alpha.cancel("ORD-A-1001"), 409)
        self.assertEqual(self.ok(self.alpha.order("ORD-A-1001")), before)
        self.assert_events(self.alpha, "ORD-A-1001", ["created"])

    def test_22_cancel_lifecycle_and_audit(self):
        item = self.new_order()
        cancelled = self.ok(self.alpha.cancel(item["id"]))
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.ok(self.alpha.order(item["id"])), cancelled)
        self.assert_events(self.alpha, item["id"], ["created", "cancelled"])
        self.error(self.alpha.cancel(item["id"]), 409)
        self.assert_events(self.alpha, item["id"], ["created", "cancelled"])
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique, status="cancelled"))["total"], 1)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique, status="processing"))["total"], 0)

    def test_23_parallel_replay_is_atomic(self):
        requests = 8
        barrier = threading.Barrier(requests)
        def worker():
            barrier.wait(timeout=10)
            return self.alpha.create(sku="MUG", quantity=2, customer=self.unique, key=self.unique)
        with concurrent.futures.ThreadPoolExecutor(max_workers=requests) as executor:
            responses = list(executor.map(lambda _: worker(), range(requests)))
        statuses = [x.status for x in responses]
        self.assertCountEqual(statuses, [201] + [200] * (requests - 1), [r.body for r in responses])
        ids = {x.body["id"] for x in responses}
        self.assertEqual(len(ids), 1)
        order_id = ids.pop()
        self.assertEqual(self.ok(self.alpha.order(order_id))["total_cents"], 3000)
        self.assertEqual(self.ok(self.alpha.list_orders(search=self.unique))["total"], 1)
        self.assert_events(self.alpha, order_id, ["created"])

    def test_24_read_only_storage_reconciliation(self):
        """Grey-box oracle, confined to runner-owned temporary database."""
        item = self.new_order(qty=4)
        self.ok(self.alpha.create(sku="LAMP", quantity=4, customer=self.unique, key=self.unique))
        self.ok(self.alpha.cancel(item["id"]))
        db = Path(os.environ["ORDERFLOW_DB_PATH"]).resolve()
        uri = db.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True) as conn:
            rows = conn.execute("SELECT tenant,sku,quantity,total_cents,status FROM orders WHERE id=?", (item["id"],)).fetchall()
            self.assertEqual(rows, [("alpha","LAMP",4,10000,"cancelled")])
            event_rows = conn.execute("SELECT tenant,event FROM events WHERE order_id=? ORDER BY seq", (item["id"],)).fetchall()
            self.assertEqual(event_rows, [("alpha","created"),("alpha","cancelled")])
            idempotency_rows = conn.execute("SELECT order_id FROM requests WHERE tenant=? AND key=?", ("alpha",self.unique)).fetchall()
            self.assertEqual(idempotency_rows, [(item["id"],)])
        self.assertEqual(self.ok(self.alpha.order(item["id"]))["status"], "cancelled")

if __name__ == "__main__":
    unittest.main()
