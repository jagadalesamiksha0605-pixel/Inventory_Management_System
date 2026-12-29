from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.payments import (
    PAYMENT_MODES,
    PAYMENT_TYPES,
    active_budget,
    apply_advances_to_invoice,
    cash_balance,
    commitment_split,
    committed_amount,
    convert_reservation,
    due_days_from_terms,
    estimate_pr_amount,
    finance_summary,
    get_setting,
    paid_total,
    payment_alerts,
    po_billable,
    po_paid_map,
    po_received_value,
    po_total,
    post_payment,
    release_for_po_cancel,
    release_reservation,
    reserve_for_pr,
    reverse_payment,
    payment_remaining_map,
    set_setting,
    suggested_rate,
    supplier_outstanding,
    OPENING_CASH_KEY,
)
from ..core.security import get_current_user, require_any_permission, require_permission, require_branch_access, audit_log, has_branch_access, AccessDeniedException, user_permissions, resolve_scoped_branch
from ..core.transactions import next_code, resolve_branch_and_warehouse
from ..database import get_db
from ..models.auth import User
from ..models.finance import Budget, BudgetIncrease, BudgetReservation, SupplierAdvanceApplication, SupplierInvoice, SupplierPayment
from ..models.master import Material, Supplier
from ..models.org import Branch
from ..models.procurement import GoodsReceipt, PurchaseOrder, PurchaseRequisition

router = APIRouter(tags=["Finance"])


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


def _serialize_budget(b: Budget, db: Session) -> dict:
    br = db.get(Branch, b.branch_id)
    committed = committed_amount(db, b.branch_id) if b.status == "Active" else 0.0
    return {
        "id": b.id,
        "branch_code": br.branch_code if br else "",
        "period": b.period,
        "total": float(b.total_amount),
        "committed": round(committed, 2),
        "available": round(float(b.total_amount) - committed, 2),
        "status": b.status,
    }


def _po_material_sku(db: Session, po) -> str:
    if not po or not po.items:
        return ""
    from ..models.master import Material
    m = db.get(Material, po.items[0].material_id)
    return m.sku if m else ""


def _serialize_invoice(inv: SupplierInvoice, db: Session) -> dict:
    sup = db.get(Supplier, inv.supplier_id)
    po = db.get(PurchaseOrder, inv.po_id)
    grn = db.get(GoodsReceipt, inv.grn_id) if inv.grn_id else None
    br = db.get(Branch, inv.branch_id)
    outstanding = round(float(inv.total_amount) - float(inv.paid_amount), 2)
    return {
        "id": inv.invoice_no,
        "db_id": inv.id,
        "supplier": sup.name if sup else "",
        "supplier_id": inv.supplier_id,
        "po": po.po_no if po else "",
        "grn": grn.grn_no if grn else "",
        "material": _po_material_sku(db, po),
        "invoice_date": inv.invoice_date.isoformat(),
        "due_date": inv.due_date.isoformat(),
        "qty": float(inv.qty),
        "amount": float(inv.amount),
        "tax": float(inv.tax_amount),
        "total": float(inv.total_amount),
        "paid": float(inv.paid_amount),
        "outstanding": outstanding,
        "status": inv.status,
        "remarks": inv.remarks or "",
        "branch_code": br.branch_code if br else "",
    }


def _serialize_payment(p: SupplierPayment, db: Session) -> dict:
    sup = db.get(Supplier, p.supplier_id)
    inv = db.get(SupplierInvoice, p.supplier_invoice_id) if p.supplier_invoice_id else None
    po = db.get(PurchaseOrder, p.po_id) if p.po_id else None
    rev_by = db.get(User, p.reversed_by) if p.reversed_by else None
    applied = 0.0
    if p.payment_type == "Advance":
        applied = float(
            db.scalar(
                select(func.coalesce(func.sum(SupplierAdvanceApplication.amount), 0)).where(
                    SupplierAdvanceApplication.advance_payment_id == p.id,
                    SupplierAdvanceApplication.status == "Applied",
                )
            ) or 0
        )
    return {
        "id": p.payment_no,
        "supplier": sup.name if sup else "",
        "invoice": inv.invoice_no if inv else "",
        "po": po.po_no if po else "",
        "payment_type": p.payment_type,
        "amount": float(p.amount),
        "payment_date": p.payment_date.isoformat(),
        "mode": p.mode,
        "reference": p.reference_no or "",
        "status": p.status,
        "remarks": p.remarks or "",
        "advance_applied": round(applied, 2),
        "reversed_at": p.reversed_at.isoformat() if p.reversed_at else None,
        "reversed_by": rev_by.name if rev_by else "",
        "reversal_reason": p.reversal_reason or "",
    }


def _serialize_reservation(r: BudgetReservation, db: Session) -> dict:
    pr = db.get(PurchaseRequisition, r.pr_id)
    po = db.get(PurchaseOrder, r.po_id) if r.po_id else None
    return {
        "id": r.reservation_no,
        "pr_no": pr.pr_no if pr else "",
        "po_no": po.po_no if po else "",
        "estimated": float(r.estimated_amount),
        "committed": float(r.committed_amount),
        "status": r.status,
    }


# ---------- Summary & alerts ----------

@router.get("/api/finance/summary")
def get_summary(
    branch: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Check permission manually
    perms = user_permissions(user)
    if "*" not in perms and "payment.read" not in perms:
        raise AccessDeniedException(
            detail="You don't have permission to view financial summary",
            required_permission="payment.read",
            module="Finance",
            action="view",
            reason="missing_permission",
        )
    
    br_id = _branch_id(db, branch)
    # Check branch access if branch is specified
    if branch and br_id:
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to access branch {branch}",
                reason="branch_restriction",
                module="Branch",
                action="access",
            )
    return finance_summary(db, br_id)


def get_summary_for_bootstrap(branch: str | None, db: Session):
    """Get finance summary for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    return finance_summary(db, br_id)


def list_budgets_for_bootstrap(branch: str | None, db: Session):
    """List budgets for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    stmt = select(Budget).order_by(Budget.id.desc())
    if br_id is not None:
        stmt = stmt.where(Budget.branch_id == br_id)
    return [_serialize_budget(b, db) for b in db.scalars(stmt).all()]


def list_reservations_for_bootstrap(branch: str | None, db: Session):
    """List budget reservations for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    stmt = select(BudgetReservation).order_by(BudgetReservation.id.desc())
    if br_id is not None:
        stmt = stmt.where(BudgetReservation.branch_id == br_id)
    return [_serialize_reservation(r, db) for r in db.scalars(stmt).all()]


def list_budget_increases_for_bootstrap(branch: str | None, db: Session):
    """List budget increases for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    stmt = select(BudgetIncrease).order_by(BudgetIncrease.id.asc())
    if br_id is not None:
        stmt = stmt.where(BudgetIncrease.branch_id == br_id)
    rows = db.scalars(stmt).all()
    bud_map = {b.id: b for b in db.scalars(select(Budget)).all()}
    br_map = {b.id: b.branch_code for b in db.scalars(select(Branch)).all()}
    out = []
    for r in rows:
        b = bud_map.get(r.budget_id)
        out.append({
            "id": r.id, "budget_id": r.budget_id,
            "period": b.period if b else None, "branch_code": br_map.get(r.branch_id),
            "transaction_at": r.transaction_at.isoformat() if r.transaction_at else None,
            "previous_amount": float(r.previous_amount), "additional_amount": float(r.additional_amount),
            "revised_amount": float(r.revised_amount), "updated_by": r.updated_by, "remarks": r.remarks,
        })
    return out


def list_supplier_invoices_for_bootstrap(branch: str | None, db: Session):
    """List supplier invoices for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    stmt = select(SupplierInvoice).order_by(SupplierInvoice.id.desc())
    if br_id is not None:
        stmt = stmt.where(SupplierInvoice.branch_id == br_id)
    return [_serialize_invoice(i, db) for i in db.scalars(stmt).all()]


def list_supplier_payments_for_bootstrap(branch: str | None, db: Session):
    """List supplier payments for bootstrap without authentication."""
    br_id = _branch_id(db, branch)
    stmt = select(SupplierPayment).order_by(SupplierPayment.id.desc())
    if br_id is not None:
        stmt = stmt.where(SupplierPayment.branch_id == br_id)
    return [_serialize_payment(p, db) for p in db.scalars(stmt).all()]


@router.get("/api/finance/pr-estimate")
def pr_estimate(pr_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("payment.read"))):
    """Compact financial summary shown before approving a PR."""
    pr = db.scalar(select(PurchaseRequisition).where(PurchaseRequisition.pr_no == pr_no))
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found")
    bud = active_budget(db, pr.branch_id)
    total = float(bud.total_amount) if bud else 0.0
    committed = committed_amount(db, pr.branch_id)
    available = round(total - committed, 2)
    estimated = estimate_pr_amount(db, pr)
    return {
        "pr_no": pr.pr_no,
        "estimated_amount": round(estimated, 2),
        "budget_total": round(total, 2),
        "budget_committed": round(committed, 2),
        "budget_available": available,
        "projected_available": round(available - estimated, 2),
        "has_budget": bud is not None,
    }


@router.get("/api/finance/rates")
def rates_suggest(db: Session = Depends(get_db), user: User = Depends(require_permission("payment.read"))):
    """Latest known rate per material SKU for PR creation display.
    Source order: last PO line rate -> latest quotation -> material master rate.
    Returns null rate when no rate exists - never invents values."""
    from ..models.master import Material, SupplierQuotation
    from ..models.procurement import PurchaseOrder, PurchaseOrderItem
    out = {}
    for m in db.scalars(select(Material).where(Material.status == "Active")).all():
        rate = db.scalar(
            select(PurchaseOrderItem.unit_rate)
            .join(PurchaseOrder, PurchaseOrderItem.po_id == PurchaseOrder.id)
            .where(PurchaseOrderItem.material_id == m.id, PurchaseOrder.status != "Cancelled")
            .order_by(PurchaseOrder.id.desc())
            .limit(1)
        )
        source = "last_po"
        if rate is None:
            rate = db.scalar(
                select(SupplierQuotation.quoted_rate)
                .where(SupplierQuotation.material_id == m.id, SupplierQuotation.status == "Active")
                .order_by(SupplierQuotation.id.desc())
                .limit(1)
            )
            source = "quotation"
        if rate is None:
            rate = m.unit_rate
            source = "material_master" if float(m.unit_rate or 0) > 0 else None
        out[m.sku] = {"rate": float(rate) if rate is not None else None, "source": source, "uom": m.uom.code if m.uom else None}
    return out


@router.get("/api/finance/po-billable")
def get_po_billable(po_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("payment.read"))):
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == po_no))
    if not po:
        raise HTTPException(status_code=404, detail="PO not found")
    return po_billable(db, po)


# ---------- Budgets ----------

class BudgetIn(BaseModel):
    branch_code: str | None = None
    period: str = "Current"
    total_amount: float = Field(ge=0)


@router.get("/api/finance/budgets")
def list_budgets(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["budget.read", "payment.read"]))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(Budget).order_by(Budget.id.desc())
    if br_id is not None:
        stmt = stmt.where(Budget.branch_id == br_id)
    return [_serialize_budget(b, db) for b in db.scalars(stmt).all()]


@router.post("/api/finance/budgets")
def upsert_budget(payload: BudgetIn, db: Session = Depends(get_db), user: User = Depends(require_permission("budget.manage"))):
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    bud = db.scalar(select(Budget).where(Budget.branch_id == br.id, Budget.period == payload.period))
    if bud:
        # Record the change in the audit trail instead of silently overwriting.
        if float(bud.total_amount) != float(payload.total_amount):
            db.add(BudgetIncrease(
                budget_id=bud.id, branch_id=br.id, previous_amount=float(bud.total_amount),
                additional_amount=round(float(payload.total_amount) - float(bud.total_amount), 2),
                revised_amount=float(payload.total_amount),
                updated_by=user.name or user.email or "Manager", remarks="Budget updated via Budget Setup",
            ))
        bud.total_amount = payload.total_amount
        bud.status = "Active"
    else:
        bud = Budget(branch_id=br.id, period=payload.period, total_amount=payload.total_amount, status="Active")
        db.add(bud)
        db.flush()
        db.add(BudgetIncrease(
            budget_id=bud.id, branch_id=br.id, previous_amount=0,
            additional_amount=float(payload.total_amount), revised_amount=float(payload.total_amount),
            updated_by=user.name or user.email or "Manager", remarks="Initial budget authorization",
        ))
    db.commit()
    db.refresh(bud)
    return _serialize_budget(bud, db)


class BudgetIncreaseIn(BaseModel):
    branch_code: str | None = None
    amount: float = Field(gt=0)
    remarks: str | None = None


@router.post("/api/finance/budgets/increase")
def increase_budget(payload: BudgetIncreaseIn, db: Session = Depends(get_db), user: User = Depends(require_permission("budget.manage"))):
    """Add funds to the single ACTIVE budget - never creates a competing balance."""
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    bud = db.scalar(
        select(Budget).where(Budget.branch_id == br.id, Budget.status == "Active").order_by(Budget.id.desc())
    )
    if not bud:
        raise HTTPException(status_code=404, detail="No active procurement budget - create one first")
    prev = float(bud.total_amount)
    new_total = round(prev + float(payload.amount), 2)
    db.add(BudgetIncrease(
        budget_id=bud.id, branch_id=br.id, previous_amount=prev,
        additional_amount=round(float(payload.amount), 2), revised_amount=new_total,
        updated_by=user.name or user.email or "Manager", remarks=payload.remarks,
    ))
    bud.total_amount = new_total
    db.commit()
    db.refresh(bud)
    return _serialize_budget(bud, db)


@router.get("/api/finance/budget-increases")
def list_budget_increases(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["budget.read", "payment.read"]))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(BudgetIncrease).order_by(BudgetIncrease.id.asc())
    if br_id is not None:
        stmt = stmt.where(BudgetIncrease.branch_id == br_id)
    rows = db.scalars(stmt).all()
    bud_map = {b.id: b for b in db.scalars(select(Budget)).all()}
    br_map = {b.id: b.branch_code for b in db.scalars(select(Branch)).all()}
    out = []
    for r in rows:
        b = bud_map.get(r.budget_id)
        out.append({
            "id": r.id, "budget_id": r.budget_id,
            "period": b.period if b else None, "branch_code": br_map.get(r.branch_id),
            "transaction_at": r.transaction_at.isoformat() if r.transaction_at else None,
            "previous_amount": float(r.previous_amount), "additional_amount": float(r.additional_amount),
            "revised_amount": float(r.revised_amount), "updated_by": r.updated_by, "remarks": r.remarks,
        })
    return out


@router.get("/api/finance/expenditure")
def expenditure(
    branch: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.read")),
):
    """PO-wise, material-wise and supplier-wise procurement expenditure."""
    br_id = _branch_id(db, branch)
    # Check branch access if branch is specified
    if branch and br_id:
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to access branch {branch}",
                reason="branch_restriction",
                module="Branch",
                action="access",
            )
    stmt = select(PurchaseOrder).where(PurchaseOrder.status.notin_(["Draft", "Cancelled"]))
    if br_id is not None:
        stmt = stmt.where(PurchaseOrder.branch_id == br_id)
    pos = db.scalars(stmt.order_by(PurchaseOrder.id.desc())).all()
    sup_map = {s.id: s.name for s in db.scalars(select(Supplier)).all()}
    paid_map = po_paid_map(db, br_id)

    # Payable outstanding is ALWAYS invoice-based - identical to Payment Tracking
    # and supplier_outstanding: sum(total - paid) over non-cancelled invoices.
    # Ordered/received PO value is commitment context only, never a payable.
    inv_stmt = select(SupplierInvoice).where(SupplierInvoice.status != "Cancelled")
    if br_id is not None:
        inv_stmt = inv_stmt.where(SupplierInvoice.branch_id == br_id)
    inv_by_po: dict[int, dict] = {}
    for inv in db.scalars(inv_stmt).all():
        agg = inv_by_po.setdefault(inv.po_id, {"invoiced": 0.0, "inv_paid": 0.0, "outstanding": 0.0, "count": 0})
        agg["invoiced"] += float(inv.total_amount)
        agg["inv_paid"] += float(inv.paid_amount)
        agg["outstanding"] += max(0.0, float(inv.total_amount) - float(inv.paid_amount))
        agg["count"] += 1

    # payments per PO by type (for advance detection)
    pay_types: dict[int, list[str]] = {}
    for p in db.scalars(select(SupplierPayment).where(SupplierPayment.status == "Recorded", SupplierPayment.po_id.isnot(None))).all():
        if br_id is not None and p.branch_id != br_id:
            continue
        pay_types.setdefault(p.po_id, []).append(p.payment_type)

    po_rows, mat_agg, sup_agg = [], {}, {}
    for po in pos:
        amt = po_total(po) if po.status in ("Open", "Partially Received", "Pending Authorization") else po_received_value(po)
        received_amt = po_received_value(po)
        paid = paid_map.get(po.id, 0.0)
        inv = inv_by_po.get(po.id, {"invoiced": 0.0, "inv_paid": 0.0, "outstanding": 0.0, "count": 0})
        invoiced_amt, inv_paid, pending = round(inv["invoiced"], 2), round(inv["inv_paid"], 2), round(inv["outstanding"], 2)
        # Received but uninvoiced = received value - invoiced value
        uninvoiced_amt = round(max(0.0, received_amt - invoiced_amt), 2)
        types = pay_types.get(po.id, [])
        if pending > 0:
            pstatus = "Partially Paid" if inv_paid > 0 or paid > 0 else "Unpaid"
        elif invoiced_amt > 0:
            pstatus = "Fully Paid"
        elif paid > 0:
            pstatus = "Advance Paid"
        else:
            pstatus = "Unpaid"
        sup = sup_map.get(po.supplier_id, "—")
        po_rows.append({
            "po": po.po_no, "supplier": sup, "status": po.status, "payment_status": pstatus,
            "amount": round(amt, 2), "received": round(received_amt, 2), "invoiced": invoiced_amt,
            "uninvoiced": uninvoiced_amt, "paid": round(paid, 2), "pending": pending,
        })
        item_total = sum(float(i.unit_rate or 0) * float(i.received_qty or 0) for i in po.items) or 1.0
        for i in po.items:
            m = db.get(Material, i.material_id) if i.material_id else None
            sku = m.sku if m else "?"
            name = m.name if m else sku
            share = (float(i.unit_rate or 0) * float(i.received_qty or 0)) / item_total
            m_recv, m_paid, m_pend, m_uninv, m_inv = round(received_amt * share, 2), round(paid * share, 2), round(pending * share, 2), round(uninvoiced_amt * share, 2), round(invoiced_amt * share, 2)
            a = mat_agg.setdefault(sku, {"material": name, "sku": sku, "received": 0.0, "paid": 0.0, "pending": 0.0, "uninvoiced": 0.0, "invoiced": 0.0})
            a["received"] += m_recv; a["paid"] += m_paid; a["pending"] += m_pend; a["uninvoiced"] += m_uninv; a["invoiced"] += m_inv
            s = sup_agg.setdefault(sup, {"supplier": sup, "received": 0.0, "paid": 0.0, "pending": 0.0, "uninvoiced": 0.0, "invoiced": 0.0})
            s["received"] += m_recv; s["paid"] += m_paid; s["pending"] += m_pend; s["uninvoiced"] += m_uninv; s["invoiced"] += m_inv
    mat_rows = [{**v, "received": round(v["received"], 2), "paid": round(v["paid"], 2), "pending": round(v["pending"], 2), "uninvoiced": round(v["uninvoiced"], 2), "invoiced": round(v["invoiced"], 2)} for v in mat_agg.values()]
    sup_rows = [{**v, "received": round(v["received"], 2), "paid": round(v["paid"], 2), "pending": round(v["pending"], 2), "uninvoiced": round(v["uninvoiced"], 2), "invoiced": round(v["invoiced"], 2)} for v in sup_agg.values()]
    mat_rows.sort(key=lambda r: -r["received"]); sup_rows.sort(key=lambda r: -r["received"])
    return {"pos": po_rows, "materials": mat_rows, "suppliers": sup_rows}


@router.get("/api/finance/reservations")
def list_reservations(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["budget.read", "payment.read"]))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(BudgetReservation).order_by(BudgetReservation.id.desc())
    if br_id is not None:
        stmt = stmt.where(BudgetReservation.branch_id == br_id)
    return [_serialize_reservation(r, db) for r in db.scalars(stmt).all()]


# ---------- Supplier invoices (payables; qty capped by received material) ----------

class SupplierInvoiceIn(BaseModel):
    supplier: str
    po_no: str
    grn_no: str | None = None
    invoice_date: date
    due_date: date | None = None
    qty: float | None = Field(default=None, ge=0)
    amount: float | None = Field(default=None, ge=0)
    tax_amount: float = Field(default=0, ge=0)
    remarks: str | None = None
    branch_code: str | None = None


@router.get("/api/finance/supplier-invoices")
def list_supplier_invoices(
    branch: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.read")),
):
    br_id = _branch_id(db, branch)
    # Check branch access if branch is specified
    if branch and br_id:
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to access branch {branch}",
                reason="branch_restriction",
                module="Branch",
                action="access",
            )
    stmt = select(SupplierInvoice).order_by(SupplierInvoice.id.desc())
    if br_id is not None:
        stmt = stmt.where(SupplierInvoice.branch_id == br_id)
    return [_serialize_invoice(i, db) for i in db.scalars(stmt).all()]


@router.post("/api/finance/supplier-invoices")
def create_supplier_invoice(
    payload: SupplierInvoiceIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_any_permission(["procurement.write", "payment.invoice"])),
):
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.supplier))
    if not sup:
        raise HTTPException(status_code=400, detail="Unknown supplier")
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == payload.po_no))
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status in ("Draft", "Cancelled"):
        raise HTTPException(status_code=400, detail=f"Cannot invoice against {po.status} PO")
    if po.supplier_id != sup.id:
        raise HTTPException(status_code=400, detail="Supplier does not match the PO supplier")

    billable = po_billable(db, po)
    if billable["pending_qty"] <= 0:
        raise HTTPException(status_code=400, detail="No received-but-uninvoiced quantity on this PO")

    qty = payload.qty if payload.qty is not None else billable["pending_qty"]
    if qty <= 0 or qty > billable["pending_qty"] + 1e-6:
        raise HTTPException(
            status_code=400,
            detail=f"Invoice qty {qty} exceeds received-uninvoiced qty {billable['pending_qty']}",
        )

    # Amount: manual override allowed; default = qty x weighted avg received rate
    avg_rate = billable["received_value"] / billable["received_qty"] if billable["received_qty"] else 0.0
    amount = payload.amount if payload.amount is not None else round(qty * avg_rate, 2)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Invoice amount must be greater than zero")

    grn = None
    if payload.grn_no:
        grn = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == payload.grn_no, GoodsReceipt.po_id == po.id))
        if not grn:
            raise HTTPException(status_code=404, detail="GRN not found for this PO")

    total = round(amount + float(payload.tax_amount or 0), 2)
    due = payload.due_date or (payload.invoice_date + timedelta(days=due_days_from_terms(sup.payment_terms)))

    inv_no = next_code(db, SupplierInvoice, SupplierInvoice.invoice_no, "PINV-", 4)
    inv = SupplierInvoice(
        invoice_no=inv_no,
        branch_id=po.branch_id,
        supplier_id=sup.id,
        po_id=po.id,
        grn_id=grn.id if grn else None,
        invoice_date=payload.invoice_date,
        due_date=due,
        qty=qty,
        amount=round(amount, 2),
        tax_amount=round(float(payload.tax_amount or 0), 2),
        total_amount=total,
        paid_amount=0,
        status="Recorded",
        remarks=payload.remarks,
        created_by=user.id,
    )
    db.add(inv)
    db.flush()
    # Consume any unapplied supplier advances (FIFO)
    apply_advances_to_invoice(db, inv, user_id=user.id)
    db.commit()
    db.refresh(inv)
    return _serialize_invoice(inv, db)


@router.post("/api/finance/supplier-invoices/{invoice_no}/cancel")
def cancel_supplier_invoice(
    invoice_no: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("procurement.approve")),
):
    inv = db.scalar(select(SupplierInvoice).where(SupplierInvoice.invoice_no == invoice_no))
    if not inv:
        raise HTTPException(status_code=404, detail="Supplier invoice not found")
    if float(inv.paid_amount) > 0:
        raise HTTPException(status_code=400, detail="Cannot cancel an invoice with recorded payments; reverse payments first")
    inv.status = "Cancelled"
    db.commit()
    return _serialize_invoice(inv, db)


# ---------- Supplier payments (always manual) ----------

class SupplierPaymentIn(BaseModel):
    supplier: str
    invoice_no: str | None = None
    po_no: str | None = None
    payment_type: str = "Regular"
    amount: float = Field(gt=0)
    payment_date: date
    mode: str
    reference_no: str | None = None
    remarks: str | None = None
    branch_code: str | None = None


@router.get("/api/finance/supplier-payments")
def list_supplier_payments(
    branch: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.read")),
):
    br_id = _branch_id(db, branch)
    # Check branch access if branch is specified
    if branch and br_id:
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to access branch {branch}",
                reason="branch_restriction",
                module="Branch",
                action="access",
            )
    stmt = select(SupplierPayment).order_by(SupplierPayment.id.desc())
    if br_id is not None:
        stmt = stmt.where(SupplierPayment.branch_id == br_id)
    pays = db.scalars(stmt).all()
    remaining = payment_remaining_map(db, pays)
    out = []
    for p in pays:
        row = _serialize_payment(p, db)
        rem = remaining.get(p.id, 0.0)
        row["remaining_pending"] = rem
        # Display settlement: Reversed keeps audit status; otherwise the row is
        # 'Completed' when it settled the supplier's whole outstanding at that time.
        row["settlement_status"] = (
            "Reversed" if p.status == "Reversed"
            else "Completed" if rem <= 0.005
            else "Pending"
        )
        out.append(row)
    return out


@router.post("/api/finance/supplier-payments")
def create_supplier_payment(
    payload: SupplierPaymentIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.record")),
):
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.supplier))
    if not sup:
        raise HTTPException(status_code=400, detail="Unknown supplier")

    invoice = None
    po = None
    if payload.invoice_no:
        invoice = db.scalar(select(SupplierInvoice).where(SupplierInvoice.invoice_no == payload.invoice_no))
        if not invoice:
            raise HTTPException(status_code=404, detail="Supplier invoice not found")
        if invoice.supplier_id != sup.id:
            raise HTTPException(status_code=400, detail="Invoice does not belong to this supplier")
        if invoice.status == "Cancelled":
            raise HTTPException(status_code=400, detail="Cannot pay a cancelled invoice")
        po = db.get(PurchaseOrder, invoice.po_id)
    if payload.po_no:
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == payload.po_no))
        if not po:
            raise HTTPException(status_code=404, detail="Purchase order not found")
        if po.supplier_id != sup.id:
            raise HTTPException(status_code=400, detail="PO does not belong to this supplier")

    if po is not None:
        br_id = po.branch_id
        # Check branch access
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to create payments for branch {po.branch_id}",
                reason="branch_restriction",
                module="Branch",
                action="create_payment",
            )
    else:
        br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
        br_id = br.id
        # Check branch access
        if not has_branch_access(user, br_id):
            raise AccessDeniedException(
                detail=f"You are not authorized to create payments for branch {br.branch_code}",
                reason="branch_restriction",
                module="Branch",
                action="create_payment",
            )

    pay = post_payment(
        db,
        supplier=sup,
        branch_id=br_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        mode=payload.mode,
        payment_type=payload.payment_type,
        invoice=invoice,
        po=po,
        reference_no=payload.reference_no,
        remarks=payload.remarks,
        user_id=user.id,
    )
    db.commit()
    db.refresh(pay)
    return _serialize_payment(pay, db)


class ReversePaymentIn(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/api/finance/supplier-payments/{payment_no}/reverse")
def reverse_supplier_payment(
    payment_no: str,
    payload: ReversePaymentIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.reverse")),
):
    """Reverse a recorded supplier payment. The row is kept (status -> Reversed)
    with reversal audit fields; invoice balances and advance applications are undone."""
    pay = db.scalar(select(SupplierPayment).where(SupplierPayment.payment_no == payment_no))
    if not pay:
        raise HTTPException(status_code=404, detail="Supplier payment not found")
    
    # Check branch access
    if not has_branch_access(user, pay.branch_id):
        raise AccessDeniedException(
            detail=f"You are not authorized to reverse payments for branch {pay.branch_id}",
            reason="branch_restriction",
            module="Branch",
            action="reverse_payment",
        )
    
    reverse_payment(db, pay, payload.reason, user_id=user.id)
    
    # Log payment reversal
    audit_log(
        db, user, "payment_reversed", "Payment",
        entity_type="SupplierPayment", entity_id=pay.payment_no,
        new_values={"reason": payload.reason, "amount": float(pay.amount)},
        request=request
    )
    
    db.commit()
    db.refresh(pay)
    return _serialize_payment(pay, db)


class ApplyAdvanceIn(BaseModel):
    amount: float | None = Field(default=None, gt=0)


@router.post("/api/finance/supplier-invoices/{invoice_no}/apply-advance")
def apply_advance_endpoint(
    invoice_no: str,
    payload: ApplyAdvanceIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("payment.record")),
):
    inv = db.scalar(select(SupplierInvoice).where(SupplierInvoice.invoice_no == invoice_no))
    if not inv:
        raise HTTPException(status_code=404, detail="Supplier invoice not found")
    
    # Check branch access
    if not has_branch_access(user, inv.branch_id):
        raise AccessDeniedException(
            detail=f"You are not authorized to apply advances for branch {inv.branch_id}",
            reason="branch_restriction",
            module="Branch",
            action="apply_advance",
        )
    
    applied = apply_advances_to_invoice(db, inv, amount=payload.amount, user_id=user.id)
    db.commit()
    db.refresh(inv)
    return {"invoice": _serialize_invoice(inv, db), "advance_applied": round(applied, 2)}


# ---------- Budget settings ----------

class CashSettingIn(BaseModel):
    opening_cash_balance: float = Field(ge=0)


@router.get("/api/finance/settings")
def get_finance_settings(db: Session = Depends(get_db), user: User = Depends(require_permission("payment.read"))):
    return {
        "opening_cash_balance": float(get_setting(db, OPENING_CASH_KEY, "0") or 0),
        "cash_balance": cash_balance(db),
        "supplier_outstanding": supplier_outstanding(db, None),
        "payment_modes": list(PAYMENT_MODES),
        "payment_types": list(PAYMENT_TYPES),
    }


@router.post("/api/finance/settings")
def set_finance_settings(payload: CashSettingIn, db: Session = Depends(get_db), _: User = Depends(require_permission("budget.manage"))):
    set_setting(db, OPENING_CASH_KEY, str(payload.opening_cash_balance))
    db.commit()
    return {"opening_cash_balance": payload.opening_cash_balance}
