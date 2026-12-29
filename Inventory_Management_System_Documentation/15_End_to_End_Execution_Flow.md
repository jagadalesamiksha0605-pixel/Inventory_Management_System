# 15 — End-to-End Execution Flow

## Flow 1: Opening the app and seeing the Dashboard

1. **Browser loads `http://localhost:5173`** → `index.html` → loads `/src/main.jsx`
2. `main.jsx`: `ReactDOM.createRoot(...).render(<StoreProvider><App/></StoreProvider>)` — StoreProvider wraps everything so all pages share state
3. `StoreProvider` mounts → `useEffect` fires → `refresh(ui.plant)` where `ui.plant` comes from `localStorage["rios:v1:plant"]` (default `PLT-01`)
4. `refresh` → `apiGet("/api/bootstrap?branch=PLT-01")` → `api.js request()` adds `Authorization: Bearer <token>` if present → `fetch` fires
5. **Vite dev server** receives `/api/bootstrap` → proxy rule forwards to `http://127.0.0.1:8000`
6. **Uvicorn** hands request to **FastAPI** → route `GET /api/bootstrap` in `main.py`
7. `bootstrap(branch, db=Depends(get_db))` — `get_db` opens a `SessionLocal()` session
8. It calls ~35 list functions across routers: `master.list_materials`, `procurement.list_prs/pos`, `inward.list_grns/inspections`, `warehouse.list_stock_balances/ledger`, `operations.*`, `commercial.*`, `finance.get_summary`, `analytics_routes.get_dashboard`, `ai_overview`, `get_reports`, plus `auth.list_users/roles`, `get_settings`
9. Each function runs SQLAlchemy `select()` queries → PostgreSQL executes → rows → Python dicts
10. All dicts assembled into one big JSON → FastAPI serializes → HTTP 200
11. Back in browser: `setData({...EMPTY_DATA, ...snap})` → `loading=false`
12. React re-renders → Dashboard mounts → `.dash-wrap` plays `dashIn`; KPI/stat cards cascade `inLeft`/`inRight`; panels cascade; `CountUp` animates numbers; charts render from `data.dashboard`/`aiOverview`

**Total:** one HTTP request powers the entire initial screen — no waterfall of per-widget calls.

## Flow 2: User creates a Purchase Requisition

1. Procurement page → user fills PR form → clicks Submit → `runApi(() => apiPost("/api/prs", body), "PR created")`
2. `apiPost` → `fetch POST /api/prs` with JSON body + Bearer token
3. FastAPI → `procurement.create_pr(payload: PrIn, db, user)`:
   - Pydantic validates `PrIn` (items, quantities — 422 if malformed)
   - `get_current_user` resolves user from JWT
   - Business logic: resolve branch/warehouse, validate materials exist & active, compute `estimate_pr_amount`, `reserve_for_pr` (budget check)
   - `db.add(PurchaseRequisition + items)` → `db.commit()`
4. Response `{...pr...}` → `runApi` → `refresh()` → new `/api/bootstrap` → `prs` collection updates → table shows new PR → success toast

## Flow 3: Goods receipt → usable stock (the critical stock path)

1. InwardGRN page → create GRN against PO-0042 → `POST /api/grns {po_no, challan, items:[{material_id, qty}]}`
2. `inward.create_grn` validates: PO exists & receivable, challan unique, materials on PO, not fully received
3. Creates `GoodsReceipt` (status `Pending QC`) + items → updates PO `received_qty`/status
4. For each line: `resolve_zone(QC_HOLD)` → `post_stock_movement(stock_bucket="QC_HOLD", qty_delta=+qty, reference_type="GRN", reference_id=grn_no)`:
   - locks/creates `stock_balances` row for (warehouse, zone, material, batch, QC_HOLD)
   - `on_hand_qty += qty`
   - inserts `stock_ledger` TXN- row
5. `db.commit()` — balance + ledger atomic
6. UI refresh → GRN shows Pending QC; stock balances show QC_HOLD qty (not usable)

## Flow 4: QC decision moves stock to usable

1. QualityControl page → inspector opens inspection → enters accepted/rejected per line → `POST /api/inspections/{no}/decide`
2. `inward.decide_inspection`: validates status Pending/On Hold, has items
3. Per line: `post_stock_movement(QC_HOLD, −received_qty)` then `post_stock_movement(USABLE, +accepted_qty)` and/or `(REJECTED, +rejected_qty)` — all in one transaction
4. Updates inspection + GRN status → commit
5. Stock now shows in USABLE → issuable; REJECTED quarantined

## Flow 5: Material issue reduces stock

1. Issue approved → `POST /api/issues {request_no, items:[{material_id, qty}]}` (perm `issue.write`)
2. `operations.create_issue`: validates request approved, stock available
3. `post_stock_movement(USABLE, −qty, reference_type="ISSUE", reference_id=issue_no)`:
   - `SELECT ... FOR UPDATE` locks balance row
   - checks `on_hand − reserved ≥ qty` → else 400
   - `on_hand_qty −= qty` → insert TXN- ledger
4. Commit → refresh → balances drop, ledger shows issue, demand analytics picks it up on next `/api/ai/analyze`

## Flow 6: Running demand analysis

1. AIIntelligence page → "Run Analysis" → `resetAll()` → `POST /api/ai/analyze`
2. `analytics_routes` → `pipeline.run_demand_analysis(db)`:
   - extractor pulls 8 DataFrames → cleaner → demand history → window metrics
   - bulk/trend/incoming/lead-time/seasonal/branch/waste detectors run
   - pipeline evaluates every (branch, material) → candidates
   - `upsert_alerts` writes/updates/resolves `ai_stock_alerts`
3. Returns summary → `runApi` refreshes → alerts appear in UI + dashboard panels

## Flow 7: Login

1. Login form → `POST /api/auth/login {email,password}` → `verify_password` (argon2) → `create_access_token` (JWT, 720min) → returns `{token, user}`
2. `api.js setToken(token)` → `localStorage["rios:token"]`
3. All subsequent requests carry `Authorization: Bearer` → `get_current_user` validates → `user_permissions` for RBAC

## Flow 8: Branch switching

Header plant selector → `setUi("plant", code)` → `useEffect([ui.plant])` → `refresh(newBranch)` → `/api/bootstrap?branch=NEW` → all branch-scoped data reloads. UI pref persisted in localStorage.

## Mutation pattern (universal)

Every write in the app follows: **form → `runApi(apiCall)` → FastAPI endpoint → Pydantic validate → auth/RBAC → business logic → `post_stock_movement` if stock changes → `db.commit()` → `refresh()` → re-render → toast**. There are no optimistic updates — the UI always reflects committed DB state after refresh.
