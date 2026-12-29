from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.security import (
    assert_branch_access, get_current_user, require_any_permission,
    require_permission, resolve_scoped_branch,
)
from ..core.transactions import get_usable_availability, next_code, post_stock_movement, resolve_branch_and_warehouse, resolve_zone
from ..database import get_db
from ..models.auth import User
from ..models.commercial import BillingTransaction, Customer, Dispatch, Invoice
from ..models.master import Material
from ..models.org import Branch

router = APIRouter(tags=["Billing & Dispatch"])


class InvoiceIn(BaseModel):
    invoice_no: str | None = None
    customer: str
    material: str
    qty: float = Field(gt=0)
    unit_price: float | None = Field(default=None, ge=0)
    invoice_date: date
    branch_code: str | None = None
    source_system: str = "Inventory Management System"
    external_ref: str | None = None


class DispatchIn(BaseModel):
    id: str | None = None
    customer: str
    product: str
    qty: float = Field(gt=0)
    vehicle: str
    date: date
    status: str = "Planned"
    branch_code: str | None = None


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


@router.get("/api/customers")
def list_customers(db: Session = Depends(get_db), user: User = Depends(require_any_permission(["dispatch.read", "payment.read"]))):
    return [
        {"id": c.customer_code, "name": c.name, "phone": c.phone or "", "city": c.city or "", "gstin": c.gstin or "", "status": c.status}
        for c in db.scalars(select(Customer).order_by(Customer.id.asc())).all()
    ]


@router.get("/api/billing/invoices")
def list_invoices(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("payment.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(BillingTransaction).order_by(BillingTransaction.txn_date.desc(), BillingTransaction.id.desc())
    if br_id:
        stmt = stmt.where(BillingTransaction.branch_id == br_id)
    out = []
    for bt in db.scalars(stmt).all():
        inv = db.get(Invoice, bt.invoice_id)
        cust = db.get(Customer, bt.customer_id)
        mat = db.get(Material, bt.material_id)
        br = db.get(Branch, bt.branch_id)
        out.append(
            {
                "id": inv.invoice_no if inv else f"TXN-{bt.id}",
                "txn_id": bt.id,
                "branch": br.name if br else "",
                "branch_code": br.branch_code if br else "",
                "customer": cust.name if cust else "",
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "qty": float(bt.qty),
                "unit_price": float(bt.unit_price),
                "total": float(bt.line_total),
                "date": bt.txn_date.isoformat(),
                "txn_type": bt.txn_type,
                "status": inv.status if inv else bt.status,
                "source_system": inv.source_system if inv else "Inventory Management System",
            }
        )
    return out


@router.post("/api/billing/invoices")
def create_invoice(payload: InvoiceIn, db: Session = Depends(get_db), user: User = Depends(require_permission("dispatch.write"))):
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    cust = db.scalar(select(Customer).where(Customer.name == payload.customer))
    if not cust:
        cust = Customer(customer_code=next_code(db, Customer, Customer.customer_code, "CUST-", 3), name=payload.customer, status="Active")
        db.add(cust)
        db.flush()
    mat = db.scalar(select(Material).where((Material.sku == payload.material) | (Material.name == payload.material)))
    if not mat:
        raise HTTPException(status_code=404, detail="Material/Product not found")

    inv_no = payload.invoice_no or next_code(db, Invoice, Invoice.invoice_no, "INV-", 5)
    if db.scalar(select(Invoice).where(Invoice.invoice_no == inv_no)):
        raise HTTPException(status_code=400, detail="Duplicate invoice number")

    price = payload.unit_price if payload.unit_price is not None else float(mat.unit_rate)
    line_total = round(price * payload.qty, 2)
    inv = Invoice(
        invoice_no=inv_no,
        branch_id=br.id,
        customer_id=cust.id,
        invoice_date=payload.invoice_date,
        status="Posted",
        source_system=payload.source_system,
        external_ref=payload.external_ref,
        total_amount=line_total,
    )
    db.add(inv)
    db.flush()
    db.add(
        BillingTransaction(
            invoice_id=inv.id,
            branch_id=br.id,
            customer_id=cust.id,
            material_id=mat.id,
            qty=payload.qty,
            unit_price=price,
            line_total=line_total,
            txn_date=payload.invoice_date,
            txn_type="SALE",
            status="Valid",
        )
    )
    db.commit()
    return {"id": inv.invoice_no, "customer": cust.name, "material": mat.sku, "qty": payload.qty, "total": line_total, "status": inv.status}


@router.post("/api/billing/invoices/{invoice_no}/cancel")
def cancel_invoice(invoice_no: str, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["payment.edit", "payment.approve", "payment.reverse"]))):
    inv = db.scalar(select(Invoice).where(Invoice.invoice_no == invoice_no))
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    assert_branch_access(db, user, inv.branch_id)
    inv.status = "Cancelled"
    for bt in db.scalars(select(BillingTransaction).where(BillingTransaction.invoice_id == inv.id)).all():
        bt.status = "Cancelled"
    db.commit()
    return {"id": inv.invoice_no, "status": inv.status}


@router.post("/api/billing/external-sync")
def sync_external_billing(records: list[InvoiceIn], db: Session = Depends(get_db), user: User = Depends(require_permission("admin.manage"))):
    """Idempotent external ERP/POS billing integration endpoint; deduplicates by invoice_no."""
    imported = 0
    skipped = 0
    for rec in records:
        if rec.invoice_no and db.scalar(select(Invoice).where(Invoice.invoice_no == rec.invoice_no)):
            skipped += 1
            continue
        create_invoice(rec, db, user)
        imported += 1
    return {"imported": imported, "skipped_duplicates": skipped}


@router.get("/api/dispatches")
def list_dispatches(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("dispatch.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(Dispatch).order_by(Dispatch.id.desc())
    if br_id:
        stmt = stmt.where(Dispatch.branch_id == br_id)
    out = []
    for d in db.scalars(stmt).all():
        cust = db.get(Customer, d.customer_id)
        mat = db.get(Material, d.material_id)
        out.append(
            {
                "id": d.dispatch_no,
                "customer": cust.name if cust else "",
                "product": mat.name if mat else "",
                "material": mat.sku if mat else "",
                "qty": float(d.qty),
                "vehicle": d.vehicle_no,
                "date": d.dispatch_date.isoformat(),
                "status": d.status,
            }
        )
    return out


@router.post("/api/dispatches")
def create_dispatch(payload: DispatchIn, db: Session = Depends(get_db), user: User = Depends(require_permission("dispatch.write"))):
    br, wh = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    mat = db.scalar(select(Material).where((Material.name == payload.product) | (Material.sku == payload.product)))
    if not mat:
        raise HTTPException(status_code=404, detail="Finished product not found")
    _, _, avail = get_usable_availability(db, mat.id, branch_id=br.id, warehouse_id=wh.id)
    if payload.qty > avail:
        raise HTTPException(status_code=400, detail=f"Insufficient stock: only {avail} available")

    cust = db.scalar(select(Customer).where(Customer.name == payload.customer))
    if not cust:
        cust = Customer(customer_code=next_code(db, Customer, Customer.customer_code, "CUST-", 3), name=payload.customer, status="Active")
        db.add(cust)
        db.flush()

    dsp_no = payload.id or next_code(db, Dispatch, Dispatch.dispatch_no, "DSP-", 4)
    dsp = Dispatch(
        dispatch_no=dsp_no,
        branch_id=br.id,
        warehouse_id=wh.id,
        customer_id=cust.id,
        material_id=mat.id,
        qty=payload.qty,
        vehicle_no=payload.vehicle,
        dispatch_date=payload.date,
        status=payload.status,
        created_by=user.id,
    )
    db.add(dsp)

    zone = resolve_zone(db, wh.id, mat, stock_bucket="USABLE", zone_type="FINISHED_GOODS")
    post_stock_movement(
        db, branch_id=br.id, warehouse_id=wh.id, zone_id=zone.id, material_id=mat.id,
        qty_delta=-payload.qty, txn_type="DISPATCH_OUT", stock_bucket="USABLE",
        reference_type="DISPATCH", reference_id=dsp_no, unit_rate=float(mat.unit_rate), user_id=user.id,
        remarks=f"Dispatched to {cust.name} ({payload.vehicle})",
    )
    db.commit()
    return {"id": dsp.dispatch_no, "customer": cust.name, "product": mat.name, "qty": float(dsp.qty), "vehicle": dsp.vehicle_no, "date": dsp.dispatch_date.isoformat(), "status": dsp.status}


@router.post("/api/dispatches/{dispatch_no}/action")
def action_dispatch(dispatch_no: str, action: str, db: Session = Depends(get_db), user: User = Depends(require_permission("dispatch.write"))):
    dsp = db.scalar(select(Dispatch).where(Dispatch.dispatch_no == dispatch_no))
    if not dsp:
        raise HTTPException(status_code=404, detail="Dispatch not found")
    act = action.lower()
    if act == "transit" and dsp.status == "Planned":
        dsp.status = "In Transit"
    elif act == "deliver" and dsp.status in ("Planned", "In Transit"):
        dsp.status = "Delivered"
    elif act == "cancel" and dsp.status in ("Planned", "In Transit"):
        dsp.status = "Cancelled"
        mat = db.get(Material, dsp.material_id)
        zone = resolve_zone(db, dsp.warehouse_id, mat, stock_bucket="USABLE", zone_type="FINISHED_GOODS")
        post_stock_movement(
            db, branch_id=dsp.branch_id, warehouse_id=dsp.warehouse_id, zone_id=zone.id, material_id=mat.id,
            qty_delta=float(dsp.qty), txn_type="REVERSAL", stock_bucket="USABLE",
            reference_type="DISPATCH_CANCEL", reference_id=dsp.dispatch_no, unit_rate=float(mat.unit_rate),
            user_id=user.id, remarks=f"Reversal for cancelled dispatch {dsp.dispatch_no}",
        )
    else:
        raise HTTPException(status_code=400, detail=f"Cannot {action} dispatch in status {dsp.status}")
    db.commit()
    return {"id": dsp.dispatch_no, "status": dsp.status}
