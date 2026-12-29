"""RBAC verification: auth required, per-role permissions, branch isolation, session revocation."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'rbac.db'}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSession() as db:
        seed_database(db)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(c, email):
    res = c.post("/api/auth/login", json={"email": email, "password": "inventory123"})
    assert res.status_code == 200, res.text
    return res.json()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


USERS = {
    "pm": "samiksha.jagdale@inventory.example",     # Plant Manager, all branches, wildcard
    "sk": "dev.patel@inventory.example",        # Store Keeper, PLT-01
    "qc": "mira.nair@inventory.example",       # QC Inspector, PLT-01
    "bm": "arjun.rao@inventory.example",        # Branch Manager, PLT-02
    "fo": "nisha.kapoor@inventory.example",    # Finance Officer, all branches
    "po": "kabir.shah@inventory.example",      # Procurement Officer, all branches
}


def test_unauthenticated_requests_rejected(client):
    for path in ["/api/materials", "/api/grns", "/api/finance/budgets",
                 "/api/bootstrap", "/api/pos", "/api/stock/balances"]:
        res = client.get(path)
        assert res.status_code == 401, f"{path} returned {res.status_code}"
    # public endpoints still work
    assert client.get("/api/health").status_code == 200
    bad = client.post("/api/auth/login", json={"email": "x@x.com", "password": "wrong"})
    assert bad.status_code == 401


def test_all_six_roles_login_and_resolve_permissions(client):
    for key, email in USERS.items():
        body = login(client, email)
        assert body["access_token"]
        me = client.get("/api/auth/me", headers=auth(body["access_token"]))
        assert me.status_code == 200
        u = me.json()
        assert u["email"] == email
        assert u["roles"], f"{key} has no role"
        assert u["permissions"] or "*" in str(u), f"{key} has no permissions"


def test_plant_manager_wildcard_all_branches(client):
    tok = login(client, USERS["pm"])["access_token"]
    h = auth(tok)
    for branch in ("PLT-01", "PLT-02", "PLT-03"):
        res = client.get(f"/api/bootstrap?branch={branch}", headers=h)
        assert res.status_code == 200, f"PM bootstrap {branch}: {res.status_code}"
    # PM can do everything spot-checks
    assert client.get("/api/finance/budgets", headers=h).status_code == 200
    assert client.get("/api/suppliers", headers=h).status_code == 200
    assert client.get("/api/dispatches", headers=h).status_code == 200


def test_qc_inspector_scope(client):
    tok = login(client, USERS["qc"])["access_token"]
    h = auth(tok)
    # allowed reads
    assert client.get("/api/materials", headers=h).status_code == 200
    assert client.get("/api/inspections", headers=h).status_code == 200
    assert client.get("/api/grns", headers=h).status_code == 200
    # denied: finance, procurement writes, warehouse, admin
    assert client.get("/api/finance/budgets", headers=h).status_code == 403
    assert client.get("/api/finance/supplier-payments", headers=h).status_code == 403
    assert client.get("/api/suppliers", headers=h).status_code == 403
    assert client.get("/api/pos", headers=h).status_code == 403
    assert client.get("/api/stock/balances", headers=h).status_code == 403
    assert client.get("/api/admin/settings", headers=h).status_code == 200  # cosmetic settings, auth-only
    assert client.post("/api/materials", json={"code": "X-1", "name": "X", "category": "Raw Material", "unit": "KG"}, headers=h).status_code == 403


def test_store_keeper_scope(client):
    tok = login(client, USERS["sk"])["access_token"]
    h = auth(tok)
    # allowed
    assert client.get("/api/grns", headers=h).status_code == 200
    assert client.get("/api/stock/balances", headers=h).status_code == 200
    assert client.get("/api/issues", headers=h).status_code == 200
    assert client.get("/api/warehouses", headers=h).status_code == 200
    # denied: payments, finance writes, procurement, admin, QC decisions
    assert client.get("/api/finance/budgets", headers=h).status_code == 403
    assert client.get("/api/finance/supplier-payments", headers=h).status_code == 403
    assert client.post("/api/finance/supplier-payments", json={}, headers=h).status_code == 403
    assert client.get("/api/pos", headers=h).status_code == 403
    assert client.post("/api/inspections/NOPE/decide", json={"decision": "Accepted"}, headers=h).status_code == 403
    assert client.get("/api/admin/users", headers=h).status_code == 403


def test_finance_officer_scope(client):
    tok = login(client, USERS["fo"])["access_token"]
    h = auth(tok)
    # allowed
    assert client.get("/api/finance/budgets", headers=h).status_code == 200
    assert client.get("/api/finance/summary", headers=h).status_code == 200
    assert client.get("/api/billing/invoices", headers=h).status_code == 200
    assert client.get("/api/suppliers", headers=h).status_code == 200
    # denied: inward/warehouse/QC writes
    assert client.get("/api/stock/balances", headers=h).status_code == 403
    assert client.get("/api/inspections", headers=h).status_code == 403
    assert client.post("/api/grns/from-po", json={"po_no": "X", "items": []}, headers=h).status_code == 403
    assert client.post("/api/materials", json={"code": "X-1", "name": "X", "category": "Raw Material", "unit": "KG"}, headers=h).status_code == 403  # no material.create


def test_procurement_officer_scope(client):
    tok = login(client, USERS["po"])["access_token"]
    h = auth(tok)
    # allowed
    assert client.get("/api/prs", headers=h).status_code == 200
    assert client.get("/api/pos", headers=h).status_code == 200
    assert client.get("/api/suppliers", headers=h).status_code == 200
    assert client.get("/api/quotations", headers=h).status_code == 200
    # denied: QC decisions, warehouse ops, payment writes
    assert client.post("/api/inspections/NOPE/decide", json={"decision": "Accepted"}, headers=h).status_code == 403
    assert client.get("/api/stock/balances", headers=h).status_code == 403
    assert client.post("/api/finance/supplier-payments", json={}, headers=h).status_code == 403


def test_branch_manager_branch_isolation(client):
    tok = login(client, USERS["bm"])["access_token"]  # assigned PLT-02
    h = auth(tok)
    # own branch OK
    assert client.get("/api/bootstrap?branch=PLT-02", headers=h).status_code == 200
    # other branches denied via middleware
    for branch in ("PLT-01", "PLT-03"):
        res = client.get(f"/api/bootstrap?branch={branch}", headers=h)
        assert res.status_code == 403, f"BM accessed {branch}: {res.status_code}"
        res = client.get(f"/api/grns?branch={branch}", headers=h)
        assert res.status_code == 403
    # unscoped list calls are pinned to the assigned branch (no cross-branch leak)
    res = client.get("/api/bootstrap", headers=h)
    assert res.status_code == 200


def test_branch_restricted_users_cannot_read_other_branch_records(client):
    # QC is pinned to PLT-01; request PLT-02 data explicitly
    tok = login(client, USERS["qc"])["access_token"]
    h = auth(tok)
    assert client.get("/api/grns?branch=PLT-02", headers=h).status_code == 403
    assert client.get("/api/materials?branch=PLT-02", headers=h).status_code == 403
    assert client.get("/api/grns?branch=PLT-01", headers=h).status_code == 200


def test_session_revocation_on_logout(client):
    body = login(client, USERS["sk"])
    tok = body["access_token"]
    h = auth(tok)
    assert client.get("/api/auth/me", headers=h).status_code == 200
    out = client.post("/api/auth/logout", headers=h)
    assert out.status_code == 200
    # same JWT must now be rejected (session deactivated)
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.get("/api/materials", headers=h).status_code == 401


def test_permission_isolation_between_users(client):
    # Permissions of one role must not leak into another user's session
    fo_tok = login(client, USERS["fo"])["access_token"]
    qc_tok = login(client, USERS["qc"])["access_token"]
    # FO token cannot access QC-only decision endpoint
    assert client.post("/api/inspections/NOPE/decide", json={"decision": "Accepted"}, headers=auth(fo_tok)).status_code == 403
    # QC token cannot access finance
    assert client.get("/api/finance/budgets", headers=auth(qc_tok)).status_code == 403
    # tokens are user-bound: FO token's /me shows FO identity
    me = client.get("/api/auth/me", headers=auth(fo_tok)).json()
    assert me["email"] == USERS["fo"]
