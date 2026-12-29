# 03 — Manufacturing Business Workflow (as actually implemented)

Inventory Management System models the real procurement-to-cash loop of a manufacturer. Below is the end-to-end flow **as verified in code** — noting where stages are manual vs automatic.

## The complete chain

```
NEED IDENTIFIED
   │  (manual — planner sees low stock / demand alert / production requirement)
   ▼
PURCHASE REQUISITION (PR)          procurement.py  ·  PurchaseRequisition(+Items)
   │  create → submit → approve/reject
   │  approve → budget RESERVED (payments.reserve_for_pr)
   ▼
SUPPLIER SELECTION & QUOTATION     master.py  ·  SupplierQuotation / AgreedRateHistory
   │  compare quotes → pick rate → agreed_rate_history updated on supersede
   ▼
PURCHASE ORDER (PO)                procurement.py  ·  PurchaseOrder(+Items)
   │  requires Plant Manager OR active PO delegation (delegation.py)
   │  PO creation → budget reservation CONVERTED to commitment
   │  PO sent to supplier → status Open, expected_delivery_date set
   ▼
GATE ENTRY                         inward.py  ·  GateEntry
   │  truck arrives → challan no, vehicle, driver logged
   ▼
GOODS RECEIPT NOTE (GRN)           inward.py  ·  GoodsReceipt(+Items)
   │  receive against PO → validates PO open, challan unique, not over-received
   │  stock posts to QC_HOLD bucket  ◄── NOT usable yet
   │  PO received_qty updated → Partially Received / Closed
   ▼
QUALITY INSPECTION                 inward.py  ·  QualityInspection(+Items)
   │  inspector decides per line: accepted / rejected / partial
   │  accepted → QC_HOLD → USABLE   (now issuable)
   │  rejected → QC_HOLD → REJECTED (quarantine/scrap)
   ▼
USABLE STOCK                       inventory.py  ·  StockBalance(USABLE) + StockLedger
   │  available = on_hand − reserved
   ▼
RESERVATION (optional)             warehouse.py  ·  StockReservation
   │  earmark stock for production order / dispatch
   ▼
MATERIAL ISSUE REQUEST → APPROVE → ISSUE   operations.py
   │  production floor requests → approve (perm issue.approve) → issue (perm issue.write)
   │  post_stock_movement(USABLE, −qty) → TXN- ledger entry
   │  issues feed demand analytics
   ▼
PRODUCTION ORDER + BOM CONSUMPTION operations.py  ·  ProductionOrder / Bom / ProductionConsumption
   │  consume components per BOM → more stock issues
   ▼
FINISHED GOODS RECEIPT             operations.py  ·  FinishedGoodsReceipt
   │  produced qty → FG-category stock increase (FINISHED_GOODS zone)
   ▼
CUSTOMER INVOICE + DISPATCH        commercial.py  ·  Invoice / BillingTransaction / Dispatch
   │  invoice lines create billing_transactions (SALE) — demand signal
   │  dispatch ships FG → stock out; returns/cancellations adjust
   ▼
SUPPLIER INVOICE + PAYMENT         finance.py + payments.py
   │  supplier bill matched to PO/GRN → payment (advance/final) → budget paid
   ▼
ALERTS & ANALYSIS (parallel)       analytics/  ·  ai_stock_alerts
   │  12-stage pipeline watches demand vs stock vs incoming vs lead time
```

## Stage-by-stage: why, who, what happens

### 1. Purchase Requisition
- **Why:** someone (store keeper/planner) spots a shortage or upcoming need — can't just buy; needs approval + budget check first.
- **Who:** Store Keeper / Planner creates; Manager approves.
- **Data:** material, qty, needed-by date, justification.
- **After approval:** `reserve_for_pr` creates a `budget_reservations` row earmarking funds. PR feeds `estimate_pr_amount`.
- **If rejected/cancelled:** reservation released.

### 2. Supplier selection & quotation
- **Why:** compare prices/terms before committing.
- **Data:** `supplier_quotations` per material; on supersede, old quote → `quotation_revisions`, new agreed rate → `agreed_rate_history`.
- **Feeds:** `payments.suggested_rate()` → PO line prices.

### 3. Purchase Order
- **Why:** the legal/financial commitment to buy.
- **Who:** **only Plant Manager or an active delegate** (`direct_po_authority`) — this is a deliberate control so POs can't be raised casually.
- **On create:** reservation → commitment (`convert_reservation`); PO status Open with `expected_delivery_date`.
- **This PO is what analytics counts as `incoming_stock`.**

### 4. Gate Entry
- **Why:** security/logistics — record what physically arrived before unloading.
- **Data:** challan no, vehicle, driver, PO ref, arrival time.

### 5. GRN (Goods Receipt Note)
- **Why:** the official "we received X qty of Y" document — triggers stock-in and PO progress.
- **Controls (verified):** PO must be receivable; challan can't be reused (duplicate GRN blocked); can't receive more than ordered; material must be on the PO.
- **Stock effect:** +qty into **QC_HOLD** — deliberately NOT usable until inspected.
- **PO effect:** `received_qty` accumulates → Partially Received → Closed when complete.

### 6. Quality Inspection
- **Why:** accept/reject incoming material — core manufacturing quality gate.
- **Per line:** accepted_qty + rejected_qty.
- **Stock effect:** QC_HOLD → USABLE (accepted) / QC_HOLD → REJECTED.
- **Partial receipts & partial acceptance** both supported.

### 7. Material Issue
- **Why:** production needs components — draw from usable stock.
- **Flow:** Issue Request → approve → Issue. Issue posts −qty from USABLE with TXN- ledger entry.
- **Control:** `available = on_hand − reserved` — can't touch reserved stock.
- **Returns:** unused material → +qty back to USABLE.

### 8. Production & FG Receipt
- **Why:** convert raw materials into saleable finished goods.
- **BOM consumption** issues components; **FG receipt** adds finished product to FG stock.

### 9. Dispatch & Billing
- **Why:** ship to customer and invoice them.
- **Billing transactions** record sales — these become the **demand signal** for the analytics engine (returns/cancellations net out).

### 10. Supplier Invoice & Payment
- **Why:** pay suppliers, track budget consumption.
- **`po_billable`** computes billable = received qty × agreed rate; advances can be applied to invoices.

## Concrete example — steel coils (as requested)

1. **Need:** Plant needs 500kg steel coils. Store keeper sees coil stock below reorder → creates **PR-0012** for 500kg.
2. **Approve:** Manager approves → ₹budget reserved.
3. **Quote:** Two suppliers quote — Supplier A ₹42/kg, Supplier B ₹45/kg → A's rate goes to `agreed_rate_history`.
4. **PO:** Plant Manager creates **PO-0042** (500kg @ ₹42 = ₹21,000) → reservation converts to commitment; expected delivery Jan 10.
5. **Arrival:** Truck reaches gate → **GE-0007** logged (challan CH-889).
6. **GRN:** Store keeper creates **GRN-0015** receiving 480kg (20kg short) → 480kg into **QC_HOLD**; PO → Partially Received (480/500).
7. **QC:** Inspector accepts 470kg, rejects 10kg (rust) → 470kg → **USABLE**, 10kg → **REJECTED**. GRN status Accepted.
8. **Issue:** Production requests coils → approved → **issue −200kg** from USABLE (TXN- ledger).
9. **Analytics:** demand engine sees coil consumption rising → may raise "Sustained Demand Increase" or "Lead-Time Risk" alert → planner raises next PR earlier.
10. **Pay:** Supplier invoice ₹20,160 (480×42) arrives → matched to PO → payment recorded → budget "paid" increases.

## Error / exception scenarios (verified handling)

| Scenario | What happens |
|---|---|
| Duplicate challan on GRN | 400 "Duplicate GRN: challan X already recorded" |
| Receive against Draft/Cancelled PO | 400 "Cannot receive goods against X PO" |
| Over-receive beyond ordered qty | blocked per-line (received_qty clamp + validation) |
| Issue more than unreserved stock | 400 "Insufficient unreserved stock: available X (reserved Y)" |
| Issue without approval | blocked — request must be approved first |
| PO by unauthorized user | 403 — needs Plant Manager or valid delegation |
| QC on already-decided inspection | 400 "Inspection already finalized" |
| Negative stock anywhere | impossible — `post_stock_movement` rejects |
| Budget exceeded | reservation/commitment math surfaces red indicator; PR approval flow shows budget status |
| Cancel PO after reservation | `release_for_po_cancel` frees the budget |
| Cancel invoice | excluded from demand analytics (`invoice_status != 'Cancelled'`) |

## What is manual vs automatic

- **Manual:** creating PRs/POs/GRNs/issues, QC decisions, approvals, payments — all user-driven via UI.
- **Automatic:** stock balance/ledger updates (every movement), budget reservation lifecycle, PO status transitions on receipt, demand-alert generation (on `/api/ai/analyze` or dashboard load), notification aggregation.
- **NOT automatic:** PR→PO conversion is manual (planner creates PO from approved PR); QC does not auto-accept; dispatch doesn't auto-create invoice. The chain is **linked by references, not a workflow engine** — each stage is a deliberate human action, which is correct for a manufacturing control system.
