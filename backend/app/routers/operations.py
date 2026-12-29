from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.security import get_current_user, require_any_permission, require_permission, resolve_scoped_branch
from ..core.transactions import get_usable_availability, next_code, post_stock_movement, resolve_branch_and_warehouse, resolve_zone
from ..database import get_db
from ..models.auth import User
from ..models.master import Material
from ..models.operations import (
    BOM,
    BOMItem,
    FinishedGoodsReceipt,
    Machine,
    MaintenanceWorkOrder,
    MaterialIssue,
    MaterialIssueItem,
    MaterialIssueRequest,
    MaterialReturn,
    ProductionConsumption,
    ProductionOrder,
)
from ..models.org import Branch, Warehouse
from ..models.procurement import QualityInspection, QualityInspectionItem

router = APIRouter(tags=["Issues, Returns, Production, Maintenance & FG"])


class IssueRequestIn(BaseModel):
    material: str
    qty: float = Field(gt=0)
    dept: str = "Production"
    work_order_type: str = "PRODUCTION"
    ref: str
    branch_code: str | None = None


class MaterialIssueIn(BaseModel):
    id: str | None = None
    request_no: str | None = None
    material: str
    qty: float = Field(gt=0)
    dept: str = "Production"
    ref: str
    date: date
    issuedBy: str = "Dev Patel"
    branch_code: str | None = None


class MaterialReturnIn(BaseModel):
    original_issue_no: str
    qty: float = Field(gt=0)
    return_condition: str = "Unused"
    reason: str | None = None


class ProductionOrderIn(BaseModel):
    id: str | None = None
    product: str
    qty: float = Field(gt=0)
    start: date
    end: date
    material: str
    reqQty: float = Field(gt=0)
    consumed: float = Field(default=0, ge=0)
    status: str = "Planned"
    branch_code: str | None = None


class ProductionConsumeIn(BaseModel):
    material: str
    consumed_qty: float = Field(ge=0)
    returned_qty: float = Field(default=0, ge=0)
    wastage_qty: float = Field(default=0, ge=0)
    actual_output_qty: float | None = Field(default=None, ge=0)
    complete: bool = False


class FGReceiptIn(BaseModel):
    production_order_no: str
    produced_qty: float = Field(gt=0)
    accepted_qty: float = Field(ge=0)
    rejected_qty: float = Field(default=0, ge=0)
    receipt_date: date


class MachineIn(BaseModel):
    name: str
    location: str | None = None
    criticality: str = "Medium"
    branch_code: str | None = None


class MaintenanceIn(BaseModel):
    machine_code: str
    maintenance_type: str = "Preventive"
    priority: str = "Medium"
    description: str
    scheduled_date: date
    branch_code: str | None = None


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


@router.get("/api/issue-requests")
def list_issue_requests(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(MaterialIssueRequest).order_by(MaterialIssueRequest.id.desc())
    if br_id:
        stmt = stmt.where(MaterialIssueRequest.branch_id == br_id)
    out = []
    for r in db.scalars(stmt).all():
        it = r.items[0] if r.items else None
        mat = db.get(Material, it.material_id) if it else None
        out.append(
            {
                "id": r.request_no,
                "material": mat.sku if mat else "",
                "qty": float(it.requested_qty) if it else 0,
                "issued_qty": float(it.issued_qty) if it else 0,
                "dept": r.department,
                "work_order_type": r.work_order_type,
                "ref": r.work_order_id,
                "status": r.status,
                "date": r.created_at.date().isoformat(),
            }
        )
    return out


@router.post("/api/issue-requests")
def create_issue_request(payload: IssueRequestIn, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["issue.create", "issue.write"]))):
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    _, _, avail = get_usable_availability(db, mat.id, branch_id=br.id)
    if avail < payload.qty:
        raise HTTPException(status_code=400, detail=f"Insufficient unreserved stock: {avail} {mat.uom.code} available")
    req = MaterialIssueRequest(
        request_no=next_code(db, MaterialIssueRequest, MaterialIssueRequest.request_no, "MIR-", 4),
        branch_id=br.id,
        department=payload.dept,
        work_order_type=payload.work_order_type,
        work_order_id=payload.ref,
        requested_by=user.id,
        status="Requested",
    )
    db.add(req)
    db.flush()
    db.add(MaterialIssueItem(request_id=req.id, material_id=mat.id, requested_qty=payload.qty))
    db.commit()
    return {"id": req.request_no, "material": mat.sku, "qty": payload.qty, "dept": req.department, "ref": req.work_order_id, "status": req.status}


@router.post("/api/issue-requests/{request_no}/approve")
def approve_issue_request(request_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.approve"))):
    req = db.scalar(select(MaterialIssueRequest).where(MaterialIssueRequest.request_no == request_no))
    if not req:
        raise HTTPException(status_code=404, detail="Issue request not found")
    req.status = "Approved"
    req.approved_by = user.id
    db.commit()
    return {"id": req.request_no, "status": req.status}


@router.get("/api/issues")
def list_issues(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(MaterialIssue).order_by(MaterialIssue.id.desc())
    if br_id:
        stmt = stmt.where(MaterialIssue.branch_id == br_id)
    out = []
    for i in db.scalars(stmt).all():
        mat = db.get(Material, i.material_id)
        out.append(
            {
                "id": i.issue_no,
                "material": mat.sku if mat else "",
                "qty": float(i.qty),
                "dept": i.department,
                "ref": i.reference_no,
                "date": i.issue_date.isoformat(),
                "issuedBy": i.issued_by_name,
            }
        )
    return out


@router.post("/api/issues")
def create_issue(payload: MaterialIssueIn, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.write"))):
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")
    br, wh = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    _, _, avail = get_usable_availability(db, mat.id, branch_id=br.id, warehouse_id=wh.id)
    if payload.qty > avail:
        raise HTTPException(status_code=400, detail=f"Insufficient stock: only {avail} {mat.uom.code} unreserved available")

    req = None
    if payload.request_no:
        req = db.scalar(select(MaterialIssueRequest).where(MaterialIssueRequest.request_no == payload.request_no))
        if not req or req.status not in ("Approved", "Partially Issued"):
            raise HTTPException(status_code=400, detail="Issue request must be Approved before issuing")

    issue_no = payload.id or next_code(db, MaterialIssue, MaterialIssue.issue_no, "ISS-", 4)
    if db.scalar(select(MaterialIssue).where(MaterialIssue.issue_no == issue_no)):
        raise HTTPException(status_code=400, detail="Duplicate issue number")

    zone = resolve_zone(db, wh.id, mat, stock_bucket="USABLE")
    post_stock_movement(
        db,
        branch_id=br.id,
        warehouse_id=wh.id,
        zone_id=zone.id,
        material_id=mat.id,
        qty_delta=-payload.qty,
        txn_type="ISSUE_OUT",
        stock_bucket="USABLE",
        reference_type="MATERIAL_ISSUE",
        reference_id=issue_no,
        unit_rate=float(mat.unit_rate),
        user_id=user.id,
        remarks=f"Issued to {payload.dept} ({payload.ref})",
    )

    iss = MaterialIssue(
        issue_no=issue_no,
        request_id=req.id if req else None,
        branch_id=br.id,
        warehouse_id=wh.id,
        material_id=mat.id,
        qty=payload.qty,
        department=payload.dept,
        reference_no=payload.ref,
        issue_date=payload.date,
        issued_by_name=payload.issuedBy,
        issued_by=user.id,
    )
    db.add(iss)

    if req and req.items:
        it = req.items[0]
        it.issued_qty = float(it.issued_qty) + payload.qty
        req.status = "Issued" if float(it.issued_qty) >= float(it.requested_qty) else "Partially Issued"

    # Link to ProductionOrder consumption tracking if ref matches an order_no
    wo = db.scalar(select(ProductionOrder).where(ProductionOrder.order_no == payload.ref))
    if wo:
        pc = db.scalar(select(ProductionConsumption).where(ProductionConsumption.production_order_id == wo.id, ProductionConsumption.material_id == mat.id))
        if pc:
            pc.issued_qty = float(pc.issued_qty) + payload.qty
        else:
            db.add(ProductionConsumption(production_order_id=wo.id, material_id=mat.id, planned_qty=0, issued_qty=payload.qty))

    db.commit()
    return {"id": iss.issue_no, "material": mat.sku, "qty": float(iss.qty), "dept": iss.department, "ref": iss.reference_no, "date": iss.issue_date.isoformat(), "issuedBy": iss.issued_by_name}


@router.get("/api/returns")
def list_returns(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(MaterialReturn).order_by(MaterialReturn.id.desc())
    if br_id:
        stmt = stmt.where(MaterialReturn.branch_id == br_id)
    out = []
    for r in db.scalars(stmt).all():
        iss = db.get(MaterialIssue, r.original_issue_id)
        mat = db.get(Material, r.material_id)
        out.append(
            {
                "id": r.return_no,
                "original_issue": iss.issue_no if iss else "",
                "material": mat.sku if mat else "",
                "qty": float(r.qty),
                "condition": r.return_condition,
                "reason": r.reason or "",
                "status": r.status,
                "date": r.created_at.date().isoformat(),
            }
        )
    return out


@router.post("/api/returns")
def create_return(payload: MaterialReturnIn, db: Session = Depends(get_db), user: User = Depends(require_permission("issue.write"))):
    iss = db.scalar(select(MaterialIssue).where(MaterialIssue.issue_no == payload.original_issue_no))
    if not iss:
        raise HTTPException(status_code=404, detail="Original material issue transaction not found")
    if payload.qty > float(iss.qty):
        raise HTTPException(status_code=400, detail=f"Return quantity cannot exceed original issued quantity ({float(iss.qty)})")

    mat = db.get(Material, iss.material_id)
    ret_no = next_code(db, MaterialReturn, MaterialReturn.return_no, "RET-", 4)
    ret = MaterialReturn(
        return_no=ret_no,
        original_issue_id=iss.id,
        branch_id=iss.branch_id,
        warehouse_id=iss.warehouse_id,
        material_id=iss.material_id,
        qty=payload.qty,
        return_condition=payload.return_condition,
        reason=payload.reason,
        status="Pending QC",
        returned_by=user.id,
    )
    db.add(ret)
    db.flush()

    # Returned materials enter QC_HOLD first until inspected
    qc_zone = resolve_zone(db, iss.warehouse_id, mat, stock_bucket="QC_HOLD")
    post_stock_movement(
        db,
        branch_id=iss.branch_id,
        warehouse_id=iss.warehouse_id,
        zone_id=qc_zone.id,
        material_id=mat.id,
        qty_delta=payload.qty,
        txn_type="RETURN_IN",
        stock_bucket="QC_HOLD",
        reference_type="MATERIAL_RETURN",
        reference_id=ret_no,
        unit_rate=float(mat.unit_rate),
        user_id=user.id,
        remarks=f"Return against {iss.issue_no} ({payload.return_condition}) awaiting QC",
    )

    qc = QualityInspection(
        inspection_no=next_code(db, QualityInspection, QualityInspection.inspection_no, "QC-", 4),
        branch_id=iss.branch_id,
        return_id=ret.id,
        inspector_name="Unassigned",
        status="Pending",
        overall_remarks=f"Return inspection for {ret_no} ({payload.return_condition})",
    )
    db.add(qc)
    db.flush()
    db.add(QualityInspectionItem(inspection_id=qc.id, material_id=mat.id, inspected_qty=payload.qty, result="Pending"))
    db.commit()
    return {"id": ret.return_no, "original_issue": iss.issue_no, "material": mat.sku, "qty": payload.qty, "condition": ret.return_condition, "status": ret.status}


@router.get("/api/production-orders")
def list_production_orders(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("production.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(ProductionOrder).order_by(ProductionOrder.id.desc())
    if br_id:
        stmt = stmt.where(ProductionOrder.branch_id == br_id)
    out = []
    for o in db.scalars(stmt).all():
        fg = db.get(Material, o.finished_material_id)
        pc = o.consumptions[0] if o.consumptions else None
        mat = db.get(Material, pc.material_id) if pc else None
        out.append(
            {
                "id": o.order_no,
                "db_id": o.id,
                "product": fg.name if fg else "",
                "qty": float(o.planned_output_qty),
                "actual_output": float(o.actual_output_qty),
                "start": o.start_date.isoformat(),
                "end": o.end_date.isoformat(),
                "material": mat.sku if mat else "",
                "reqQty": float(pc.planned_qty) if pc else 0.0,
                "issuedQty": float(pc.issued_qty) if pc else 0.0,
                "consumed": float(pc.consumed_qty) if pc else 0.0,
                "returned": float(pc.returned_qty) if pc else 0.0,
                "wastage": float(pc.wastage_qty) if pc else 0.0,
                "status": o.status,
            }
        )
    return out


@router.post("/api/production-orders")
def create_production_order(payload: ProductionOrderIn, db: Session = Depends(get_db), user: User = Depends(require_permission("production.write"))):
    if payload.end < payload.start:
        raise HTTPException(status_code=400, detail="End date must be on or after start date")
    fg = db.scalar(select(Material).where((Material.name == payload.product) | (Material.sku == payload.product)))
    rm = db.scalar(select(Material).where(Material.sku == payload.material))
    if not fg or not rm:
        raise HTTPException(status_code=404, detail="Finished product or raw material not found")
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    wo_no = payload.id or next_code(db, ProductionOrder, ProductionOrder.order_no, "WO-", 3)
    wo = ProductionOrder(
        order_no=wo_no,
        branch_id=br.id,
        finished_material_id=fg.id,
        planned_output_qty=payload.qty,
        start_date=payload.start,
        end_date=payload.end,
        status=payload.status,
        created_by=user.id,
    )
    db.add(wo)
    db.flush()
    db.add(ProductionConsumption(production_order_id=wo.id, material_id=rm.id, planned_qty=payload.reqQty, consumed_qty=payload.consumed))
    db.commit()
    return {"id": wo.order_no, "product": fg.name, "qty": float(wo.planned_output_qty), "material": rm.sku, "reqQty": payload.reqQty, "status": wo.status}


@router.post("/api/production-orders/{order_no}/consume")
def record_production_consumption(order_no: str, payload: ProductionConsumeIn, db: Session = Depends(get_db), user: User = Depends(require_permission("production.write"))):
    wo = db.scalar(select(ProductionOrder).where(ProductionOrder.order_no == order_no))
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not wo or not mat:
        raise HTTPException(status_code=404, detail="Production order or material not found")
    pc = db.scalar(select(ProductionConsumption).where(ProductionConsumption.production_order_id == wo.id, ProductionConsumption.material_id == mat.id))
    if not pc:
        raise HTTPException(status_code=400, detail="Material is not assigned to this production order")
    accounted = payload.consumed_qty + payload.returned_qty + payload.wastage_qty
    if float(pc.issued_qty) > 0 and accounted > float(pc.issued_qty):
        raise HTTPException(
            status_code=400,
            detail=f"Consumed + Returned + Wastage ({accounted}) cannot exceed issued qty ({float(pc.issued_qty)})",
        )
    pc.consumed_qty = payload.consumed_qty
    pc.returned_qty = payload.returned_qty
    pc.wastage_qty = payload.wastage_qty
    if payload.actual_output_qty is not None:
        wo.actual_output_qty = payload.actual_output_qty
    if payload.complete:
        wo.status = "Completed"
    elif wo.status == "Planned":
        wo.status = "In Progress"
    db.commit()
    return {"id": wo.order_no, "consumed": float(pc.consumed_qty), "returned": float(pc.returned_qty), "wastage": float(pc.wastage_qty), "status": wo.status}


@router.get("/api/finished-goods")
def list_finished_goods(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("finished.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    mats = db.scalars(select(Material).order_by(Material.id.asc())).all()
    out = []
    for m in mats:
        if m.category.category_type != "Finished Good":
            continue
        _, _, avail = get_usable_availability(db, m.id, branch_id=br_id)
        _, wh = resolve_branch_and_warehouse(db, br_id)
        out.append(
            {
                "code": m.sku,
                "name": m.name,
                "uom": m.uom.code,
                "qty": avail,
                "minQty": float(m.min_stock),
                "price": float(m.unit_rate),
                "warehouse": wh.name,
            }
        )
    return out


@router.post("/api/finished-goods/receipts")
def create_fg_receipt(payload: FGReceiptIn, db: Session = Depends(get_db), user: User = Depends(require_permission("production.write"))):
    wo = db.scalar(select(ProductionOrder).where(ProductionOrder.order_no == payload.production_order_no))
    if not wo:
        raise HTTPException(status_code=404, detail="Production order not found")
    if abs((payload.accepted_qty + payload.rejected_qty) - payload.produced_qty) > 0.001:
        raise HTTPException(status_code=400, detail="Accepted + Rejected must equal Produced quantity")
    fg = db.get(Material, wo.finished_material_id)
    br, wh = resolve_branch_and_warehouse(db, branch_id=wo.branch_id, user=user)
    rec_no = next_code(db, FinishedGoodsReceipt, FinishedGoodsReceipt.receipt_no, "FGR-", 4)

    rec = FinishedGoodsReceipt(
        receipt_no=rec_no,
        production_order_id=wo.id,
        branch_id=br.id,
        warehouse_id=wh.id,
        finished_material_id=fg.id,
        produced_qty=payload.produced_qty,
        accepted_qty=payload.accepted_qty,
        rejected_qty=payload.rejected_qty,
        receipt_date=payload.receipt_date,
        status="Accepted" if payload.rejected_qty == 0 else ("Rejected" if payload.accepted_qty == 0 else "Partially Accepted"),
    )
    db.add(rec)

    if payload.accepted_qty > 0:
        fg_zone = resolve_zone(db, wh.id, fg, stock_bucket="USABLE", zone_type="FINISHED_GOODS")
        post_stock_movement(
            db, branch_id=br.id, warehouse_id=wh.id, zone_id=fg_zone.id, material_id=fg.id,
            qty_delta=payload.accepted_qty, txn_type="FG_RECEIPT", stock_bucket="USABLE",
            reference_type="FG_RECEIPT", reference_id=rec_no, unit_rate=float(fg.unit_rate), user_id=user.id,
            remarks=f"FG QC accepted from {wo.order_no}",
        )
    if payload.rejected_qty > 0:
        rej_zone = resolve_zone(db, wh.id, fg, stock_bucket="REJECTED")
        post_stock_movement(
            db, branch_id=br.id, warehouse_id=wh.id, zone_id=rej_zone.id, material_id=fg.id,
            qty_delta=payload.rejected_qty, txn_type="QC_REJECT", stock_bucket="REJECTED",
            reference_type="FG_RECEIPT", reference_id=rec_no, unit_rate=float(fg.unit_rate), user_id=user.id,
            remarks=f"FG QC rejected from {wo.order_no}",
        )
    wo.actual_output_qty = float(wo.actual_output_qty) + payload.accepted_qty
    wo.status = "Completed"
    db.commit()
    return {"id": rec_no, "production_order": wo.order_no, "produced": payload.produced_qty, "accepted": payload.accepted_qty, "rejected": payload.rejected_qty, "status": rec.status}


@router.get("/api/machines")
def list_machines(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("production.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(Machine).order_by(Machine.id.asc())
    if br_id:
        stmt = stmt.where(Machine.branch_id == br_id)
    return [{"id": m.machine_code, "name": m.name, "location": m.location or "", "criticality": m.criticality, "status": m.status} for m in db.scalars(stmt).all()]


@router.post("/api/machines")
def create_machine(payload: MachineIn, db: Session = Depends(get_db), user: User = Depends(require_permission("production.write"))):
    br, _ = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    m = Machine(machine_code=next_code(db, Machine, Machine.machine_code, "MCH-", 3), branch_id=br.id, name=payload.name, location=payload.location, criticality=payload.criticality)
    db.add(m)
    db.commit()
    return {"id": m.machine_code, "name": m.name, "location": m.location or "", "criticality": m.criticality, "status": m.status}


@router.get("/api/maintenance-orders")
def list_maintenance_orders(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("production.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(MaintenanceWorkOrder).order_by(MaintenanceWorkOrder.id.desc())
    if br_id:
        stmt = stmt.where(MaintenanceWorkOrder.branch_id == br_id)
    out = []
    for mwo in db.scalars(stmt).all():
        mc = db.get(Machine, mwo.machine_id)
        out.append({"id": mwo.mwo_no, "machine": mc.name if mc else "", "machine_code": mc.machine_code if mc else "", "type": mwo.maintenance_type, "priority": mwo.priority, "description": mwo.description, "date": mwo.scheduled_date.isoformat(), "status": mwo.status})
    return out


@router.post("/api/maintenance-orders")
def create_maintenance_order(payload: MaintenanceIn, db: Session = Depends(get_db), user: User = Depends(require_permission("production.write"))):
    mc = db.scalar(select(Machine).where((Machine.machine_code == payload.machine_code) | (Machine.name == payload.machine_code)))
    if not mc:
        raise HTTPException(status_code=404, detail="Machine not found")
    mwo = MaintenanceWorkOrder(
        mwo_no=next_code(db, MaintenanceWorkOrder, MaintenanceWorkOrder.mwo_no, "MWO-", 4),
        branch_id=mc.branch_id,
        machine_id=mc.id,
        maintenance_type=payload.maintenance_type,
        priority=payload.priority,
        description=payload.description,
        scheduled_date=payload.scheduled_date,
        status="Open",
        created_by=user.id,
    )
    db.add(mwo)
    db.commit()
    return {"id": mwo.mwo_no, "machine": mc.name, "type": mwo.maintenance_type, "priority": mwo.priority, "date": mwo.scheduled_date.isoformat(), "status": mwo.status}
