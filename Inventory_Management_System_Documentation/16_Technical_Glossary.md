# 16 — Technical Glossary

Each term: definition · everyday explanation · where used in Inventory Management System · example.

---

**API (Application Programming Interface)** — a contract letting two systems talk. *Like a waiter taking your order to the kitchen.* Used everywhere `/api/*`. Example: `GET /api/materials` returns the material list.

**Endpoint** — a specific URL+method that does one thing. *A menu item.* `POST /api/grns` creates a GRN.

**REST** — architectural style for APIs using HTTP methods on resources. Inventory Management System follows it: `/api/materials` + GET/POST/PUT.

**HTTP methods** — GET (read), POST (create/action), PUT (update), DELETE (remove). Inventory Management System uses all; state changes often use POST `.../action`.

**JSON** — text format for structured data `{ "key": value }`. All API request/response bodies.

**Frontend / client** — the React app in the browser. Makes requests, renders UI.

**Backend / server** — FastAPI app. Receives requests, runs logic, talks to DB.

**Full-stack** — both frontend and backend in one project.

**Framework** — pre-built structure you fill in. FastAPI (backend), React (frontend).

**Library** — reusable code you call (pandas, recharts). Frameworks call your code; libraries are called by you.

**ORM (Object-Relational Mapping)** — maps DB tables to code objects. SQLAlchemy maps `Material` class → `materials` table. *Like an automatic translator between Python objects and SQL rows.*

**SQLAlchemy** — Python ORM. Inventory Management System uses `DeclarativeBase`, `select()`, `db.add/commit`.

**Pydantic** — validation library; your class fields become auto-checked request schemas → 422 on bad input. Used for every `*In` payload model.

**Dependency injection (DI)** — FastAPI passes dependencies (`db`, `user`) into your function automatically via `Depends()`. *Like Spring's `@Autowired`.*

**JWT (JSON Web Token)** — signed token proving identity, sent as Bearer. `get_current_user` decodes it.

**RBAC (Role-Based Access Control)** — permissions attached to roles attached to users. `require_permission("issue.write")`.

**Middleware** — code that runs on every request before routing. CORS middleware lets browser call the API.

**CORS** — browser security rule; backend must explicitly allow the frontend origin.

**Uvicorn** — ASGI server running FastAPI (the thing listening on :8000).

**ASGI** — async Python server interface (the standard Uvicorn speaks).

**Serialization** — converting Python objects → JSON for the response.

**Deserialization** — JSON body → Python/Pydantic object.

**Status codes** — 200 OK, 201 created, 400 bad request, 401 unauthenticated, 403 forbidden, 404 not found, 422 validation error, 500 server error.

**Transaction** — a unit of DB work that's all-or-nothing (ACID). `db.commit()` saves; exception rolls back.

**ACID** — Atomic, Consistent, Isolated, Durable — guarantees DB correctness.

**Commit / rollback** — commit = save permanently; rollback = undo on failure.

**Row lock (`with_for_update`)** — `SELECT ... FOR UPDATE` locks the row so concurrent writers serialize.

**Connection pool** — reusable DB connections; `pool_pre_ping` checks they're alive.

**Primary key (PK)** — unique row identifier (`id`).

**Foreign key (FK)** — column referencing another table's PK (`material_id` → materials.id).

**Join** — combining tables on related keys. Used throughout queries.

**Index** — DB structure speeding up lookups on filtered columns.

**Constraint** — rule enforced by DB (unique, not-null, check).

**Normalization** — splitting data into related tables to avoid duplication.

**Stock ledger** — append-only log of every quantity change (TXN-*). *Like a bank statement.*

**Stock balance** — current on-hand quantity per material/location/bucket — the "balance" the ledger sums to.

**Stock bucket** — stock category: USABLE (issuable), QC_HOLD (awaiting inspection), REJECTED (failed QC).

**Reserved stock** — quantity earmarked; `available = on_hand − reserved`.

**GRN (Goods Receipt Note)** — document recording material received against a PO.

**Gate entry** — log of a vehicle/truck arrival at the plant gate.

**PR (Purchase Requisition)** — internal request to buy material.

**PO (Purchase Order)** — formal order to a supplier.

**QC (Quality Control/Inspection)** — accept/reject decision on received goods.

**BOM (Bill of Materials)** — list of components needed to produce a finished good.

**UOM (Unit of Measure)** — kg, pcs, liters etc.

**Reconciliation/variance** — difference between counted and system stock in audits.

**pandas DataFrame** — in-memory table for analysis. `groupby`, filtering, aggregation.

**GroupBy** — pandas/SQL aggregation by key (per branch+material).

**Window (15-day)** — sliding period comparison for demand trends.

**Dedup key** — unique string preventing duplicate alerts (`CATEGORY:branch:material`).

**Rule-based analytics** — alerts from explicit thresholds/logic, not ML.

**Lead time** — days between ordering and receiving material.

**Safety stock** — buffer quantity kept for demand/lead-time variability.

**Reorder point** — stock level triggering replenishment.

**EOQ-style logic** — (not implemented; engine uses min/max/safety + demand projection instead).

**React component** — reusable UI function returning JSX.

**JSX** — HTML-in-JS syntax compiled by Vite.

**Props** — inputs passed to a component.

**State (`useState`)** — component memory triggering re-render on change.

**useEffect** — run side effects (API calls) after render.

**Context API** — app-wide shared state (`StoreProvider`/`useStore`).

**React Router** — client-side URL routing (`<Routes>`, `useNavigate`).

**Hook** — `use*` function (useState, useEffect, useContext, custom useTilt).

**Re-render** — React re-computing UI when state changes.

**SPA (Single Page App)** — one HTML page, JS swaps views without reload.

**Vite** — build tool/dev server with instant HMR and `/api` proxy.

**HMR (Hot Module Replacement)** — update code in browser without full reload.

**localStorage** — browser key-value store (JWT, UI prefs).

**Promise / async-await** — JS async pattern; `await apiGet(...)`.

**fetch** — browser's built-in HTTP client (no axios here).

**Bootstrap endpoint** — `/api/bootstrap` returning the whole app snapshot.

**Seed data** — `seed.py` inserts demo records on first run.

**Migration** — versioned schema change (alembic installed; `create_all` used at boot).

**Environment variable / `.env`** — config outside code (`database_url`, `jwt_secret`).

**Type hint** — Python `def f(x: int) -> str` annotation (not enforced).

**Decorator** — `@router.get(...)` wraps a function to register it as a route.

**List/dict comprehension** — `[x for x in list]`, `{k:v for ...}` — concise collection building.

**Lambda** — anonymous function `lambda x: x*2`.

**Virtual environment (venv)** — isolated Python package environment.

**pip / requirements.txt** — Python package installer / pinned dependency list.

**Node.js** — JS runtime used ONLY for Vite tooling here, not a backend.

**npm** — Node package manager (installs React deps, runs scripts).

**argon2** — modern password hashing algorithm (via pwdlib).

**pool_pre_ping** — SQLAlchemy option pinging pooled connections before reuse.

**ASGI/WSGI** — Python server interfaces; ASGI is async (Uvicorn uses it).
