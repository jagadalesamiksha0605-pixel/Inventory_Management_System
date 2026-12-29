# 02 — Complete UI & Feature Explanation (every page)

All pages share the same shell: **Sidebar** (logo→Dashboard, grouped nav) + **Header** (plant selector, date range, notification bell, user) + content area. Data comes from `useStore().data` (the `/api/bootstrap` snapshot); every action goes through `runApi()` → API call → full refresh → toast.

Common UI elements everywhere: loading spinner while `loading`, error toast on failure (`apiError`), success/error toasts, empty states ("No records"), modals/forms for create/edit, confirm-before-destructive actions, search/sort in tables, `prefers-reduced-motion` respected, golden Inventory Management System theme, entrance animations on Dashboard, global click sparkles.

---

## 1. Dashboard (`/`)

**What:** The landing page — the plant's operational cockpit.

**Who uses it:** Plant Manager, Store Keeper, Purchase Officer — anyone wanting a daily overview.

**Displays:**
- **KPI row (5 cards):** Total Inventory Value, Raw Materials, Spare Parts, Finished Goods, Low Stock Items — animated `CountUp` numbers
- **Stat row (6 cards):** Pending PRs, Pending POs, Inward/GRNs, QC Pending, Production Orders, Dispatch Today — each with icon, trend, click-through where relevant
- **Panels (6):** Inventory by Category (donut), Stock Movement (chart), AI Insights (right-slide), Top 5 Materials by Value (table), Material Consumption vs Plan, Alerts & Notifications (right-slide)

**Behavior:** entrance choreography (dashIn 1s + alternating inLeft/inRight cards + panel cascade); logo re-click replays it. Cards have hover tilt + sheen + zoom-panel hover scale.

**APIs:** data from `/api/bootstrap` → `dashboard`, `aiOverview` slices. No direct calls from the page itself.

---

## 2. Material Master (`/materials`)

**What:** Central registry of everything the plant buys, stores, or makes.

**Displays/manages:**
- **Materials** — sku, name, category, UOM, min/max/reorder/safety stock, unit rate, preferred supplier, shelf life, status (Active/Inactive)
- **Categories** — Raw Material / Spare Part / Finished Good
- **Suppliers** — code, name, contact, payment terms, lead time, status
- **Quotations** — supplier quotes per material; supersede creates revision history + agreed-rate history
- **Material-Supplier links** — approved supplier matrix

**Actions:** full CRUD via `CrudPanel` + custom forms. Create material → POST `/api/materials`. Edit → PUT. Quotation supersede → POST `.../supersede`. Deactivate instead of delete (history preserved).

**Why it matters:** every downstream module (PR, PO, GRN, issue) references `material_id` — this is the root of the data model.

---

## 3. Procurement (`/procurement`) — biggest page (613 lines)

**What:** the buy-side workflow — from "we need material" to "PO sent to supplier".

**Sections:**
- **Purchase Requisitions (PRs)** — internal request: material, qty, needed-by, justification. Actions: Submit → Approve/Reject (multi-level via status), Cancel. On approve → `payments.reserve_for_pr` earmarks budget. Estimated cost shown via `/api/finance/pr-estimate`.
- **Purchase Orders (POs)** — created from approved PRs or directly (direct PO requires Plant Manager or active delegation — shown via `/api/admin/po-delegation` authority check). PO has supplier, items, prices, expected delivery date, status lifecycle: Draft → Pending Authorization → Open → Partially Received → Closed / Cancelled.
- **Quotations comparison** — view competing supplier quotes to pick best rate before PO.
- **PO Delegation admin** — Plant Manager can delegate direct-PO authority to another user for a date range.
- **Budget indicator** — custom approval modal shows green/red budget status (committed vs budget) — implemented earlier in this project.

**APIs:** `/api/prs`, `/api/prs/{no}/action`, `/api/pos`, `/api/pos/{no}/action`, `/api/quotations*`, `/api/admin/po-delegation*`, `/api/finance/*`.

**Stock effect:** none directly — PO only *promises* incoming stock (feeds analytics `incoming_stock`).

---

## 4. Inward & GRN (`/inward`)

**What:** receiving dock — goods arriving from suppliers.

**Flow on this page:**
1. **Gate Entry** — log vehicle/truck arrival (challan no, vehicle no, driver, PO reference)
2. **GRN (Goods Receipt Note)** — against an Open/Partially Received PO: enter received qty per PO line, challan, date, upload scanned document. System validates: PO receivable, challan not duplicated, material on PO, not over-received.
3. Stock posts to **QC_HOLD** bucket (not usable yet!) — `post_stock_movement(stock_bucket="QC_HOLD")`
4. PO `received_qty` updates → status Partially Received/Closed

**Displays:** gate entries list, GRNs with status (Pending QC/Accepted/Rejected), document links.

**APIs:** `/api/gate-entries`, `/api/grns`, `/api/grns/{no}/document` (multipart upload).

---

## 5. Quality Control (`/quality`)

**What:** QC inspector's workbench.

**Displays:** pending inspections — each GRN's received lines awaiting decision.

**Action:** open inspection → per line enter accepted/rejected qty + result → POST `/api/inspections/{no}/decide`.

**Backend effect (verified):**
- Accepted qty → movement QC_HOLD → **USABLE** (now issuable)
- Rejected qty → movement QC_HOLD → **REJECTED** bucket
- Partial acceptance supported; GRN status updated accordingly

**Why:** prevents uninspected material entering production — a core manufacturing control.

---

## 6. Warehouse (`/warehouse`)

**What:** storage management.

**Manages:**
- **Warehouses** per branch + **locations** (zones → racks → bins)
- **Stock Balances** — current on-hand per material/warehouse/zone/bucket (USABLE/QC_HOLD/REJECTED), reserved qty, available = on_hand − reserved
- **Stock Ledger** — full TXN-* audit trail of every movement
- **Transfers** — move stock between warehouses/branches (create → complete posts out/in movements)
- **Stock Reserve** — earmark qty for a reference
- **Audits** (see StockAudit page too) — physical count vs system, post adjustments

**APIs:** `/api/warehouses`, `/api/locations`, `/api/stock/balances`, `/api/stock/ledger`, `/api/stock/reserve`, `/api/stock/transfers*`, `/api/audits*`.

---

## 7. Material Issue (`/issue`)

**What:** issuing raw materials/spares to production or maintenance.

**Flow:**
1. **Issue Request** — production floor requests material (material, qty, purpose, needed date)
2. **Approve** — store keeper/manager approves (perm `issue.approve`) — may reserve stock
3. **Issue** — actual issue posted (perm `issue.write`) → `post_stock_movement(USABLE, qty_delta=-qty)` → stock decreases, TXN- ledger entry, feeds demand analytics
4. **Returns** — unused material returned → stock increases back

**Validations:** can't issue more than unreserved available; can't issue against unapproved request; UOM-aware qty display.

**APIs:** `/api/issue-requests*`, `/api/issues`, `/api/returns`.

---

## 8. Production (`/production`)

**What:** manufacturing execution.

**Manages:**
- **Production Orders** — what to produce, qty, dates, status
- **BOM consumption** — `POST /api/production-orders/{no}/consume` records component usage per BOM (issues components from stock)
- **Machines** registry
- **Maintenance Work Orders** — machine servicing schedule/repairs

**APIs:** `/api/production-orders*`, `/api/machines`, `/api/maintenance-orders`.

---

## 9. Finished Goods (`/finished`)

**What:** receiving produced goods into FG warehouse.

**Action:** create FG receipt against a production order → posts **FG-category stock increase** via `post_stock_movement` into FINISHED_GOODS zone. This stock is what dispatch/billing sells.

**API:** `/api/finished-goods/receipts`.

---

## 10. Dispatch (`/dispatch`)

**What:** shipping finished goods to customers.

**Flow:** create dispatch against invoice/customer → actions (pick/dispatch/deliver/cancel) → on dispatch, FG stock reserved/reduced; vehicle/gate-out documented. Status lifecycle tracked in `dispatches` table.

**API:** `/api/dispatches`, `/api/dispatches/{no}/action`.

---

## 11. Payments (`/payments`) — 476 lines, finance hub

**What:** the money side — budgets, supplier bills, payments, advances.

**Sections:**
- **Budget dashboard** — budget vs committed vs paid; custom PR-approval modal with green/red indicator (built earlier this project)
- **Budget increases** — request/approve top-ups
- **Supplier Invoices** — bills from suppliers matched to POs/GRNs; `po_billable` shows how much is billable (received qty × agreed rate)
- **Supplier Payments** — record advance or final payments; `apply-advance` applies advance to invoice
- **Rate suggestions** — `suggested_rate` from agreed-rate history powers PR/PO pricing
- **Payment alerts** — due/overdue warnings from `payment_alerts()`

**APIs:** all `/api/finance/*` (see file 07).

**Key business rule:** PR approval **reserves** budget → PO **converts** reservation to commitment → payment **reduces** paid. Cancel at any stage releases appropriately.

---

## 12. Stock Audit (`/audit`)

**What:** physical stock verification.

**Flow:** create audit (scope: warehouse/zone/materials) → enter counted quantities per line → complete → system compares counted vs `stock_balances` → `POST /api/audit-lines/{no}/adjust` posts variance adjustments to the ledger (surplus +, shortage −) with audit reference.

**Why:** cycle-counting control — catches shrinkage, misplacement, data entry errors.

**APIs:** `/api/audits`, `/api/audits/{no}/complete`, `/api/audit-lines`, `/api/audit-lines/{no}/adjust`.

---

## 13. Reports (`/reports`)

**What:** read-only analytical reports from `/api/reports/summary`:
- **Wastage** — rejected/scrapped material analysis
- **Stock ageing** — how long stock has been sitting
- **Branch comparison** — stock/demand across branches

---

## 14. AI Intelligence (`/ai`)

**What:** the demand-trend alert engine UI.

**Displays:** generated `ai_stock_alerts` — each with category (Sustained Demand Increase, Bulk Purchase Isolated, Incoming Covered, Lead-Time Risk, Seasonal, Branch Redistribution, Waste Prevention, Low Stock), triggering reason (plain-language explanation), risk level, recommendation, demand numbers. Buttons: run analysis (`POST /api/ai/analyze`), mark alerts actioned/dismissed.

**Important:** this is **rule-based pandas analytics**, NOT a trained ML model — see file 08.

---

## 15. Administration (`/admin`)

**What:** system configuration.
- **Users** — create/edit accounts, assign roles
- **Roles & Permissions** — RBAC matrix (e.g., `issue.write`, `issue.approve`, `production.write`, `*` for admin)
- **Branches** — add/edit plants
- **Settings** — app-wide key-values

**APIs:** `/api/admin/*`, `/api/branches`, `/api/auth/me`.

---

## Cross-cutting behaviors (every page)

| Feature | Implementation |
|---|---|
| Search | `SearchBar` + table filter |
| Sort | `DataTable` column sorting |
| Pagination | table slicing where lists are long |
| Validation | Pydantic backend (422) + required-field checks in forms + business rules (stock, duplicate challan) |
| Notifications | toast (3s) + bell notification panel |
| Confirm dialogs | destructive actions ask first |
| Loading | `loading` flag → spinner/disabled buttons |
| Errors | `apiError`/toast with backend `detail` message |
| Empty states | "No records found" |
| Animations | Dashboard entrances, hover tilt/zoom, bell swing, sparkles, count-up numbers |
| Responsive | `fluid` scale-to-fit canvas mode |
