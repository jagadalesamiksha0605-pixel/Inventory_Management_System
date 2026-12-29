# 07 — Complete API Documentation

Base URL: `http://127.0.0.1:8000` (dev; Vite proxies `/api/*` from :5173). All endpoints return JSON. Auth: `Authorization: Bearer <JWT>` (stored in `localStorage["rios:token"]` by `api.js`).

**Conventions:**
- `GET` = read, `POST` = create/action, `PUT` = update, `DELETE` = delete
- Errors: `{"detail": "message"}` with 400/401/403/404/422
- Most list endpoints accept `?branch=PLT-01` to scope to a branch
- Codes are human-readable: PR-, PO-, GRN-, GE-, INSP-/QC-, TXN-, RES-, ALT-, INV-, DSP- etc.

## Auth & admin (`routers/auth.py`)

| Method | Endpoint | Purpose | Body/Params | Frontend caller |
|---|---|---|---|---|
| POST | `/api/auth/login` | Existing credential-based login → JWT | `{email, password}` | External clients |
| POST | `/api/auth/demo-session` | Local Plant Manager demo session; requires `PORTFOLIO_DEMO_ENABLED=true` and a loopback client | `{}` | Store startup |
| GET | `/api/auth/me` | Current user + permissions | — | Header/user menu |
| GET | `/api/admin/users` | List users | — | Administration |
| POST | `/api/admin/users` | Create user | user fields | Administration |
| PUT | `/api/admin/users/{user_code}` | Update user | user fields | Administration |
| GET | `/api/admin/roles` | List roles+permissions | — | Administration |
| POST | `/api/admin/roles` | Create role | role fields | Administration |
| GET | `/api/branches` | List branches | — | Header plant selector |
| POST | `/api/branches` | Create branch | branch fields | Administration |
| PUT | `/api/branches/{branch_code}` | Update branch | branch fields | Administration |
| GET | `/api/admin/settings` | App settings | — | Administration |
| PUT | `/api/admin/settings` | Update settings | key-values | Administration |

**Login example:**
```http
POST /api/auth/login
{"email":"manager@example.com","password":"..."}
→ 200 {"token":"eyJ...","user":{...}}
```

## Master data (`routers/master.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/categories` | List/create material categories |
| PUT/DELETE | `/api/categories/{code}` | Update/delete category |
| GET/POST | `/api/materials` | List/create materials (sku, name, category, min/max/reorder/safety stock, UOM, preferred supplier) |
| PUT | `/api/materials/{sku}` | Update material |
| GET/POST | `/api/suppliers` | List/create suppliers |
| PUT | `/api/suppliers/{supplier_code}` | Update supplier |
| GET/POST | `/api/quotations` | List/create supplier quotations |
| PUT | `/api/quotations/{quotation_no}` | Update quotation |
| POST | `/api/quotations/{quotation_no}/supersede` | Replace quotation → writes `quotation_revisions` + `agreed_rate_history` |
| GET | `/api/quotations/{quotation_no}/history` | Revision history |
| GET/POST | `/api/material-suppliers` | Approved supplier list per material |
| PUT | `/api/material-suppliers/{id}` | Update link |
| GET | `/api/agreed-rate-history` | Historical agreed rates (feeds suggested_rate) |

## Procurement (`routers/procurement.py`)

| Method | Endpoint | Purpose | Notes |
|---|---|---|---|
| GET/POST | `/api/prs` | List/create purchase requisitions | POST estimates amount via `payments.estimate_pr_amount`, reserves budget via `reserve_for_pr` |
| POST | `/api/prs/{pr_no}/action` | `{action: submit/approve/reject/cancel}` | approve → budget reservation confirmed |
| GET/POST | `/api/pos` | List/create POs | POST requires Plant Manager or active PO delegation (`direct_po_authority`); converts PR reservation |
| POST | `/api/pos/{po_no}/action` | `{action: send/close/cancel/...}` | cancel → `release_for_po_cancel` |
| GET/POST | `/api/admin/po-delegation` | List/create delegations | admin |
| POST | `/api/admin/po-delegation/revoke` | Revoke delegation | admin |

**PO create body example:**
```json
{"po_no":"PO-0042","supplier_id":3,"branch_id":1,"expected_delivery_date":"2026-01-10",
 "items":[{"material_id":7,"ordered_qty":500,"unit_price":42.5}]}
```

## Inward / receiving (`routers/inward.py`)

| Method | Endpoint | Purpose | Stock effect |
|---|---|---|---|
| GET/POST | `/api/gate-entries` | Vehicle gate check-in for incoming trucks | none (logistics record) |
| GET/POST | `/api/grns` | List/create Goods Receipt Notes | **QC_HOLD** stock posted; PO received_qty updated; PO→Partially Received/Closed |
| POST | `/api/grns/{grn_no}/document` | Upload scanned GRN doc (multipart) | file → `uploads/` |
| GET | `/api/inspections` | QC inspection queue | — |
| POST | `/api/inspections/{inspection_no}/decide` | `{accepted_qty, rejected_qty, result}` | **moves stock QC_HOLD→USABLE (accepted) or →REJECTED**; updates GRN status |

**GRN flow (verified in `inward.py`):**
1. Validate PO exists, not Draft/Cancelled/Closed; challan not already used (duplicate check)
2. Validate each material is on the PO and not already fully received
3. Create GRN (status `Pending QC`) + items
4. `post_stock_movement(..., stock_bucket="QC_HOLD")` — stock enters QC hold, NOT usable
5. Update PO `received_qty`, status → `Partially Received` or `Closed`

**QC decide flow:** for each line, post movement out of QC_HOLD and into USABLE (accepted qty) and/or REJECTED (rejected qty). Partial acceptance supported → GRN status `Accepted`/`Rejected`/`Pending QC` accordingly.

## Warehouse (`routers/warehouse.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/warehouses` | List/create warehouses |
| GET/POST | `/api/locations` | List/create zones+racks+bins |
| GET | `/api/stock/balances` | Current stock per material/warehouse/zone/bucket |
| GET | `/api/stock/ledger` | Full movement history (TXN-*) |
| POST | `/api/stock/reserve` | Reserve usable stock (RES-*) |
| GET/POST | `/api/stock/transfers` | List/create inter-branch/warehouse transfers |
| POST | `/api/stock/transfers/{transfer_no}/complete` | Execute transfer (out from source, into dest) |
| GET/POST | `/api/audits` | Physical stock audits |
| POST | `/api/audits/{audit_no}/complete` | Finish audit |
| POST | `/api/audit-lines` | Enter counted qty per line |
| POST | `/api/audit-lines/{line_no}/adjust` | Post variance adjustment to ledger |

## Operations (`routers/operations.py`)

| Method | Endpoint | Purpose | Stock effect |
|---|---|---|---|
| GET/POST | `/api/issue-requests` | Request material issue to production | — |
| POST | `/api/issue-requests/{request_no}/approve` | Approve (perm `issue.approve`) | may reserve stock |
| GET/POST | `/api/issues` | Actual material issues (perm `issue.write`) | **USABLE stock decreases** via `post_stock_movement` |
| GET/POST | `/api/returns` | Material returns from production | **USABLE stock increases** |
| GET/POST | `/api/production-orders` | Production orders (perm `production.write`) | — |
| POST | `/api/production-orders/{order_no}/consume` | Record component consumption | issues components per BOM |
| GET/POST | `/api/finished-goods/receipts` | FG receipt against production order | **FG stock increases** |
| GET/POST | `/api/machines` | Machine registry | — |
| GET/POST | `/api/maintenance-orders` | Maintenance work orders | — |

## Commercial / billing / dispatch (`routers/commercial.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/customers` | Customer list |
| GET/POST | `/api/billing/invoices` | Customer invoices |
| POST | `/api/billing/invoices/{invoice_no}/cancel` | Cancel invoice (excluded from demand analytics) |
| POST | `/api/billing/external-sync` | Import billing transactions from external system |
| GET/POST | `/api/dispatches` | Dispatch orders to customers |
| POST | `/api/dispatches/{dispatch_no}/action` | `{action: dispatch/deliver/cancel...}` — gate-out, may reserve/reduce FG stock |

## Finance (`routers/finance.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/finance/summary` | KPIs: budget, committed, paid, cash, outstanding, advances |
| GET | `/api/finance/pr-estimate` | Estimated cost of a PR |
| GET | `/api/finance/rates` | Suggested/agreed rates per material |
| GET | `/api/finance/po-billable` | Billable amounts per PO |
| GET/POST | `/api/finance/budgets` | List/create budgets |
| POST | `/api/finance/budgets/increase` | Request budget increase |
| GET | `/api/finance/budget-increases` | List increases |
| GET | `/api/finance/expenditure` | Spend breakdown |
| GET | `/api/finance/reservations` | Budget reservations |
| GET/POST | `/api/finance/supplier-invoices` | Supplier bills |
| POST | `/api/finance/supplier-invoices/{invoice_no}/cancel` | Cancel bill |
| GET/POST | `/api/finance/supplier-payments` | Record payments (advance/final) |
| POST | `/api/finance/supplier-invoices/{invoice_no}/apply-advance` | Apply advance to invoice |
| GET/POST | `/api/finance/settings` | Finance settings (payment terms, advance % etc.) |

## Analytics & reports (`routers/analytics_routes.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/dashboard` | Aggregated dashboard payload (KPIs, charts, alerts) |
| POST | `/api/ai/analyze` | **Run the 12-stage demand pipeline** → writes `ai_stock_alerts` |
| GET | `/api/ai/alerts` | List generated alerts |
| POST | `/api/ai/alerts/{alert_code}/status` | Mark alert Actioned/Resolved/Dismissed |
| GET | `/api/ai/overview` | Alerts + demand summary + low-stock + excess for AI page |
| GET | `/api/reports/summary` | Wastage, ageing, branch comparison reports |

## Meta

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET | `/api/bootstrap?branch=` | **The master snapshot** — ~35 collections powering the entire UI |

## HTTP methods explained with Inventory Management System examples

- **GET** `/api/materials` — safe read, no side effects, cacheable
- **POST** `/api/grns` — creates a resource (non-idempotent — calling twice makes two GRNs; code guards via challan-duplicate check)
- **PUT** `/api/materials/{sku}` — full update of existing resource
- **DELETE** `/api/categories/{code}` — removes resource (only where implemented; many entities use status="Inactive" instead of hard delete — softer, preserves history)
- **POST action endpoints** (`/prs/{pr_no}/action`, `/inspections/{no}/decide`, `/dispatches/{no}/action`) — RPC-style commands for state transitions, since a state change isn't a pure CRUD op

## Request-response lifecycle (concrete)

```
Browser: apiPost("/api/issues", {material_id:5, qty:100, issue_date:"..."})
  → fetch POST /api/issues  (Authorization: Bearer eyJ...)
Vite proxy → FastAPI :8000
  → operations.create_issue()
      Depends(get_db) opens Session; Depends(require_permission("issue.write")) resolves User
      Pydantic MaterialIssueIn validates body → 422 if bad
      business checks (stock availability, request approved?)
      post_stock_movement(..., qty_delta=-100, reference_type="ISSUE", reference_id=issue_no)
        → locks stock_balances row, checks unreserved, updates on_hand, inserts TXN- ledger row
      db.add(MaterialIssue); db.commit()
  → returns serialized issue dict
Browser: runApi → refresh() → GET /api/bootstrap → new whstock/ledger → UI updates → toast "Issue created"
```
