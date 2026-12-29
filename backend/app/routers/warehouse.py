from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.security import assert_branch_access, allowed_branch_ids, get_current_user, require_permission, resolve_scoped_branch
from ..core.transactions import get_usable_availability, next_code, post_stock_movement, reserve_stock, resolve_branch_and_warehouse, resolve_zone
from ..database import get_db
from ..models.auth import User
from ..models.inventory import StockAudit, StockAuditLine, StockBalance, StockLedger, StockReservation, StockTransfer
from ..models.master import Material
from ..models.org import Bin, Branch, Rack, StorageZone, Warehouse

router = APIRouter(tags=["Warehouse & Stock Ledger"])


class WarehouseIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1)
    plant: str
    manager: str
    capacity: float = Field(ge=0)
    status: str = "Active"


class LocationIn(BaseModel):
    warehouse: str
    zone_type: str = "RAW_MATERIAL"
    rack: str
    type: str = "Rack"
    status: str = "Available"


class ReserveIn(BaseModel):
    material: str
    qty: float = Field(gt=0)
    reference_type: str = "PRODUCTION"
    reference_id: str
    branch_code: str | None = None


class TransferIn(BaseModel):
    from_branch: str
    to_branch: str
    material: str
    qty: float = Field(gt=0)
    reason: str | None = None


class AuditIn(BaseModel):
    id: str | None = None
    name: str
    warehouse: str
    date: date
    status: str = "In Progress"


class AuditLineIn(BaseModel):
    audit: str
    material: str
    physical: float = Field(ge=0)


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


@router.get("/api/warehouses")
def list_warehouses(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(Warehouse).order_by(Warehouse.id.asc())
    if br_id:
        stmt = stmt.where(Warehouse.branch_id == br_id)
    out = []
    for w in db.scalars(stmt).all():
        br = db.get(Branch, w.branch_id)
        out.append(
            {
                "id": w.warehouse_code,
                "db_id": w.id,
                "name": w.name,
                "plant": br.name if br else "",
                "branch_code": br.branch_code if br else "",
                "manager": w.manager_name or "",
                "capacity": float(w.capacity),
                "is_default": w.is_default,
                "status": w.status,
            }
        )
    return out


@router.post("/api/warehouses")
def create_warehouse(payload: WarehouseIn, db: Session = Depends(get_db), _: User = Depends(require_permission("warehouse.write"))):
    br = db.scalar(select(Branch).where((Branch.name == payload.plant) | (Branch.branch_code == payload.plant)))
    if not br:
        raise HTTPException(status_code=400, detail="Unknown branch/plant")
    if db.scalar(select(Warehouse).where(Warehouse.name == payload.name)):
        raise HTTPException(status_code=400, detail="Warehouse name already exists")
    wh = Warehouse(
        warehouse_code=payload.id or next_code(db, Warehouse, Warehouse.warehouse_code, "WH-", 2),
        branch_id=br.id,
        name=payload.name,
        manager_name=payload.manager,
        capacity=payload.capacity,
        status=payload.status,
    )
    db.add(wh)
    db.flush()
    for zc, zn, zt in [
        ("Z-RM", "Raw Material Storage", "RAW_MATERIAL"),
        ("Z-SP", "Spare Parts Storage", "SPARE_PARTS"),
        ("Z-FG", "Finished Goods Storage", "FINISHED_GOODS"),
        ("Z-QH", "QC Hold Area", "QC_HOLD"),
        ("Z-RJ", "Rejected Material Area", "REJECTED"),
        ("Z-DP", "Dispatch Area", "DISPATCH"),
    ]:
        db.add(StorageZone(warehouse_id=wh.id, zone_code=zc, name=zn, zone_type=zt))
    db.commit()
    return {"id": wh.warehouse_code, "name": wh.name, "plant": br.name, "manager": wh.manager_name, "capacity": float(wh.capacity), "status": wh.status}


@router.get("/api/locations")
def list_locations(db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.read"))):
    allowed = allowed_branch_ids(user)
    bins = db.scalars(select(Bin).order_by(Bin.id.asc())).all()
    out = []
    for b in bins:
        rack = db.get(Rack, b.rack_id)
        zone = db.get(StorageZone, rack.zone_id) if rack else None
        wh = db.get(Warehouse, zone.warehouse_id) if zone else None
        if allowed is not None and (wh is None or wh.branch_id not in allowed):
            continue
        out.append(
            {
                "id": f"LOC-{b.id:03d}",
                "warehouse": wh.name if wh else "",
                "zone": zone.name if zone else "",
                "rack": f"{rack.rack_code}/{b.bin_code}" if rack else b.bin_code,
                "type": rack.rack_type if rack else "Rack",
                "status": b.status,
            }
        )
    return out


@router.post("/api/locations")
def create_location(payload: LocationIn, db: Session = Depends(get_db), _: User = Depends(require_permission("warehouse.write"))):
    wh = db.scalar(select(Warehouse).where(Warehouse.name == payload.warehouse))
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    zone = db.scalar(select(StorageZone).where(StorageZone.warehouse_id == wh.id, StorageZone.zone_type == payload.zone_type))
    if not zone:
        zone = db.scalar(select(StorageZone).where(StorageZone.warehouse_id == wh.id))
    rack_code, _, bin_code = payload.rack.partition("/")
    bin_code = bin_code or "B1"
    rack = db.scalar(select(Rack).where(Rack.zone_id == zone.id, Rack.rack_code == rack_code))
    if not rack:
        rack = Rack(zone_id=zone.id, rack_code=rack_code, rack_type=payload.type)
        db.add(rack)
        db.flush()
    b = Bin(rack_id=rack.id, bin_code=bin_code, status=payload.status)
    db.add(b)
    db.commit()
    return {"id": f"LOC-{b.id:03d}", "warehouse": wh.name, "zone": zone.name, "rack": payload.rack, "type": payload.type, "status": b.status}


@router.get("/api/stock/balances")
def list_stock_balances(branch: str | None = None, bucket: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(StockBalance).where(StockBalance.on_hand_qty > 0).order_by(StockBalance.id.asc())
    if br_id:
        stmt = stmt.where(StockBalance.branch_id == br_id)
    if bucket:
        stmt = stmt.where(StockBalance.stock_bucket == bucket)
    out = []
    for sb in db.scalars(stmt).all():
        wh = db.get(Warehouse, sb.warehouse_id)
        zone = db.get(StorageZone, sb.zone_id)
        mat = db.get(Material, sb.material_id)
        br = db.get(Branch, sb.branch_id)
        out.append(
            {
                "id": f"WS-{sb.id:03d}",
                "branch": br.name if br else "",
                "branch_code": br.branch_code if br else "",
                "warehouse": wh.name if wh else "",
                "zone": zone.name if zone else "",
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "bucket": sb.stock_bucket,
                "qty": float(sb.on_hand_qty),
                "reserved": float(sb.reserved_qty),
                "available": max(0.0, float(sb.on_hand_qty) - float(sb.reserved_qty)),
            }
        )
    return out


@router.get("/api/stock/ledger")
def list_stock_ledger(branch: str | None = None, material: str | None = None, limit: int = 200, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(StockLedger).order_by(StockLedger.id.desc()).limit(limit)
    if br_id:
        stmt = stmt.where(StockLedger.branch_id == br_id)
    if material:
        mat = db.scalar(select(Material).where(Material.sku == material))
        if mat:
            stmt = stmt.where(StockLedger.material_id == mat.id)
    out = []
    for l in db.scalars(stmt).all():
        mat = db.get(Material, l.material_id)
        wh = db.get(Warehouse, l.warehouse_id)
        br = db.get(Branch, l.branch_id)
        out.append(
            {
                "id": l.txn_no,
                "date": l.created_at.date().isoformat(),
                "timestamp": l.created_at.isoformat(),
                "branch": br.name if br else "",
                "warehouse": wh.name if wh else "",
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "txn_type": l.txn_type,
                "bucket": l.stock_bucket,
                "qty_delta": float(l.qty_delta),
                "ref": f"{l.reference_type}:{l.reference_id}",
                "remarks": l.remarks or "",
            }
        )
    return out


@router.post("/api/stock/reserve")
def create_reservation(payload: ReserveIn, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.write"))):
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")
    br, wh = resolve_branch_and_warehouse(db, _branch_id(db, payload.branch_code), user=user)
    res = reserve_stock(db, branch_id=br.id, warehouse_id=wh.id, material=mat, qty=payload.qty, reference_type=payload.reference_type, reference_id=payload.reference_id)
    db.commit()
    return {"id": res.reservation_no, "material": mat.sku, "qty": float(res.reserved_qty), "status": res.status}


@router.get("/api/stock/transfers")
def list_transfers(db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.read"))):
    allowed = allowed_branch_ids(user)
    rows = db.scalars(select(StockTransfer).order_by(StockTransfer.id.desc())).all()
    if allowed is not None:
        rows = [t for t in rows if t.from_branch_id in allowed or t.to_branch_id in allowed]
    out = []
    for t in rows:
        fb = db.get(Branch, t.from_branch_id)
        tb = db.get(Branch, t.to_branch_id)
        mat = db.get(Material, t.material_id)
        out.append(
            {
                "id": t.transfer_no,
                "from_branch": fb.name if fb else "",
                "to_branch": tb.name if tb else "",
                "material": mat.sku if mat else "",
                "qty": float(t.qty),
                "reason": t.reason or "",
                "status": t.status,
                "date": t.created_at.date().isoformat(),
            }
        )
    return out


@router.post("/api/stock/transfers")
def create_transfer(payload: TransferIn, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.write"))):
    fb = db.scalar(select(Branch).where((Branch.branch_code == payload.from_branch) | (Branch.name == payload.from_branch)))
    tb = db.scalar(select(Branch).where((Branch.branch_code == payload.to_branch) | (Branch.name == payload.to_branch)))
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not fb or not tb or not mat:
        raise HTTPException(status_code=400, detail="Valid source branch, destination branch, and material required")
    if fb.id == tb.id:
        raise HTTPException(status_code=400, detail="Source and destination branches must differ")
    assert_branch_access(db, user, fb.id)
    assert_branch_access(db, user, tb.id)
    _, fwh = resolve_branch_and_warehouse(db, fb.id)
    _, twh = resolve_branch_and_warehouse(db, tb.id)
    _, _, avail = get_usable_availability(db, mat.id, branch_id=fb.id)
    if avail < payload.qty:
        raise HTTPException(status_code=400, detail=f"Insufficient stock at {fb.name}: {avail} available")
    tr = StockTransfer(
        transfer_no=next_code(db, StockTransfer, StockTransfer.transfer_no, "TRF-", 4),
        from_branch_id=fb.id,
        from_warehouse_id=fwh.id,
        to_branch_id=tb.id,
        to_warehouse_id=twh.id,
        material_id=mat.id,
        qty=payload.qty,
        reason=payload.reason,
        status="Requested",
        requested_by=user.id,
    )
    db.add(tr)
    db.commit()
    return {"id": tr.transfer_no, "from_branch": fb.name, "to_branch": tb.name, "material": mat.sku, "qty": float(tr.qty), "status": tr.status}


@router.post("/api/stock/transfers/{transfer_no}/complete")
def complete_transfer(transfer_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("warehouse.write"))):
    tr = db.scalar(select(StockTransfer).where(StockTransfer.transfer_no == transfer_no))
    if not tr:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if tr.status in ("Received", "Cancelled"):
        raise HTTPException(status_code=400, detail=f"Transfer already {tr.status}")
    mat = db.get(Material, tr.material_id)
    fzone = resolve_zone(db, tr.from_warehouse_id, mat, stock_bucket="USABLE")
    tzone = resolve_zone(db, tr.to_warehouse_id, mat, stock_bucket="USABLE")
    post_stock_movement(
        db, branch_id=tr.from_branch_id, warehouse_id=tr.from_warehouse_id, zone_id=fzone.id,
        material_id=mat.id, qty_delta=-float(tr.qty), txn_type="TRANSFER_OUT", stock_bucket="USABLE",
        reference_type="TRANSFER", reference_id=tr.transfer_no, unit_rate=float(mat.unit_rate), user_id=user.id,
        remarks=tr.reason or "Inter-branch stock transfer out",
    )
    post_stock_movement(
        db, branch_id=tr.to_branch_id, warehouse_id=tr.to_warehouse_id, zone_id=tzone.id,
        material_id=mat.id, qty_delta=float(tr.qty), txn_type="TRANSFER_IN", stock_bucket="USABLE",
        reference_type="TRANSFER", reference_id=tr.transfer_no, unit_rate=float(mat.unit_rate), user_id=user.id,
        remarks=tr.reason or "Inter-branch stock transfer in",
    )
    tr.status = "Received"
    tr.approved_by = user.id
    db.commit()
    return {"id": tr.transfer_no, "status": tr.status}


@router.get("/api/audits")
def list_audits(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("audit.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(StockAudit).order_by(StockAudit.id.desc())
    if br_id:
        stmt = stmt.where(StockAudit.branch_id == br_id)
    audit_rows = list(db.scalars(stmt).all())
    audits = []
    audit_ids = set()
    for a in audit_rows:
        wh = db.get(Warehouse, a.warehouse_id)
        audits.append({"id": a.audit_no, "name": a.name, "warehouse": wh.name if wh else "", "date": a.audit_date.isoformat(), "status": a.status})
        audit_ids.add(a.id)
    lines = []
    for ln in db.scalars(select(StockAuditLine).order_by(StockAuditLine.id.desc())).all():
        if ln.audit_id not in audit_ids:
            continue
        aud = db.get(StockAudit, ln.audit_id)
        mat = db.get(Material, ln.material_id)
        sys_q = float(ln.system_qty)
        var = float(ln.variance_qty)
        lines.append(
            {
                "id": ln.line_no,
                "audit": aud.audit_no if aud else "",
                "material": mat.sku if mat else "",
                "system": sys_q,
                "physical": float(ln.physical_qty),
                "variance": var,
                "varPct": f"{round((var / sys_q) * 100, 1)}%" if sys_q else "—",
                "value": round(var * float(mat.unit_rate if mat else 0), 2),
                "status": "Adjusted" if ln.adjusted_ledger_id else ("Match" if var == 0 else "Variance"),
            }
        )
    return {"audits": audits, "auditLines": lines}


@router.post("/api/audits")
def create_audit(payload: AuditIn, db: Session = Depends(get_db), _: User = Depends(require_permission("audit.write"))):
    wh = db.scalar(select(Warehouse).where(Warehouse.name == payload.warehouse))
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    a = StockAudit(
        audit_no=payload.id or next_code(db, StockAudit, StockAudit.audit_no, "AUD-", 3),
        name=payload.name,
        branch_id=wh.branch_id,
        warehouse_id=wh.id,
        audit_date=payload.date,
        status=payload.status,
    )
    db.add(a)
    db.commit()
    return {"id": a.audit_no, "name": a.name, "warehouse": wh.name, "date": a.audit_date.isoformat(), "status": a.status}


@router.post("/api/audits/{audit_no}/complete")
def complete_audit(audit_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("audit.approve"))):
    a = db.scalar(select(StockAudit).where(StockAudit.audit_no == audit_no))
    if not a:
        raise HTTPException(status_code=404, detail="Audit not found")
    a.status = "Completed"
    a.approved_by = user.id
    db.commit()
    return {"id": a.audit_no, "status": a.status}


@router.post("/api/audit-lines")
def add_audit_line(payload: AuditLineIn, db: Session = Depends(get_db), _: User = Depends(require_permission("audit.write"))):
    aud = db.scalar(select(StockAudit).where(StockAudit.audit_no == payload.audit))
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not aud or not mat:
        raise HTTPException(status_code=404, detail="Audit or material not found")
    if aud.status == "Completed":
        raise HTTPException(status_code=400, detail="Cannot add counts to a completed audit")
    sys_qty, _, _ = get_usable_availability(db, mat.id, warehouse_id=aud.warehouse_id)
    ln = StockAuditLine(
        line_no=next_code(db, StockAuditLine, StockAuditLine.line_no, "AL-", 3),
        audit_id=aud.id,
        material_id=mat.id,
        system_qty=sys_qty,
        physical_qty=payload.physical,
        variance_qty=round(payload.physical - sys_qty, 3),
    )
    db.add(ln)
    db.commit()
    return {"id": ln.line_no, "audit": aud.audit_no, "material": mat.sku, "system": sys_qty, "physical": payload.physical, "variance": float(ln.variance_qty)}


@router.post("/api/audit-lines/{line_no}/adjust")
def adjust_audit_variance(line_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("audit.approve"))):
    ln = db.scalar(select(StockAuditLine).where(StockAuditLine.line_no == line_no))
    if not ln:
        raise HTTPException(status_code=404, detail="Audit line not found")
    if ln.adjusted_ledger_id:
        raise HTTPException(status_code=400, detail="Audit variance already adjusted")
    aud = db.get(StockAudit, ln.audit_id)
    mat = db.get(Material, ln.material_id)
    sys_qty, _, _ = get_usable_availability(db, mat.id, warehouse_id=aud.warehouse_id)
    delta = round(float(ln.physical_qty) - sys_qty, 3)
    if delta == 0:
        raise HTTPException(status_code=400, detail="No variance to adjust")
    zone = resolve_zone(db, aud.warehouse_id, mat, stock_bucket="USABLE")
    ledger = post_stock_movement(
        db,
        branch_id=aud.branch_id,
        warehouse_id=aud.warehouse_id,
        zone_id=zone.id,
        material_id=mat.id,
        qty_delta=delta,
        txn_type="AUDIT_ADJUSTMENT",
        stock_bucket="USABLE",
        reference_type="STOCK_AUDIT",
        reference_id=f"{aud.audit_no}/{ln.line_no}",
        unit_rate=float(mat.unit_rate),
        user_id=user.id,
        remarks=f"Authorized physical audit variance adjustment ({sys_qty} -> {ln.physical_qty})",
    )
    ln.adjusted_ledger_id = ledger.id
    db.commit()
    return {"id": ln.line_no, "ledger_txn": ledger.txn_no, "delta": delta}
