"""Comprehensive RBAC verification probe against the live backend.

Read-only w.r.t. business data: write endpoints are probed with empty/invalid
payloads or nonexistent IDs so permission gates (403) are distinguished from
handler-level validation (400/404/422) without creating records.
"""
import json
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000"


def req(method, path, tok=None, body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    if tok:
        r.add_header("Authorization", f"Bearer {tok}")
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return f"ERR:{e}"


def login(email):
    r = urllib.request.Request(
        BASE + "/api/auth/login", method="POST",
        data=json.dumps({"email": email, "password": "inventory123"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    return json.loads(urllib.request.urlopen(r, timeout=30).read())


USERS = {
    "PlantMgr": "samiksha.jagdale@inventory.example",
    "BranchMgr": "arjun.rao@inventory.example",
    "StoreKeep": "dev.patel@inventory.example",
    "QCInsp": "mira.nair@inventory.example",
    "Finance": "nisha.kapoor@inventory.example",
    "Procure": "kabir.shah@inventory.example",
}

# (label, method, path, body)  -- 403 means permission denied; anything else = passed gate
GETS = [
    ("Dashboard",        "GET", "/api/dashboard"),
    ("Material Master",  "GET", "/api/materials"),
    ("Categories",       "GET", "/api/categories"),
    ("Suppliers",        "GET", "/api/suppliers"),
    ("Quotations",       "GET", "/api/quotations"),
    ("Mat-Suppliers",    "GET", "/api/material-suppliers"),
    ("PRs",              "GET", "/api/prs"),
    ("POs",              "GET", "/api/pos"),
    ("PO Delegation",    "GET", "/api/admin/po-delegation"),
    ("Gate Entries",     "GET", "/api/gate-entries"),
    ("GRNs",             "GET", "/api/grns"),
    ("Inspections/QC",   "GET", "/api/inspections"),
    ("Warehouses",       "GET", "/api/warehouses"),
    ("Locations",        "GET", "/api/locations"),
    ("Stock Balances",   "GET", "/api/stock/balances"),
    ("Stock Ledger",     "GET", "/api/stock/ledger"),
    ("Stock Transfers",  "GET", "/api/stock/transfers"),
    ("Issue Requests",   "GET", "/api/issue-requests"),
    ("Issues",           "GET", "/api/issues"),
    ("Returns",          "GET", "/api/returns"),
    ("Prod Orders",      "GET", "/api/production-orders"),
    ("Machines",         "GET", "/api/machines"),
    ("Maint Orders",     "GET", "/api/maintenance-orders"),
    ("Finished Goods",   "GET", "/api/finished-goods"),
    ("Customers",        "GET", "/api/customers"),
    ("Billing Invoices", "GET", "/api/billing/invoices"),
    ("Dispatches",       "GET", "/api/dispatches"),
    ("Finance Summary",  "GET", "/api/finance/summary"),
    ("Budgets",          "GET", "/api/finance/budgets"),
    ("Budget Increases", "GET", "/api/finance/budget-increases"),
    ("Finance Rates",    "GET", "/api/finance/rates"),
    ("Expenditure",      "GET", "/api/finance/expenditure"),
    ("Reservations",     "GET", "/api/finance/reservations"),
    ("Supp Invoices",    "GET", "/api/finance/supplier-invoices"),
    ("Supp Payments",    "GET", "/api/finance/supplier-payments"),
    ("Finance Settings", "GET", "/api/finance/settings"),
    ("Stock Audits",     "GET", "/api/audits"),
    ("Reports Summary",  "GET", "/api/reports/summary"),
    ("AI Alerts",        "GET", "/api/ai/alerts"),
    ("AI Overview",      "GET", "/api/ai/overview"),
    ("Admin Users",      "GET", "/api/admin/users"),
    ("Admin Roles",      "GET", "/api/admin/roles"),
    ("Branches",         "GET", "/api/branches"),
    ("Admin Settings",   "GET", "/api/admin/settings"),
]

WRITES = [
    ("Mat Create",        "POST", "/api/materials", {}),
    ("Mat Edit",          "PUT",  "/api/materials/NOPE", {}),
    ("Cat Create",        "POST", "/api/categories", {}),
    ("Cat Edit",          "PUT",  "/api/categories/NOPE", {}),
    ("Cat Delete",        "DELETE","/api/categories/NOPE", None),
    ("Supp Create",       "POST", "/api/suppliers", {}),
    ("Supp Edit",         "PUT",  "/api/suppliers/NOPE", {}),
    ("Quot Create",       "POST", "/api/quotations", {}),
    ("Quot Edit",         "PUT",  "/api/quotations/NOPE", {}),
    ("Quot Supersede",    "POST", "/api/quotations/NOPE/supersede", {}),
    ("MatSupp Create",    "POST", "/api/material-suppliers", {}),
    ("PR Create",         "POST", "/api/prs", {}),
    ("PR Action",         "POST", "/api/prs/NOPE/action", {"action": "approve"}),
    ("PO Create",         "POST", "/api/pos", {}),
    ("PO Action",         "POST", "/api/pos/NOPE/action", {"action": "authorize"}),
    ("Delegation Set",    "POST", "/api/admin/po-delegation", {"delegate_email": "x@x.com", "valid_from": "2026-01-01", "valid_to": "2026-12-31"}),
    ("Delegation Revoke", "POST", "/api/admin/po-delegation/revoke", {}),
    ("GateEntry Create",  "POST", "/api/gate-entries", {}),
    ("GRN FromPO",        "POST", "/api/grns/from-po", {"po_no": "NOPE", "items": []}),
    ("GRN Legacy",        "POST", "/api/grns", {}),
    ("QC Decide",         "POST", "/api/inspections/NOPE/decide", {"decision": "Accepted"}),
    ("IssueReq Create",   "POST", "/api/issue-requests", {}),
    ("IssueReq Approve",  "POST", "/api/issue-requests/NOPE/approve", {}),
    ("Issue Create",      "POST", "/api/issues", {}),
    ("Return Create",     "POST", "/api/returns", {}),
    ("ProdOrder Create",  "POST", "/api/production-orders", {}),
    ("ProdOrder Consume", "POST", "/api/production-orders/NOPE/consume", {}),
    ("FG Receipt",        "POST", "/api/finished-goods/receipts", {}),
    ("Machine Create",    "POST", "/api/machines", {}),
    ("MaintOrder Create", "POST", "/api/maintenance-orders", {}),
    ("Warehouse Create",  "POST", "/api/warehouses", {}),
    ("Location Create",   "POST", "/api/locations", {}),
    ("Stock Reserve",     "POST", "/api/stock/reserve", {}),
    ("Transfer Create",   "POST", "/api/stock/transfers", {}),
    ("Transfer Complete", "POST", "/api/stock/transfers/NOPE/complete", {}),
    ("Audit Create",      "POST", "/api/audits", {}),
    ("Audit Complete",    "POST", "/api/audits/NOPE/complete", {}),
    ("AuditLine Add",     "POST", "/api/audit-lines", {}),
    ("AuditLine Adjust",  "POST", "/api/audit-lines/NOPE/adjust", {}),
    ("Invoice Create",    "POST", "/api/billing/invoices", {}),
    ("Invoice Cancel",    "POST", "/api/billing/invoices/NOPE/cancel", {}),
    ("Billing Sync",      "POST", "/api/billing/external-sync", []),
    ("Dispatch Create",   "POST", "/api/dispatches", {}),
    ("Dispatch Action",   "POST", "/api/dispatches/NOPE/action", {"action": "approve"}),
    ("Budget Upsert",     "POST", "/api/finance/budgets", {}),
    ("Budget Increase",   "POST", "/api/finance/budgets/increase", {}),
    ("SuppInv Create",    "POST", "/api/finance/supplier-invoices", {}),
    ("SuppInv Cancel",    "POST", "/api/finance/supplier-invoices/NOPE/cancel", {}),
    ("SuppPay Create",    "POST", "/api/finance/supplier-payments", {}),
    ("SuppPay Reverse",   "POST", "/api/finance/supplier-payments/NOPE/reverse", {}),
    ("Apply Advance",     "POST", "/api/finance/supplier-invoices/NOPE/apply-advance", {}),
    ("Finance Settings",  "POST", "/api/finance/settings", {}),
    ("AI Analyze",        "POST", "/api/ai/analyze", {}),
    ("AI Alert Status",   "POST", "/api/ai/alerts/NOPE/status", {"status": "Acknowledged"}),
    ("User Create",       "POST", "/api/admin/users", {}),
    ("User Edit",         "PUT",  "/api/admin/users/NOPE", {}),
    ("Role Create",       "POST", "/api/admin/roles", {}),
    ("Branch Create",     "POST", "/api/branches", {}),
    ("Branch Edit",       "PUT",  "/api/branches/NOPE", {}),
    ("Settings Update",   "PUT",  "/api/admin/settings", {}),
]

BRANCH_PROBES = [
    ("Bootstrap?branch=PLT-01", "GET", "/api/bootstrap?branch=PLT-01"),
    ("Bootstrap?branch=PLT-02", "GET", "/api/bootstrap?branch=PLT-02"),
    ("Bootstrap?branch=PLT-03", "GET", "/api/bootstrap?branch=PLT-03"),
    ("GRNs?branch=PLT-01",      "GET", "/api/grns?branch=PLT-01"),
    ("GRNs?branch=PLT-02",      "GET", "/api/grns?branch=PLT-02"),
    ("Materials?branch=PLT-03", "GET", "/api/materials?branch=PLT-03"),
]


def mark(code):
    if code == 403:
        return "DENY"
    if code == 401:
        return "NOAUTH"
    if isinstance(code, int) and code < 500:
        return "OK"   # passed permission gate (400/404/422 = reached handler)
    return f"ERR{code}"


def main():
    tokens = {}
    for role, email in USERS.items():
        body = login(email)
        tokens[role] = body["access_token"]
        print(f"# login {role}: {email} -> roles={body['user']['roles']} branch={body['user'].get('branch_access')}")

    for role, tok in tokens.items():
        print(f"\n===== {role} =====")
        print("-- READ --")
        for label, method, path in GETS:
            print(f"{label:18} {mark(req(method, path, tok)):6} {req(method, path, tok)}")
        print("-- WRITE --")
        for label, method, path, body in WRITES:
            print(f"{label:20} {mark(req(method, path, tok, body)):6} {req(method, path, tok, body)}")
        print("-- BRANCH --")
        for label, method, path in BRANCH_PROBES:
            print(f"{label:26} {mark(req(method, path, tok)):6} {req(method, path, tok)}")


if __name__ == "__main__":
    main()
