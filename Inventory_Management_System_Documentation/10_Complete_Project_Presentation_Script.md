# 10 — Project Presentation Script

Natural speaking script for presenting Inventory Management System to your manager. Simple English, technical terms explained inline. Includes 2-min, 5-min, and 15-20-min versions plus a demo script.

---

## 2-minute introduction

> "I'm presenting Inventory Management System — Inventory Management System — a web-based inventory management system I built for a manufacturing company with multiple plants.
>
> The problem it solves: manufacturers run a long chain — you need material, you buy it, it arrives, quality checks it, it goes into storage, production consumes it, finished goods get dispatched and billed. Doing this across branches on spreadsheets or separate tools leads to stock-outs, over-buying, and no audit trail.
>
> Inventory Management System puts that entire chain in one system. On the frontend it's React — the same technology used by modern websites — giving a fast, interactive dashboard. On the backend it's Python with FastAPI, a lightweight API framework, talking to PostgreSQL, a robust relational database. There's also a smart layer: a rules-based demand engine that watches how each material is consumed at each branch and raises alerts before stock runs out — telling you whether to buy more, wait for an incoming order, or transfer stock from another branch.
>
> Everything is real — every stock movement is recorded in a ledger, every purchase goes through approval and budget checks, and quality inspection controls what actually becomes usable stock."

---

## 5-minute presentation

**1. The business problem (30s)**
> "A manufacturing plant manages raw materials, spare parts, and finished goods across multiple branches and warehouses. The chain is: purchase requisition → supplier quotation → purchase order → gate entry → goods receipt → quality inspection → storage → issue to production → finished goods → dispatch and billing → supplier payment. Spreadsheets can't enforce approvals, prevent negative stock, or tell you demand is rising before you run out."

**2. What I built (1 min)**
> "Inventory Management System is a full-stack web app. Frontend: React 18 with Vite — component-based UI, React Router for pages, Recharts for charts. Backend: Python FastAPI — REST APIs with automatic request validation. Database: PostgreSQL with 51 tables. Auth: JWT tokens with role-based access control — different users see different permissions."

**3. How it works (1.5 min)**
> "The whole app loads from one endpoint — `/api/bootstrap` returns every collection — materials, PRs, POs, GRNs, stock, finance, dashboard data — in a single JSON snapshot. When you do anything — create a PR, receive goods, issue material — the frontend calls the API, the backend validates and updates the database inside a transaction, then refreshes the snapshot. There's no page reload and no data inconsistency.
>
> The critical piece is the stock engine. Every quantity change — receipt, issue, transfer, adjustment — goes through one function that locks the stock row, checks you can't go negative or touch reserved stock, updates the balance, and writes an immutable ledger entry. All in one transaction — so stock and its history can never disagree."

**4. The smart part (1 min)**
> "The demand engine analyzes consumption — both sales billing and internal issues — per branch and material. It compares the last 15 days against the previous 15, filters out one-off bulk orders and seasonal peaks, checks open purchase orders and supplier lead times, and raises categorized alerts: sustained demand increase, lead-time risk, incoming stock already covers it, branch redistribution, low stock, waste risk. Each alert explains itself in plain language and says what to do."

**5. Why it matters (30s)**
> "It prevents stock-outs that stop production, prevents over-buying, enforces financial control through budgets and approvals, maintains a full audit trail, and gives management a live dashboard instead of week-old reports."

---

## 15-20 minute presentation

### Introduction (2 min)
Cover the 2-min version above, then: "Let me walk you through the actual system — the architecture, the modules, and the interesting engineering decisions."

### Architecture (3 min)
> "Three tiers. Browser runs a React single-page app — Vite serves it in dev and builds it for production. All API calls go to `/api/*` which Vite proxies to the FastAPI backend on port 8000.
>
> The backend has nine routers — auth, master data, procurement, inward receiving, warehouse, operations, commercial billing, finance, and analytics. Shared business logic lives in a `core` layer — the stock engine, the payments engine, security. The models layer defines 51 tables via SQLAlchemy ORM.
>
> Frontend state is one React Context — `StoreProvider` — holding the bootstrap snapshot. Every page reads from it; every mutation goes through a `runApi` wrapper that calls the API then refreshes. Simple, consistent, no cache bugs."

### Modules walkthrough (5 min)
> "Fifteen pages. Dashboard — KPIs, charts, AI insights. Material Master — the root registry everything references. Procurement — the biggest module: PRs with budget reservation on approval, POs restricted to Plant Manager or delegates, quotation comparison. Inward & GRN — gate entry, receiving, document upload. Quality Control — accept/reject that physically moves stock between buckets. Warehouse — balances, ledger, transfers, audits. Material Issue — request→approve→issue with permission checks. Production — orders, BOM consumption, machines, maintenance. Finished Goods — receipts into FG stock. Dispatch — shipping to customers. Payments — budgets, supplier invoices, advances, the money side. Stock Audit — physical counts with variance adjustments. Reports — wastage, ageing, branch comparison. AI Intelligence — the demand alerts. Administration — users, roles, permissions, branches, settings."

### The stock engine (3 min)
> "This is the part I'm most confident about. There's a function `post_stock_movement` that EVERY stock change calls — GRN receipt, QC decision, issue, return, transfer, audit adjustment, FG receipt. It takes a row lock on the balance, validates three rules — can't go negative, can't create stock from nothing, can't issue reserved stock — updates the on-hand quantity, and writes a ledger row. All in one transaction.
>
> Stock lives in buckets — USABLE, QC_HOLD, REJECTED. When goods arrive they go to QC_HOLD — they literally cannot be issued until inspection moves the accepted quantity to USABLE. That's how we enforce quality. Available stock is always `on_hand − reserved`, so a production order that reserved 250 of 300 units leaves only 50 issuable."

### Demand engine (3 min)
> "The analytics pipeline has twelve stages. Extract data into pandas DataFrames — materials, balances, open POs, billing transactions, issues, batches, supplier delivery history. Clean it — drop cancelled invoices, dedupe, net out returns. Build a unified daily demand series per branch-material from sales billing plus internal issues. Compute window metrics — last 15 days vs the prior 15, 30-day, 90-day baseline.
>
> Then the detectors: bulk purchase detection removes one-off spikes; sustained trend needs ≥30% growth over ≥3 active days; incoming stock sums open PO quantities; lead-time risk adds supplier lead time plus their historical delay days; seasonal compares same-month history to annual average; branch comparison finds surplus elsewhere; waste risk flags slow movers and near-expiry.
>
> The pipeline then evaluates every branch-material pair against all rules and writes alerts with a dedup key — so re-running updates rather than duplicates, and alerts auto-resolve when conditions clear. It's rule-based statistics, not a black-box ML model — which means every alert can explain exactly why it fired."

### Finance & controls (2 min)
> "Money is tied to material. PR approval reserves budget; PO creation converts it to commitment; supplier invoices get matched to received quantities; payments can be advances applied later. The budget indicator in the approval modal is real math. Direct POs require the Plant Manager or a time-boxed delegate — server-enforced, not just hidden buttons."

### Results & close (2 min)
> "What you get: one source of truth for stock across branches, enforced approvals and budgets, quality-gated inventory, a complete audit ledger, proactive replenishment alerts instead of stock-out surprises, and a live dashboard. It's built to be extended — the router/core/analytics separation means new modules plug in cleanly."

---

## Demo script — what to click and say

1. **Login** → "JWT auth, roles decide what you can do"
2. **Dashboard** → "live KPIs and charts from one bootstrap call; click the logo to replay the entrance"
3. **Material Master** → "root registry — materials, categories, suppliers, quotations"
4. **Procurement** → "create a PR, approve it — watch budget get reserved; show the green/red indicator"
5. **Create PO** → "only Plant Manager or delegate can do this — it's enforced server-side"
6. **Inward & GRN** → "receive goods — stock goes to QC hold, not usable"
7. **Quality Control** → "accept part, reject part — stock physically moves buckets"
8. **Warehouse** → "balances and the full ledger — every movement traced"
9. **Material Issue** → "issue to production — stock drops, can't exceed unreserved"
10. **Payments** → "supplier invoice matched to PO, payment, budget impact"
11. **AI Intelligence** → "run analysis — show a categorized alert with its plain-language reason"
12. **Administration** → "users, roles, permissions — RBAC in action"

**Demo tips:** have a couple of materials with known demand so the AI page shows real alerts; show the ledger after an issue to prove traceability; mention the sparkle/animation polish only if asked about UX.
