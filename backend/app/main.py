from contextlib import asynccontextmanager
import jwt
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .config import settings
from .core.security import (
    AccessDeniedException, get_current_user, user_branch_access, user_permissions,
)
from .database import Base, SessionLocal, engine, get_db
from .models.auth import User
from .models.org import Branch
from .routers import analytics_routes, auth, commercial, finance, inward, master, operations, procurement, warehouse
from .seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_database(db)
    except Exception:
        # Allows FastAPI to boot and expose /api/health even before PostgreSQL DB is initialized
        pass
    yield


app = FastAPI(title="Inventory Management System Inventory Management API", version="1.0.0", lifespan=lifespan)


@app.exception_handler(AccessDeniedException)
async def access_denied_handler(request: Request, exc: AccessDeniedException):
    """Handle access denied exceptions with detailed error information."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )

# Endpoints reachable without a token. Everything else under /api requires a valid JWT.
# Branch-level enforcement lives in get_current_user (runs inside the request DB session).
_PUBLIC_API_PATHS = {"/api/health", "/api/auth/login", "/api/auth/demo-session"}


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    path = request.url.path
    if (
        not path.startswith("/api/")
        or path in _PUBLIC_API_PATHS
        or request.method == "OPTIONS"
    ):
        return await call_next(request)

    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return JSONResponse(status_code=401, content={"detail": "Authentication required. Please login."})
    token = auth_header.split(" ", 1)[1].strip()
    try:
        jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except Exception:
        return JSONResponse(status_code=401, content={"detail": "Invalid or expired token"})

    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(master.router)
app.include_router(procurement.router)
app.include_router(inward.router)
app.include_router(warehouse.router)
app.include_router(operations.router)
app.include_router(commercial.router)
app.include_router(finance.router)
app.include_router(analytics_routes.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "inventory-management-api"}


# Bootstrap collections gated behind read permissions. Anything not listed here
# (plants, dashboard) is available to every authenticated user.
_BOOTSTRAP_PERM_KEYS = {
    "material.read": ["categories", "materials"],
    "supplier.read": ["suppliers"],
    "quotation.read": ["quotations"],
    "procurement.read": ["prs", "pos", "poDelegations"],
    "inward.read": ["gateEntries", "grns", "inspections"],
    "warehouse.read": ["warehouses", "locations", "whstock", "ledger", "transfers", "audits", "auditLines"],
    "issue.read": ["issueRequests", "issues", "returns"],
    "production.read": ["prodOrders", "machines", "maintenanceOrders"],
    "finished.read": ["finished"],
    "dispatch.read": ["customers", "invoices", "dispatches"],
    "payment.read": ["financeSummary", "supplierInvoices", "supplierPayments"],
    "budget.read": ["budgets", "budgetReservations", "budgetIncreases"],
    "reports.read": ["reportsSummary"],
    "ai.read": ["aiOverview"],
    "admin.read": ["users", "roles", "settings"],
}


@app.get("/api/bootstrap")
def bootstrap(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Aggregate live PostgreSQL state into the unified shape consumed by the Inventory Management System React store.
    Requires authentication; collections are filtered by the caller's read permissions and
    branch-restricted users are pinned to their assigned branch."""
    # Pin branch-restricted users to an allowed branch when none is requested
    access = user_branch_access(user)
    if not access["all_branches"]:
        if not branch and access["allowed_branches"]:
            b = db.get(Branch, access["allowed_branches"][0])
            if b:
                branch = b.branch_code

    # NOTE: router list functions take a `user` param for permission/branch scoping.
    # The real user is passed explicitly; per-collection results are filtered below.
    audits_data = warehouse.list_audits(branch=branch, db=db, user=user)

    snap = {
        "plants": auth.list_branches(db=db, user=user),
        "categories": master.list_categories(db=db, user=user),
        "materials": master.list_materials(branch=branch, db=db, user=user),
        "suppliers": master.list_suppliers(db=db, user=user),
        "quotations": master.list_quotations(db=db, user=user),
        "prs": procurement.list_prs(branch=branch, db=db, user=user),
        "pos": procurement.list_pos(branch=branch, db=db, user=user),
        "gateEntries": inward.list_gate_entries(branch=branch, db=db, user=user),
        "grns": inward.list_grns(branch=branch, db=db, user=user),
        "inspections": inward.list_inspections(branch=branch, db=db, user=user),
        "warehouses": warehouse.list_warehouses(branch=branch, db=db, user=user),
        "locations": warehouse.list_locations(db=db, user=user),
        "whstock": warehouse.list_stock_balances(branch=branch, db=db, user=user),
        "ledger": warehouse.list_stock_ledger(branch=branch, db=db, user=user),
        "transfers": warehouse.list_transfers(db=db, user=user),
        "issueRequests": operations.list_issue_requests(branch=branch, db=db, user=user),
        "issues": operations.list_issues(branch=branch, db=db, user=user),
        "returns": operations.list_returns(branch=branch, db=db, user=user),
        "finished": operations.list_finished_goods(branch=branch, db=db, user=user),
        "prodOrders": operations.list_production_orders(branch=branch, db=db, user=user),
        "machines": operations.list_machines(branch=branch, db=db, user=user),
        "maintenanceOrders": operations.list_maintenance_orders(branch=branch, db=db, user=user),
        "customers": commercial.list_customers(db=db, user=user),
        "invoices": commercial.list_invoices(branch=branch, db=db, user=user),
        "dispatches": commercial.list_dispatches(branch=branch, db=db, user=user),
        "financeSummary": finance.get_summary_for_bootstrap(branch, db),
        "budgets": finance.list_budgets_for_bootstrap(branch, db),
        "budgetReservations": finance.list_reservations_for_bootstrap(branch, db),
        "budgetIncreases": finance.list_budget_increases_for_bootstrap(branch, db),
        "poDelegations": procurement.delegation_list(db),
        "supplierInvoices": finance.list_supplier_invoices_for_bootstrap(branch, db),
        "supplierPayments": finance.list_supplier_payments_for_bootstrap(branch, db),
        "audits": audits_data["audits"],
        "auditLines": audits_data["auditLines"],
        "users": auth.list_users(db=db, **{"_": user}),
        "roles": auth.list_roles(db=db, **{"_": user}),
        "settings": auth.get_settings(db=db, user=user),
        "dashboard": analytics_routes.get_dashboard(branch=branch, db=db, user=user),
        "aiOverview": analytics_routes.ai_overview(branch=branch, db=db, user=user),
        "reportsSummary": analytics_routes.get_reports(branch=branch, db=db, user=user),
    }

    # Strip collections the caller's roles cannot read
    perms = user_permissions(user)
    if "*" in perms:
        return snap
    allowed = {"plants", "dashboard"}
    for pcode, keys in _BOOTSTRAP_PERM_KEYS.items():
        if pcode in perms:
            allowed.update(keys)
    return {k: v for k, v in snap.items() if k in allowed}
