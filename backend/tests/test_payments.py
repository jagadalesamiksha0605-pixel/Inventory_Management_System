"""End-to-end tests for the Supplier Payment module:
recording, advances, partial application, reversal, audit trail and finance consistency."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models.finance import SupplierAdvanceApplication, SupplierInvoice, SupplierPayment
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_payments.db"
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


def _open_invoice(c):
    """Return the seeded supplier invoice that still has an outstanding balance."""
    invs = c.get("/api/finance/supplier-invoices").json()
    open_invs = [i for i in invs if i["status"] in ("Recorded", "Partially Paid") and i["outstanding"] > 0]
    assert open_invs, "seed data should contain an unpaid supplier invoice"
    return open_invs[0]


def _pay(c, **kw):
    payload = {
        "supplier": kw.pop("supplier"),
        "payment_type": kw.pop("payment_type", "Regular"),
        "amount": kw.pop("amount"),
        "payment_date": kw.pop("payment_date", date.today().isoformat()),
        "mode": kw.pop("mode", "Bank Transfer"),
        "invoice_no": kw.pop("invoice_no", None),
        "po_no": kw.pop("po_no", None),
        "reference_no": kw.pop("reference_no", None),
        "remarks": kw.pop("remarks", None),
        "branch_code": kw.pop("branch_code", "PLT-01"),
    }
    payload.update(kw)
    return c.post("/api/finance/supplier-payments", json=payload)


def _invoice_state(c, inv_no):
    return next(i for i in c.get("/api/finance/supplier-invoices").json() if i["id"] == inv_no)


def _advances_balance(c):
    return c.get("/api/finance/summary?branch=PLT-01").json()["supplier_advances"]


def _cash_balance(c):
    return c.get("/api/finance/settings").json()["cash_balance"]


def test_record_regular_payment_and_overpayment_rejected(client):
    c, _ = client
    inv = _open_invoice(c)
    outstanding = inv["outstanding"]

    ok = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=1000)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "Recorded"
    assert ok.json()["payment_type"] == "Regular"

    state = _invoice_state(c, inv["id"])
    assert state["paid"] == pytest.approx(1000)
    assert state["outstanding"] == pytest.approx(outstanding - 1000)
    assert state["status"] == "Partially Paid"

    too_much = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=outstanding)
    assert too_much.status_code == 400
    assert "exceeds invoice outstanding" in too_much.json()["detail"]

    # regular payment without invoice must fail
    no_inv = _pay(c, supplier=inv["supplier"], amount=10)
    assert no_inv.status_code == 400


def test_advance_payment_and_partial_then_full_application(client):
    c, SessionCls = client
    inv = _open_invoice(c)
    supplier = inv["supplier"]
    # find a PO of this supplier for the advance reference
    pos = [p for p in c.get("/api/bootstrap?branch=PLT-01").json()["pos"] if p["supplier"] == supplier and p["status"] not in ("Draft", "Cancelled")]
    assert pos, "supplier should have an open PO"
    po_no = pos[0]["id"]

    base_adv = _advances_balance(c)
    cash0 = _cash_balance(c)

    adv = _pay(c, supplier=supplier, payment_type="Advance", po_no=po_no, amount=5000, reference_no="ADV-T1")
    assert adv.status_code == 200, adv.text
    assert _advances_balance(c) == pytest.approx(base_adv + 5000)
    # advance alone does not touch the invoice
    assert _invoice_state(c, inv["id"])["paid"] == pytest.approx(inv["paid"])

    # partial application
    part = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={"amount": 2000})
    assert part.status_code == 200, part.text
    assert part.json()["advance_applied"] == pytest.approx(2000)
    state = _invoice_state(c, inv["id"])
    assert state["paid"] == pytest.approx(inv["paid"] + 2000)
    assert state["status"] == "Partially Paid"
    assert _advances_balance(c) == pytest.approx(base_adv + 3000)

    # application larger than outstanding rejected
    huge = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={"amount": state["outstanding"] + 1})
    assert huge.status_code == 400

    # application larger than remaining advance rejected (4000 > 3000 left, but < outstanding)
    too_big = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={"amount": 4000})
    assert too_big.status_code == 400
    assert "Insufficient unapplied advance" in too_big.json()["detail"]

    # full remaining application (no amount -> FIFO up to outstanding)
    full = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={})
    assert full.status_code == 200, full.text
    assert full.json()["advance_applied"] == pytest.approx(3000)
    assert _advances_balance(c) == pytest.approx(base_adv)

    # advance fully consumed -> second application is a no-op
    again = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={})
    assert again.status_code == 200
    assert again.json()["advance_applied"] == 0

    # audit rows exist
    with SessionCls() as db:
        apps = db.scalars(select(SupplierAdvanceApplication)).all()
        assert len(apps) == 2
        assert {a.status for a in apps} == {"Applied"}
        assert sum(float(a.amount) for a in apps) == pytest.approx(5000)


def test_reverse_regular_payment_restores_invoice_and_blocks_double_reversal(client):
    c, _ = client
    inv = _open_invoice(c)
    outstanding = inv["outstanding"]

    pay = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=outstanding, reference_no="REG-T1")
    assert pay.status_code == 200
    pay_no = pay.json()["id"]
    assert _invoice_state(c, inv["id"])["status"] == "Paid"

    cash_before = _cash_balance(c)

    # reversal requires a reason
    no_reason = c.post(f"/api/finance/supplier-payments/{pay_no}/reverse", json={"reason": "  "})
    assert no_reason.status_code == 400

    rev = c.post(f"/api/finance/supplier-payments/{pay_no}/reverse", json={"reason": "Duplicate entry"})
    assert rev.status_code == 200, rev.text
    body = rev.json()
    assert body["status"] == "Reversed"
    assert body["reversal_reason"] == "Duplicate entry"
    assert body["reversed_at"]
    assert body["reversed_by"]

    state = _invoice_state(c, inv["id"])
    assert state["paid"] == pytest.approx(inv["paid"])
    assert state["outstanding"] == pytest.approx(outstanding)
    assert state["status"] == inv["status"]  # seed invoice starts unpaid -> back to Recorded

    # cash balance restored (reversed payment no longer subtracted)
    assert _cash_balance(c) == pytest.approx(cash_before + outstanding)

    # record stays in the list, marked Reversed - never deleted
    payments = c.get("/api/finance/supplier-payments").json()
    assert any(p["id"] == pay_no and p["status"] == "Reversed" for p in payments)

    # second reversal rejected
    again = c.post(f"/api/finance/supplier-payments/{pay_no}/reverse", json={"reason": "again"})
    assert again.status_code == 400
    assert "already reversed" in again.json()["detail"]


def test_reverse_advance_reverses_applications_and_restores_invoice(client):
    c, SessionCls = client
    inv = _open_invoice(c)
    supplier = inv["supplier"]
    pos = [p for p in c.get("/api/bootstrap?branch=PLT-01").json()["pos"] if p["supplier"] == supplier and p["status"] not in ("Draft", "Cancelled")]
    po_no = pos[0]["id"]

    adv = _pay(c, supplier=supplier, payment_type="Advance", po_no=po_no, amount=4000, reference_no="ADV-T2")
    assert adv.status_code == 200
    adv_no = adv.json()["id"]
    base_adv = _advances_balance(c)

    app = c.post(f"/api/finance/supplier-invoices/{inv['id']}/apply-advance", json={"amount": 4000})
    assert app.status_code == 200
    assert app.json()["advance_applied"] == pytest.approx(4000)
    assert _invoice_state(c, inv["id"])["paid"] == pytest.approx(inv["paid"] + 4000)

    rev = c.post(f"/api/finance/supplier-payments/{adv_no}/reverse", json={"reason": "Advance no longer needed"})
    assert rev.status_code == 200, rev.text
    assert rev.json()["status"] == "Reversed"

    # invoice fully restored, advance balance restored to pre-advance level
    state = _invoice_state(c, inv["id"])
    assert state["paid"] == pytest.approx(inv["paid"])
    assert _advances_balance(c) == pytest.approx(base_adv - 4000)

    with SessionCls() as db:
        apps = db.scalars(select(SupplierAdvanceApplication)).all()
        assert len(apps) == 1
        assert apps[0].status == "Reversed"
        assert apps[0].reversal_reason == "Advance no longer needed"
        assert apps[0].reversed_at is not None

        pay = db.scalar(select(SupplierPayment).where(SupplierPayment.payment_no == adv_no))
        assert pay.status == "Reversed"
        assert pay.reversal_reason == "Advance no longer needed"


def _expenditure(c):
    return c.get("/api/finance/expenditure").json()


def _invoice_outstanding_by(c, key_field):
    """Sum of outstanding over payable invoices grouped by 'supplier' or 'po'."""
    out = {}
    for i in c.get("/api/finance/supplier-invoices").json():
        if i["status"] not in ("Recorded", "Partially Paid"):
            continue
        k = i[key_field]
        out[k] = out.get(k, 0.0) + float(i["outstanding"])
    return out


def test_expenditure_pending_matches_invoice_outstanding(client):
    """Supplier-Wise Expenditure 'Pending Payable' must equal the sum of supplier
    invoice outstanding balances - identical to Payment Tracking and
    /api/finance/summary supplier_outstanding. Ordered/received PO value is
    commitment context only and must never inflate payables."""
    c, _ = client
    inv = _open_invoice(c)
    supplier = inv["supplier"]

    inv_by_sup = _invoice_outstanding_by(c, "supplier")
    inv_by_po = _invoice_outstanding_by(c, "po")
    summary_outstanding = c.get("/api/finance/summary?branch=PLT-01").json()["supplier_outstanding"]

    exp = _expenditure(c)

    # Every supplier row's pending == that supplier's invoice outstanding
    for s in exp["suppliers"]:
        assert s["pending"] == pytest.approx(inv_by_sup.get(s["supplier"], 0.0))
    # Every PO row's pending == that PO's invoice outstanding (0 when uninvoiced)
    for p in exp["pos"]:
        assert p["pending"] == pytest.approx(inv_by_po.get(p["po"], 0.0))
    # Total pending across suppliers == finance summary supplier_outstanding
    assert sum(s["pending"] for s in exp["suppliers"]) == pytest.approx(summary_outstanding)

    # Uninvoiced received value must NOT appear as payable (PO commitment only)
    for p in exp["pos"]:
        assert p["pending"] <= p["invoiced"] + 0.01

    # Partial payment reduces pending by exactly the paid amount
    pay = _pay(c, supplier=supplier, invoice_no=inv["id"], amount=300000, reference_no="EXP-T1")
    assert pay.status_code == 200
    exp1 = _expenditure(c)
    sup1 = next(s for s in exp1["suppliers"] if s["supplier"] == supplier)
    assert sup1["pending"] == pytest.approx(inv_by_sup[supplier] - 300000)

    # Reversal restores the payable figure exactly
    rev = c.post(f"/api/finance/supplier-payments/{pay.json()['id']}/reverse", json={"reason": "test"})
    assert rev.status_code == 200
    exp2 = _expenditure(c)
    sup2 = next(s for s in exp2["suppliers"] if s["supplier"] == supplier)
    assert sup2["pending"] == pytest.approx(inv_by_sup[supplier])


def test_grn_to_invoice_advance_payment_expenditure_reversal(client):
    """Full cross-module workflow on a SECOND supplier (Meridian Alloy Supply / PO-4588):
    GRN receipt -> supplier invoice -> seeded advance auto-applied ->
    regular payment -> expenditure pending == invoice outstanding ->
    reversals restore every figure."""
    c, SessionCls = client
    today = date.today().isoformat()

    # 1. Partial GRN receipt on PO-4588 (RM-002, ordered 10000, received 0)
    grn = c.post("/api/grns", json={
        "po": "PO-4588", "material": "RM-002", "received": 4000, "invoice_qty": 4000,
        "challan": "CH-TEST-1", "vehicle": "MH00XX0001", "date": today,
    })
    assert grn.status_code == 200, grn.text

    # 2. Supplier invoice auto-creates and consumes the seeded 150000 advance (FIFO)
    inv = c.post("/api/finance/supplier-invoices", json={
        "supplier": "Meridian Alloy Supply", "po_no": "PO-4588", "invoice_date": today,
    })
    assert inv.status_code == 200, inv.text
    inv_no = inv.json()["id"]
    total = inv.json()["total"]           # 4000 x 300 = 1,200,000
    assert total == pytest.approx(1200000)
    assert inv.json()["paid"] == pytest.approx(150000)   # advance auto-applied
    assert inv.json()["status"] == "Partially Paid"
    assert _advances_balance(c) == pytest.approx(0)      # fully consumed

    # 3. Regular partial payment on top
    pay = _pay(c, supplier="Meridian Alloy Supply", invoice_no=inv_no, amount=300000, reference_no="HCL-REG-1")
    assert pay.status_code == 200, pay.text
    state = _invoice_state(c, inv_no)
    assert state["paid"] == pytest.approx(450000)
    assert state["outstanding"] == pytest.approx(total - 450000)

    # 4. Expenditure pending for Meridian Alloy Supply == invoice outstanding (not PO value)
    exp = _expenditure(c)
    sup_row = next(s for s in exp["suppliers"] if s["supplier"] == "Meridian Alloy Supply")
    po_row = next(p for p in exp["pos"] if p["po"] == "PO-4588")
    expected_out = total - 450000
    assert po_row["pending"] == pytest.approx(expected_out)
    assert po_row["invoiced"] == pytest.approx(total)
    assert sup_row["pending"] == pytest.approx(expected_out)
    # Ordered value (30L) is commitment context, NOT payable
    assert po_row["amount"] == pytest.approx(3000000)
    assert po_row["pending"] < po_row["amount"]

    # 5. Reverse the regular payment -> outstanding restored
    rev1 = c.post(f"/api/finance/supplier-payments/{pay.json()['id']}/reverse", json={"reason": "wrong amount"})
    assert rev1.status_code == 200
    assert _invoice_state(c, inv_no)["outstanding"] == pytest.approx(total - 150000)

    # 6. Reverse the advance -> its application is undone, invoice drops by 150000
    pays = c.get("/api/finance/supplier-payments").json()
    adv_no = next(p["id"] for p in pays if p["supplier"] == "Meridian Alloy Supply" and p["payment_type"] == "Advance")
    rev2 = c.post(f"/api/finance/supplier-payments/{adv_no}/reverse", json={"reason": "advance recalled"})
    assert rev2.status_code == 200
    state = _invoice_state(c, inv_no)
    assert state["paid"] == pytest.approx(0)
    assert state["outstanding"] == pytest.approx(total)
    assert state["status"] == "Recorded"

    # 7. Every aggregate agrees again
    exp2 = _expenditure(c)
    assert next(s for s in exp2["suppliers"] if s["supplier"] == "Meridian Alloy Supply")["pending"] == pytest.approx(total)
    summary = c.get("/api/finance/summary?branch=PLT-01").json()
    assert summary["supplier_outstanding"] == pytest.approx(
        sum(i["outstanding"] for i in c.get("/api/finance/supplier-invoices").json()
            if i["status"] in ("Recorded", "Partially Paid"))
    )

    # 8. Audit trail: application row marked Reversed, payment rows kept
    with SessionCls() as db:
        apps = db.scalars(select(SupplierAdvanceApplication)).all()
        assert len(apps) == 1 and apps[0].status == "Reversed"
        assert apps[0].amount == pytest.approx(150000)


def _make_invoice(SessionCls, supplier_name="Precision Motion Supply", total=10000.0):
    """Insert a supplier invoice directly (bypasses API billable checks) for
    deterministic outstanding scenarios."""
    from app.models.finance import SupplierInvoice
    from app.models.master import Supplier
    from app.models.procurement import PurchaseOrder
    from app.models.org import Branch
    with SessionCls() as db:
        sup = db.scalar(select(Supplier).where(Supplier.name == supplier_name))
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.supplier_id == sup.id))
        br = db.get(Branch, po.branch_id)
        inv = SupplierInvoice(
            invoice_no="PINV-TEST-1", branch_id=br.id, supplier_id=sup.id, po_id=po.id,
            invoice_date=date.today(), due_date=date.today() + timedelta(days=30),
            qty=1, amount=total, tax_amount=0, total_amount=total,
            paid_amount=0, status="Recorded",
        )
        db.add(inv)
        db.commit()
        return inv.invoice_no


def test_three_payments_show_historical_remaining_pending(client):
    """The spec example: outstanding 10000 -> payments 4000/5000/1000 must show
    remaining 6000/1000/0 on their OWN rows, and earlier rows must not update."""
    c, SessionCls = client
    inv_no = _make_invoice(SessionCls, "Precision Motion Supply", 10000.0)

    pays = []
    for amt, ref in [(4000, "P1"), (5000, "P2"), (1000, "P3")]:
        r = _pay(c, supplier="Precision Motion Supply", invoice_no=inv_no, amount=amt, reference_no=ref)
        assert r.status_code == 200, r.text
        pays.append(r.json()["id"])

    rows = {p["id"]: p for p in c.get("/api/finance/supplier-payments").json()}
    assert rows[pays[0]]["remaining_pending"] == pytest.approx(6000)
    assert rows[pays[0]]["settlement_status"] == "Pending"
    assert rows[pays[1]]["remaining_pending"] == pytest.approx(1000)
    assert rows[pays[1]]["settlement_status"] == "Pending"
    assert rows[pays[2]]["remaining_pending"] == pytest.approx(0)
    assert rows[pays[2]]["settlement_status"] == "Completed"

    # Invoice itself settled independently
    assert _invoice_state(c, inv_no)["status"] == "Paid"


def test_reversal_updates_only_its_own_snapshot(client):
    c, SessionCls = client
    inv_no = _make_invoice(SessionCls, "Precision Motion Supply", 10000.0)
    ids = []
    for amt in (4000, 5000, 1000):
        ids.append(_pay(c, supplier="Precision Motion Supply", invoice_no=inv_no, amount=amt).json()["id"])

    # Reverse the middle payment
    rev = c.post(f"/api/finance/supplier-payments/{ids[1]}/reverse", json={"reason": "fix"})
    assert rev.status_code == 200

    rows = {p["id"]: p for p in c.get("/api/finance/supplier-payments").json()}
    # Reversed row reports post-reversal balance (10000 - 4000 - 1000 = 5000);
    # historical rows keep their own snapshots and never update.
    assert rows[ids[1]]["settlement_status"] == "Reversed"
    assert rows[ids[1]]["remaining_pending"] == pytest.approx(5000)
    assert rows[ids[0]]["remaining_pending"] == pytest.approx(6000)
    assert rows[ids[2]]["remaining_pending"] == pytest.approx(0)
    # Live outstanding is back to 5000 (only 4000 + 1000 remain effectively paid)
    assert _invoice_state(c, inv_no)["outstanding"] == pytest.approx(5000)


def test_advance_row_snapshot_not_rewritten_by_later_application(client):
    c, SessionCls = client
    inv_no = _make_invoice(SessionCls, "Precision Motion Supply", 10000.0)
    outstanding_before = _invoice_state(c, inv_no)["outstanding"]

    adv = _pay(c, supplier="Precision Motion Supply", payment_type="Advance", po_no="PO-4586", amount=2000, reference_no="ADV-SKF")
    assert adv.status_code == 200
    adv_id = adv.json()["id"]

    # Apply the advance partially - invoice outstanding drops
    app = c.post(f"/api/finance/supplier-invoices/{inv_no}/apply-advance", json={"amount": 2000})
    assert app.status_code == 200
    assert app.json()["advance_applied"] == pytest.approx(2000)

    rows = {p["id"]: p for p in c.get("/api/finance/supplier-payments").json()}
    # Advance row keeps the outstanding as of ITS recording time (pre-application)
    assert rows[adv_id]["remaining_pending"] == pytest.approx(outstanding_before)
    # ...while live invoice outstanding reflects the application
    assert _invoice_state(c, inv_no)["outstanding"] == pytest.approx(outstanding_before - 2000)


def test_duplicate_reference_and_missing_fields_rejected(client):
    c, _ = client
    inv = _open_invoice(c)
    p1 = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=100, reference_no="DUP-1")
    assert p1.status_code == 200
    p2 = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=100, reference_no="DUP-1")
    assert p2.status_code == 400
    assert "Duplicate payment reference" in p2.json()["detail"]

    bad_mode = _pay(c, supplier=inv["supplier"], invoice_no=inv["id"], amount=100, mode="Crypto")
    assert bad_mode.status_code == 400

    adv_with_invoice = _pay(c, supplier=inv["supplier"], payment_type="Advance", invoice_no=inv["id"], amount=100)
    assert adv_with_invoice.status_code == 400
    assert "cannot be linked to an invoice" in adv_with_invoice.json()["detail"]
