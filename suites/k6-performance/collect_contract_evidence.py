"""Collect actual k6 case logs, reconcile exact case identities and read SQLite separately."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


def oracle(db: Path, matrix: dict) -> dict:
    """Use an independent read-only connection and documented case expectations."""
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as c:
        c.row_factory = sqlite3.Row
        orders = {x["id"]: dict(x) for x in c.execute("SELECT * FROM orders")}
        events = [dict(x) for x in c.execute("SELECT order_id,tenant,event FROM events ORDER BY seq")]
        requests = [dict(x) for x in c.execute("SELECT tenant,key,payload,order_id FROM requests")]
    seeds = {s["id"]: s for s in matrix["seed_orders"]}
    keys = ("id", "tenant", "customer", "sku", "product", "quantity", "total_cents", "status")
    expected_products = {"LAMP": "Desk Lamp", "MUG": "Travel Mug", "CABLE": "USB Cable"}
    expected_writes: dict[tuple[str, str], dict] = {}
    for case in matrix["cases"]:
        if case["kind"] == "lifecycle":
            expected_writes[(case["tenant"], "contract-"+case["id"])] = {
                "case_id": case["id"], "tenant": case["tenant"], "sku": case["sku"],
                "quantity": case["quantity"], "total_cents": case["total_cents"],
                "customer": f"Contract {case['id']} synthetic",
                "product": expected_products[case["sku"]], "status": "cancelled",
            }
        elif case["kind"] == "cross_tenant_lifecycle":
            for tenant in ("alpha", "beta"):
                expected_writes[(tenant, "contract-"+case["id"])] = {
                    "case_id": case["id"], "tenant": tenant, "sku": case["sku"],
                    "quantity": case["quantity"], "total_cents": case["total_cents"],
                    "customer": f"Contract {case['id']} {tenant} synthetic",
                    "product": expected_products[case["sku"]], "status": "cancelled",
                }
    checked: list[dict] = []

    def record(label: str, passed: bool, case_id: str | None = None):
        value = {"assertion": label, "passed": bool(passed)}
        if case_id:
            value["case_id"] = case_id
        checked.append(value)

    for oid, seed in seeds.items():
        record(f"seed {oid} exact row unchanged", oid in orders and
               {k: orders[oid][k] for k in keys} == seed)
        actual_events = [e for e in events if e["order_id"] == oid]
        record(f"seed {oid} exactly original create audit", actual_events == [
            {"order_id": oid, "tenant": seed["tenant"], "event": "created"}
        ])
    actual_keys = {(r["tenant"], r["key"]): r for r in requests}
    record("all successful idempotency namespaces exactly expected; all negatives non-mutating",
           set(actual_keys) == set(expected_writes) and len(requests) == len(expected_writes))
    used_ids = []
    for pair, expected in expected_writes.items():
        cid = expected["case_id"]
        request = actual_keys.get(pair)
        record(f"{pair[0]} {pair[1]} exactly one idempotency record", request is not None, cid)
        if not request:
            continue
        oid = request["order_id"]
        used_ids.append(oid)
        actual = orders.get(oid)
        e = {k: v for k, v in expected.items() if k != "case_id"}
        record(f"{pair[0]} {pair[1]} exact persisted order/price and cancelled state", actual is not None and
               {k: actual[k] for k in keys if k != "id"} == e, cid)
        try:
            payload = json.loads(request["payload"])
        except (ValueError, TypeError):
            payload = None
        record(f"{pair[0]} {pair[1]} canonical payload retained", payload == {
            "sku": expected["sku"], "quantity": expected["quantity"], "customer": expected["customer"]
        }, cid)
        actual_events = [ev for ev in events if ev["order_id"] == oid]
        record(f"{pair[0]} {pair[1]} exact ordered created/cancel audit", actual_events == [
            {"order_id": oid, "tenant": expected["tenant"], "event": "created"},
            {"order_id": oid, "tenant": expected["tenant"], "event": "cancelled"},
        ], cid)
    record("all new IDs unique, independent of tenant key reuse", len(used_ids) == len(set(used_ids)) == len(expected_writes))
    record("no unexpected order created by validation, role or conflict cases",
           set(orders) == set(seeds) | set(used_ids) and len(orders) == len(seeds) + len(expected_writes))
    record("no unexpected audit events by denial, replay or repeat cancellation",
           len(events) == len(seeds) + 2 * len(expected_writes))
    record("tenant counts exact", Counter(o["tenant"] for o in orders.values()) ==
           Counter([x["tenant"] for x in seeds.values()] + [x["tenant"] for x in expected_writes.values()]))
    record("no orphan event rows", all(e["order_id"] in orders for e in events))
    return {
        "scope": "Independent SQLite read-only state oracle; no application API used.",
        "expected_new_orders": len(expected_writes),
        "actual_new_orders": len(orders) - len(seeds),
        "actual_order_count": len(orders),
        "actual_audit_count": len(events),
        "actual_idempotency_count": len(requests),
        "assertions": checked,
        "checks_passed": sum(x["passed"] for x in checked),
        "checks_failed": sum(not x["passed"] for x in checked),
        "gate": "PASS" if all(x["passed"] for x in checked) else "FAIL",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--matrix", type=Path, required=True)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--k6-report", type=Path, required=True)
    ap.add_argument("--prefix", type=Path, required=True)
    ap.add_argument("--k6-exit", type=int, required=True)
    args = ap.parse_args()
    matrix = json.loads(args.matrix.read_text())
    expected = {c["id"]: c for c in matrix["cases"]}
    found = defaultdict(list)
    parse_errors = 0
    marker = "ORDERFLOW_CASE_RESULT "
    if args.log.exists():
        for line in args.log.read_text(errors="replace").splitlines():
            if marker not in line:
                continue
            try:
                # --log-format raw writes console.log message without an envelope.
                case = json.JSONDecoder().raw_decode(line.split(marker, 1)[1])[0]
                found[case["id"]].append(case)
            except (KeyError, TypeError, ValueError):
                parse_errors += 1
    unknown = sorted(set(found) - set(expected))
    duplicates = {cid: len(values) for cid, values in found.items() if len(values) > 1}
    outcomes = []
    for cid, declared in expected.items():
        values = found.get(cid, [])
        if len(values) != 1:
            outcomes.append({"id": cid, "category": declared["category"], "title": declared["title"],
                             "verdict": "NOT_RUN" if not values else "INVALID",
                             "checks": 0, "passed_checks": 0, "failed_checks": 0,
                             "requests": [], "assertions": []})
            continue
        case = values[0]
        # Do not blindly trust log verdict or identity; verify semantic consistency.
        ok = case.get("category") == declared["category"] and case.get("title") == declared["title"]
        actual_checks = case.get("assertions", [])
        consistent = case.get("checks") == len(actual_checks) and case.get("passed_checks") == sum(
            x.get("passed") is True for x in actual_checks
        ) and case.get("failed_checks") == sum(x.get("passed") is not True for x in actual_checks)
        computed = "PASS" if actual_checks and all(x.get("passed") is True for x in actual_checks) else "FAIL"
        if not ok or not consistent or case.get("verdict") != computed:
            case["verdict"] = "INVALID"
        outcomes.append(case)
    counts = Counter(r["verdict"] for r in outcomes)
    category_counts = defaultdict(Counter)
    for r in outcomes:
        category_counts[r["category"]][r["verdict"]] += 1
    parse_ok = not unknown and not duplicates and parse_errors == 0 and counts["INVALID"] == 0
    k6 = json.loads(args.k6_report.read_text()) if args.k6_report.exists() else {}
    db_oracle = oracle(args.db, matrix)
    xcheck = k6.get("completed_cases") == len(found) and k6.get("case_passed") == counts["PASS"] and (
        k6.get("case_failed") == counts["FAIL"]
    )
    total_assertions = sum(r["checks"] for r in outcomes)
    actual_case_requests = sum(len(r["requests"]) for r in outcomes)
    # The three preflight requests are intentionally excluded from unique cases.
    xcheck = xcheck and k6.get("checks_passed") == sum(r["passed_checks"] for r in outcomes) and (
        k6.get("checks_failed") == sum(r["failed_checks"] for r in outcomes)
    ) and k6.get("http_requests") == actual_case_requests + 3
    clean = parse_ok and xcheck and counts["PASS"] == len(expected) and args.k6_exit == 0 and (
        k6.get("gate") == "PASS"
    ) and db_oracle["gate"] == "PASS"
    timestamp = datetime.now(timezone.utc).isoformat()
    result = {
        "schema_version": 1,
        "timestamp_utc": timestamp,
        "scope": "Sequential data-driven functional contract cases executed by k6 on one fresh synthetic loopback fixture; not load-test scenario count or production capacity.",
        "matrix_sha256": hashlib.sha256(args.matrix.read_bytes()).hexdigest(),
        "declared_cases": len(expected),
        "case_verdicts": {v: counts[v] for v in ("PASS", "FAIL", "NOT_RUN", "INVALID")},
        "case_requests": actual_case_requests,
        "http_requests_including_preflight": k6.get("http_requests"),
        "case_assertions": total_assertions,
        "k6_checks_passed": k6.get("checks_passed"),
        "k6_checks_failed": k6.get("checks_failed"),
        "http_p95_ms": k6.get("http_p95_ms"),
        "unexpected_http_failure_rate": k6.get("unexpected_http_failure_rate"),
        "database_checks_passed": db_oracle["checks_passed"],
        "database_checks_failed": db_oracle["checks_failed"],
        "case_log_integrity": {
            "gate": "PASS" if parse_ok else "FAIL", "unknown_ids": unknown,
            "duplicate_ids": duplicates, "parse_errors": parse_errors,
            "k6_summary_reconciled": bool(xcheck),
        },
        "categories": {k: {v: counts[v] for v in ("PASS", "FAIL", "NOT_RUN", "INVALID")} for k, counts in category_counts.items()},
        "k6_exit_code": args.k6_exit,
        "k6_gate": k6.get("gate", "MISSING"),
        "database_gate": db_oracle["gate"],
        "gate": "PASS" if clean else "FAIL",
    }
    prefix = args.prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    def save(suffix, data):
        Path(str(prefix) + suffix).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    save("-cases.json", {"scope": result["scope"], "cases": outcomes})
    save("-db-oracle.json", db_oracle)
    save("-summary.json", result)
    with Path(str(prefix) + "-cases.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("case_id", "category", "intent", "verdict", "requests", "checks", "passed_checks",
                         "failed_checks", "duration_ms", "failed_assertions"))
        for r in outcomes:
            writer.writerow((r["id"], r["category"], r["title"], r["verdict"], len(r["requests"]),
                             r["checks"], r["passed_checks"], r["failed_checks"], r.get("duration_ms", ""),
                             "; ".join(a["name"] for a in r["assertions"] if not a["passed"])))
    print(json.dumps({k: v for k, v in result.items() if k != "categories"}, indent=2))
    raise SystemExit(0 if clean else 1)


if __name__ == "__main__":
    main()
