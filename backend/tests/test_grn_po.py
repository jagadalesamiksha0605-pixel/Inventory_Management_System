from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models.master import Material
from app.models.procurement import PurchaseOrder, PurchaseOrderItem
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_grn_po.db"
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


def _grn_payload(po, challan, items, **kw):
    body = {
        "po": po,
        "challan": challan,
        "received_date": date.today().isoformat(),
        "items": items,
    }
    body.update(kw)
    return body


def test_receipt_items_context(client):
    c, _ = client
    res = c.get("/api/pos/PO-4588/receipt-items")
    assert res.status_code == 200
    body = res.json()
    assert body["po_no"] == "PO-4588"
    assert body["supplier"]
    assert body["branch_code"] == "PLT-01"
    assert body["order_date"]
    assert body["expected_delivery_date"]
    assert len(body["items"]) == 1
    it = body["items"][0]
    assert it["ordered_qty"] == 10000
    assert it["received_qty"] == 0
    assert it["pending_qty"] == 10000
    assert it["unit_rate"] == 300
    assert it["material"] == "RM-002"
    assert it["uom"]

    # Closed PO cannot be received
    assert c.get("/api/pos/PO-4586/receipt-items").status_code == 400
    # Unknown PO -> 404
    assert c.get("/api/pos/PO-XXXX/receipt-items").status_code == 404


def test_partial_grns_recalculate_pending(client):
    c, _ = client
    ctx = c.get("/api/pos/PO-4588/receipt-items").json()
    poi = ctx["items"][0]["po_item_id"]

    # First partial GRN: 4000 of 10000
    g1 = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-100", [{"po_item_id": poi, "received_qty": 4000}]))
    assert g1.status_code == 200
    assert g1.json()["received"] == 4000
    assert g1.json()["item_count"] == 1
    assert g1.json()["status"] == "Pending QC"

    # Context recalculates: received 4000, pending 6000
    ctx2 = c.get("/api/pos/PO-4588/receipt-items").json()
    assert ctx2["items"][0]["received_qty"] == 4000
    assert ctx2["items"][0]["pending_qty"] == 6000
    assert ctx2["status"] == "Partially Received"

    # Second GRN completes the PO
    g2 = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-102", [{"po_item_id": poi, "received_qty": 6000}]))
    assert g2.status_code == 200

    # PO now Closed - no more receipts
    assert c.get("/api/pos/PO-4588/receipt-items").status_code == 400
    assert c.post(
        "/api/grns/from-po",
        json=_grn_payload("PO-4588", "DC-103", [{"po_item_id": poi, "received_qty": 1}]),
    ).status_code == 400


def test_over_receipt_and_validation(client):
    c, _ = client
    ctx = c.get("/api/pos/PO-4588/receipt-items").json()
    poi = ctx["items"][0]["po_item_id"]

    # Exceeds pending -> 400
    over = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-X1", [{"po_item_id": poi, "received_qty": 10001}]))
    assert over.status_code == 400
    assert "exceeds pending" in over.json()["detail"].lower()

    # Zero qty -> 422 (pydantic gt=0)
    zero = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-X2", [{"po_item_id": poi, "received_qty": 0}]))
    assert zero.status_code == 422

    # Empty items -> 422
    empty = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-X3", []))
    assert empty.status_code == 422

    # Duplicate challan on same PO -> 400
    ok = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-DUP", [{"po_item_id": poi, "received_qty": 100}]))
    assert ok.status_code == 200
    dup = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-DUP", [{"po_item_id": poi, "received_qty": 100}]))
    assert dup.status_code == 400
    assert "Duplicate" in dup.json()["detail"]

    # PO item from another PO -> 400
    ctx_other = c.get("/api/pos/PO-4587/receipt-items").json()
    other_item = ctx_other["items"][0]["po_item_id"]
    wrong = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-X4", [{"po_item_id": other_item, "received_qty": 10}]))
    assert wrong.status_code == 400


def test_multi_item_grn_and_qc_flow(client):
    c, SessionCls = client
    # Add a second line to PO-4587 (RM-001 ordered 25000, received 10000 -> pending 15000)
    with SessionCls() as db:
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == "PO-4587"))
        mat = db.scalar(select(Material).where(Material.sku == "RM-002"))
        poi2 = PurchaseOrderItem(po_id=po.id, material_id=mat.id, ordered_qty=500, received_qty=0, unit_rate=300)
        db.add(poi2)
        db.commit()
        new_item_id = poi2.id

    ctx = c.get("/api/pos/PO-4587/receipt-items").json()
    assert len(ctx["items"]) == 2
    item_rm001 = next(i for i in ctx["items"] if i["material"] == "RM-001")
    item_rm002 = next(i for i in ctx["items"] if i["material"] == "RM-002")
    assert item_rm001["pending_qty"] == 15000
    assert item_rm002["pending_qty"] == 500

    mats_before = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    usable_before = mats_before["RM-002"]["stock"]

    # Multi-item GRN: 100 RM-001 + 200 RM-002
    res = c.post(
        "/api/grns/from-po",
        json=_grn_payload(
            "PO-4587",
            "DC-MULTI",
            [
                {"po_item_id": item_rm001["po_item_id"], "received_qty": 100, "batch_no": "B-RM001-1"},
                {"po_item_id": item_rm002["po_item_id"], "received_qty": 200, "batch_no": "B-RM002-1"},
            ],
            challan_date=date.today().isoformat(),
            vehicle="MH12ZZ0001",
            remarks="Multi-line receipt test",
        ),
    )
    assert res.status_code == 200
    grn = res.json()
    assert grn["item_count"] == 2
    assert grn["received"] == 300
    assert grn["challan_date"] == date.today().isoformat()
    assert grn["remarks"] == "Multi-line receipt test"
    assert grn["vehicle"] == "MH12ZZ0001"
    assert grn["received_by"]

    # Usable stock must NOT increase before QC
    mats_mid = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    assert mats_mid["RM-002"]["stock"] == usable_before
    assert mats_mid["RM-002"]["qc_hold_stock"] >= 200

    # Two QC inspections auto-created, one per line
    insps = [q for q in c.get("/api/inspections").json() if q["grn"] == grn["id"]]
    assert len(insps) == 2
    insp_rm001 = next(q for q in insps if q["material"] == "RM-001")
    insp_rm002 = next(q for q in insps if q["material"] == "RM-002")

    # Decide first line -> GRN becomes Partially Inspected
    d1 = c.post(f"/api/inspections/{insp_rm001['id']}/decide", json={"accepted_qty": 100, "rejected_qty": 0, "quarantined_qty": 0, "inspector": "P. More"})
    assert d1.status_code == 200
    grn_mid = next(g for g in c.get("/api/grns").json() if g["id"] == grn["id"])
    assert grn_mid["status"] == "Partially Inspected"
    line001 = next(i for i in grn_mid["items"] if i["material"] == "RM-001")
    line002 = next(i for i in grn_mid["items"] if i["material"] == "RM-002")
    assert line001["accepted_qty"] == 100
    assert line002["accepted_qty"] == 0

    # Decide second line -> all accepted -> GRN Accepted
    d2 = c.post(f"/api/inspections/{insp_rm002['id']}/decide", json={"accepted_qty": 200, "rejected_qty": 0, "quarantined_qty": 0, "inspector": "P. More"})
    assert d2.status_code == 200
    grn_fin = next(g for g in c.get("/api/grns").json() if g["id"] == grn["id"])
    assert grn_fin["status"] == "Accepted"
    line002_fin = next(i for i in grn_fin["items"] if i["material"] == "RM-002")
    assert line002_fin["accepted_qty"] == 200

    # Usable stock increased by accepted qty only
    mats_after = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    assert mats_after["RM-002"]["stock"] == pytest.approx(usable_before + 200)


def test_rejected_qc_does_not_enter_usable(client):
    c, _ = client
    ctx = c.get("/api/pos/PO-4588/receipt-items").json()
    poi = ctx["items"][0]["po_item_id"]
    res = c.post("/api/grns/from-po", json=_grn_payload("PO-4588", "DC-REJ", [{"po_item_id": poi, "received_qty": 500}]))
    assert res.status_code == 200
    grn_no = res.json()["id"]

    mats_before = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    usable_before = mats_before["RM-002"]["stock"]
    rejected_before = mats_before["RM-002"].get("rejected_stock", 0)

    insp = [q for q in c.get("/api/inspections").json() if q["grn"] == grn_no][0]
    dec = c.post(f"/api/inspections/{insp['id']}/decide", json={"accepted_qty": 0, "rejected_qty": 500, "quarantined_qty": 0, "inspector": "P. More", "rejection_reason": "Damaged"})
    assert dec.status_code == 200

    mats_after = {m["code"]: m for m in c.get("/api/materials?branch=PLT-01").json()}
    assert mats_after["RM-002"]["stock"] == pytest.approx(usable_before)
    assert mats_after["RM-002"].get("rejected_stock", 0) >= rejected_before + 500
