from datetime import date, timedelta
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models.commercial import AIStockAlert, BillingTransaction
from app.models.inventory import StockLedger
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_inventory.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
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
        login = c.post("/api/auth/login", json={"email": "samiksha.jagdale@inventory.example", "password": "inventory123"})
        assert login.status_code == 200, login.text
        c.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield c, TestingSession
    app.dependency_overrides.clear()


def test_seed_bootstrap_and_dashboard_live_calculations(client):
    c, _ = client
    res = c.get("/api/bootstrap?branch=PLT-01")
    assert res.status_code == 200
    body = res.json()
    assert len(body["materials"]) >= 10
    assert body["dashboard"]["total_value"] > 0
    assert len(body["dashboard"]["movement"]) >= 7
    assert len(body["dashboard"]["topMaterials"]) == 5


def test_duplicate_material_and_category_delete_protection(client):
    c, _ = client
    dup = c.post("/api/materials", json={"code": "RM-001", "name": "Dup Steel", "category": "Raw Material", "unit": "KG", "min": 10, "max": 100})
    assert dup.status_code == 400
    assert "Duplicate" in dup.json()["detail"]

    del_cat = c.delete("/api/categories/CAT-01")
    assert del_cat.status_code == 400


def test_grn_qc_quarantine_and_usable_isolation(client):
    c, SessionCls = client
    mats_before = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    before_usable = mats_before["RM-002"]["stock"]

    # Create partial GRN on PO-4588 (ordered 10,000 RM-002)
    grn = c.post(
        "/api/grns",
        json={
            "po": "PO-4588",
            "material": "RM-002",
            "received": 3000,
            "invoice_qty": 3000,
            "challan": "CH-NEW-01",
            "vehicle": "MH12XX9999",
            "date": date.today().isoformat(),
        },
    )
    assert grn.status_code == 200
    grn_no = grn.json()["id"]

    # Duplicate GRN with same PO + challan must fail
    dup_grn = c.post(
        "/api/grns",
        json={"po": "PO-4588", "material": "RM-002", "received": 100, "challan": "CH-NEW-01", "date": date.today().isoformat()},
    )
    assert dup_grn.status_code == 400

    # Usable stock MUST NOT increase before QC approval; only qc_hold_stock increases
    mats_mid = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    assert mats_mid["RM-002"]["stock"] == before_usable
    assert mats_mid["RM-002"]["qc_hold_stock"] >= 3000

    # Find pending QC created for this GRN and split: 2000 Accepted, 500 Rejected, 500 On Hold
    insp = [q for q in c.get("/api/inspections").json() if q["grn"] == grn_no][0]
    dec = c.post(
        f"/api/inspections/{insp['id']}/decide",
        json={"accepted_qty": 2000, "rejected_qty": 500, "quarantined_qty": 500, "inspector": "P. More", "rejection_reason": "Edge burr"},
    )
    assert dec.status_code == 200

    mats_after = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    assert mats_after["RM-002"]["stock"] == pytest.approx(before_usable + 2000)
    assert mats_after["RM-002"]["rejected_stock"] >= 500


def test_negative_stock_and_reservation_protection(client):
    c, _ = client
    # Reserve 250 out of 300 RM-004 at PLT-01
    res = c.post("/api/stock/reserve", json={"material": "RM-004", "qty": 250, "reference_id": "WO-999", "branch_code": "PLT-01"})
    assert res.status_code == 200

    # Issuing 100 (when only 50 unreserved remain) MUST be rejected
    iss_fail = c.post(
        "/api/issues",
        json={"material": "RM-004", "qty": 100, "dept": "Production", "ref": "WO-999", "date": date.today().isoformat(), "branch_code": "PLT-01"},
    )
    assert iss_fail.status_code == 400

    # Issuing 40 succeeds
    iss_ok = c.post(
        "/api/issues",
        json={"material": "RM-004", "qty": 40, "dept": "Production", "ref": "WO-999", "date": date.today().isoformat(), "branch_code": "PLT-01"},
    )
    assert iss_ok.status_code == 200
    iss_no = iss_ok.json()["id"]

    # Return against original issue enters QC Hold, not usable stock immediately
    ret = c.post("/api/returns", json={"original_issue_no": iss_no, "qty": 10, "return_condition": "Unused"})
    assert ret.status_code == 200
    assert ret.json()["status"] == "Pending QC"


def test_pandas_demand_trend_engine_all_seven_scenarios(client):
    c, SessionCls = client
    res = c.post("/api/ai/analyze")
    assert res.status_code == 200

    alerts = c.get("/api/ai/alerts").json()
    categories = {a["category"] for a in alerts}

    # Verify all 7 core intelligent alert scenarios are detected & explainable
    assert "SUSTAINED_DEMAND_INCREASE" in categories
    assert "BULK_PURCHASE_ISOLATED" in categories
    assert "INCOMING_COVERED" in categories
    assert "LEAD_TIME_RISK" in categories
    assert "SEASONAL_PATTERN" in categories
    assert "BRANCH_REDISTRIBUTION" in categories
    assert "WASTE_PREVENTION" in categories

    # Verify single bulk purchase was NOT discarded from billing history
    with SessionCls() as db:
        bulk_bills = db.scalars(select(BillingTransaction).where(BillingTransaction.qty == 450)).all()
        assert len(bulk_bills) == 1
        # Verify cancelled invoice was excluded from FG-001 sustained demand false alert
        fg1_sustained = [a for a in alerts if a["material_code"] == "FG-001" and a["category"] == "SUSTAINED_DEMAND_INCREASE"]
        assert len(fg1_sustained) == 0

    # Re-running analysis must NOT create duplicate alerts (dedup_key idempotency)
    res2 = c.post("/api/ai/analyze")
    assert res2.status_code == 200
    assert res2.json()["summary"]["created"] == 0
