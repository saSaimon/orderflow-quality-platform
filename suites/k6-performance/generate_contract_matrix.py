"""Build a uniquely identified, independent contract dataset from documented fixtures.

A case is one distinct intent with its own input data and expected outcome. Positive
write cases contain multiple steps. Requests/iterations/checks are not case counts.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
SEEDS = [
    {"id": "ORD-A-1001", "tenant": "alpha", "customer": "Alpha Seed Shipped",
     "sku": "LAMP", "product": "Desk Lamp", "quantity": 1, "total_cents": 2500, "status": "shipped"},
    {"id": "ORD-A-1002", "tenant": "alpha", "customer": "Alpha Seed Processing",
     "sku": "MUG", "product": "Travel Mug", "quantity": 2, "total_cents": 3000, "status": "processing"},
    {"id": "ORD-B-1001", "tenant": "beta", "customer": "Beta Seed Processing",
     "sku": "CABLE", "product": "USB Cable", "quantity": 1, "total_cents": 800, "status": "processing"},
]
PRODUCTS = [
    {"sku": "LAMP", "name": "Desk Lamp", "price_cents": 2500},
    {"sku": "MUG", "name": "Travel Mug", "price_cents": 1500},
    {"sku": "CABLE", "name": "USB Cable", "price_cents": 800},
]
ACTORS = ("alpha-manager", "alpha-viewer", "beta-manager", "beta-viewer")
MANAGERS = ("alpha-manager", "beta-manager")
VIEWERS = ("alpha-viewer", "beta-viewer")
PREFIX = {
    "authentication": "AUTH",
    "catalog": "CAT",
    "visibility": "VIS",
    "status_filter": "STATUS",
    "search": "SEARCH",
    "combined_filter": "COMBO",
    "pagination": "PAGE",
    "query_validation": "QUERY",
    "create_validation": "CREATE",
    "role_denial": "RBAC",
    "cancel_validation": "CANCEL",
    "lifecycle": "LIFE",
}
seq: Counter[str] = Counter()
cases: list[dict] = []
MISSING = object()


def add(category: str, title: str, *, method="GET", path="", auth=MISSING, body=MISSING,
        key=MISSING, expected=None, kind="direct", **extra):
    seq[category] += 1
    cid = f"{PREFIX[category]}-{seq[category]:03d}"
    c = {"id": cid, "category": category, "title": title, "kind": kind}
    if kind == "direct":
        c.update(method=method, path=path, expected=expected)
        if auth is not MISSING:
            c["auth"] = auth
        if body is not MISSING:
            c["body"] = body
        if key is not MISSING:
            c["key"] = cid if key == "__UNIQUE__" else key
    c.update(extra)
    cases.append(c)
    return cid


def error(status):
    return {"status": status, "type": "error"}


def auth(actor):
    return "Bearer " + actor


def list_expected(actor, *, status="all", search="", page=1, limit=10):
    # Deliberately calculate expectations against the fixed public seed model,
    # never against an application response or implementation under test.
    tenant = actor.split("-")[0]
    target = search.strip().casefold()
    matching = [
        row for row in reversed(SEEDS) if row["tenant"] == tenant and
        (status in ("", "all") or row["status"] == status) and
        (not target or any(target in row[k].casefold() for k in ("id", "product", "customer")))
    ]
    return {"status": 200, "type": "list", "tenant": tenant,
            "value": {"items": matching[(page-1)*limit: page*limit],
                      "total": len(matching), "page": page, "limit": limit}}


def list_case(category, title, actor, params):
    add(category, f"{actor}: {title}", path="/api/orders" + ("?" + urlencode(params) if params else ""),
        auth=auth(actor), expected=list_expected(actor, **params))


# Auth boundary across four distinct protected surfaces. Explicit missing, bare,
# invalid scheme and case-sensitive actor values are different contract inputs.
invalid_headers = [
    ("missing authorization", MISSING),
    ("empty bearer value", "Bearer "),
    ("unsupported Basic scheme", "Basic c3ludGhldGlj"),
    ("bare token without scheme", "alpha-manager"),
    ("lowercase bearer scheme", "bearer alpha-manager"),
    ("unknown bearer token", "Bearer invalid"),
    ("wrong tenant in token", "Bearer gamma-manager"),
    ("case-changed token", "Bearer ALPHA-MANAGER"),
]
for label, header in invalid_headers:
    for route, endpoint in (
        ("orders list", "/api/orders"), ("catalog", "/api/products"),
        ("order detail", "/api/orders/ORD-A-1002"),
        ("order audit", "/api/orders/ORD-A-1002/events"),
    ):
        add("authentication", f"{label}: {route}", path=endpoint, auth=header, expected=error(401))

add("catalog", "public health endpoint requires no credentials", path="/health",
    expected={"status": 200, "type": "health"})
for actor in ACTORS:
    add("catalog", f"{actor}: catalog SKU/name/price contract", path="/api/products", auth=auth(actor),
        expected={"status": 200, "type": "products", "value": PRODUCTS})

# Every row and both detail/audit surfaces are checked per actor. Actor roles have
# separate access contracts and each seed represents different state/tenant/SKU.
for actor in ACTORS:
    tenant = actor.split("-")[0]
    for seed in SEEDS:
        for surface, suffix in (("detail", ""), ("audit", "/events")):
            own = seed["tenant"] == tenant
            expected = (
                {"status": 200, "type": "order", "value": seed} if surface == "detail" else
                {"status": 200, "type": "events", "value": {"items": [{"order_id": seed["id"],
                 "tenant": seed["tenant"], "event": "created"}]}}
            ) if own else error(404)
            add("visibility", f"{actor}: {'own' if own else 'foreign'} {seed['status']} order {seed['id']} {surface}",
                path=f"/api/orders/{seed['id']}{suffix}", auth=auth(actor), expected=expected)
    for surface, suffix in (("detail", ""), ("audit", "/events")):
        add("visibility", f"{actor}: unknown order {surface} returns opaque not-found",
            path=f"/api/orders/ORD-NOT-FOUND{suffix}", auth=auth(actor), expected=error(404))

for actor in ACTORS:
    for name, q in (
        ("default status omitted", {}), ("explicit all", {"status": "all"}),
        ("processing only", {"status": "processing"}), ("shipped only", {"status": "shipped"}),
        ("cancelled only before mutations", {"status": "cancelled"}),
    ):
        list_case("status_filter", name, actor, q)
    tenant = actor.split("-")[0]
    if tenant == "alpha":
        search_inputs = [
            ("product partial match", "Mug"), ("product case-insensitive match", "travel mug"),
            ("exact customer", "Alpha Seed Shipped"), ("exact order ID", "ORD-A-1001"),
            ("shared customer substring", "Seed"), ("foreign customer name", "Beta Seed"),
            ("trim leading/trailing query spaces", "  Alpha Seed Processing  "),
            ("unmatched term", "unavailable-product"), ("wildcard literal percent", "%"),
            ("unmatched Unicode", "Ω"),
        ]
        own_processing_product, other = "Travel Mug", "Beta Seed"
    else:
        search_inputs = [
            ("product partial match", "Cable"), ("product case-insensitive match", "usb cable"),
            ("exact customer", "Beta Seed Processing"), ("exact order ID", "ORD-B-1001"),
            ("shared customer substring", "Seed"), ("foreign customer name", "Alpha Seed"),
            ("trim leading/trailing query spaces", "  Beta Seed Processing  "),
            ("unmatched term", "unavailable-product"), ("wildcard literal percent", "%"),
            ("unmatched Unicode", "Ω"),
        ]
        own_processing_product, other = "USB Cable", "Alpha Seed"
    for label, term in search_inputs:
        list_case("search", label, actor, {"search": term})
    for label, q in (
        ("processing AND matching product", {"status": "processing", "search": own_processing_product}),
        ("shipped AND processing product excluded", {"status": "shipped", "search": own_processing_product}),
        ("cancelled AND seed absent", {"status": "cancelled", "search": "Seed"}),
        ("all AND foreign customer excluded", {"status": "all", "search": other}),
    ):
        list_case("combined_filter", label, actor, q)
    for label, q in (
        ("first page, limit one", {"page": 1, "limit": 1}),
        ("second page, limit one", {"page": 2, "limit": 1}),
        ("third page, limit one empty", {"page": 3, "limit": 1}),
        ("limit two includes available orders", {"page": 1, "limit": 2}),
        ("second page with limit two", {"page": 2, "limit": 2}),
        ("maximum allowed limit", {"page": 1, "limit": 50}),
    ):
        list_case("pagination", label, actor, q)

# Invalid query classes in both tenants; each explicitly tests a unique boundary
# or parsing failure. Use read-capable role in each tenant rather than 4-way repeat.
for actor in ("alpha-viewer", "beta-viewer"):
    invalid_query = [
        ("zero page", {"page": "0"}), ("negative page", {"page": "-1"}),
        ("non-numeric page", {"page": "abc"}), ("fractional page", {"page": "1.5"}),
        ("blank page", {"page": ""}), ("zero limit", {"limit": "0"}),
        ("negative limit", {"limit": "-1"}), ("over maximum limit", {"limit": "51"}),
        ("non-numeric limit", {"limit": "abc"}), ("fractional limit", {"limit": "1.5"}),
        ("blank limit", {"limit": ""}), ("invalid state", {"status": "pending"}),
        ("search too long", {"search": "x" * 201}),
    ]
    for title, q in invalid_query:
        add("query_validation", f"{actor}: {title}", path="/api/orders?" + urlencode(q),
            auth=auth(actor), expected=error(400))

# Create validation — controlled equivalence classes with otherwise valid inputs,
# in both manager tenant contexts; each negative expectation must be non-mutating.
valid = {"sku": "LAMP", "quantity": 2, "customer": "Synthetic invalid input check"}
invalid_fields = [
    ("SKU missing", "sku", MISSING), ("SKU unknown", "sku", "NOPE"),
    ("SKU wrong case", "sku", "lamp"), ("SKU wrong type", "sku", 100),
    ("SKU empty", "sku", ""),
    ("quantity missing", "quantity", MISSING), ("quantity zero", "quantity", 0),
    ("quantity negative", "quantity", -1), ("quantity upper bound exceeded", "quantity", 11),
    ("quantity fractional", "quantity", 1.5), ("quantity numeric string", "quantity", "2"),
    ("quantity boolean", "quantity", True), ("quantity null", "quantity", None),
    ("customer missing", "customer", MISSING), ("customer empty", "customer", ""),
    ("customer whitespace", "customer", "   "), ("customer above max length", "customer", "X" * 121),
    ("customer wrong type", "customer", 123), ("customer null", "customer", None),
]
for actor in MANAGERS:
    for title, field, value in invalid_fields:
        payload = dict(valid)
        if value is MISSING:
            del payload[field]
        else:
            payload[field] = value
        add("create_validation", f"{actor}: {title}", method="POST", path="/api/orders",
            auth=auth(actor), body=json.dumps(payload), key="__UNIQUE__", expected=error(400))
    for title, key in (
        ("Idempotency-Key missing", MISSING), ("Idempotency-Key empty", ""),
        ("Idempotency-Key whitespace-only", "   "), ("Idempotency-Key above max length", "K" * 129),
    ):
        add("create_validation", f"{actor}: {title}", method="POST", path="/api/orders",
            auth=auth(actor), body=json.dumps(valid), key=key, expected=error(400))
    for title, body in (
        ("malformed JSON syntax", '{"sku":'), ("non-object JSON array", "[]"),
        ("non-object JSON null", "null"), ("empty body", ""),
    ):
        add("create_validation", f"{actor}: {title}", method="POST", path="/api/orders",
            auth=auth(actor), body=body, key="__UNIQUE__", expected=error(400))

processing = {"alpha": "ORD-A-1002", "beta": "ORD-B-1001"}
for actor in VIEWERS:
    tenant = actor.split("-")[0]
    foreign_tenant = "beta" if tenant == "alpha" else "alpha"
    add("role_denial", f"{actor}: viewer cannot create order", method="POST", path="/api/orders",
        auth=auth(actor), body=json.dumps(valid), key="__UNIQUE__", expected=error(403))
    for label, oid in (("own processing order", processing[tenant]),
                       ("foreign processing order", processing[foreign_tenant])):
        add("role_denial", f"{actor}: viewer cannot cancel {label}", method="POST",
            path=f"/api/orders/{oid}/cancel", auth=auth(actor),
            body='{"confirmed":true}', expected=error(403))

for actor in MANAGERS:
    tenant = actor.split("-")[0]
    foreign_tenant = "beta" if tenant == "alpha" else "alpha"
    for title, body in (
        ("confirmation missing", "{}"), ("confirmation false", '{"confirmed":false}'),
        ("confirmation string instead of boolean", '{"confirmed":"true"}'),
        ("confirmation integer instead of boolean", '{"confirmed":1}'),
        ("confirmation null", '{"confirmed":null}'),
    ):
        add("cancel_validation", f"{actor}: {title}", method="POST",
            path=f"/api/orders/{processing[tenant]}/cancel", auth=auth(actor),
            body=body, expected=error(400))
    for title, oid in (("foreign processing order", processing[foreign_tenant]),
                       ("unknown order", "ORD-NOT-FOUND")):
        add("cancel_validation", f"{actor}: cannot cancel {title}", method="POST",
            path=f"/api/orders/{oid}/cancel", auth=auth(actor),
            body='{"confirmed":true}', expected=error(404))
add("cancel_validation", "alpha-manager: shipped order is not cancellable",
    method="POST", path="/api/orders/ORD-A-1001/cancel", auth=auth("alpha-manager"),
    body='{"confirmed":true}', expected=error(409))

# Seven data-driven positive lifecycle variants deliberately cover distinct
# SKU/tenant/quantity/pricing boundaries. Each case has its own persisted outcome.
for tenant, sku, price, qty, note, trim in (
    ("alpha", "LAMP", 2500, 1, "lower quantity boundary", False),
    ("alpha", "MUG", 1500, 10, "upper quantity boundary", False),
    ("alpha", "CABLE", 800, 5, "alternate catalog price and intermediate quantity", False),
    ("beta", "CABLE", 800, 1, "beta lower quantity boundary", False),
    ("beta", "LAMP", 2500, 10, "beta upper quantity boundary", False),
    ("beta", "MUG", 1500, 4, "beta alternate catalog price and intermediate quantity", False),
    ("alpha", "MUG", 1500, 3, "trimmed-customer canonical replay", True),
):
    add("lifecycle", f"{tenant} {sku} x{qty}: {note}; create/replay/conflict/cancel/audit",
        kind="lifecycle", tenant=tenant, sku=sku, quantity=qty,
        total_cents=price*qty, normalize_customer=trim,
        expected_steps=["create 201", "same-key replay 200", "conflicting-key input 409", "read processing 200",
                        "cancel 200", "read cancelled 200", "repeat cancel 409", "audit exactly create+cancel 200"])
add("lifecycle", "same idempotency key independently scoped to alpha and beta tenants",
    kind="cross_tenant_lifecycle", sku="CABLE", quantity=2, total_cents=1600,
    expected_steps=["create alpha 201", "create beta 201", "distinct IDs", "tenant replay each 200",
                    "foreign read denied each 404", "cancel each 200", "audit each 200"])

ids = [c["id"] for c in cases]
assert len(cases) == len(set(ids))
assert 200 <= len(cases) <= 300
direct_signatures = [
    json.dumps({k: "__GENERATED_KEY__" if k == "key" and v == c["id"] else v
                for k, v in c.items() if k in ("method", "path", "auth", "body", "key")},
               sort_keys=True, ensure_ascii=False)
    for c in cases if c["kind"] == "direct"
]
assert len(direct_signatures) == len(set(direct_signatures)), "duplicate direct request input"
matrix = {
    "schema_version": 1,
    "coverage_definition": "Distinct intentional contract scenarios; not a throughput/scale-case count.",
    "scope": "Disposable local synthetic OrderFlow fixture only.",
    "seed_orders": SEEDS,
    "cases": cases,
    "category_counts": dict(Counter(c["category"] for c in cases)),
}
(ROOT / "contract-cases.json").write_text(json.dumps(matrix, indent=2, ensure_ascii=False) + "\n")
with (ROOT / "contract-cases.csv").open("w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(("case_id", "category", "intent", "method", "path", "actor", "input", "expected"))
    for c in cases:
        if c["kind"] == "direct":
            inp = {k: c[k] for k in ("body", "key") if k in c}
            writer.writerow((c["id"], c["category"], c["title"], c["method"], c["path"],
                             c.get("auth", "").removeprefix("Bearer ") or "(none)",
                             json.dumps(inp, ensure_ascii=False),
                             json.dumps(c["expected"], ensure_ascii=False)))
        else:
            writer.writerow((c["id"], c["category"], c["title"], "multi-step", "/api/orders",
                             c.get("tenant", "alpha+beta") + "-manager", json.dumps({
                                 "sku": c["sku"], "quantity": c["quantity"], "total_cents": c["total_cents"],
                                 "normalize_customer": c.get("normalize_customer", False),
                             }), "; ".join(c["expected_steps"])))
print(f"{len(cases)} unique cases across {len(seq)} categories: {dict(seq)}")
