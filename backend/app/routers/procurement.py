from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.delegation import direct_po_authority, is_plant_manager
from ..core.payments import committed_amount, convert_reservation, estimate_pr_amount, release_for_po_cancel, release_reservation, reserve_for_pr, suggested_rate
from ..core.security import get_current_user, require_any_permission, require_permission, resolve_scoped_branch, user_permissions
from ..core.transactions import next_code, resolve_branch_and_warehouse
from ..database import get_db
from ..models.auth import User
from ..models.master import Material, Supplier, SupplierQuotation
from ..models.org import Branch
from ..models.procurement import PoAuditLog, PoDelegation, PurchaseOrder, PurchaseOrderItem, PurchaseRequisition, PurchaseRequisitionItem

router = APIRouter(tags=["Procurement"])


class PRLineIn(BaseModel):
    material: str
    qty: float = Field(gt=0)


class PRIn(BaseModel):
    id: str | None = None
    material: str | None = None
    qty: float | None = Field(default=None, gt=0)
    items: list[PRLineIn] | None = None
    dept: str = "Production"
    required: date
    purpose: str | None = None
    status: str = "Pending Approval"
    branch_code: str | None = None


class POLineIn(BaseModel):
    material: str
    qty: float = Field(gt=0)
    rate: float = Field(ge=0)
    pr_item_id: int | None = None


class POIn(BaseModel):
    id: str | None = None
    pr_no: str | None = None
    supplier: str
    material: str | None = None
    qty: float | None = Field(default=None, gt=0)
    rate: float | None = Field(default=None, ge=0)
    items: list[POLineIn] | None = None
    due: date
    status: str = "Open"
    payment_terms: str | None = None
    rate_reason: str | None = None
    total: float | None = Field(default=None, ge=0)
    branch_code: str | None = None


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


def _serialize_pr(pr: PurchaseRequisition, db: Session) -> dict:
    br = db.get(Branch, pr.branch_id)
    first_item = pr.items[0] if pr.items else None
    mat = db.get(Material, first_item.material_id) if first_item else None
    total_qty = sum(float(i.requested_qty) for i in pr.items)
    items_out = []
    for it in pr.items:
        m = db.get(Material, it.material_id)
        items_out.append(
            {
                "id": it.id,
                "material": m.sku if m else "",
                "material_name": m.name if m else "",
                "qty": float(it.requested_qty),
                "converted_qty": float(it.converted_qty),
            }
        )
    return {
        "id": pr.pr_no,
        "db_id": pr.id,
        "material": mat.sku if mat else "",
        "qty": total_qty,
        "items": items_out,
        "dept": pr.department,
        "required": pr.required_by_date.isoformat(),
        "purpose": pr.purpose or "",
        "status": pr.status,
        "estimated_amount": float(pr.estimated_amount or 0),
        "branch_code": br.branch_code if br else "",
        "rejection_reason": pr.rejection_reason or "",
    }


def _serialize_po(po: PurchaseOrder, db: Session) -> dict:
    br = db.get(Branch, po.branch_id)
    sup = db.get(Supplier, po.supplier_id)
    pr = db.get(PurchaseRequisition, po.pr_id) if po.pr_id else None
    first = po.items[0] if po.items else None
    mat = db.get(Material, first.material_id) if first else None
    ordered = sum(float(i.ordered_qty) for i in po.items)
    received = sum(float(i.received_qty) for i in po.items)
    total_val = sum(float(i.ordered_qty) * float(i.unit_rate) for i in po.items)
    items_out = []
    for it in po.items:
        m = db.get(Material, it.material_id)
        items_out.append(
            {
                "id": it.id,
                "material": m.sku if m else "",
                "material_name": m.name if m else "",
                "qty": float(it.ordered_qty),
                "received_qty": float(it.received_qty),
                "pending_qty": max(0.0, float(it.ordered_qty) - float(it.received_qty)),
                "rate": float(it.unit_rate),
            }
        )
    return {
        "id": po.po_no,
        "db_id": po.id,
        "pr_no": pr.pr_no if pr else "",
        "supplier": sup.name if sup else "",
        "material": mat.sku if mat else "",
        "qty": ordered,
        "received_qty": received,
        "pending_qty": max(0.0, ordered - received),
        "rate": float(first.unit_rate) if first else 0.0,
        "total": round(total_val, 2),
        "order_date": po.order_date.isoformat(),
        "due": po.expected_delivery_date.isoformat(),
        "status": po.status,
        "status_reason": po.status_reason or "",
        "payment_terms": po.payment_terms or "Credit",
        "branch_code": br.branch_code if br else "",
        "items": items_out,
    }


@router.get("/api/prs")
def list_prs(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("procurement.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(PurchaseRequisition).order_by(PurchaseRequisition.id.desc())
    if br_id:
        stmt = stmt.where(PurchaseRequisition.branch_id == br_id)
    return [_serialize_pr(pr, db) for pr in db.scalars(stmt).all()]


@router.post("/api/prs")
def create_pr(payload: PRIn, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["procurement.create", "procurement.write"]))):
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    lines = payload.items or ([PRLineIn(material=payload.material, qty=payload.qty)] if payload.material and payload.qty else [])
    if not lines:
        raise HTTPException(status_code=400, detail="At least one material line is required")

    pr_no = payload.id or next_code(db, PurchaseRequisition, PurchaseRequisition.pr_no, "PR-", 4)
    if db.scalar(select(PurchaseRequisition).where(PurchaseRequisition.pr_no == pr_no)):
        raise HTTPException(status_code=400, detail="PR number already exists")

    status_val = payload.status if payload.status in ("Draft", "Submitted", "Pending Approval") else "Pending Approval"
    pr = PurchaseRequisition(
        pr_no=pr_no,
        branch_id=br.id,
        department=payload.dept,
        requested_by=user.id,
        required_by_date=payload.required,
        purpose=payload.purpose,
        status=status_val,
    )
    db.add(pr)
    db.flush()
    for ln in lines:
        mat = db.scalar(select(Material).where(Material.sku == ln.material))
        if not mat:
            raise HTTPException(status_code=400, detail=f"Unknown material: {ln.material}")
        db.add(PurchaseRequisitionItem(pr_id=pr.id, material_id=mat.id, requested_qty=ln.qty))
    db.flush()
    pr.estimated_amount = estimate_pr_amount(db, pr)
    db.commit()
    db.refresh(pr)
    return _serialize_pr(pr, db)


@router.post("/api/prs/{pr_no}/action")
def action_pr(
    pr_no: str,
    action: str,
    reason: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("procurement.approve")),
):
    pr = db.scalar(select(PurchaseRequisition).where(PurchaseRequisition.pr_no == pr_no))
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found")
    act = action.lower()
    if act == "submit" and pr.status == "Draft":
        pr.status = "Pending Approval"
    elif act == "approve" and pr.status in ("Draft", "Submitted", "Pending Approval"):
        pr.status = "Approved"
        pr.approved_by = user.id
        pr.approved_at = datetime.now(timezone.utc)
        pr.estimated_amount = estimate_pr_amount(db, pr)
        reserve_for_pr(db, pr, user.id)
    elif act == "reject" and pr.status in ("Draft", "Submitted", "Pending Approval"):
        pr.status = "Rejected"
        pr.rejection_reason = reason or "Rejected by approver"
        release_reservation(db, pr.id)
    elif act == "cancel" and pr.status == "Approved":
        pr.status = "Cancelled"
        pr.rejection_reason = reason or "Cancelled before PO creation"
        release_reservation(db, pr.id)
    else:
        raise HTTPException(status_code=400, detail=f"Cannot {action} PR in status {pr.status}")
    db.commit()
    db.refresh(pr)
    return _serialize_pr(pr, db)


@router.get("/api/pos")
def list_pos(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("procurement.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(PurchaseOrder).order_by(PurchaseOrder.id.desc())
    if br_id:
        stmt = stmt.where(PurchaseOrder.branch_id == br_id)
    return [_serialize_po(po, db) for po in db.scalars(stmt).all()]


@router.post("/api/pos")
def create_po(
    payload: POIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("procurement.write")),
):
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.supplier))
    if not sup:
        raise HTTPException(status_code=400, detail="Unknown supplier")

    pr = None
    if payload.pr_no:
        pr = db.scalar(select(PurchaseRequisition).where(PurchaseRequisition.pr_no == payload.pr_no))
        if not pr:
            raise HTTPException(status_code=404, detail="Referenced PR not found")
        if pr.status not in ("Approved", "Converted to PO"):
            raise HTTPException(status_code=400, detail="Only Approved PRs can be converted to PO")

    lines = payload.items or (
        [POLineIn(material=payload.material, qty=payload.qty, rate=payload.rate or 0)]
        if payload.material and payload.qty
        else []
    )
    if not lines and pr:
        lines = []
        for it in pr.items:
            rem = float(it.requested_qty) - float(it.converted_qty)
            if rem > 0:
                m = db.get(Material, it.material_id)
                lines.append(POLineIn(material=m.sku, qty=rem, rate=float(m.unit_rate), pr_item_id=it.id))
    if not lines:
        raise HTTPException(status_code=400, detail="PO must contain at least one line item")

    po_no = payload.id or next_code(db, PurchaseOrder, PurchaseOrder.po_no, "PO-", 4)
    if db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == po_no)):
        raise HTTPException(status_code=400, detail="Duplicate PO number")

    # ---- Direct PO authority: only Plant Manager or active delegate ----
    delegated = False
    manager_id = user.id
    if not pr:
        auth = direct_po_authority(db, user)
        if not auth["allowed"]:
            raise HTTPException(status_code=403, detail="Direct PO requires Plant Manager authority or an active delegation")
        if auth["mode"] == "delegated":
            delegated = True
            d = db.scalar(
                select(PoDelegation).where(
                    PoDelegation.delegate_user_id == user.id, PoDelegation.active.is_(True),
                    PoDelegation.valid_from <= date.today(), PoDelegation.valid_to >= date.today(),
                ).order_by(PoDelegation.id.desc())
            )
            manager_id = d.manager_id if d else user.id

    # Total Amount entry: derive per-unit rate when only the total is supplied
    if payload.total is not None and payload.rate is None and payload.qty:
        payload.rate = round(float(payload.total) / float(payload.qty), 4)

    # ---- Rate audit: manual rate without a quotation/PO basis needs a reason ----
    manual_rate_used = False
    for ln in lines:
        mat = db.scalar(select(Material).where(Material.sku == ln.material))
        if not mat:
            continue
        sup = db.get(Supplier, sup.id)
        qrate = db.scalar(
            select(SupplierQuotation.quoted_rate)
            .where(SupplierQuotation.supplier_id == sup.id, SupplierQuotation.material_id == mat.id, SupplierQuotation.status == "Active")
            .order_by(SupplierQuotation.id.desc()).limit(1)
        )
        prate = db.scalar(
            select(PurchaseOrderItem.unit_rate)
            .join(PurchaseOrder, PurchaseOrderItem.po_id == PurchaseOrder.id)
            .where(PurchaseOrder.supplier_id == sup.id, PurchaseOrderItem.material_id == mat.id, PurchaseOrder.status != "Cancelled")
            .order_by(PurchaseOrder.id.desc()).limit(1)
        )
        detected = float(qrate) if qrate is not None else (float(prate) if prate is not None else None)
        if detected is None and ln.rate is not None and ln.rate != suggested_rate(db, mat.id):
            if not (payload.rate_reason or "").strip():
                raise HTTPException(status_code=400, detail=f"No quotation/PO rate for {ln.material} - manual rate requires a reason")
            manual_rate_used = True
        elif detected is not None and ln.rate is not None and abs(float(ln.rate) - detected) > 0.01:
            manual_rate_used = True

    budget_before = committed_amount(db, br.id)
    po_value = round(sum(float(ln.qty) * float(ln.rate or 0) for ln in lines), 2)

    terms = payload.payment_terms if payload.payment_terms in ("Prepaid", "Credit") else "Credit"
    po = PurchaseOrder(
        po_no=po_no,
        branch_id=br.id,
        pr_id=pr.id if pr else None,
        supplier_id=sup.id,
        order_date=date.today(),
        expected_delivery_date=payload.due,
        status=payload.status if payload.status in ("Draft", "Pending Authorization", "Open") else "Open",
        payment_terms=terms,
        authorized_by=manager_id,
        created_by=user.id,
    )
    db.add(po)
    db.flush()

    for ln in lines:
        mat = db.scalar(select(Material).where(Material.sku == ln.material))
        if not mat:
            raise HTTPException(status_code=400, detail=f"Unknown material: {ln.material}")
        db.add(
            PurchaseOrderItem(
                po_id=po.id,
                pr_item_id=ln.pr_item_id,
                material_id=mat.id,
                ordered_qty=ln.qty,
                received_qty=0,
                unit_rate=ln.rate,
            )
        )
        if pr and ln.pr_item_id:
            pr_item = db.get(PurchaseRequisitionItem, ln.pr_item_id)
            if pr_item:
                pr_item.converted_qty = float(pr_item.converted_qty) + ln.qty

    if pr:
        all_done = all(float(i.converted_qty) >= float(i.requested_qty) for i in pr.items)
        if all_done:
            pr.status = "Converted to PO"
        convert_reservation(db, pr, po)

    # ---- Immutable PO audit record ----
    item_summary = "; ".join(f"{ln.material} x{ln.qty}@{ln.rate}" for ln in lines)[:500]
    db.add(PoAuditLog(
        po_id=po.id, po_no=po.po_no, created_by_id=user.id, authorized_by_id=manager_id,
        delegated=delegated, supplier=sup.name if sup else "",
        item_summary=item_summary, total_amount=po_value,
        budget_before=budget_before, budget_after=round(budget_before + po_value, 2),
        manual_rate=manual_rate_used, rate_reason=payload.rate_reason,
    ))

    db.commit()
    db.refresh(po)
    return _serialize_po(po, db)


# ---------- Direct PO delegation (Plant Manager only) ----------

def _require_po_manager(user: User) -> None:
    if not (is_plant_manager(user) or "*" in user_permissions(user)):
        raise HTTPException(status_code=403, detail="Only the Plant Manager can manage Direct PO delegation")


class DelegationIn(BaseModel):
    delegate_email: str
    valid_from: date
    valid_to: date


def _ser_delegation(d: PoDelegation, db: Session) -> dict:
    mgr = db.get(User, d.manager_id)
    dlg = db.get(User, d.delegate_user_id)
    return {
        "id": d.id,
        "manager": mgr.name if mgr else "?",
        "delegate": dlg.name if dlg else "?",
        "delegate_email": dlg.email if dlg else "",
        "valid_from": d.valid_from.isoformat(),
        "valid_to": d.valid_to.isoformat(),
        "active": bool(d.active and not d.revoked_at),
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def delegation_list(db: Session) -> list[dict]:
    rows = db.scalars(select(PoDelegation).order_by(PoDelegation.id.desc())).all()
    return [_ser_delegation(d, db) for d in rows]


@router.get("/api/admin/po-delegation")
def list_delegations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return delegation_list(db)


@router.post("/api/admin/po-delegation")
def set_delegation(payload: DelegationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_po_manager(user)
    if payload.valid_to < payload.valid_from:
        raise HTTPException(status_code=400, detail="Expiry must be on/after start date")
    dlg = db.scalar(select(User).where(User.email == payload.delegate_email))
    if not dlg:
        raise HTTPException(status_code=404, detail="Delegate user not found")
    if dlg.status != "Active":
        raise HTTPException(status_code=400, detail="Delegate must be an active user")
    if is_plant_manager(dlg) or dlg.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot delegate to the Plant Manager or yourself")
    # One active delegation at a time: deactivate previous ones
    for old in db.scalars(select(PoDelegation).where(PoDelegation.active.is_(True))).all():
        old.active = False
        old.revoked_at = datetime.now(timezone.utc)
    d = PoDelegation(manager_id=user.id, delegate_user_id=dlg.id,
                     valid_from=payload.valid_from, valid_to=payload.valid_to, active=True)
    db.add(d)
    db.commit()
    db.refresh(d)
    return _ser_delegation(d, db)


@router.post("/api/admin/po-delegation/revoke")
def revoke_delegation(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_po_manager(user)
    for d in db.scalars(select(PoDelegation).where(PoDelegation.active.is_(True))).all():
        d.active = False
        d.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"revoked": True}


@router.post("/api/pos/{po_no}/action")
def action_po(
    po_no: str,
    action: str,
    reason: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("procurement.approve")),
):
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == po_no))
    if not po:
        raise HTTPException(status_code=404, detail="PO not found")
    act = action.lower()
    reason = (reason or "").strip()
    pending = sum(max(0.0, float(i.ordered_qty) - float(i.received_qty)) for i in po.items)
    if act == "authorize" and po.status in ("Draft", "Pending Authorization"):
        po.status = "Open"
        po.authorized_by = user.id
    elif act == "close" and po.status in ("Open", "Partially Received"):
        if pending > 0 and not reason:
            raise HTTPException(status_code=400, detail="Closure reason is required when closing a PO with pending quantity")
        po.status = "Closed"
        po.status_reason = reason or None
    elif act == "cancel" and po.status in ("Draft", "Pending Authorization", "Open"):
        if any(float(i.received_qty) > 0 for i in po.items):
            raise HTTPException(status_code=400, detail="Cannot cancel PO with existing GRN receipts; close it instead")
        if not reason:
            raise HTTPException(status_code=400, detail="Cancellation reason is required")
        po.status = "Cancelled"
        po.status_reason = reason
        release_for_po_cancel(db, po)
    else:
        raise HTTPException(status_code=400, detail=f"Invalid PO action {action} for status {po.status}")
    db.commit()
    db.refresh(po)
    return _serialize_po(po, db)
