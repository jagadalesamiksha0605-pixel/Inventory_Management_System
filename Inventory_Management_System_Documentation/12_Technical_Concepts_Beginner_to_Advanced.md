# 12 — Technical Concepts: Beginner → Advanced (with Java comparisons)

Your background is Java. Below, every concept used in Inventory Management System is explained simply, with a Java parallel where useful.

---

## A. Python fundamentals (as used in Inventory Management System)

### Variables & dynamic typing
Python variables have no declared type — the type is inferred from the value.
```python
po_no = "PO-0001"        # str
qty = 500                # int
delta = Decimal("12.5")  # Decimal — chosen for money/qty precision
```
**Java:** `String poNo = "PO-0001";` — Java requires the type first. Python does not.

### Data types actually used
- `str`, `int`, `float` — basic
- `Decimal` (from `decimal`) — used in `transactions.py` for stock quantities so `0.1 + 0.2` doesn't produce float errors
- `datetime`, `date`, `timedelta`, `timezone` — all dates stored timezone-aware UTC
- `dict` — used everywhere as JSON-like objects
- `list`, `tuple` — `tuple[int, int]` used as dict keys like `(branch_id, material_id)` in analytics
- `None` — Python's null
- `bool`

### Collections
```python
d = {"USABLE": zone, "QC_HOLD": qc_zone}   # dict — key→value, like Java HashMap
pairs = [(1, 2), (3, 4)]                    # list of tuples
```
**Java:** `Map<String, Zone>`, `List<int[]>` — Python is more concise; no generics syntax needed.

### Functions
```python
def post_stock_movement(db: Session, *, branch_id: int, qty_delta: float, ...) -> StockLedger:
```
- `*` after `db` makes everything after it **keyword-only** — callers must write `qty_delta=5`, never positional. Prevents argument-order bugs.
- `-> StockLedger` is a **type hint** (not enforced — documentation + IDE help).
- **Java:** `public StockLedger postStockMovement(Session db, int branchId, ...)` — Java enforces types at compile time; Python hints are optional.

### Classes & objects
SQLAlchemy models are classes:
```python
class Material(Base):
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True)
    sku = Column(String, unique=True)
```
**Java:** like a JPA `@Entity` class, but the table name and columns are declared as class attributes, not annotations on fields.

### Inheritance
`class Base(DeclarativeBase)` — every model inherits table-creation machinery. Also `StockLedger(Base)` etc.
**Java:** `extends` — same idea.

### Exception handling
```python
try:
    user = db.get(User, int(payload["sub"]))
except jwt.PyJWTError as exc:
    raise HTTPException(status_code=401, detail="Invalid token") from exc
```
- `as exc` binds the exception; `raise ... from exc` preserves the original cause (like Java's `throw new X(e)`).
- FastAPI turns `HTTPException` into the correct HTTP status + JSON `{"detail": ...}`.

### Modules, packages, imports
`backend/app/` is a package (folders with `__init__.py`). Imports use dots like Java packages:
```python
from ..models.inventory import StockBalance   # parent package
from .database import get_db                  # same package
```
**Java:** `import com.inventory.models.Inventory.StockBalance` — nearly identical concept.

### Decorators — THE key Python concept in FastAPI
```python
@router.post("/api/prs")
def create_pr(...): ...
```
A decorator is a function that wraps another function. `@router.post(...)` registers `create_pr` as a POST handler. Other decorators used: `@app.get`, `@asynccontextmanager`, SQLAlchemy's `@property`-style column definitions.
**Java:** closest analogue is **annotations** (`@PostMapping`) + reflection — but Python decorators actually *execute* and return a wrapped function at definition time.

### Lambda & comprehensions
```python
perms = {perm.code for role in user.roles for perm in role.permissions}  # set comprehension
```
List/set/dict comprehensions = Java Streams `.map().collect()` condensed.

### Type hints & Optional
```python
def resolve_branch_and_warehouse(db, branch_id: int | None = None) -> tuple[Branch, Warehouse]:
```
`int | None` = "int or None" (Python 3.10+ syntax; older code used `Optional[int]`).

### Async & await
FastAPI endpoints can be `async def`; `await` suspends without blocking. **Inventory Management System uses mostly synchronous `def` endpoints** — FastAPI runs them in a threadpool automatically, which is simpler and fine for DB-bound work.
**Java:** `CompletableFuture`/virtual threads — conceptually similar non-blocking idea, but Inventory Management System mostly doesn't need it.

### Virtual environments, pip, requirements.txt
- `venv`/virtualenv isolates project packages (like a per-project Maven repo)
- `pip install -r requirements.txt` installs pinned deps (like `mvn install` reading pom.xml)
- `requirements.txt` lists: fastapi, uvicorn, sqlalchemy, psycopg, alembic, pydantic-settings, pandas, numpy, python-multipart, pyjwt, pwdlib, pytest, httpx

### Environment variables & config
`backend/.env` → `config.py` `Settings(BaseSettings)` reads `database_url`, `jwt_secret`, `jwt_expire_minutes`, `upload_dir`. Never hardcoded secrets in code.

### File handling
`python-multipart` enables file uploads — used by `POST /api/grns/{grn_no}/document` (GRN scanned documents) saved under `uploads/`.

### pandas (analytics engine)
DataFrames = in-memory tables. Operations used in Inventory Management System:
- `df.groupby(["branch_id","material_id"])` — aggregate per key (like SQL GROUP BY)
- `df[(df.col >= a) & (df.col <= b)]` — filtering (like WHERE)
- `df["qty"].sum()`, `.mean()`, `.clip(lower=0)` — aggregates
- `pd.to_datetime`, `pd.Timedelta` — date arithmetic for 15-day windows
- `.iterrows()`, `.to_dict(orient="records")` — convert to Python dicts for JSON

---

## B. FastAPI concepts

- **API** = contract: client asks, server answers over HTTP.
- **REST** = style: resources (`/api/materials`) + methods (GET/POST/PUT/DELETE).
- **Framework** = code that handles HTTP parsing, routing, validation so you write only business logic. FastAPI = modern Python framework; **Spring Boot is the Java equivalent**.
- **Endpoint** = a URL+method pair mapped to a Python function via decorator.
- **Route decorator** `@router.get("/api/materials")` — registers the function.
- **Pydantic** = validation library: you declare a class with typed fields; FastAPI auto-validates the JSON body and returns 422 on bad input. Like a stricter version of what you'd hand-write in a servlet.
- **Dependency injection** `Depends(get_db)` / `Depends(get_current_user)` / `Depends(require_permission("issue.write"))` — FastAPI calls these before your function and passes results as arguments. `get_db` yields a DB session and closes it after; `get_current_user` resolves JWT→User; `require_permission` enforces RBAC.
- **Serialization** — Python objects → JSON automatically (FastAPI uses pydantic/jsonable_encoder).
- **Middleware** — `CORSMiddleware` added in `main.py` lets the browser on :5173 call :8000.
- **Uvicorn** = ASGI server that actually listens on a socket and runs the FastAPI app (like Tomcat/Jetty for Java, but lighter).
- **ASGI** = the async Python server interface standard (like Servlet API but async-first).
- **Swagger/OpenAPI** — FastAPI auto-generates interactive docs at `/docs` from your routes and type hints.
- **HTTP status codes** — 200 OK, 201, 400 bad input, 401 unauthenticated, 403 forbidden, 404 not found, 422 validation error. Inventory Management System uses `HTTPException(status_code=..., detail=...)`.

---

## C. React & JavaScript

- **React** = UI library: you describe UI as a function of state; React re-renders changed parts. Think of it as a component tree, not manual DOM manipulation like old JSP/servlets.
- **Component** = reusable function returning JSX. `function KpiCard({icon,label,value}) {...}`.
- **JSX** = HTML-like syntax inside JavaScript — compiled by Vite/Babel into `React.createElement` calls.
- **Props** = inputs to a component (like constructor args / method params).
- **State** `useState` = component memory; changing it re-renders. `const [count, setCount] = useState(0)`.
- **useEffect** = side effects (API calls, listeners) that run after render; dependency array controls re-run.
- **Context API / StoreProvider** = app-wide state without prop-drilling. `store.jsx` creates `Ctx`, `StoreProvider` holds `data`, `ui`, `toast`, and exposes via `useStore()` hook to every page.
- **React Router** (`react-router-dom`) = client-side routing: `<Routes><Route path="/" element={<Dashboard/>}/></Routes>` — URL changes without page reload.
- **Hooks** = functions starting with `use` that let functional components use state/effects/context (`useState`, `useEffect`, `useContext`, `useCallback`, `useRef`, custom `useTilt`).
- **Event handling** = `onClick={fn}`, `onChange={e => setX(e.target.value)}` — synthetic events, camelCase props.
- **Conditional rendering** = `{cond && <X/>}`, `{cond ? <A/> : <B/>}`.
- **Lists & keys** = `items.map(i => <Row key={i.id}/>)` — `key` helps React track identity.
- **Controlled forms** = input `value` bound to state + `onChange` updates it (React controlled component).
- **Promises / async-await** — `async function refresh(){ const snap = await apiGet(...) }`. `api.js` `request()` is async, uses `fetch`.
- **Fetch** = browser's built-in HTTP client (no axios in this project — verified: only `fetch` is used).
- **Data loading pattern** — `useEffect(() => { refresh(ui.plant) }, [ui.plant])` → loading spinner → setData → re-render.
- **State management** — no Redux; a single Context (`StoreProvider`) + per-page local state.

---

## D. PostgreSQL & SQLAlchemy

- **Relational DB** = data in tables with rows/columns and enforced relationships. PostgreSQL = the server; `existing configured PostgreSQL database` = the database.
- **Table/row/column** — `materials` table, each row = one material, columns = sku, name, min_stock...
- **Primary key (PK)** = unique row id (`id` column, auto-increment).
- **Foreign key (FK)** = column pointing to another table's PK (`material_id` → `materials.id`) — enforces referential integrity.
- **Relationships** — one material has many `material_suppliers`, one PR has many `purchase_requisition_items`, etc.
- **Joins** — SQL `JOIN` combines tables; SQLAlchemy does this via relationships/`select(...).join(...)`.
- **Constraints** — `unique=True`, `CheckConstraint` (e.g., `received_qty <= ordered_qty`), `nullable=False`.
- **Indexes** — speed up lookups on frequently filtered columns.
- **Normalization** — splitting data into related tables to avoid duplication (materials vs material_suppliers vs supplier_quotations).
- **Transactions & ACID** — a transaction is a unit of work that is **A**tomic (all-or-nothing), **C**onsistent, **I**solated, **D**urable. `post_stock_movement` updates balance + inserts ledger in one transaction — if it fails, both roll back.
- **Commit / rollback** — `db.commit()` saves permanently; on exception SQLAlchemy rolls back automatically when the session closes.
- **Connection pooling** — `create_engine(..., pool_pre_ping=True)` keeps warm DB connections and checks they're alive before reuse.
- **SQLAlchemy ORM** = maps Python classes to tables so you write `db.scalar(select(Material).where(...))` instead of raw SQL. Like JPA/Hibernate.
- **CRUD** = Create, Read, Update, Delete — the four basic operations every module performs.
- **Aggregate functions** — `func.sum()`, `func.coalesce()` used in `get_usable_availability` (`SELECT SUM(on_hand_qty), SUM(reserved_qty) ... GROUP BY`).
- **Stock ledger pattern** — `stock_ledger` is an append-only log of every quantity change; `stock_balances` is the current-state cache kept in sync by `post_stock_movement`.

---

## E. Software architecture concepts (what Inventory Management System actually implements)

- **Client-server** — React in browser = client; FastAPI = server.
- **Three-tier** — Presentation (React) → Application (FastAPI business logic) → Data (PostgreSQL). All three exist.
- **MVC-ish** — Routers ≈ controllers, models ≈ models, React components ≈ views (not strict MVC but separation of concerns holds).
- **ORM** — SQLAlchemy sits between Python objects and SQL.
- **Separation of concerns** — `models/` (data shape), `routers/` (HTTP endpoints), `core/` (shared business logic), `analytics/` (demand engine), `seed.py` (demo data).
- **RBAC (Role-Based Access Control)** — `users` → `user_roles` → `roles` → `role_permissions` → `permissions`. `require_permission("issue.write")` checks before allowing.
- **JWT auth** — login returns a signed token; client stores it in `localStorage` and sends `Authorization: Bearer <token>`; `get_current_user` validates it.
- **Business logic layer** — `core/transactions.py` (stock movements), `core/payments.py` (finance math), `core/delegation.py` (PO authority) — routers call these, they don't duplicate logic.
- **Request-response lifecycle** — see file 15.
- **What is NOT implemented:** microservices, message queues, caching layer, real-time websockets, ML model training (analytics is rule-based pandas — see file 08), distributed transactions, row-level security in DB.
