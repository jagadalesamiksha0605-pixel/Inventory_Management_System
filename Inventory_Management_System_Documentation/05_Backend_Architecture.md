# 05 — Backend Architecture (Python + FastAPI)

## Boot sequence (`backend/app/main.py`)

```python
@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(bind=engine)   # create all 51 tables if missing
    with SessionLocal() as db:
        seed_database(db)                     # insert demo data if empty
    yield

app = FastAPI(title="Inventory Management System Inventory Management API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[...5173, "*"])
app.include_router(auth.router) ... # 9 routers
```

- `lifespan` runs once at startup: creates tables, seeds demo data (guarded by try/except so `/api/health` still works if DB is down)
- CORS allows the Vite dev origin
- `GET /api/health` → `{"status":"ok"}` (used to check backend is alive)
- `GET /api/bootstrap` → the mega-aggregation endpoint powering the whole frontend

## Layers

```
routers/      HTTP endpoints — parse request, call core logic, return dict/JSON
core/         shared business logic — stock engine, payments, security, delegation
models/       SQLAlchemy ORM classes — table definitions only
analytics/    demand-trend pipeline (pandas)
database.py   engine, session factory, get_db dependency
config.py     env-driven settings
seed.py       demo data
```

**Separation of concern:** routers are thin — they validate input (Pydantic), call `core/` helpers or do ORM work, return serializable dicts. Business rules live in `core/` so they're reused across routers.

## Database layer (`database.py`)

```python
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
```

- `pool_pre_ping=True` — before reusing a pooled connection, ping it; dead connections are replaced automatically (PostgreSQL reliability)
- `get_db` is a **FastAPI dependency** — every endpoint that declares `db: Session = Depends(get_db)` gets its own session, auto-closed after the request
- `expire_on_commit=False` — objects stay readable after commit without lazy-reload queries

## Config (`config.py`)

```python
class Settings(BaseSettings):
    database_url = "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/existing configured PostgreSQL database"
    jwt_secret = "<existing development JWT secret>"
    jwt_expire_minutes = 720
    upload_dir = "uploads"
```

Reads `backend/.env` if present; `extra="ignore"` tolerates unrelated vars. **Note:** default JWT secret is a dev placeholder — must be changed in production.

## Auth & RBAC (`core/security.py`)

```python
def get_current_user(creds = Depends(bearer_scheme), db = Depends(get_db)) -> User:
    # if Bearer token present → decode JWT → load User → check status=="Active"
    # else → fallback: first Active user (dev single-plant convenience)

def require_permission(perm_code):
    def checker(user = Depends(get_current_user)) -> User:
        perms = user_permissions(user)   # union of all role permissions
        if "*" in perms or perm_code in perms: return user
        raise HTTPException(403, ...)
    return checker
```

- Login (`POST /api/auth/login`) verifies argon2 password hash → returns JWT (HS256, 720-min expiry)
- `user_permissions` flattens `user.roles[].permissions[].code` into a set
- Endpoints declare `user: User = Depends(require_permission("issue.write"))` to enforce RBAC
- **Dev fallback:** if no token sent, returns the first Active user — convenient locally, must be locked down for production

## Stock engine (`core/transactions.py`) — the heart of inventory correctness

### `post_stock_movement(...)` — every stock change goes through here

```python
bal = db.scalar(select(StockBalance).where(...).with_for_update())  # row lock!
if bal is None:
    if delta < 0: raise "Insufficient stock"
    bal = StockBalance(on_hand_qty=delta, ...)
else:
    new_on_hand = current + delta
    if new_on_hand < 0: raise "Insufficient stock"
    if delta < 0 and stock_bucket == "USABLE" and not ignore_reserved:
        unreserved = on_hand - reserved
        if -delta > unreserved: raise "Insufficient unreserved stock"
    bal.on_hand_qty = new_on_hand
# then insert StockLedger row (append-only audit log)
```

Guarantees:
- **Negative stock impossible** — checked before applying delta
- **Reserved stock protected** — can't issue more than `on_hand - reserved` from USABLE bucket
- **Concurrency safe** — `with_for_update()` takes a row-level lock so two simultaneous issues can't both read the same balance
- **Audit trail** — every change writes a `stock_ledger` row with txn_no, type, delta, reference (GRN/issue/transfer), reversal link
- `next_code(db, Model, col, "TXN-", 6)` generates sequential business codes

### `reserve_stock(...)`
Locks the balance row, checks `on_hand - reserved >= qty`, increments `reserved_qty`, inserts a `stock_reservations` row (RES-xxxx). Used when stock is earmarked (e.g., for a production order or dispatch).

### `get_usable_availability(...)`
`SELECT SUM(on_hand_qty), SUM(reserved_qty) ... WHERE stock_bucket='USABLE'` → returns `(on_hand, reserved, on_hand-reserved)`.

### `resolve_branch_and_warehouse` / `resolve_zone`
- Pick the branch (explicit or default `is_default` branch) and its default active warehouse
- Pick the storage zone by stock bucket: `QC_HOLD`→QC zone, `REJECTED`→reject zone, else by material category (Raw Material/Spare Part/Finished Good)

## Payments engine (`core/payments.py`) — finance brain

Key functions:
- `estimate_pr_amount(pr)` — sum item qty × suggested rate
- `suggested_rate(material_id)` — latest agreed/quotation rate
- `active_budget(branch_id)` / `committed_amount(branch_id)` / `cash_balance(db)` / `supplier_outstanding` / `advances_balance` — finance summary math
- `commitment_split` — budget vs committed vs paid breakdown
- `po_billable(po)` — how much of a PO is billable (received qty × rate)
- `reserve_for_pr` / `convert_reservation` / `release_reservation` / `release_for_po_cancel` — **budget reservation lifecycle**: PR approval reserves budget → PO creation converts reservation to commitment → cancel releases
- `post_payment(...)` — records supplier payment, updates invoice status
- `apply_advances_to_invoice` — applies advance payments to invoices
- `payment_alerts` — due-date/overdue payment warnings
- `finance_summary` — powers the Payments page KPIs

## PO delegation (`core/delegation.py`)

```python
def direct_po_authority(db, user) -> dict:
    # Plant Manager → allowed (mode="primary")
    # else → check active PoDelegation within valid_from..valid_to → allowed (mode="delegated")
    # else → not allowed
```

Direct PO creation requires Plant Manager role OR an active, unexpired delegation record — enforced in `POST /api/pos`.

## Routers (9 files, ~120 endpoints)

| Router | Prefix area | What it does |
|---|---|---|
| `auth.py` | `/api/auth`, `/api/admin`, `/api/branches` | login, me, users/roles CRUD, branches CRUD, settings |
| `master.py` | `/api/categories`, `/api/materials`, `/api/suppliers`, `/api/quotations`, `/api/material-suppliers`, `/api/agreed-rate-history` | master data + supplier quotations with revisions |
| `procurement.py` | `/api/prs`, `/api/pos`, `/api/admin/po-delegation` | PR lifecycle (submit/approve/reject), PO create/action, delegation admin |
| `inward.py` | `/api/gate-entries`, `/api/grns`, `/api/inspections` | gate entry, GRN create (+document upload), QC decide |
| `warehouse.py` | `/api/warehouses`, `/api/locations`, `/api/stock/*`, `/api/audits`, `/api/audit-lines` | warehouses/zones, stock balances/ledger, reserve, transfers, audits |
| `operations.py` | `/api/issue-requests`, `/api/issues`, `/api/returns`, `/api/production-orders`, `/api/finished-goods`, `/api/machines`, `/api/maintenance-orders` | material issue flow, production, FG receipts, maintenance |
| `commercial.py` | `/api/customers`, `/api/billing/*`, `/api/dispatches` | customers, invoices, billing transactions, external sync, dispatches |
| `finance.py` | `/api/finance/*` | budgets, increases, expenditure, reservations, supplier invoices/payments, settings |
| `analytics_routes.py` | `/api/dashboard`, `/api/ai/*`, `/api/reports/*` | dashboard aggregation, run demand analysis, alerts, reports |

Each endpoint follows the same pattern:
```python
@router.post("/api/prs")
def create_pr(payload: PrIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # validate business rules → mutate ORM objects → db.commit() → return serialized dict
```

## Request lifecycle (backend)

```
HTTP request → Uvicorn → FastAPI routing → dependency injection
  (get_db opens session, get_current_user/require_permission auth)
→ Pydantic validates body (auto 422 on failure)
→ endpoint function runs business logic + ORM queries
→ db.commit() (or rollback on exception)
→ return dict → FastAPI serializes to JSON → HTTP response
→ get_db finally: db.close()
```

## Error handling

- `HTTPException(status_code=400/404/403, detail="...")` → JSON `{"detail": "..."}` — frontend shows it as a toast
- Unexpected exceptions → 500; the lifespan try/except keeps `/api/health` alive during DB outages
- Business-rule violations are explicit 400s with human-readable messages (e.g., "Insufficient unreserved stock: available 50 (reserved 250)")
