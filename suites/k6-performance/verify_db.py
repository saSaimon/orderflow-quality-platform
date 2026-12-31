"""Separate SQLite oracle, independent of the application API and k6 assertions."""
import argparse
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


def verify(db: Path, profile: str) -> dict:
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as c:
        c.row_factory = sqlite3.Row
        seeds = {
            "ORD-A-1001": ("alpha", "LAMP", 1, 2500, "shipped"),
            "ORD-A-1002": ("alpha", "MUG", 2, 3000, "processing"),
            "ORD-B-1001": ("beta", "CABLE", 1, 800, "processing"),
        }
        orders = {x["id"]: x for x in c.execute("SELECT * FROM orders")}
        events = list(c.execute("SELECT order_id,tenant,event FROM events"))
        requests = list(c.execute("SELECT tenant,key,order_id FROM requests"))
        checks = {
            "seed_orders_unchanged": all(
                oid in orders and tuple(orders[oid][k] for k in ("tenant","sku","quantity","total_cents","status")) == v
                for oid, v in seeds.items()
            ),
            "seed_audit_exactly_one_created": all(
                [(e["tenant"], e["event"]) for e in events if e["order_id"] == oid] == [(v[0], "created")]
                for oid, v in seeds.items()
            ),
        }
        new = {oid: o for oid, o in orders.items() if oid not in seeds}
        if profile == "lifecycle":
            checks.update({
                "exactly_two_new_orders": len(new) == 2,
                "each_new_order_cancelled_with_correct_total": all(
                    (o["tenant"], o["sku"], o["quantity"], o["total_cents"], o["status"]) ==
                    ("alpha", "LAMP", 2, 5000, "cancelled") for o in new.values()
                ),
                "each_new_order_audit_exactly_created_cancelled": all(
                    sorted((e["tenant"], e["event"]) for e in events if e["order_id"] == oid) ==
                    [("alpha", "cancelled"), ("alpha", "created")] for oid in new
                ),
                "idempotency_no_duplicate_request_rows": len(requests) == 2 and
                    {r["order_id"] for r in requests} == set(new) and
                    len({r["key"] for r in requests}) == 2 and all(r["tenant"] == "alpha" for r in requests),
                "total_audit_events": len(events) == 7,
            })
        else:
            checks.update({
                "no_new_orders": len(new) == 0,
                "no_write_requests": len(requests) == 0,
                "seed_audit_only": len(events) == 3,
            })
        checks["beta_tenant_unchanged"] = sum(o["tenant"] == "beta" for o in orders.values()) == 1
        return {
            "schemaVersion": 1,
            "timestampUtc": datetime.now(timezone.utc).isoformat(),
            "profile": profile,
            "gate": "PASS" if all(checks.values()) else "FAIL",
            "checkedAssertions": checks,
            "persistedCounts": {"orders": len(orders), "auditEvents": len(events), "idempotencyRows": len(requests)},
            "scope": "Fresh local synthetic SQLite fixture. No production inference.",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--profile", required=True, choices=("smoke", "baseline", "peak", "lifecycle"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.db, args.profile)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"SQLite independent oracle: {result['gate']} ({args.out})")
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
