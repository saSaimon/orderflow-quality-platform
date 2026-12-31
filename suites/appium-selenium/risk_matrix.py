"""Deterministic catalogue of unique synthetic contract scenarios, not browser permutations.
Shared contract data only; each native/web suite uses its own browser engine.
"""
import argparse
import csv
import json
from pathlib import Path

ACCOUNTS = ("alpha", "beta")
PRODUCTS = {"LAMP": 2500, "MUG": 1500, "CABLE": 800}
ROOT = Path(__file__).resolve().parents[1]

def catalogue(prefix):
    rows = []
    def add(group, name, parameters, risk, layers, smoke=False):
        rows.append(dict(id=f"{prefix}-{len(rows)+1:03d}", group=group, title=name,
                         parameters=parameters, risk=risk, layers=layers, smoke=smoke))
    # Exhaustive small business domain (all ten accepted whole-number quantities).
    for tenant in ACCOUNTS:
        for sku, price in PRODUCTS.items():
            for qty in range(1, 11):
                add("valid-create", f"{tenant} {sku} x{qty}: persisted price and quantity",
                    dict(tenant=tenant, sku=sku, quantity=qty, total_cents=price*qty),
                    "price, quantity, stored order, event and tenant separation",
                    "native+web+api", tenant=="alpha" and sku=="LAMP" and qty in (1,10))
    # Native invalid input and API validation are distinct: native keyboard cannot represent
    # JSON booleans/arrays, while backend callers can bypass client validation.
    for tenant in ACCOUNTS:
        for qty in ("", "0", "11", "99", "2147483648"):
            add("native-invalid-quantity", f"{tenant}: native rejects quantity {qty!r}",
                dict(tenant=tenant, quantity=qty), "no order generated", "native+web+api",
                tenant=="alpha" and qty=="11")
        for label,val in (("blank",""),("space-only","   "),("over-120","X"*121)):
            add("native-invalid-customer", f"{tenant}: native rejects {label} customer",
                dict(tenant=tenant, label=label, customer=val), "no order generated", "native+web+api",
                tenant=="beta" and label=="blank")
        for label,val in (("one-character","A"),("boundary-120","X"*120),("trim","  Ada Test  "),
                          ("internal-spaces","Ada   Test"),("punctuation","Ada-Test. Jr")):
            add("native-valid-customer", f"{tenant}: native accepts {label} customer",
                dict(tenant=tenant, label=label, customer=val), "customer normalization and persistence",
                "native+web+api", tenant=="beta" and label=="trim")
    # Cancellation policies, different valid fixtures to avoid dependence on earlier tests.
    for tenant in ACCOUNTS:
        for sku in PRODUCTS:
            for action in ("dismiss","confirm","repeat","web-to-native","api-to-native","unconfirmed-api"):
                add("lifecycle", f"{tenant} {sku}: {action} cancellation",
                    dict(tenant=tenant, sku=sku, action=action), "confirmation, side effects and audit",
                    "native+web+api", sku=="CABLE" and tenant=="alpha" and action in ("dismiss","web-to-native"))
    for tenant in ACCOUNTS:
        for role in ("manager","viewer"):
            for action in ("own-read","foreign-read","foreign-events","foreign-cancel","foreign-hidden","role-controls",
                           "logout","account-switch"):
                add("access", f"{tenant}-{role}: {action}",
                    dict(tenant=tenant, role=role, action=action), "identity, read/write boundary and UI leakage",
                    "native+web+api", tenant=="beta" and role=="viewer" and action in ("foreign-hidden","role-controls"))
    for tenant in ACCOUNTS:
        for label, field, value in (
            ("quantity-negative","quantity",-1),("quantity-zero","quantity",0),
            ("quantity-above-max","quantity",11),("quantity-fraction","quantity",1.5),
            ("quantity-string","quantity","2"),("quantity-boolean","quantity",True),
            ("quantity-null","quantity",None),("quantity-array","quantity",[2]),
            ("sku-unknown","sku","GHOST"),("sku-number","sku",42),("sku-null","sku",None),
            ("customer-null","customer",None),("customer-number","customer",42),
            ("missing-quantity","quantity",None),("missing-sku","sku",None),("missing-customer","customer",None),
            ("customer-empty","customer",""),("customer-space-only","customer","   "),
            ("customer-over-120","customer","X"*121),
            ("missing-key","key",None),("blank-key","key","   "),("oversize-key","key","K"*129)):
            add("api-invalid", f"{tenant}: direct API rejects {label}",
                dict(tenant=tenant, label=label, field=field, value=value), "server-side validation bypass",
                "api+native+web", tenant=="alpha" and label in ("quantity-boolean","missing-key"))
    for tenant in ACCOUNTS:
        for role in ("manager","viewer"):
            for action in ("replay","conflict-qty","conflict-sku","conflict-customer","cross-tenant-key","viewer-write"):
                if role=="viewer" and action!="viewer-write":continue
                if role=="manager" and action=="viewer-write":continue
                add("idempotency", f"{tenant}-{role}: {action}", dict(tenant=tenant, role=role, action=action),
                    "one actual order per key, event integrity or viewer rejection",
                    "api+native+web", tenant=="alpha" and action=="replay")
    for tenant in ACCOUNTS:
        for action in ("cancelled-no-control","shipped-read-only","viewer-cancel","missing-confirmation","false-confirmation"):
            # Alpha has a shipped seed; beta does not.
            if tenant=="beta" and action=="shipped-read-only":continue
            add("state-guards", f"{tenant}: {action}", dict(tenant=tenant, action=action),
                "status transitions and immutable audit", "native+web+api",
                tenant=="alpha" and action=="shipped-read-only")
    return rows

def validate(rows):
    assert 200<=len(rows)<=300, len(rows)
    assert len(set(r["id"] for r in rows))==len(rows)
    semantic=[(r["group"],json.dumps(r["parameters"],sort_keys=True)) for r in rows]
    assert len(set(semantic))==len(rows), "Duplicate logical scenario"
    assert all(r["risk"] and r["layers"] and r["title"] for r in rows)
    assert 8<=sum(r["smoke"] for r in rows)<=16
    expected={1,2,3,4,5,6,7,8,9,10}
    for tenant in ACCOUNTS:
        for sku in PRODUCTS:
            assert {r["parameters"]["quantity"] for r in rows if r["group"]=="valid-create" and
                r["parameters"]["tenant"]==tenant and r["parameters"]["sku"]==sku}==expected
    return rows

def main():
    import yaml
    p=argparse.ArgumentParser();p.add_argument("--write",action="store_true");args=p.parse_args()
    for prefix, folder in (("AS-RISK",ROOT/"appium-selenium"),("PW-RISK",ROOT/"playwright-mobile-walker")):
        rows=validate(catalogue(prefix));out=folder/"risk-manifest.json"
        data=json.dumps(rows,indent=2,ensure_ascii=False)+"\n"
        if args.write:
            out.write_text(data)
            if prefix=="PW-RISK":
                (folder/"flows"/"risk-matrix.yml").write_text(yaml.safe_dump({"version":1,"scenarios":rows},sort_keys=False))
        else:
            assert out.read_text()==data,"Manifest does not match generator"
            if prefix=="PW-RISK":
                assert yaml.safe_load((folder/"flows"/"risk-matrix.yml").read_text())=={"version":1,"scenarios":rows}
        from collections import Counter
        print(prefix,len(rows),"unique cases; CI",sum(r["smoke"] for r in rows),dict(Counter(r["group"] for r in rows)))
if __name__=="__main__":main()
