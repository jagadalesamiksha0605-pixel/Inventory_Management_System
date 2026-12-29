# 06 — Database Complete Explanation (PostgreSQL via SQLAlchemy)

PostgreSQL database `existing configured PostgreSQL database`, 51 tables across 8 model files. All money/qty math uses `Decimal`/float columns; dates are timezone-aware.

## Table groups

### Org structure (`models/org.py`)
- **branches** — plants/branches (branch_code, name, is_default, status). `PLT-01` is the default.
- **warehouses** — belong to a branch (branch_id FK), has is_default, status
- **storage_zones** — inside a warehouse; `zone_type` ∈ RAW_MATERIAL / SPARE_PARTS / FINISHED_GOODS / QC_HOLD / REJECTED
- **racks**, **bins** — finer storage locations inside zones

### Master data (`models/master.py`)
- **categories** — material categories with `category_type` (Raw Material / Spare Part / Finished Good)
- **units_of_measure** — UOM lookup
- **materials** — the central item table: sku (unique), name, category_id FK, min_stock, max_stock, reorder_point, safety_stock, unit_rate, preferred_supplier_id FK, shelf_life_days, status
- **material_suppliers** — which suppliers can supply which material (many-to-many link)
- **supplier_quotations** — supplier quotes per material (price, validity)
- **quotation_revisions** — version history when a quotation is superseded
- **agreed_rate_history** — history of agreed purchase rates (feeds `suggested_rate`)
- **batches** — batch/lot numbers per material (expiry_date for shelf-life)
- **serial_numbers** — serialized items tracking

### Procurement (`models/procurement.py`)
- **purchase_requisitions** — internal request to buy (pr_no, branch_id, status, requested_by, approved_by...) 
- **purchase_requisition_items** — lines: material_id, qty, suggested rate
- **purchase_orders** — PO to supplier (po_no, supplier_id, branch_id, status Open/Partially Received/Closed/Cancelled/Pending Authorization/Draft, expected_delivery_date, total)
- **purchase_order_items** — lines: material_id, ordered_qty, received_qty (with check `received_qty <= ordered_qty` handling via clamp), unit_price
- **gate_entries** — vehicle/gate check-in record for incoming material (challan no, vehicle, driver)
- **goods_receipts** — GRN header (grn_no, po_id FK, received_date, challan, status Pending QC/Accepted/Rejected, document path)
- **goods_receipt_items** — received lines: material_id, qty, accepted_qty, rejected_qty, batch
- **quality_inspections** — QC record per GRN (inspection_no, status Pending/On Hold/Accepted/Rejected/Approved)
- **quality_inspection_items** — per-line QC results
- **po_delegations** — who can create direct POs for whom, valid_from/valid_to, active
- **po_audit_log** — audit trail of PO actions

### Inventory (`models/inventory.py`) — the stock core
- **stock_ledger** — append-only transaction log: txn_no (TXN-xxxxxx), branch/warehouse/zone/bin, material_id, batch_id, txn_type, stock_bucket, qty_delta (+/-), unit_rate, reference_type+reference_id (e.g., GRN-0001), reversal_of_id, created_by
- **stock_balances** — current on-hand per (warehouse, zone, material, batch, stock_bucket): on_hand_qty, reserved_qty. Updated atomically by `post_stock_movement`.
- **stock_reservations** — RES-xxxx records earmarking qty for a reference
- **stock_transfers** — inter-branch/warehouse transfers
- **stock_audits** + **stock_audit_lines** — physical count audits and adjustments

**Stock buckets:** `USABLE` (available for issue), `QC_HOLD` (received, awaiting/under inspection), `REJECTED` (failed QC). This is how Inventory Management System keeps uninspected stock out of circulation.

### Operations (`models/operations.py`)
- **material_issue_requests** — request to issue material to production (request_no, status, approved_by)
- **material_issue_items** — request lines
- **material_issues** — actual issue records (issue_no, issue_date) — these feed demand analytics
- **material_returns** — unused material returned from production back to stock
- **boms** + **bom_items** — Bill of Materials: what components a finished good needs
- **production_orders** — production runs (order_no, product material, qty, status)
- **production_consumption** — components consumed per production order
- **finished_goods_receipts** — FG receipt records
- **machines**, **maintenance_work_orders** — plant machinery & maintenance

### Commercial (`models/commercial.py`)
- **customers** — B2B customers
- **invoices** — customer invoices
- **billing_transactions** — invoice line transactions (qty, txn_type SALE/RETURN/CANCELLATION, txn_date) — **this is a key demand signal for analytics**
- **dispatches** — dispatch orders to customers (dispatch_no, status, action history)
- **ai_stock_alerts** — generated demand alerts (alert_code ALT-xxxx, category, triggering_reason, demand numbers, risk_level, recommendation, analysis_metadata JSON, dedup_key, status Open/Resolved/Actioned)
- **system_settings** — key-value app settings

### Finance (`models/finance.py`)
- **budgets** — per-branch budget (amount, period)
- **budget_increases** — approved budget top-ups
- **budget_reservations** — funds earmarked at PR stage
- **supplier_invoices** — bills received from suppliers
- **supplier_payments** — payments made (advance/final), applied amounts

### Auth (`models/auth.py`)
- **users** — login accounts (email, password_hash, name, status)
- **roles** — role definitions (e.g., Plant Manager, Store Keeper, Purchase Officer)
- **permissions** — permission codes (e.g., `issue.write`, `issue.approve`, `production.write`)
- **role_permissions** — role↔permission link
- **user_roles** — user↔role link

## Key relationships (how tables connect)

```
branches 1───* warehouses 1───* storage_zones 1───* bins
materials *───1 categories, *───1 preferred_supplier
materials *───* suppliers  (via material_suppliers)
suppliers 1───* supplier_quotations *───1 materials
purchase_requisitions 1───* purchase_requisition_items *───1 materials
purchase_orders 1───* purchase_order_items *───1 materials
purchase_orders 1───* goods_receipts 1───* goods_receipt_items
goods_receipts 1───1 quality_inspections 1───* quality_inspection_items
stock_balances *───1 materials, *───1 warehouses, *───1 zones, *───1 batches
stock_ledger *───1 materials (reference_type/id → source document)
material_issue_requests 1───* material_issue_items → material_issues
boms 1───* bom_items; production_orders → production_consumption → finished_goods_receipts
invoices 1───* billing_transactions; dispatches link to invoices/stock
budgets 1───* budget_reservations; supplier_invoices 1───* supplier_payments
users *───* roles *───* permissions
```

## Stock balance math — the core formula

```
available_to_issue = on_hand_qty − reserved_qty   (USABLE bucket only)
```

**Example:** physical stock 300, reserved 250 → only **50 available** for new issues. `post_stock_movement` enforces this: a `-60` issue on USABLE is rejected with "Insufficient unreserved stock: available 50 (reserved 250)".

Buckets are separate balance rows: 300 USABLE + 100 QC_HOLD = `on_hand` queries filter by bucket. QC_HOLD doesn't count as available until inspection accepts it (then a `QC_ACCEPT` movement moves it QC_HOLD→USABLE).

## How stock changes (ledger + balance kept in sync)

Every mutation calls `post_stock_movement` which in ONE transaction:
1. Locks the `stock_balances` row (`with_for_update`)
2. Validates no negative / no over-issue of unreserved
3. Updates `on_hand_qty` (+/- delta)
4. Inserts a `stock_ledger` row documenting it

If step 3 or 4 fails → whole transaction rolls back → balance and ledger never diverge. This is the **ledger pattern**: ledger = history, balance = current state, always consistent.

## Transactions, ACID, concurrency

- Each endpoint's `db` session is one transaction; `db.commit()` at the end makes it durable, exception → rollback (atomicity)
- `with_for_update()` = `SELECT ... FOR UPDATE` row lock → concurrent issues serialize → no lost updates (isolation)
- Duplicate prevention: unique constraints (sku, codes), `next_code` sequential numbering, challan-duplicate check in GRN creation, `dedup_key` on alerts
- No DB-level triggers; all logic in Python `core/` — easier to test, but means every write path MUST go through `post_stock_movement` (verified: all stock changes in routers call it)
