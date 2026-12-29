from datetime import date
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..core.security import (
    assert_branch_access, get_current_user, require_any_permission,
    require_permission, resolve_scoped_branch,
)
from ..core.transactions import next_code, post_stock_movement, resolve_branch_and_warehouse, resolve_zone
from ..database import get_db
from ..models.auth import User
from ..models.master import Batch, Material, Supplier
from ..models.org import Branch, Warehouse
from ..models.procurement import (
    GateEntry,
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
    QualityInspection,
    QualityInspectionItem,
)

router = APIRouter(tags=["Inward & Quality Control"])


class GateEntryIn(BaseModel):
    po: str
    vehicle: str
    driver_name: str | None = None
    challan: str
    challan_date: date


class GRNIn(BaseModel):
    id: str | None = None
    po: str
    supplier: str | None = None
    material: str
    received: float = Field(gt=0)
    invoice_qty: float | None = Field(default=None, gt=0)
    invoice_no: str | None = None
    challan: str
    vehicle: str | None = None
    date: date
    batch_no: str | None = None
    expiry_date: date | None = None
    warehouse_id: int | None = None


class GRNItemIn(BaseModel):
    po_item_id: int
    received_qty: float = Field(gt=0)
    invoice_qty: float | None = Field(default=None, gt=0)
    batch_no: str | None = None
    expiry_date: date | None = None


class GRNFromPOIn(BaseModel):
    po: str
    challan: str
    challan_date: date | None = None
    vehicle: str | None = None
    invoice_no: str | None = None
    received_date: date
    warehouse_id: int | None = None
    remarks: str | None = None
    items: list[GRNItemIn] = Field(min_length=1)


class QCDecisionIn(BaseModel):
    accepted_qty: float = Field(ge=0)
    rejected_qty: float = Field(default=0, ge=0)
    quarantined_qty: float = Field(default=0, ge=0)
    inspector: str = "P. More"
    criteria: str | None = None
    measurements: str | None = None
    rejection_reason: str | None = None
    remarks: str | None = None


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


def _received_qty_for_po_item(db: Session, po_item_id: int) -> float:
    """Total physically received qty across all valid (non-cancelled) GRNs for a PO item."""
    return float(
        db.scalar(
            select(func.coalesce(func.sum(GoodsReceiptItem.received_qty), 0))
            .join(GoodsReceipt, GoodsReceiptItem.grn_id == GoodsReceipt.id)
            .where(GoodsReceiptItem.po_item_id == po_item_id)
        )
        or 0.0
    )


def _serialize_grn(g: GoodsReceipt, db: Session) -> dict:
    po = db.get(PurchaseOrder, g.po_id)
    sup = db.get(Supplier, g.supplier_id)
    creator = db.get(User, g.created_by) if g.created_by else None
    total_rec = sum(float(i.received_qty) for i in g.items)
    total_inv = sum(float(i.invoice_qty) for i in g.items)
    shortage = sum(float(i.shortage_qty) for i in g.items)
    excess = sum(float(i.excess_qty) for i in g.items)
    skus = []
    items_out = []
    batch_cache: dict[int, str] = {}
    for i in g.items:
        mat = db.get(Material, i.material_id)
        poi = db.get(PurchaseOrderItem, i.po_item_id) if i.po_item_id else None
        ordered = float(poi.ordered_qty) if poi else float(i.po_qty)
        prev = _received_qty_for_po_item(db, i.po_item_id) - float(i.received_qty) if i.po_item_id else 0.0
        if i.batch_id:
            if i.batch_id not in batch_cache:
                b = db.get(Batch, i.batch_id)
                batch_cache[i.batch_id] = b.batch_no if b else ""
        if mat and mat.sku not in skus:
            skus.append(mat.sku)
        items_out.append(
            {
                "grn_item_id": i.id,
                "po_item_id": i.po_item_id,
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "uom": mat.uom.code if mat and mat.uom else "",
                "ordered_qty": ordered,
                "previously_received": round(max(0.0, prev), 3),
                "pending_qty": round(max(0.0, ordered - prev), 3),
                "received_qty": float(i.received_qty),
                "invoice_qty": float(i.invoice_qty),
                "shortage_qty": float(i.shortage_qty),
                "excess_qty": float(i.excess_qty),
                "accepted_qty": float(i.accepted_qty),
                "rejected_qty": float(i.rejected_qty),
                "quarantined_qty": float(i.quarantined_qty),
                "batch_no": batch_cache.get(i.batch_id, "") if i.batch_id else "",
            }
        )
    return {
        "id": g.grn_no,
        "db_id": g.id,
        "po": po.po_no if po else "",
        "supplier": sup.name if sup else "",
        "material": ", ".join(skus),
        "item_count": len(g.items),
        "items": items_out,
        "received": total_rec,
        "invoice_qty": total_inv,
        "shortage": shortage,
        "excess": excess,
        "challan": g.challan_no,
        "challan_date": g.challan_date.isoformat() if g.challan_date else "",
        "invoice_no": g.invoice_no or "",
        "vehicle": g.vehicle_no or "",
        "date": g.received_date.isoformat(),
        "received_by": creator.name if creator else "",
        "remarks": g.remarks or "",
        "document_path": g.document_path or "",
        "status": g.status,
    }


def _serialize_qc(q: QualityInspection, db: Session) -> dict:
    grn = db.get(GoodsReceipt, q.grn_id) if q.grn_id else None
    first = q.items[0] if q.items else None
    mat = db.get(Material, first.material_id) if first else None
    qty = sum(float(i.inspected_qty) for i in q.items)
    acc = sum(float(i.accepted_qty) for i in q.items)
    rej = sum(float(i.rejected_qty) for i in q.items)
    hold = sum(float(i.quarantined_qty) for i in q.items)
    return {
        "id": q.inspection_no,
        "db_id": q.id,
        "grn": grn.grn_no if grn else (f"RET-{q.return_id}" if q.return_id else f"FGR-{q.fg_receipt_id}"),
        "material": mat.sku if mat else "",
        "qty": qty,
        "accepted_qty": acc,
        "rejected_qty": rej,
        "quarantined_qty": hold,
        "inspector": q.inspector_name,
        "inspection_date": q.inspection_date.isoformat() if q.inspection_date else "",
        "criteria": first.criteria if first and first.criteria else "",
        "measurements": first.measurements if first and first.measurements else "",
        "rejection_reason": first.rejection_reason if first and first.rejection_reason else "",
        "status": "Approved" if q.status == "Accepted" else q.status,
        "remarks": q.overall_remarks or (first.remarks if first else "") or "",
    }


@router.get("/api/gate-entries")
def list_gate_entries(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("inward.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(GateEntry).order_by(GateEntry.id.desc())
    if br_id:
        stmt = stmt.where(GateEntry.branch_id == br_id)
    rows = db.scalars(stmt).all()
    out = []
    for ge in rows:
        po = db.get(PurchaseOrder, ge.po_id)
        out.append(
            {
                "id": ge.entry_no,
                "po": po.po_no if po else "",
                "vehicle": ge.vehicle_no,
                "driver": ge.driver_name or "",
                "challan": ge.challan_no,
                "date": ge.challan_date.isoformat(),
            }
        )
    return out


@router.post("/api/gate-entries")
def create_gate_entry(payload: GateEntryIn, db: Session = Depends(get_db), user: User = Depends(require_permission("inward.write"))):
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == payload.po))
    if not po:
        raise HTTPException(status_code=404, detail="PO not found")
    ge = GateEntry(
        entry_no=next_code(db, GateEntry, GateEntry.entry_no, "GE-", 4),
        branch_id=po.branch_id,
        po_id=po.id,
        vehicle_no=payload.vehicle,
        driver_name=payload.driver_name,
        challan_no=payload.challan,
        challan_date=payload.challan_date,
        recorded_by=user.id,
    )
    db.add(ge)
    db.commit()
    return {"id": ge.entry_no, "po": po.po_no, "vehicle": ge.vehicle_no, "challan": ge.challan_no}


@router.get("/api/grns")
def list_grns(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("inward.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(GoodsReceipt).order_by(GoodsReceipt.id.desc())
    if br_id:
        stmt = stmt.where(GoodsReceipt.branch_id == br_id)
    return [_serialize_grn(g, db) for g in db.scalars(stmt).all()]


@router.get("/api/pos/{po_no}/receipt-items")
def po_receipt_items(po_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("inward.read"))):
    """Return PO header + per-item receipt context for the PO-based GRN form."""
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == po_no))
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    assert_branch_access(db, user, po.branch_id)
    if po.status in ("Cancelled", "Closed", "Draft"):
        raise HTTPException(status_code=400, detail=f"Cannot receive goods against {po.status} PO")

    br = db.get(Branch, po.branch_id)
    sup = db.get(Supplier, po.supplier_id)
    wh = db.scalar(
        select(Warehouse)
        .where(Warehouse.branch_id == po.branch_id, Warehouse.status == "Active")
        .order_by(Warehouse.is_default.desc(), Warehouse.id.asc())
    )

    items_out = []
    for it in po.items:
        mat = db.get(Material, it.material_id)
        prev = _received_qty_for_po_item(db, it.id)
        pending = max(0.0, float(it.ordered_qty) - prev)
        items_out.append(
            {
                "po_item_id": it.id,
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "description": mat.description if mat else "",
                "uom": mat.uom.code if mat and mat.uom else "",
                "batch_tracked": bool(mat.batch_tracked) if mat else False,
                "ordered_qty": float(it.ordered_qty),
                "received_qty": round(prev, 3),
                "pending_qty": round(pending, 3),
                "unit_rate": float(it.unit_rate),
            }
        )

    return {
        "po_no": po.po_no,
        "supplier": sup.name if sup else "",
        "supplier_id": po.supplier_id,
        "branch_code": br.branch_code if br else "",
        "branch_id": po.branch_id,
        "order_date": po.order_date.isoformat(),
        "expected_delivery_date": po.expected_delivery_date.isoformat(),
        "status": po.status,
        "warehouse_id": wh.id if wh else None,
        "items": items_out,
    }


@router.post("/api/grns/from-po")
def create_grn_from_po(
    payload: GRNFromPOIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("inward.write")),
):
    """Create a multi-item GRN against a PO. All quantities are validated against
    per-item pending qty computed from previous valid GRNs. PO row is locked to
    serialize concurrent receipts."""
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == payload.po).with_for_update())
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status in ("Cancelled", "Closed", "Draft"):
        raise HTTPException(status_code=400, detail=f"Cannot receive goods against {po.status} PO")

    # Prevent duplicate GRN for same PO + challan
    if db.scalar(select(GoodsReceipt).where(GoodsReceipt.po_id == po.id, GoodsReceipt.challan_no == payload.challan)):
        raise HTTPException(status_code=400, detail=f"Duplicate GRN: challan {payload.challan} already recorded for {po.po_no}")

    seen: set[int] = set()
    for it_in in payload.items:
        if it_in.po_item_id in seen:
            raise HTTPException(status_code=400, detail=f"Duplicate line for PO item {it_in.po_item_id}")
        seen.add(it_in.po_item_id)

    br, wh = resolve_branch_and_warehouse(db, branch_id=po.branch_id, warehouse_id=payload.warehouse_id, user=user)
    grn_no = next_code(db, GoodsReceipt, GoodsReceipt.grn_no, "GRN-", 4)
    if db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == grn_no)):
        raise HTTPException(status_code=400, detail="GRN number already exists")

    grn = GoodsReceipt(
        grn_no=grn_no,
        branch_id=br.id,
        warehouse_id=wh.id,
        po_id=po.id,
        supplier_id=po.supplier_id,
        challan_no=payload.challan,
        challan_date=payload.challan_date,
        invoice_no=payload.invoice_no,
        vehicle_no=payload.vehicle,
        received_date=payload.received_date,
        remarks=payload.remarks,
        status="Pending QC",
        created_by=user.id,
    )
    db.add(grn)
    db.flush()

    for it_in in payload.items:
        # Lock the PO item row so concurrent GRNs cannot over-receive
        poi = db.scalar(
            select(PurchaseOrderItem)
            .where(PurchaseOrderItem.id == it_in.po_item_id, PurchaseOrderItem.po_id == po.id)
            .with_for_update()
        )
        if not poi:
            raise HTTPException(status_code=400, detail=f"PO item {it_in.po_item_id} is not on PO {po.po_no}")

        mat = db.get(Material, poi.material_id)
        if not mat:
            raise HTTPException(status_code=400, detail=f"Material missing for PO item {poi.id}")

        prev = _received_qty_for_po_item(db, poi.id)
        pending = max(0.0, float(poi.ordered_qty) - prev)
        if pending <= 0:
            raise HTTPException(status_code=400, detail=f"{mat.sku} is already fully received on {po.po_no}")
        if float(it_in.received_qty) > pending + 1e-6:
            raise HTTPException(
                status_code=400,
                detail=f"Receiving {it_in.received_qty} {mat.uom.code if mat.uom else ''} exceeds pending {round(pending, 3)} for {mat.sku}",
            )

        inv_qty = float(it_in.invoice_qty) if it_in.invoice_qty is not None else float(it_in.received_qty)
        shortage = max(0.0, pending - float(it_in.received_qty))
        excess = max(0.0, float(it_in.received_qty) - pending)

        batch = None
        if it_in.batch_no:
            batch = Batch(batch_no=it_in.batch_no, material_id=mat.id, expiry_date=it_in.expiry_date, grn_id=grn.id)
            db.add(batch)
            db.flush()

        grn_item = GoodsReceiptItem(
            grn_id=grn.id,
            po_item_id=poi.id,
            material_id=mat.id,
            batch_id=batch.id if batch else None,
            po_qty=pending,
            invoice_qty=inv_qty,
            received_qty=it_in.received_qty,
            shortage_qty=shortage,
            excess_qty=excess,
        )
        db.add(grn_item)
        db.flush()

        # Update PO item received qty (clamped to ordered to honor check constraint)
        poi.received_qty = min(float(poi.ordered_qty), float(poi.received_qty) + float(it_in.received_qty))

        # Post into QC_HOLD - never usable stock before QC
        qc_zone = resolve_zone(db, wh.id, mat, stock_bucket="QC_HOLD")
        post_stock_movement(
            db,
            branch_id=br.id,
            warehouse_id=wh.id,
            zone_id=qc_zone.id,
            material_id=mat.id,
            qty_delta=it_in.received_qty,
            txn_type="GRN_INWARD",
            stock_bucket="QC_HOLD",
            reference_type="GRN",
            reference_id=grn.grn_no,
            unit_rate=float(poi.unit_rate),
            batch_id=batch.id if batch else None,
            user_id=user.id,
            remarks=f"Inward via {grn.grn_no} awaiting quality inspection",
        )

        # One QC inspection per received line keeps the existing single-item QC workflow
        qc = QualityInspection(
            inspection_no=next_code(db, QualityInspection, QualityInspection.inspection_no, "QC-", 4),
            branch_id=br.id,
            grn_id=grn.id,
            inspector_name="Unassigned",
            status="Pending",
        )
        db.add(qc)
        db.flush()
        db.add(
            QualityInspectionItem(
                inspection_id=qc.id,
                grn_item_id=grn_item.id,
                material_id=mat.id,
                batch_id=batch.id if batch else None,
                inspected_qty=it_in.received_qty,
                result="Pending",
            )
        )

    # Update PO status
    all_items = db.scalars(select(PurchaseOrderItem).where(PurchaseOrderItem.po_id == po.id)).all()
    if all(float(i.received_qty) >= float(i.ordered_qty) for i in all_items):
        po.status = "Closed"
    else:
        po.status = "Partially Received"

    db.commit()
    db.refresh(grn)
    return _serialize_grn(grn, db)


@router.post("/api/grns")
def create_grn(
    payload: GRNIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("inward.write")),
):
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == payload.po))
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status in ("Cancelled", "Closed", "Draft"):
        raise HTTPException(status_code=400, detail=f"Cannot receive goods against {po.status} PO")

    # Prevent duplicate GRN for same PO + challan
    if db.scalar(select(GoodsReceipt).where(GoodsReceipt.po_id == po.id, GoodsReceipt.challan_no == payload.challan)):
        raise HTTPException(status_code=400, detail=f"Duplicate GRN: challan {payload.challan} already recorded for {po.po_no}")

    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")

    po_item = db.scalar(select(PurchaseOrderItem).where(PurchaseOrderItem.po_id == po.id, PurchaseOrderItem.material_id == mat.id))
    if not po_item:
        raise HTTPException(status_code=400, detail=f"Material {mat.sku} is not on PO {po.po_no}")

    pending_po_qty = max(0.0, float(po_item.ordered_qty) - float(po_item.received_qty))
    if pending_po_qty <= 0:
        raise HTTPException(status_code=400, detail=f"PO item {mat.sku} is already fully received")

    br, wh = resolve_branch_and_warehouse(db, branch_id=po.branch_id, warehouse_id=payload.warehouse_id, user=user)
    grn_no = payload.id or next_code(db, GoodsReceipt, GoodsReceipt.grn_no, "GRN-", 4)
    if db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == grn_no)):
        raise HTTPException(status_code=400, detail="GRN number already exists")

    inv_qty = payload.invoice_qty if payload.invoice_qty is not None else payload.received
    shortage = max(0.0, pending_po_qty - payload.received)
    excess = max(0.0, payload.received - pending_po_qty)

    grn = GoodsReceipt(
        grn_no=grn_no,
        branch_id=br.id,
        warehouse_id=wh.id,
        po_id=po.id,
        supplier_id=po.supplier_id,
        challan_no=payload.challan,
        invoice_no=payload.invoice_no,
        vehicle_no=payload.vehicle,
        received_date=payload.date,
        status="Pending QC",
        created_by=user.id,
    )
    db.add(grn)
    db.flush()

    batch = None
    if payload.batch_no:
        batch = Batch(batch_no=payload.batch_no, material_id=mat.id, expiry_date=payload.expiry_date, grn_id=grn.id)
        db.add(batch)
        db.flush()

    grn_item = GoodsReceiptItem(
        grn_id=grn.id,
        po_item_id=po_item.id,
        material_id=mat.id,
        batch_id=batch.id if batch else None,
        po_qty=pending_po_qty,
        invoice_qty=inv_qty,
        received_qty=payload.received,
        shortage_qty=shortage,
        excess_qty=excess,
    )
    db.add(grn_item)

    # Update PO received qty & status (clamp to ordered_qty to honor check constraint while recording excess on GRN)
    po_item.received_qty = min(float(po_item.ordered_qty), float(po_item.received_qty) + payload.received)
    all_items = db.scalars(select(PurchaseOrderItem).where(PurchaseOrderItem.po_id == po.id)).all()
    if all(float(i.received_qty) >= float(i.ordered_qty) for i in all_items):
        po.status = "Closed"
    else:
        po.status = "Partially Received"

    # Rule: Never count received material as usable stock before QC; post into QC_HOLD bucket!
    qc_zone = resolve_zone(db, wh.id, mat, stock_bucket="QC_HOLD")
    post_stock_movement(
        db,
        branch_id=br.id,
        warehouse_id=wh.id,
        zone_id=qc_zone.id,
        material_id=mat.id,
        qty_delta=payload.received,
        txn_type="GRN_INWARD",
        stock_bucket="QC_HOLD",
        reference_type="GRN",
        reference_id=grn.grn_no,
        unit_rate=float(po_item.unit_rate),
        batch_id=batch.id if batch else None,
        user_id=user.id,
        remarks=f"Inward via {grn.grn_no} awaiting quality inspection",
    )

    # Auto-create Quality Inspection task
    qc = QualityInspection(
        inspection_no=next_code(db, QualityInspection, QualityInspection.inspection_no, "QC-", 4),
        branch_id=br.id,
        grn_id=grn.id,
        inspector_name="Unassigned",
        status="Pending",
    )
    db.add(qc)
    db.flush()
    db.add(
        QualityInspectionItem(
            inspection_id=qc.id,
            material_id=mat.id,
            batch_id=batch.id if batch else None,
            inspected_qty=payload.received,
            result="Pending",
        )
    )
    db.commit()
    db.refresh(grn)
    return _serialize_grn(grn, db)


@router.post("/api/grns/{grn_no}/document")
def upload_grn_document(
    grn_no: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("inward.write")),
):
    grn = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == grn_no))
    if not grn:
        raise HTTPException(status_code=404, detail="GRN not found")
    upload_dir = Path(settings.upload_dir) / "grns"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{grn.grn_no}_{Path(file.filename or 'doc').name}"
    dest = upload_dir / safe_name
    dest.write_bytes(file.file.read())
    grn.document_path = str(dest)
    db.commit()
    return {"grn_no": grn.grn_no, "document_path": grn.document_path}


@router.get("/api/inspections")
def list_inspections(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["qc.read", "inward.read"]))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(QualityInspection).order_by(QualityInspection.id.desc())
    if br_id:
        stmt = stmt.where(QualityInspection.branch_id == br_id)
    return [_serialize_qc(q, db) for q in db.scalars(stmt).all()]


@router.post("/api/inspections/{inspection_no}/decide")
def decide_inspection(
    inspection_no: str,
    payload: QCDecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("qc.decide")),
):
    qc = db.scalar(select(QualityInspection).where(QualityInspection.inspection_no == inspection_no))
    if not qc:
        raise HTTPException(status_code=404, detail="Inspection not found")
    if qc.status not in ("Pending", "On Hold"):
        raise HTTPException(status_code=400, detail=f"Inspection already finalized ({qc.status})")
    if not qc.items:
        raise HTTPException(status_code=400, detail="Inspection has no line items")

    item = qc.items[0]
    total_decided = payload.accepted_qty + payload.rejected_qty + payload.quarantined_qty
    if abs(total_decided - float(item.inspected_qty)) > 0.001:
        raise HTTPException(
            status_code=400,
            detail=f"Accepted + Rejected + Quarantined ({total_decided}) must equal inspected quantity ({float(item.inspected_qty)})",
        )

    mat = db.get(Material, item.material_id)
    grn = db.get(GoodsReceipt, qc.grn_id) if qc.grn_id else None
    wh_id = grn.warehouse_id if grn else None
    br, wh = resolve_branch_and_warehouse(db, branch_id=qc.branch_id, warehouse_id=wh_id, user=user)
    qc_zone = resolve_zone(db, wh.id, mat, stock_bucket="QC_HOLD")

    # Release from QC_HOLD and move accepted -> USABLE, rejected -> REJECTED
    release_qty = payload.accepted_qty + payload.rejected_qty
    if release_qty > 0:
        post_stock_movement(
            db,
            branch_id=br.id,
            warehouse_id=wh.id,
            zone_id=qc_zone.id,
            material_id=mat.id,
            qty_delta=-release_qty,
            txn_type="QC_HOLD",
            stock_bucket="QC_HOLD",
            reference_type="QC",
            reference_id=qc.inspection_no,
            unit_rate=float(mat.unit_rate),
            batch_id=item.batch_id,
            user_id=user.id,
            remarks=f"Released from QC Hold via {qc.inspection_no}",
        )

    if payload.accepted_qty > 0:
        usable_zone = resolve_zone(db, wh.id, mat, stock_bucket="USABLE")
        post_stock_movement(
            db,
            branch_id=br.id,
            warehouse_id=wh.id,
            zone_id=usable_zone.id,
            material_id=mat.id,
            qty_delta=payload.accepted_qty,
            txn_type="QC_ACCEPT",
            stock_bucket="USABLE",
            reference_type="QC",
            reference_id=qc.inspection_no,
            unit_rate=float(mat.unit_rate),
            batch_id=item.batch_id,
            user_id=user.id,
            remarks=payload.remarks or "QC accepted into usable stock",
        )

    if payload.rejected_qty > 0:
        rej_zone = resolve_zone(db, wh.id, mat, stock_bucket="REJECTED")
        post_stock_movement(
            db,
            branch_id=br.id,
            warehouse_id=wh.id,
            zone_id=rej_zone.id,
            material_id=mat.id,
            qty_delta=payload.rejected_qty,
            txn_type="QC_REJECT",
            stock_bucket="REJECTED",
            reference_type="QC",
            reference_id=qc.inspection_no,
            unit_rate=float(mat.unit_rate),
            batch_id=item.batch_id,
            user_id=user.id,
            remarks=payload.rejection_reason or "QC rejected",
        )

    item.accepted_qty = payload.accepted_qty
    item.rejected_qty = payload.rejected_qty
    item.quarantined_qty = payload.quarantined_qty
    item.criteria = payload.criteria
    item.measurements = payload.measurements
    item.rejection_reason = payload.rejection_reason
    item.remarks = payload.remarks

    if payload.quarantined_qty > 0 and payload.accepted_qty == 0 and payload.rejected_qty == 0:
        qc.status = "On Hold"
        item.result = "On Hold"
    elif payload.accepted_qty > 0 and payload.rejected_qty == 0 and payload.quarantined_qty == 0:
        qc.status = "Accepted"
        item.result = "Accepted"
    elif payload.rejected_qty > 0 and payload.accepted_qty == 0 and payload.quarantined_qty == 0:
        qc.status = "Rejected"
        item.result = "Rejected"
    else:
        qc.status = "Accepted" if payload.accepted_qty > 0 else "On Hold"
        item.result = qc.status

    qc.inspector_name = payload.inspector
    qc.inspector_id = user.id
    qc.inspection_date = date.today()
    qc.overall_remarks = payload.remarks

    if grn:
        # Match the exact GRN line via grn_item_id; fall back to material for legacy rows
        gi = db.get(GoodsReceiptItem, item.grn_item_id) if item.grn_item_id else None
        if gi is None or gi.grn_id != grn.id:
            gi = next((g for g in grn.items if g.material_id == mat.id and g.batch_id == item.batch_id), None) or next(
                (g for g in grn.items if g.material_id == mat.id), None
            )
        if gi:
            gi.accepted_qty = payload.accepted_qty
            gi.rejected_qty = payload.rejected_qty
            gi.quarantined_qty = payload.quarantined_qty
        _refresh_grn_status(db, grn)

    db.commit()
    db.refresh(qc)
    return _serialize_qc(qc, db)


def _refresh_grn_status(db: Session, grn: GoodsReceipt) -> None:
    """Recompute GRN status from per-line QC outcomes across all GRN items."""
    qc_items = db.scalars(
        select(QualityInspectionItem)
        .join(QualityInspection, QualityInspectionItem.inspection_id == QualityInspection.id)
        .where(QualityInspection.grn_id == grn.id)
    ).all()
    by_item: dict[int, str] = {}
    by_mat: dict[int, str] = {}
    for qi in qc_items:
        if qi.result == "Pending":
            continue
        if qi.grn_item_id:
            by_item[qi.grn_item_id] = qi.result
        by_mat.setdefault(qi.material_id, qi.result)
    results = []
    for gi in grn.items:
        res = by_item.get(gi.id) or by_mat.get(gi.material_id)
        if res:
            results.append(res)
    if not results:
        grn.status = "Pending QC"
    elif len(results) < len(grn.items):
        grn.status = "Partially Inspected"
    elif all(r == "Accepted" for r in results):
        grn.status = "Accepted"
    elif all(r == "Rejected" for r in results):
        grn.status = "Rejected"
    else:
        grn.status = "Partially Inspected"
