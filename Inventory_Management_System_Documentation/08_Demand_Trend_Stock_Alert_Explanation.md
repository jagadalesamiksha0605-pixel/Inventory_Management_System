# 08 — Demand Trend-Based Stock Alert: Complete Deep Analysis

This is Inventory Management System's flagship "intelligence" feature. **Verified against source: it is RULE-BASED pandas analytics — NOT a trained ML model.** No model is fitted, no weights learned; it's deterministic rules over historical demand data. This is honest and defensible — explain it as "rules + statistical windows", not "AI/ML".

## 1. The problem it solves

Traditional inventory alerts only say "stock < minimum". That's too late and too dumb:
- A one-time bulk order looks like a demand spike → false alarm
- Demand growing steadily won't trigger until it hits min stock → stock-out
- A PO already on the way makes a low-stock alert noise → alert fatigue
- Different branches have different demand — global alerts are wrong
- Seasonal peaks look like permanent growth → over-buying
- One branch is short while another hoards the same material → unnecessary purchase when a transfer would do

## 2. Why it matters in manufacturing

Stock-outs stop production lines (expensive). Over-stocking ties up cash and risks obsolescence/shelf-life expiry. The engine tells a planner **what to do** — buy, wait for incoming PO, transfer between branches, or do nothing — with a plain-language reason.

## 3. Architecture — the 12-stage pipeline

`POST /api/ai/analyze` → `analytics_routes` → `pipeline.run_demand_analysis(db)` runs 12 stages:

| # | Module | Stage | What it does |
|---|---|---|---|
| 1 | `extractor.py` | Extract | Pulls 8 datasets from PostgreSQL into pandas DataFrames: materials, branches, stock_balances, open POs, billing_transactions+invoices, material_issues, batches, supplier GRN performance |
| 2 | `cleaner.py` | Clean | `clean_billing`: drops cancelled invoices/transactions/CANCELLATION types, dedupes lines, nets RETURNs as negative. `clean_issues`: valid dates, qty>0 |
| 3 | `demand.py` | Demand history | `build_demand_history`: unifies billing sales + internal issues into one daily demand series per (branch, material). `compute_window_metrics`: for each pair computes current-15d vs prior-15d qty, last-30d, 90d baseline→30d avg, daily_demand, active_days, txn_count |
| 4 | `bulk_detector.py` | Bulk detection | Finds isolated bulk purchases (single outlier txn) vs genuine sustained demand; tags `is_isolated`, computes `non_outlier_current_qty` |
| 5 | `trends.py` | Trend detection | `detect_sustained_trends`: growth ≥30% AND ≥3 active days AND not explained by isolated bulk → `is_sustained_increase` with growth_pct |
| 6 | `incoming.py` | Stock & incoming | `compute_stock_and_incoming`: per (branch,material) → usable on_hand, reserved, available=on_hand−reserved, incoming_stock=Σ(ordered−received) over Open/Partially Received POs, open_po_nos, earliest_eta |
| 7 | `lead_time.py` | Lead time | `compute_supplier_delays`: avg days late per supplier from GRN received_date vs PO expected_date. `evaluate_lead_time_risk`: effective_lt = lead_time + avg_delay; required_cover = daily_demand×effective_lt + safety_stock; days_until_stockout = available/daily_demand; checks if incoming ETA arrives before stockout |
| 8 | `seasonal.py` | Seasonal | `detect_seasonal_patterns`: compares same-month historical avg vs annual monthly avg → seasonal_index; flags recurring peaks |
| 9 | `branch_compare.py` | Redistribution | `analyze_branch_redistribution`: finds branches with projected shortage while another branch holds surplus of same material → suggests transfer qty |
| 10 | `waste_risk.py` | Waste | `evaluate_waste_risk`: flags over-stocked/slow-moving/expiring material (uses batches' expiry_date, shelf_life) → waste risk + recommendation |
| 11 | `pipeline.py` | Evaluate | For every (branch, material) pair, runs all rules, builds `candidates` list — each with category, triggering_reason, demand numbers, risk_level, recommendation, dedup_key |
| 12 | `alert_manager.py` | Persist | `upsert_alerts`: creates new alerts (ALT-xxxx), updates existing by `dedup_key`, auto-resolves Open alerts whose condition cleared. No duplicates ever. |

## 4. The alert categories (all verified in `pipeline.py`)

### A. SUSTAINED_DEMAND_INCREASE
- **Trigger:** current-15d demand ≥ prior-15d × 1.30 (≥30% growth), ≥3 active days, not a bulk outlier, not seasonal, AND projected-30d demand > available+incoming.
- **Inputs:** window metrics, stock map, material min/max stock.
- **Output:** risk HIGH if deficit>0 else MEDIUM; recommendation includes suggested procurement qty = max(deficit, min_stock − available).
- **Example:** coils went 100→160 in 15 days across 5 days → "Sustained demand increase of 60%".

### B. BULK_PURCHASE_ISOLATED
- **Trigger:** current window dominated by one outlier transaction; demand otherwise at baseline.
- **Effect:** generates an INFO-level alert saying "bulk preserved in history, excluded from growth calc, no emergency PO" — and crucially **suppresses** a false SUSTAINED alert.
- **Benefit:** prevents over-ordering after a one-off large order.

### C. INCOMING_COVERED
- **Trigger:** demand increased (or stock below min) BUT `available + incoming ≥ expected` — open POs already cover it.
- **Output:** risk LOW; "existing PO is expected to cover requirement; additional procurement may not be necessary."
- **Benefit:** stops duplicate purchasing — huge cost saver.

### D. LEAD_TIME_RISK
- **Trigger:** `available < daily_demand × (lead_time + supplier_avg_delay) + safety_stock`, AND incoming doesn't arrive before stockout.
- **Output:** risk CRITICAL if days_until_stockout < lead_time else HIGH; recommendation: "Initiate early procurement of ≥ X units or expedite open POs."
- **Inputs:** material's supplier_lead_time_days, supplier's historical delay, earliest PO ETA, safety_stock.
- **Example:** 10 units/day, 14-day lead + 3-day avg delay, safety 50 → needs 220 cover; only 100 available → 12 days of cover < 17-day risk window → CRITICAL.

### E. SEASONAL_PATTERN
- **Trigger:** same calendar month historically averages ≥ threshold× annual monthly average (recurring peak).
- **Output:** risk MEDIUM/LOW; "align replenishment for the seasonal window without permanently raising baseline reorder levels."
- **Benefit:** distinguishes "every December we need more" from "demand permanently grew".

### F. BRANCH_REDISTRIBUTION
- **Trigger:** branch A projected shortage while branch B has surplus (available >> its 30d demand).
- **Output:** "Transfer X units from Branch B to Branch A before creating a new PO."
- **Benefit:** uses internal stock before buying — saves purchase cost + lead time.

### G. WASTE_PREVENTION
- **Trigger:** material over-stocked relative to demand, slow-moving, or near expiry (uses batch expiry_date / shelf_life_days).
- **Output:** risk level + recommendation to avoid wastage/obsolescence.

### H. LOW_STOCK (baseline)
- **Trigger:** `available < min_stock` (and not already covered by a higher-priority alert).
- **Sub-case:** if incoming covers the gap → INCOMING_COVERED instead; else LOW_STOCK with suggested PR qty = max_stock − available − incoming.
- **Risk:** CRITICAL if available ≤ 0.

## 5. How the numbers flow (concrete)

For each (branch_id, material_id):
```
daily_demand     = max(current_15d/15, last_30d/30)
expected_30d     = daily_demand × 30
available        = Σ USABLE on_hand − reserved
incoming         = Σ (ordered_qty − received_qty) on Open POs
effective_lt     = supplier_lead_time_days + supplier_avg_delay
days_of_cover    = available / daily_demand
```

## 6. Dedup & lifecycle

`dedup_key = "CATEGORY:branch_id:material_id"` — running analysis again **updates** the same alert (new numbers, new reason) rather than duplicating. If the condition disappears (stock arrived, demand fell), the alert auto-flips to **Resolved**. Users can mark Actioned/Dismissed via `/api/ai/alerts/{code}/status`.

## 7. Display

- **AI Intelligence page** (`/ai`) — alert cards/table with category badge, risk level color, triggering reason, recommendation, demand metrics.
- **Dashboard AI Insights panel** — top alerts summary.
- **Dashboard Alerts panel** — notification-style list.

## 8. Honest assessment

- ✅ Genuinely useful rule engine: windowed comparison, outlier rejection, incoming-PO awareness, lead-time math, seasonal index, inter-branch logic.
- ⚠️ It's **rules + thresholds**, not ML — say "rules-based demand analytics" or "statistical alert engine", never "trained AI model".
- ⚠️ Runs on-demand (`/api/ai/analyze`) — not a scheduled background job (no cron/celery in the project).
- ⚠️ Demand = billing sales + internal issues only; doesn't yet factor forecasted production plans or seasonality into ordering qty (only alerts).
