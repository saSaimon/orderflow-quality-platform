"""Risk-based, explicitly identified Selenium scenario catalog.

The parameter rows are distinct business inputs, access transitions or state
conditions, not browser repeats or individual assertion counts.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from itertools import permutations
import json
from pathlib import Path

PRODUCTS = {
    "LAMP": ("Desk Lamp", 2500),
    "MUG": ("Travel Mug", 1500),
    "CABLE": ("USB Cable", 800),
}
TENANTS = ("alpha", "beta")
TOKENS = ("alpha-manager", "alpha-viewer", "beta-manager", "beta-viewer")
MANAGERS = ("alpha-manager", "beta-manager")

@dataclass(frozen=True)
class Case:
    id: str
    group: str
    actor: str
    inputs: dict
    expected: str
    risk: str

def row(group: str, slug: str, actor: str, inputs: dict, expected: str, risk: str) -> Case:
    return Case(f"SEL-{group}-{slug}", group, actor, inputs, expected, risk)

def short(actor): return actor.replace("alpha", "A").replace("beta", "B").replace("manager", "M").replace("viewer", "V")

# Exhaustive finite VALID quantity domain with every catalog price and both tenant
# manager identities. Different business inputs and persisted tenant/order totals.
PRICE = tuple(
    row("PRICE", f"{t[0].upper()}-{sku}-Q{qty:02}", f"{t}-manager",
        {"sku": sku, "quantity": qty, "tenant": t, "total_cents": price*qty},
        "UI creates exactly one processing order; product/qty/customer/tenant/total and created audit event reconcile",
        "Pricing, valid quantity domain, tenant ownership and write persistence")
    for t in TENANTS for sku, (_, price) in PRODUCTS.items() for qty in range(1, 11)
)

# Different customer-string equivalence classes and explicit supported UI boundaries.
# Every other case receives an isolated synthetic marker in the value.
CUSTOMER_SPEC = (
    ("ONE", "single", "X", "minimum length 1"),
    ("TWO", "literal", "Xz", "length immediately above minimum"),
    ("LEN119", "length", 119, "one below maxlength"),
    ("LEN120", "length", 120, "exact maxlength"),
    ("LEN121", "length", 121, "native maxlength truncates to 120"),
    ("LEADSPACE", "pattern", "   {m}", "trim leading spaces"),
    ("TRAILSPACE", "pattern", "{m}   ", "trim trailing spaces"),
    ("BOTHSPACE", "pattern", "   {m}   ", "trim surrounding spaces"),
    ("DOUBLESPACE", "pattern", "{m}  Sample  Name", "preserve internal double spaces"),
    ("HYPHEN", "pattern", "{m}-Test-Customer", "literal hyphens"),
    ("APOSTROPHE", "pattern", "{m} O'Connor", "apostrophe literal"),
    ("QUOTE", "pattern", '{m} "Quoted"', "double quotes literal"),
    ("COMMA", "pattern", "{m}, Example", "comma literal"),
    ("DECIMAL", "pattern", "{m} 1.25", "dot and numeric characters"),
    ("SLASH", "pattern", "{m}/A", "slash literal"),
    ("AMPERSAND", "pattern", "{m} A&B", "ampersand round-trip"),
    ("MARKUP", "pattern", "{m} <b>example</b>", "markup displayed as text, not active DOM"),
    ("PERCENT", "pattern", "{m} 100%", "percent literal"),
    ("UNDERSCORE", "pattern", "{m}_example", "underscore literal"),
    ("BRACKETS", "pattern", "{m} (A) [B]", "brackets literal"),
    ("PLUS", "pattern", "{m} A+B", "plus literal"),
    ("BANGLA", "pattern", "{m} গ্রাহক", "Bangla Unicode preservation"),
    ("JAPANESE", "pattern", "{m} 顧客", "CJK Unicode preservation"),
    ("ACCENT", "pattern", "{m} José Café", "accented Unicode preservation"),
    ("ARABIC", "pattern", "{m} عميل", "right-to-left Unicode preservation"),
)
CUSTOMER = tuple(
    row("CUSTOMER", slug, MANAGERS[i%2],
        {"mode": mode, "value": value, "constraint": description, "sku": tuple(PRODUCTS)[i%3]},
        "Only intended trim/length constraint applied; stored customer and rendered text match exactly",
        "Customer field boundary, encoding and safe rendering")
    for i,(slug,mode,value,description) in enumerate(CUSTOMER_SPEC)
)

# User-entered number values that are invalid after HTML number normalization.
INVALID_QTY_SPEC = (
    ("EMPTY", ""), ("ZERO","0"), ("NEGATIVE","-1"), ("ABOVE","12"),
    ("HIGH","99"), ("FRACTION","1.5"), ("BELOW","0.1"), ("ABOVE_FRACTION","10.1"),
    ("NEG_FRACTION","-2.5"), ("SCI_HIGH","1e2"), ("SCI_FRACTION","1e-2"),
    ("EXCESS","999999999999999"), ("SCI_OVERFLOW","1e309"), ("MIN_FRACTION","0.999"),
)
INVALID_QTY = tuple(
    row("QINVALID",slug,MANAGERS[i%2],{"quantity_input":value,"sku":tuple(PRODUCTS)[i%3]},
        "Validation error appears and no order is persisted for isolated customer",
        "Invalid quantity, numeric boundary or browser number conversion")
    for i,(slug,value) in enumerate(INVALID_QTY_SPEC)
)

# Missing/invalid customer combinations; input has maxlength=120, so >120
# is covered as a real browser truncation case above, not fake API-only UI input.
INVALID_FORM = tuple(
    row("FORM",slug,actor,{"quantity":qty,"customer":customer},
        "Service validation message replaces signed-in state; no new visible order created by this invalid form",
        "Required fields and compound validation")
    for slug,actor,qty,customer in (
        ("EMPTY-CUSTOMER","alpha-manager",1,""),
        ("SPACES-CUSTOMER","beta-manager",1,"   "),
        ("EMPTY-BOTH","alpha-manager","",""),
        ("ZERO-WHITESPACE","beta-manager",0,"     "),
    )
)

ROLE = tuple(
    row("ROLE",f"{short(actor)}-{status.upper()}",actor,{"state":status},
        "Own order visible; only manager + processing exposes cancel, only manager exposes create; event count unchanged",
        "Role and lifecycle action visibility")
    for actor in TOKENS for status in ("processing","cancelled","shipped")
    if status!="shipped" or actor.startswith("alpha")
)
FOREIGN = tuple(
    row("ISOLATE",f"{short(actor)}-{status.upper()}",actor,{"foreign_state":status},
        "Foreign ID/customer is absent in the UI; detail and events return 404",
        "Cross-tenant data isolation across lifecycle and roles")
    for actor in TOKENS for status in ("processing","cancelled","shipped")
    if status!="shipped" or actor.startswith("beta")
)
SWITCH = tuple(
    row("SWITCH",f"{short(a)}-TO-{short(b)}",a,{"next_actor":b},
        "Sign-out hides stale data; next account resets filters, role and tenant scope before independent read",
        "Ordered role/tenant transitions and stale session state")
    for a,b in permutations(TOKENS,2)
)
SESSION = tuple(
    row("SESSION",f"{short(a)}-RELOAD",a,{"action":"browser reload"},
        "Browser reload starts signed out; no prior order data or role controls shown; fresh sign-in reads persisted own order",
        "Session lifecycle and unauthorized stale DOM exposure")
    for a in TOKENS
)

# Search fixtures include a marker to isolate queries under parallel writes.
# Each row defines a unique query transformation or literal semantics.
SEARCH_SPEC = (
    ("CUSTOMER-EXACT", "exact", "Match Token"),
    ("CUSTOMER-PREFIX", "prefix", "prefix-target"),
    ("CUSTOMER-SUFFIX", "suffix", "_suffix-target"),
    ("CUSTOMER-INNER", "inner", "Alpha scope target"),
    ("CUSTOMER-UPPER", "upper", "mixed Case"),
    ("CUSTOMER-LOWER", "lower", "MiXeD Case"),
    ("CUSTOMER-TRIM", "trim", "trim-target"),
    ("CUSTOMER-SPACES", "pattern", "  multiple  space"),
    ("LITERAL-PERCENT", "literal", "100%"),
    ("LITERAL-UNDERSCORE", "literal", "item_42"),
    ("LITERAL-APOSTROPHE", "literal", "O'Brian"),
    ("LITERAL-QUOTES", "literal", 'Say "Hello"'),
    ("LITERAL-AMPERSAND", "literal", "A&B"),
    ("LITERAL-PLUS", "literal", "A+B"),
    ("LITERAL-HYPHEN", "literal", "A-B"),
    ("LITERAL-DOT", "literal", "1.25"),
    ("LITERAL-SLASH", "literal", "A/B"),
    ("LITERAL-MARKUP", "literal", "<test>"),
    ("UNICODE-BANGLA", "literal", "গ্রাহক"),
    ("UNICODE-JAPANESE", "literal", "商品"),
    ("UNICODE-ACCENT", "literal", "Café"),
    ("ID-EXACT", "id", ""),
    ("ID-CASE", "id_case", ""),
    ("ID-SUFFIX", "id_suffix", ""),
    ("MARKER-MULTIPLE", "multiple", "multi"),
    ("NO-MATCH", "missing", "missing"),
    ("LITERAL-SQL-LIKE", "literal", "' OR 1=1"),
)
SEARCH = tuple(
    row("SEARCH",slug,TOKENS[i%len(TOKENS)],{"mode":mode,"value":value,"fixture_sku":tuple(PRODUCTS)[i%3]},
        "Rendered result set exactly matches isolated literal search expectation and independent API result",
        "Search exact/partial/trim, literal symbols or Unicode and role visibility")
    for i,(slug,mode,value) in enumerate(SEARCH_SPEC)
)
PRODUCT_SEARCH = tuple(
    row("PRODUCTSEARCH",slug,actor,{"query":query,"sku":sku,"state":state},
        "Nonempty UI rows satisfy product/customer/id literal predicate, expected status, visible tenant ownership; fixture exists in independently traversed API pages",
        "Product-name matching and composed status filters")
    for slug,actor,query,sku,state in (
        ("DESK-PREFIX","alpha-viewer","Desk","LAMP","all"),
        ("LAMP-LOWER-SHIPPED","alpha-manager","desk lamp","LAMP","shipped"),
        ("LAMP-UPPER-PROCESSING","beta-viewer","LAMP","LAMP","processing"),
        ("MUG-EXACT","alpha-manager","Travel Mug","MUG","processing"),
        ("MUG-MIXED-CANCELLED","beta-manager","mUG","MUG","cancelled"),
        ("USB-PREFIX","beta-viewer","USB","CABLE","all"),
        ("CABLE-SUFFIX","alpha-viewer","Cable","CABLE","processing"),
        ("LAMP-TRIM","beta-manager","  Desk Lamp  ","LAMP","all"),
    )
)
SEARCH_LIMIT = tuple(
    row("SEARCHLIMIT",slug,actor,{"length":length,"padding":padding,"valid":valid},
        "Allowed trimmed length yields empty results; length above 200 shows explicit error and API rejects",
        "Maximum search length and normalization")
    for slug,actor,length,padding,valid in (
        ("AT200","alpha-manager",200,0,True),
        ("ABOVE201","beta-viewer",201,0,False),
        ("TRIMMED200","alpha-viewer",200,4,True),
    )
)
PAGINATION = tuple(
    row("PAGE",f"N{n:02}",TOKENS[i%len(TOKENS)],{"count":n},
        "All filtered rows appear once in newest-first order; previous/next button states and exact page label match count, both directions",
        "0/1/page-size boundaries, multi-page integrity")
    for i,n in enumerate((0,1,4,5,6,9,10,11,14,15,16))
)
PAGE_RESET = tuple(
    row("PAGERESET",slug,actor,{"processing":processing,"cancelled":cancelled,"status":status},
        "Changing status from page 2 resets to page 1, retains search and shows only matching rows and pagination count",
        "Composed status/search filters, page-reset and shrinking results")
    for slug,actor,processing,cancelled,status in (
        ("SIX-FOUR","alpha-manager",6,4,"cancelled"),
        ("FOUR-SIX","beta-viewer",4,6,"processing"),
        ("FIVE-FIVE","alpha-viewer",5,5,"cancelled"),
        ("ELEVEN-ONE","beta-manager",11,1,"cancelled"),
    )
)
CANCEL = tuple(
    row("CANCEL",f"{short(actor)}-{sku}-Q{qty:02}",actor,{"sku":sku,"quantity":qty},
        "Explicit confirm changes processing to cancelled; filtered UI status, API and exactly one cancellation event agree",
        "Cancellation lifecycle and persisted audit on both quantity boundaries / catalog types")
    for actor in MANAGERS for sku in PRODUCTS for qty in (1,10)
)
DISMISS = tuple(
    row("DISMISS",f"{short(actor)}-{sku}",actor,{"sku":sku},
        "Dismiss closes prompt; status remains processing, cancel still available, no event added even after reopen/dismiss",
        "Non-committing confirmation path")
    for actor in MANAGERS for sku in PRODUCTS
)
PENDING = tuple(
    row("PENDING",f"{short(actor)}-{transition.upper()}",actor,{"transition":transition},
        "Pending confirmation disappears on filter or logout; no accidental write and persisted order unchanged",
        "Interrupted pending action and session/filter safety")
    for actor in MANAGERS for transition in ("filter","logout")
)
CONFIRM_BAD = tuple(
    row("CONFIRM",slug,MANAGERS[i%2],{"body":body},
        "Real UI processing row unchanged after rejected malformed/negative raw confirmation; no cancel audit added",
        "Explicit server-side confirmation type validation")
    for i,(slug,body) in enumerate((
        ("FALSE",{"confirmed":False}),("MISSING",{}),("NULL",{"confirmed":None}),
        ("STRING",{"confirmed":"true"}),("INT1",{"confirmed":1}),("INT0",{"confirmed":0}),
        ("ARRAY",{"confirmed":[True]}),("OBJECT",{"confirmed":{"value":True}}),("EMPTY-STRING",{"confirmed":""})
    ))
)
REPEAT_CANCEL = tuple(
    row("CANCELRETRY",short(actor),actor,{"sku":"MUG"},
        "After browser confirmation, repeat HTTP cancellation rejects 409; cancelled UI row remains non-actionable and two events only",
        "Duplicate cancellation prevention after successful UI commit")
    for actor in MANAGERS
)
IDEMP_REPLAY = tuple(
    row("IDEMP",f"{short(actor)}-{sku}-REPLAY",actor,{"sku":sku,"kind":"same"},
        "Replay same tenant/key/payload returns same ID (201 then 200); UI exact one row, one created audit event",
        "Idempotent retry and persisted state for each product/tenant")
    for actor in MANAGERS for sku in PRODUCTS
)
IDEMP_CONFLICT = tuple(
    row("IDEMPCONFLICT",f"{short(actor)}-{field.upper()}",actor,{"field":field},
        "Reuse key with changed payload yields HTTP 409; original order and UI remain unchanged, exactly one row/event",
        "Request idempotency payload conflict per changed business field")
    for actor in MANAGERS for field in ("sku","quantity","customer")
)
IDEMP_EXTRA = tuple(
    row("IDEMPX",slug,actor,{"kind":kind},expected,risk)
    for slug,actor,kind,expected,risk in (
        ("TRIM-KEY","alpha-manager","key_trim","Whitespace-normalized key replay returns same ID; one UI row and event","Idempotency key normalization"),
        ("TRIM-CUSTOMER","beta-manager","customer_trim","Trimmed customer spelling replays same payload; one UI row and event","Payload normalization and replay"),
        ("CROSS-TENANT","alpha-manager","tenant","Same key allowed per tenant; IDs differ, each UI session sees only own row","Tenant-scoped idempotency namespace"),
        ("CONCURRENT-A","alpha-manager","concurrent","Two concurrent identical API requests return 200 and 201 for same ID; one UI row/event","Atomic concurrent retry"),
        ("CONCURRENT-B","beta-manager","concurrent","Two concurrent identical API requests return 200 and 201 for same ID; one UI row/event","Atomic concurrent retry across tenant"),
        ("UI-FRESH-A","alpha-manager","fresh","Two intentional browser creates with identical payload produce distinct IDs, one event each; UI finds both","Independent submissions receive distinct keys"),
        ("UI-FRESH-B","beta-manager","fresh","Two intentional browser creates with identical payload produce distinct IDs, one event each; UI finds both","Independent submissions under second tenant"),
    )
)
GROUPS = {
    "Price/domain":PRICE, "Customer field":CUSTOMER, "Invalid quantities":INVALID_QTY,
    "Required-field forms":INVALID_FORM, "Role/state":ROLE, "Foreign scope":FOREIGN,
    "Account switch":SWITCH, "Session reload":SESSION, "Search/literals":SEARCH,
    "Product/status search":PRODUCT_SEARCH, "Search length":SEARCH_LIMIT, "Pagination":PAGINATION,
    "Pagination/filter reset":PAGE_RESET, "Cancel confirm":CANCEL, "Cancel dismiss":DISMISS,
    "Pending cancellation":PENDING, "Malformed confirmation":CONFIRM_BAD, "Repeat cancel":REPEAT_CANCEL,
    "Idempotent replay":IDEMP_REPLAY, "Idempotency conflict":IDEMP_CONFLICT,
    "Idempotency/state extras":IDEMP_EXTRA,
}
ALL_CASES = tuple(case for cases in GROUPS.values() for case in cases)
assert len({c.id for c in ALL_CASES}) == len(ALL_CASES), "Duplicate case IDs"

if __name__ == "__main__":
    out={"unique_logical_cases":len(ALL_CASES), "scope":"expanded browser-visible synthetic scenarios, no browser multiplier",
         "category_counts":{k:len(v) for k,v in GROUPS.items()}, "cases":[asdict(c) for c in ALL_CASES]}
    dest=Path(__file__).with_name("case-inventory.json")
    dest.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"count":out["unique_logical_cases"],"categories":out["category_counts"]},indent=2))
