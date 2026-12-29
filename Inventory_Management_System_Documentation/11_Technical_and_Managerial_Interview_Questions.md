# 11 — Technical & Managerial Interview Questions (120 Q&A)

Answers based on the actual Inventory Management System implementation. Grouped by category.

## A. Project understanding

**1. What is Inventory Management System?**
A B2B manufacturing inventory management system (ERP-lite) for a multi-branch plant — covering procurement, receiving, quality, warehousing, production, dispatch, billing, and finance in one app.

**2. What problem does it solve?**
Replaces spreadsheets/separate tools that can't enforce approvals, prevent stock errors, link stock to money, or warn about rising demand before stock-outs.

**3. Who are the users?**
Plant Manager, Store Keeper, Purchase Officer, QC Inspector, Production floor, Finance — each with different RBAC permissions.

**4. Is it retail or manufacturing?**
Manufacturing — it has BOMs, production orders, QC inspection of incoming goods, material issue to production, and finished goods — none of which exist in retail.

**5. What's the tech stack?**
React 18 + Vite frontend, Python FastAPI backend, PostgreSQL, SQLAlchemy ORM, pandas analytics, JWT auth.

**6. How many modules/pages?**
15 pages: Dashboard, Material Master, Procurement, Inward/GRN, Quality Control, Warehouse, Material Issue, Production, Finished Goods, Dispatch, Payments, Stock Audit, Reports, AI Intelligence, Administration.

**7. How many database tables?**
51 tables across 8 model files.

**8. How many API endpoints?**
~120 endpoints across 9 routers.

**9. What makes it "intelligent"?**
A rules-based demand-trend engine (12 pandas stages) that raises categorized, explainable stock alerts — NOT a trained ML model.

**10. Is any part mocked/hardcoded?**
Seed data is demo data; all business logic is real. Static parts: default settings, demo seed, some UI labels.

## B. Manufacturing workflow

**11. Walk me through a material purchase.**
Need identified → PR created → approved (budget reserved) → supplier quote compared → PO created (Plant Manager/delegate only) → truck gate entry → GRN received into QC_HOLD → QC accepts→USABLE/rejects→REJECTED → usable stock issued to production → FG produced → dispatched & billed → supplier paid.

**12. Why does received stock go to QC_HOLD first?**
To enforce quality — uninspected material physically cannot be issued. Only QC-accepted qty moves to USABLE.

**13. What happens if QC rejects material?**
Rejected qty moves QC_HOLD→REJECTED bucket — quarantined, not issuable, tracked for returns/claims.

**14. What about partial receipts/acceptance?**
GRN supports partial qty vs ordered; QC supports partial accept/reject per line; PO shows Partially Received until fully received.

**15. How does material get to production?**
Issue Request → approve (perm issue.approve) → Issue posts (perm issue.write) → stock decreases from USABLE with ledger entry.

**16. What are material returns?**
Unused material returned from production → stock increases back to USABLE.

**17. How are finished goods handled?**
Production order + BOM consumption issues components; FG receipt adds finished product to FINISHED_GOODS stock; dispatch ships it.

**18. How does dispatch connect to billing?**
Dispatch ships FG to customer; separate invoice/billing transactions record the sale (manual linkage, not fully auto).

**19. What controls spending?**
PR approval reserves budget → PO converts to commitment → supplier invoice/payment reduces paid. Budget indicator shows green/red headroom.

**20. Who can create a PO and why?**
Only Plant Manager or an active delegate (`direct_po_authority`) — server-enforced so purchases can't be raised casually.

## C. Frontend

**21. What framework and why?**
React 18 — component model, huge ecosystem, industry standard for SPAs.

**22. How is state managed?**
One React Context — `StoreProvider` holds the `/api/bootstrap` snapshot + UI prefs; `useStore()` exposes it to all pages. No Redux needed.

**23. How does data load?**
On mount and plant-switch, `refresh()` calls `GET /api/bootstrap` once — returns all ~35 collections — populating the whole store.

**24. How do mutations update the UI?**
`runApi(fn)` wraps every API call → on success calls `refresh()` → new snapshot → re-render → toast. No optimistic updates.

**25. What is JSX?**
HTML-like syntax in JS compiled by Vite into React element calls.

**26. What are hooks used?**
useState (component state), useEffect (API calls/listeners), useContext (store), useCallback (stable fn refs), useRef (timers), useLocation (dashboard replay key), custom useTilt.

**27. How does routing work?**
react-router-dom `<Routes>` — 15 routes; `useNavigate()` for client-side nav; logo click `nav("/")`.

**28. How does the logo replay animations?**
Dashboard wrapper uses `useLocation().key` as React `key` — new navigation → remount → CSS entrance animations replay. No reload/refetch.

**29. How is the API called?**
`api.js` `request()` uses browser `fetch` with `Authorization: Bearer <JWT>` from localStorage; throws Error(detail) on failure.

**30. What reusable components exist?**
CrudPanel (generic CRUD), DataTable, Modal, Sidebar, Header, KpiCard/StatCard, charts (Donut/StockMovement/TopMaterials/Consumption/AIInsights/Alerts), CountUp, DateRange, SearchBar, Icon, TabbedPage.

**31. How are forms handled?**
Controlled inputs bound to state; submit → `runApi(apiPost(...))`; backend Pydantic validates → error toast on 422/400.

**32. Loading/error/empty states?**
`loading` flag → spinner; `apiError`/toast for errors; "No records" empty states.

**33. What animations exist?**
Dashboard entrance choreography (dashIn + inLeft/inRight stagger), CountUp numbers, card tilt on hover, donut hover, bell swing, notification popup, global click sparkles, page transitions — all CSS, respecting prefers-reduced-motion.

**34. Why was text blurry and how fixed?**
`.tilt` always applied a 3D `transform` → forced compositing → blurry text in the scaled canvas. Fixed: `transform:none` at rest, transform only on hover.

**35. How does branch switching work?**
Header selector → `setUi("plant")` → useEffect → `refresh(branch)` → bootstrap refetches scoped to branch; persisted in localStorage.

## D. Python

**36. Why Python for backend?**
Fast to write, pandas essential for the analytics pipeline, huge library ecosystem, async-capable.

**37. Key Python features used?**
Type hints, decorators (@router.get), dependency injection via Depends, comprehensions, f-strings, Decimal for precision, context managers (lifespan, session), dataclasses (ExtractedDatasets), exceptions (HTTPException).

**38. How do decorators work here?**
`@router.post("/api/prs")` registers `create_pr` as the POST handler — decorator wraps function at definition time.

**39. What are type hints for?**
Documentation + IDE help + FastAPI uses them for request/response modeling. Not runtime-enforced.

**40. How is precision handled?**
`Decimal(str(round(qty,3)))` in stock movements — avoids binary float error on quantities/money.

**41. Modules/packages?**
`backend/app/` package; `models/`, `routers/`, `core/`, `analytics/` sub-packages; `from ..models.x import Y` relative imports like Java packages.

**42. Exception handling?**
`try/except HTTPException` patterns; FastAPI converts HTTPException → JSON error; unexpected → 500.

**43. venv/pip/requirements?**
Isolated env; `pip install -r requirements.txt` installs pinned deps (fastapi, sqlalchemy, psycopg, pandas, pyjwt, pwdlib...).

**44. Environment config?**
`backend/.env` → `config.py Settings(BaseSettings)` → database_url, jwt_secret, expiry, upload_dir.

**45. Async in Inventory Management System?**
Mostly sync `def` endpoints — FastAPI runs them in a threadpool; async not needed for DB-bound work.

**46. pandas usage?**
DataFrames for demand analytics: extract → clean → groupby(branch,material) → window sums → detectors → dict outputs.

## E. FastAPI

**47. What is FastAPI?**
Modern Python web framework — auto request validation (Pydantic), auto docs (/docs), dependency injection, async-capable. Like Spring Boot but lighter.

**48. Why FastAPI over Flask/Django?**
Automatic validation + OpenAPI docs + type hints + async — less boilerplate for a typed REST API.

**49. How are routes defined?**
`@router.get/post/put/delete("/path")` decorators on functions; routers mounted in main.py.

**50. What is dependency injection?**
`Depends(get_db)` gives each endpoint a DB session; `Depends(get_current_user)`/`require_permission` handle auth — injected automatically.

**51. How is request validation done?**
Pydantic models (`PrIn`, `MaterialIssueIn`...) — FastAPI parses JSON body → validates types/constraints → 422 on failure.

**52. How are responses formed?**
Endpoints return dicts/lists → FastAPI serializes to JSON automatically.

**53. What is middleware?**
CORSMiddleware added in main.py — lets browser on :5173 call :8000.

**54. What is Uvicorn/ASGI?**
Uvicorn is the ASGI server listening on :8000 running the FastAPI app — like Tomcat for Java.

**55. How is auth enforced?**
`get_current_user` decodes JWT → loads User → checks Active; `require_permission(code)` → 403 if lacking. Dev fallback: first Active user if no token.

**56. How does file upload work?**
`python-multipart` — `POST /api/grns/{no}/document` accepts multipart → saved to `uploads/`.

## F. REST API

**57. What is REST?**
Resources + HTTP methods: `/api/materials` GET(list)/POST(create)/PUT(update). Inventory Management System follows it, plus POST `.../action` for state transitions.

**58. GET vs POST vs PUT vs DELETE in Inventory Management System?**
GET reads (materials, balances), POST creates (prs, grns) or actions (approve, decide), PUT updates (materials/{sku}), DELETE rare (categories) — many entities soft-delete via status.

**59. What does a request-response cycle look like?**
fetch → Vite proxy → FastAPI route → Depends(db,user) → Pydantic validate → business logic → commit → JSON → refresh → re-render. (File 15 details it.)

**60. How are errors returned?**
`HTTPException(status_code, detail)` → `{"detail":"..."}` → frontend toast. 400 business rule, 401 auth, 403 permission, 404 missing, 422 validation.

**61. Is the API idempotent?**
GET yes; POST not (duplicate GRN prevented by challan check, not HTTP semantics); PUT idempotent; action endpoints guarded by status checks.

**62. How does frontend attach auth?**
`api.js` adds `Authorization: Bearer <token>` from localStorage on every request.

**63. What is /api/bootstrap?**
Master snapshot endpoint returning ~35 collections — powers the entire UI in one call.

**64. How are list endpoints filtered?**
`?branch=PLT-01` query param scopes most lists to a branch.

## G. PostgreSQL & SQL

**65. Why PostgreSQL?**
ACID transactions, relational integrity (FK/constraints), JSON columns, mature, free. Right for transactional ERP data.

**66. How does SQLAlchemy work?**
ORM mapping classes→tables; `select()` queries; `db.add/commit`; sessions via `get_db` dependency. Like JPA/Hibernate.

**67. What is a transaction/ACID?**
All-or-nothing unit of work. `post_stock_movement` updates balance + inserts ledger atomically — both or neither.

**68. How is concurrency handled?**
`with_for_update()` row lock on stock_balances — concurrent issues serialize; no lost updates.

**69. How is negative stock prevented?**
`post_stock_movement` checks `new_on_hand < 0` → 400; also can't issue > unreserved.

**70. How is reserved stock protected?**
USABLE issue checks `on_hand − reserved`; `reserve_stock` can't over-reserve.

**71. What is the stock ledger?**
Append-only `stock_ledger` table — every movement (TXN-*) with type, delta, reference. Balances are the current-state cache kept in sync.

**72. How do stock buckets work?**
USABLE (issuable), QC_HOLD (awaiting inspection), REJECTED — separate balance rows per bucket.

**73. Available stock formula?**
`available = on_hand_qty − reserved_qty` (USABLE only).

**74. How are duplicates prevented?**
Unique constraints (sku, codes), challan-duplicate check on GRN, `dedup_key` on alerts, sequential `next_code`.

**75. Joins used?**
Supplier↔materials, PO↔items, GRN↔PO, user↔roles↔permissions — via SQLAlchemy relationships/joins.

**76. Indexes/migrations?**
Indexes minimal (PK/unique); alembic installed but `create_all` used at boot — gap noted.

**77. Connection pooling?**
`create_engine(pool_pre_ping=True)` — reuses connections, pings before reuse.

## H. Software architecture

**78. What architecture?**
Three-tier client-server: React SPA → FastAPI REST → PostgreSQL. Separation: routers (HTTP) / core (business logic) / models (data) / analytics.

**79. How do layers communicate?**
Routers call `core/` functions and ORM; `core/` never imports routers; models are passive.

**80. State management choice?**
Single Context + bootstrap snapshot — simpler than Redux given the whole-dataset design.

**81. How is business logic organized?**
`core/transactions.py` (stock), `core/payments.py` (finance), `core/delegation.py` (PO authority), `core/security.py` (auth) — reused across routers.

**82. Error handling strategy?**
HTTPException→JSON detail→toast; transaction rollback on exception; lifespan try/except keeps /health alive.

**83. Logging?**
Minimal explicit logging; uvicorn logs requests; po_audit_log + stock_ledger provide domain audit trails.

**84. Scalability limits?**
Bootstrap returns everything — fine now, needs pagination at scale; next_code is O(n); few explicit indexes.

**85. Security measures?**
JWT auth, argon2 hashing, RBAC permissions, server-side business-rule enforcement. Gaps: dev secret, wildcard CORS, no rate-limit, localStorage token.

## I. Demand analysis

**86. Is the AI/ML?**
No — rule-based pandas statistics. Say "rules-based demand analytics", never "trained model".

**87. What data does it analyze?**
billing_transactions (sales) + material_issues (internal consumption) + stock_balances + open POs + supplier delivery history + batches/expiry.

**88. How is demand calculated?**
Unified daily series per (branch,material); current-15d vs prior-15d; daily = max(15d/15, 30d/30); 90d→30d baseline.

**89. How are bulk orders handled?**
`bulk_detector` finds isolated outlier txns; `non_outlier_current_qty` used for trend calc → prevents false demand spikes.

**90. How are the 15-day comparisons done?**
`compute_window_metrics`: cur_start=as_of−14d, prior window = the 15d before; sums per group.

**91. How are incoming POs considered?**
`compute_stock_and_incoming`: incoming = Σ(ordered−received) on Open/Partially Received POs; earliest_eta tracked.

**92. How is lead time considered?**
effective_lt = supplier_lead_time_days + supplier_avg_delay (from GRN vs expected dates); required_cover = daily×effective_lt + safety_stock.

**93. How is reserved stock considered?**
available = on_hand − reserved; alerts use available, not raw on_hand.

**94. List the alert categories.**
SUSTAINED_DEMAND_INCREASE, BULK_PURCHASE_ISOLATED, INCOMING_COVERED, LEAD_TIME_RISK, SEASONAL_PATTERN, BRANCH_REDISTRIBUTION, WASTE_PREVENTION, LOW_STOCK.

**95. How are alerts deduplicated?**
`dedup_key = CATEGORY:branch:material` — re-run updates in place; cleared conditions auto-Resolve.

**96. How is it triggered?**
`POST /api/ai/analyze` on-demand (AI page / resetAll) — not scheduled.

**97. How does it display?**
AI Intelligence page alert cards + Dashboard AI Insights/Alerts panels, with reason, risk, recommendation.

**98. What's the business benefit?**
Proactive replenishment, avoids stock-outs AND over-buying, suggests transfers before purchases, explains itself.

## J. Practical scenarios

**99. User submits a PR — trace it.**
Form → apiPost /api/prs → Pydantic PrIn → auth user → estimate amount → reserve budget → db.add+commit → runApi refresh → bootstrap → table updates → toast.

**100. What if two users issue the same stock simultaneously?**
`with_for_update` locks the balance row — second waits, re-reads updated qty, then validates — no oversell.

**101. What if incoming PO is delayed?**
Supplier delay avg feeds lead-time risk; if ETA passes stockout date → LEAD_TIME_RISK alert → expedite/early procurement.

**102. What if supplier changes agreed price?**
New quotation → supersede → quotation_revisions + agreed_rate_history updated → future suggested_rate reflects it; existing PO keeps its price.

**103. How is rejected material handled?**
QC decide → QC_HOLD→REJECTED bucket; tracked for supplier claim/return; excluded from usable.

**104. How do you prevent incorrect stock?**
Single write path (post_stock_movement), row locks, negative+reservation checks, ledger audit, physical audits with variance adjustment.

**105. How do you avoid duplicate stock entries?**
Unique constraints, challan-duplicate GRN check, dedup_key alerts, sequential codes.

**106. What happens on cancel?**
PR/PO cancel → release budget reservation; invoice cancel → excluded from demand analytics.

**107. How does branch isolation work?**
Most queries filter by branch_id; bootstrap takes ?branch=; stock/alerts keyed by (branch,material).

**108. What if DB is down at startup?**
Lifespan try/except → app still boots → /api/health responds; bootstrap fails gracefully with apiError.

**109. How is data refreshed after a change?**
runApi → refresh() → full bootstrap → all collections update atomically.

**110. How would you add a new module?**
New model file → router → include_router → bootstrap collection → frontend page reading useStore.

## K. Limitations & future

**111. Why not ML?**
Rule-based is transparent/explainable and sufficient for alerting; ML forecasting is a future enhancement on the same demand history.

**112. Biggest scalability limit?**
/api/bootstrap returns entire dataset — needs pagination/per-module endpoints at scale.

**113. Security gaps?**
Dev JWT secret, wildcard CORS, no rate-limit, localStorage token XSS risk, no token revocation.

**114. Missing features?**
MRP auto-requisition, scheduled analytics/emails, PDF reports, barcode scanning, supplier/customer portals, WebSockets.

**115. How to migrate schema safely?**
Wire alembic migrations instead of create_all for production.

**116. Why React over Vue/Angular?**
Ecosystem, recharts/lucide integration, team familiarity, SPA fit.

**117. Why PostgreSQL over MongoDB?**
Relational integrity, ACID transactions, FK constraints — essential for stock/finance correctness.

**118. Why FastAPI over Spring Boot?**
Python+pandas synergy for analytics, less boilerplate, auto-validation/docs; Java would make the pandas pipeline much harder.

**119. What's the hardest part of the project?**
The stock engine correctness — locking, reservation math, bucket transitions, keeping ledger and balance consistent atomically.

**120. What would you improve first?**
Auth hardening (real secret, disable dev fallback, httpOnly cookies) + alembic migrations + bootstrap pagination — the production blockers.
