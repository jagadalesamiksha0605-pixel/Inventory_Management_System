# 01 — Inventory Management System Project Overview

## What Inventory Management System is

**Inventory Management System** — a B2B **manufacturing inventory management system** (ERP-lite) for a multi-branch industrial plant. The local portfolio demo opens as **Samiksha Jagdale — Plant Manager**. It is NOT a retail/B2C app: it covers the full manufacturing supply chain — procurement → receiving → quality inspection → warehousing → production consumption → finished goods → dispatch/billing → finance.

## Business problem it solves

A manufacturing company running multiple plants/branches needs one system that:
- Tracks raw materials, spare parts and finished goods across branches and warehouses
- Enforces approval flows (purchase requisitions, purchase orders, material issues)
- Prevents stock errors (negative stock, over-reservation, duplicate receipts)
- Connects physical stock to money (budgets, supplier invoices, payments, customer billing)
- Warns planners **before** stock-outs by analyzing demand trends — not just "below minimum" alerts

## Technology stack (verified from package.json / requirements.txt / vite.config.js)

| Layer | Technology |
|---|---|
| Frontend | React 18, JSX, React Router DOM, Recharts, lucide-react icons |
| Build tool | Vite (dev server :5173, proxies `/api` → :8000) |
| Backend | Python 3.13, FastAPI, Uvicorn (ASGI) |
| ORM / DB | SQLAlchemy 2.x + psycopg → **PostgreSQL** |
| Auth | JWT (PyJWT) + pwdlib/argon2 password hashing |
| Analytics | pandas, numpy (demand-trend engine) |
| Validation | Pydantic v2 (via FastAPI) |
| Config | pydantic-settings reading `backend/.env` |
| Tests | pytest + httpx |

## High-level architecture

```
┌─────────────────────────────────────────────────────────┐
│ Browser — React SPA (Vite dev server :5173)             │
│  src/App.jsx → StoreProvider (context) → pages          │
│  All data via fetch() in src/data/api.js (JWT Bearer)   │
└──────────────────────────┬──────────────────────────────┘
                           │ /api/*  (vite proxy in dev)
                           ▼
┌─────────────────────────────────────────────────────────┐
│ FastAPI backend (:8000, uvicorn)                        │
│  main.py → lifespan(create_all + seed)                  │
│  9 routers: auth, master, procurement, inward,           │
│  warehouse, operations, commercial, finance,            │
│  analytics_routes                                       │
│  core/: security.py (JWT+RBAC), transactions.py         │
│        (stock ledger engine), payments.py (finance),    │
│        delegation.py (PO authority)                     │
│  analytics/: 12-stage demand-trend pipeline (pandas)    │
└──────────────────────────┬──────────────────────────────┘
                           │ SQLAlchemy ORM
                           ▼
                  PostgreSQL (existing configured PostgreSQL database)
                  51 tables
```

**Key fact:** Node.js is used ONLY as frontend build tooling (Vite/npm). There is no Node/Express backend. All business logic is Python/FastAPI.

## Application map (frontend pages)

`src/pages/`: Dashboard, MaterialMaster, Procurement, InwardGRN, QualityControl, Warehouse, MaterialIssue, Production, FinishedGoods, Dispatch, Payments, StockAudit, Reports, AIIntelligence, Administration — 15 pages.

`src/components/`: reusable building blocks — CrudPanel (generic CRUD UI), DataTable, Modal, Popup, Header (bell + notifications), Sidebar (logo + nav), KpiCard/StatCard, charts (InventoryDonut, StockMovement, TopMaterials, Consumption, AIInsights, Alerts), CountUp, DateRange, SearchBar, Icon, TabbedPage, Factory, NotificationPanel, useTilt.

`src/data/`: api.js (fetch wrapper + JWT), store.jsx (global state context + `/api/bootstrap` loader), dashboardData.js, inventoryData.js, analytics.js.

## Backend map

- `backend/app/main.py` — app factory, CORS, router mounting, `/api/health`, `/api/bootstrap`
- `backend/app/database.py` — engine (pool_pre_ping), SessionLocal, `get_db` dependency, `Base`
- `backend/app/config.py` — Settings (database_url, jwt_secret, jwt_expire_minutes=720, upload_dir)
- `backend/app/models/` — 8 model files, 51 tables
- `backend/app/routers/` — 9 routers, ~120 endpoints
- `backend/app/core/` — security, transactions (stock engine), payments, delegation
- `backend/app/analytics/` — 12-module demand pipeline
- `backend/app/seed.py` — demo data seeding on startup
- `backend/init_db.py`, `migrate_finance.py`, `update_demo_data.py` — DB maintenance scripts

## Scale numbers

- **51 database tables**, **~120 API endpoints**, **15 frontend pages**, **24 React components**, **12 analytics stages**, **8 backend model files**, **9 routers**.

## Execution flow (one paragraph)

User opens `localhost:5173` → `main.jsx` mounts `<App/>` inside `<StoreProvider>` → `store.jsx` calls `GET /api/bootstrap?branch=PLT-01` → Vite proxies to FastAPI → `main.py:bootstrap()` aggregates ~35 queries (materials, PRs, POs, GRNs, stock, ledger, finance, dashboard, AI alerts) into one JSON snapshot → React renders Dashboard with staggered CSS entrance animations.
