# OrderFlow local synthetic application contract

Independent application; no proprietary data, credentials, or source. Run from repository root:
```
python3.15 app/server.py --port 8767 --db /tmp/orderflow-unique.sqlite
```
Use a fresh database per suite/run, an assigned unused loopback port, and stop only your own process. The app binds 127.0.0.1. All tokens below are intentionally fictional local fixtures. Mobile emulator sees host via 10.0.2.2 or adb reverse.

## API
- Public GET /health → 200 {"status":"ok"}
- Authorization: Bearer alpha-manager | alpha-viewer | beta-manager | beta-viewer. All /api endpoints require a token. Invalid/missing → 401; viewer writes → 403. Tenant derived from token.
- GET /api/products → 200 {"items":[{"sku":"LAMP","name":"Desk Lamp","price_cents":2500},{"sku":"MUG","name":"Travel Mug","price_cents":1500},{"sku":"CABLE","name":"USB Cable","price_cents":800}]}.
- GET /api/orders?status=processing&search=Desk&page=1&limit=10 → 200 {"items":[order...],"total":number,"page":number,"limit":number}; status optional, search matches product name/customer/id, order fixed newest-first. Invalid status/page/limit → 400.
- Seeded orders: alpha ORD-A-1001 shipped LAMP quantity 1, ORD-A-1002 processing MUG quantity 2; beta ORD-B-1001 processing CABLE quantity 1. Order fields: id, tenant, customer, sku, product, quantity, total_cents, status.
- GET /api/orders/{id} → order JSON (200), missing/other tenant 404.
- POST /api/orders: body {"sku":"LAMP","quantity":2,"customer":"Test Customer"} plus header Idempotency-Key: unique nonempty key. → 201 order JSON status processing, total_cents computed from product. Same tenant+key+payload replay returns 200 same order; changed payload same key → 409. Unknown SKU, invalid quantity (integer 1–10), blank/oversize customer or missing key → 400. ALPHA manager only alpha tenant. Invalid body returns 400.
- POST /api/orders/{id}/cancel with {"confirmed":true} → 200 order JSON status cancelled if processing, 409 if shipped/cancelled; missing or false confirmed → 400; 403 viewer; 404 foreign.
- GET /api/orders/{id}/events → 200 {"items":[{"order_id":id,"event":"created"|"cancelled","tenant":tenant}, ...]} (one event per actual write; seed orders have created events). Foreign → 404.
- Error body {"error":"..."}; independent verification should assert status and actual stored/order/event state.
- No external network, all mutation tests on isolated fixture; do not load test remote/production.

## Web UI
GET / serves a real browser UI. Stable test IDs:
- select [data-testid=account] values above, button [data-testid=login]; starts signed out; selecting token and clicking login loads actual API orders. After login [data-testid=identity] contains selected token; [data-testid=logout] resets.
- [data-testid=order-filter] select values all, processing, shipped, cancelled; [data-testid=order-search] input; [data-testid=apply-filter] button; [data-testid=order-table] table; each row [data-testid=order-row] data-order-id=actual ID, cells [data-testid=order-id], [data-testid=order-status], [data-testid=order-product], [data-testid=order-customer], [data-testid=order-total]; manager processing row [data-testid=cancel-order] button. Clicking opens inline [data-testid=confirm-cancel] (button) and [data-testid=dismiss-cancel] button; only confirm writes. Viewer sees no create or cancel button.
- Manager form [data-testid=create-form], select [data-testid=product] values LAMP, MUG, CABLE; input [data-testid=quantity] and [data-testid=customer]; [data-testid=create-order] button. Successful submission displays new order and message [data-testid=message]; role/filters visually updated.
- [data-testid=previous-page], [data-testid=next-page] and [data-testid=page-label] for default page size 5.
- [data-testid=message] shows successful action or API validation error; [data-testid=empty-state] no matching orders.
- Page titles: OrderFlow QA Platform. Use these IDs instead of brittle coordinates.

### Browser asynchronous response ownership
- Every sign-in/sign-out boundary invalidates the prior session identity, even re-login to the same token. List rendering, pagination, status and error handling belong only to the latest list request in the current session.
- `order-table` exposes `aria-busy`; `list-status` distinguishes loading and current network failure. Loading and failure clear previous rows and disable pagination, while `empty-state` is reserved for a successful empty result.
- Delayed mutation responses may represent an already persisted write but must not modify a different session's UI; a successful creation preserves a filter applied after submission. This is a synthetic browser presentation contract, not a production security assertion.
