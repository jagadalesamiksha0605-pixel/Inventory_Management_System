from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.security import get_current_user, require_any_permission, require_permission, resolve_scoped_branch
from ..core.transactions import get_usable_availability, next_code, post_stock_movement, resolve_branch_and_warehouse, resolve_zone
from ..database import get_db
from ..models.auth import User
from ..models.inventory import StockBalance, StockLedger
from ..models.master import Category, Material, AgreedRateHistory, MaterialSupplier, QuotationRevision, Supplier, SupplierQuotation, UnitOfMeasure
from ..models.org import Branch
from ..models.procurement import GoodsReceipt, PurchaseOrder

router = APIRouter(tags=["Master Data"])


class CategoryIn(BaseModel):
    code: str | None = None
    name: str = Field(min_length=1)
    category_type: str = "Raw Material"
    description: str | None = None
    is_active: bool = True


class MaterialIn(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str
    subcategory: str | None = None
    unit: str = "KG"
    hsn_code: str | None = None
    min: float = Field(ge=0)
    max: float = Field(ge=0)
    reorder_point: float | None = None
    safety_stock: float = Field(default=0, ge=0)
    rate: float = Field(default=0, ge=0)
    stock: float | None = Field(default=None, ge=0)
    preferred_supplier: str | None = None
    batch_tracked: bool = False
    serial_tracked: bool = False
    shelf_life_days: int | None = None
    is_critical_spare: bool = False
    status: str = "Active"
    description: str | None = None


class SupplierIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1)
    contact: str = Field(min_length=1)
    phone: str = Field(min_length=1)
    email: str | None = None
    address: str | None = None
    city: str = Field(min_length=1)
    gstin: str | None = None
    payment_terms: str | None = None
    lead_time_days: int = Field(default=7, ge=1)
    status: str = "Active"


class QuotationIn(BaseModel):
    supplier: str
    material: str
    quoted_rate: float = Field(gt=0)
    min_order_qty: float = Field(default=1, gt=0)
    lead_time_days: int = Field(default=7, ge=1)
    valid_until: date | None = None


def _branch_id_from_code(db: Session, branch_code: str | None) -> int | None:
    if not branch_code or branch_code == "ALL":
        return None
    br = db.scalar(select(Branch).where(Branch.branch_code == branch_code))
    return br.id if br else None


@router.get("/api/categories")
def list_categories(db: Session = Depends(get_db), user: User = Depends(require_permission("material.read"))):
    cats = db.scalars(select(Category).order_by(Category.id.asc())).all()
    counts = dict(db.execute(select(Material.category_id, func.count(Material.id)).group_by(Material.category_id)).all())
    return [
        {
            "id": c.code,
            "code": c.code,
            "name": c.name,
            "category_type": c.category_type,
            "description": c.description or "",
            "is_active": c.is_active,
            "material_count": counts.get(c.id, 0),
        }
        for c in cats
    ]


@router.post("/api/categories")
def create_category(payload: CategoryIn, db: Session = Depends(get_db), _: User = Depends(require_permission("master.write"))):
    if db.scalar(select(Category).where(Category.name == payload.name)):
        raise HTTPException(status_code=400, detail="Category name already exists")
    code = payload.code or next_code(db, Category, Category.code, "CAT-", 2)
    cat = Category(code=code, name=payload.name, category_type=payload.category_type, description=payload.description, is_active=payload.is_active)
    db.add(cat)
    db.commit()
    return {"id": cat.code, "code": cat.code, "name": cat.name, "category_type": cat.category_type, "is_active": cat.is_active}


@router.put("/api/categories/{code}")
def update_category(code: str, payload: CategoryIn, db: Session = Depends(get_db), _: User = Depends(require_permission("master.write"))):
    cat = db.scalar(select(Category).where(Category.code == code))
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    cat.name = payload.name
    cat.category_type = payload.category_type
    cat.description = payload.description
    cat.is_active = payload.is_active
    db.commit()
    return {"id": cat.code, "code": cat.code, "name": cat.name, "category_type": cat.category_type, "is_active": cat.is_active}


@router.delete("/api/categories/{code}")
def delete_category(code: str, db: Session = Depends(get_db), _: User = Depends(require_permission("master.write"))):
    cat = db.scalar(select(Category).where(Category.code == code))
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    mat_ids = db.scalars(select(Material.id).where(Material.category_id == cat.id)).all()
    if mat_ids:
        has_txns = db.scalar(select(func.count(StockLedger.id)).where(StockLedger.material_id.in_(mat_ids))) or 0
        if has_txns > 0 or len(mat_ids) > 0:
            raise HTTPException(status_code=400, detail="Cannot delete category associated with existing materials or inventory transactions")
    db.delete(cat)
    db.commit()
    return {"deleted": code}


@router.get("/api/materials")
def list_materials(branch: str | None = None, category: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("material.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id_from_code(db, branch)
    mats = db.scalars(select(Material).order_by(Material.id.asc())).all()
    out = []
    for m in mats:
        if category and m.category.name != category and m.category.category_type != category:
            continue
        oh, res, avail = get_usable_availability(db, m.id, branch_id=br_id)
        qc_hold = float(
            db.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_qty), 0)).where(
                    StockBalance.material_id == m.id,
                    StockBalance.stock_bucket == "QC_HOLD",
                    *([StockBalance.branch_id == br_id] if br_id else []),
                )
            )
            or 0
        )
        rejected = float(
            db.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_qty), 0)).where(
                    StockBalance.material_id == m.id,
                    StockBalance.stock_bucket == "REJECTED",
                    *([StockBalance.branch_id == br_id] if br_id else []),
                )
            )
            or 0
        )
        out.append(
            {
                "db_id": m.id,
                "code": m.sku,
                "name": m.name,
                "category": m.category.name,
                "category_type": m.category.category_type,
                "subcategory": m.subcategory or "",
                "unit": m.uom.code,
                "hsn_code": m.hsn_code or "",
                "min": float(m.min_stock),
                "max": float(m.max_stock),
                "reorder_point": float(m.reorder_point),
                "safety_stock": float(m.safety_stock),
                "stock": round(avail, 3),
                "physical_stock": round(oh, 3),
                "reserved_stock": round(res, 3),
                "qc_hold_stock": round(qc_hold, 3),
                "rejected_stock": round(rejected, 3),
                "rate": float(m.unit_rate),
                "preferred_supplier": m.preferred_supplier.name if m.preferred_supplier else "",
                "batch_tracked": m.batch_tracked,
                "serial_tracked": m.serial_tracked,
                "is_critical_spare": m.is_critical_spare,
                "status": m.status,
                "description": m.description or "",
            }
        )
    return out


@router.post("/api/materials")
def create_material(
    payload: MaterialIn,
    branch: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("master.write")),
):
    if payload.max < payload.min:
        raise HTTPException(status_code=400, detail="Maximum stock must be >= minimum stock")
    if db.scalar(select(Material).where(Material.sku == payload.code.strip())):
        raise HTTPException(status_code=400, detail=f"Duplicate material code: {payload.code}")
    cat = db.scalar(select(Category).where((Category.name == payload.category) | (Category.category_type == payload.category)))
    if not cat:
        raise HTTPException(status_code=400, detail=f"Unknown category: {payload.category}")
    uom = db.scalar(select(UnitOfMeasure).where(UnitOfMeasure.code == payload.unit))
    if not uom:
        uom = UnitOfMeasure(code=payload.unit, name=payload.unit)
        db.add(uom)
        db.flush()
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.preferred_supplier)) if payload.preferred_supplier else None

    m = Material(
        sku=payload.code.strip(),
        name=payload.name.strip(),
        description=payload.description,
        category_id=cat.id,
        subcategory=payload.subcategory,
        uom_id=uom.id,
        hsn_code=payload.hsn_code,
        min_stock=payload.min,
        max_stock=payload.max,
        reorder_point=payload.reorder_point if payload.reorder_point is not None else payload.min,
        safety_stock=payload.safety_stock,
        unit_rate=payload.rate,
        preferred_supplier_id=sup.id if sup else None,
        batch_tracked=payload.batch_tracked,
        serial_tracked=payload.serial_tracked,
        shelf_life_days=payload.shelf_life_days,
        is_critical_spare=payload.is_critical_spare,
        status=payload.status,
    )
    db.add(m)
    db.flush()

    # Optional initial opening balance posted strictly as an OPENING_BALANCE ledger transaction
    if payload.stock and payload.stock > 0:
        br_id = _branch_id_from_code(db, branch)
        br, wh = resolve_branch_and_warehouse(db, branch_id=br_id, user=user)
        zone = resolve_zone(db, wh.id, m, stock_bucket="USABLE")
        post_stock_movement(
            db,
            branch_id=br.id,
            warehouse_id=wh.id,
            zone_id=zone.id,
            material_id=m.id,
            qty_delta=payload.stock,
            txn_type="OPENING_BALANCE",
            stock_bucket="USABLE",
            reference_type="MATERIAL_MASTER",
            reference_id=m.sku,
            unit_rate=float(m.unit_rate),
            user_id=user.id,
            remarks="Initial material opening balance",
        )
    db.commit()
    db.refresh(m)
    return {"code": m.sku, "name": m.name, "category": cat.name, "unit": uom.code, "min": float(m.min_stock), "max": float(m.max_stock), "stock": float(payload.stock or 0), "rate": float(m.unit_rate), "status": m.status}


@router.put("/api/materials/{sku}")
def update_material(
    sku: str,
    payload: MaterialIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("master.write")),
):
    if payload.max < payload.min:
        raise HTTPException(status_code=400, detail="Maximum stock must be >= minimum stock")
    m = db.scalar(select(Material).where(Material.sku == sku))
    if not m:
        raise HTTPException(status_code=404, detail="Material not found")
    cat = db.scalar(select(Category).where((Category.name == payload.category) | (Category.category_type == payload.category)))
    if not cat:
        raise HTTPException(status_code=400, detail=f"Unknown category: {payload.category}")
    uom = db.scalar(select(UnitOfMeasure).where(UnitOfMeasure.code == payload.unit))
    if uom:
        m.uom_id = uom.id
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.preferred_supplier)) if payload.preferred_supplier else None

    m.name = payload.name.strip()
    m.category_id = cat.id
    m.subcategory = payload.subcategory
    m.hsn_code = payload.hsn_code
    m.min_stock = payload.min
    m.max_stock = payload.max
    if payload.reorder_point is not None:
        m.reorder_point = payload.reorder_point
    m.safety_stock = payload.safety_stock
    m.unit_rate = payload.rate
    m.preferred_supplier_id = sup.id if sup else m.preferred_supplier_id
    m.batch_tracked = payload.batch_tracked
    m.serial_tracked = payload.serial_tracked
    m.shelf_life_days = payload.shelf_life_days
    m.is_critical_spare = payload.is_critical_spare
    m.status = payload.status
    m.description = payload.description
    # Notice: Direct stock edits on Material Master are intentionally ignored to enforce ledger integrity!
    db.commit()
    oh, res, avail = get_usable_availability(db, m.id)
    return {"code": m.sku, "name": m.name, "category": cat.name, "unit": m.uom.code, "min": float(m.min_stock), "max": float(m.max_stock), "stock": avail, "rate": float(m.unit_rate), "status": m.status}


@router.get("/api/suppliers")
def list_suppliers(db: Session = Depends(get_db), user: User = Depends(require_any_permission(["supplier.read", "procurement.read", "quotation.read"]))):
    sups = db.scalars(select(Supplier).order_by(Supplier.id.asc())).all()
    out = []
    for s in sups:
        pos = db.scalars(select(PurchaseOrder).where(PurchaseOrder.supplier_id == s.id)).all()
        grns = db.scalars(select(GoodsReceipt).where(GoodsReceipt.supplier_id == s.id)).all()
        on_time = 0
        total_checked = 0
        for g in grns:
            po = db.get(PurchaseOrder, g.po_id)
            if po:
                total_checked += 1
                if g.received_date <= po.expected_delivery_date:
                    on_time += 1
        out.append(
            {
                "id": s.supplier_code,
                "db_id": s.id,
                "name": s.name,
                "contact": s.contact_person,
                "phone": s.phone,
                "email": s.email or "",
                "address": s.address or "",
                "city": s.city,
                "gstin": s.gstin or "",
                "payment_terms": s.payment_terms or "Net 30",
                "lead_time_days": s.default_lead_time_days,
                "po_count": len(pos),
                "deliveries": len(grns),
                "on_time_pct": f"{round((on_time / total_checked) * 100)}%" if total_checked else "—",
                "status": s.status,
            }
        )
    return out


@router.post("/api/suppliers")
def create_supplier(payload: SupplierIn, db: Session = Depends(get_db), _: User = Depends(require_any_permission(["supplier.create", "supplier.manage"]))):
    if db.scalar(select(Supplier).where(Supplier.name == payload.name.strip())):
        raise HTTPException(status_code=400, detail="Supplier name already exists")
    code = payload.id or next_code(db, Supplier, Supplier.supplier_code, "SUP-", 3)
    s = Supplier(
        supplier_code=code,
        name=payload.name.strip(),
        contact_person=payload.contact,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        city=payload.city,
        gstin=payload.gstin,
        payment_terms=payload.payment_terms,
        default_lead_time_days=payload.lead_time_days,
        status=payload.status,
    )
    db.add(s)
    db.commit()
    return {"id": s.supplier_code, "name": s.name, "contact": s.contact_person, "phone": s.phone, "city": s.city, "status": s.status}


@router.put("/api/suppliers/{supplier_code}")
def update_supplier(supplier_code: str, payload: SupplierIn, db: Session = Depends(get_db), _: User = Depends(require_any_permission(["supplier.edit", "supplier.manage"]))):
    s = db.scalar(select(Supplier).where(Supplier.supplier_code == supplier_code))
    if not s:
        raise HTTPException(status_code=404, detail="Supplier not found")
    s.name = payload.name.strip()
    s.contact_person = payload.contact
    s.phone = payload.phone
    s.email = payload.email
    s.address = payload.address
    s.city = payload.city
    s.gstin = payload.gstin
    s.payment_terms = payload.payment_terms
    s.default_lead_time_days = payload.lead_time_days
    s.status = payload.status
    db.commit()
    return {"id": s.supplier_code, "name": s.name, "contact": s.contact_person, "phone": s.phone, "city": s.city, "status": s.status}


@router.get("/api/quotations")
def list_quotations(db: Session = Depends(get_db), user: User = Depends(require_permission("quotation.read"))):
    rows = db.scalars(select(SupplierQuotation).order_by(SupplierQuotation.id.desc())).all()
    today = date.today()
    out = []
    # Group by (supplier_id, material_id); compatible = same supplier+material (UOM inherited from material)
    groups: dict[tuple[int, int], list] = {}
    for q in rows:
        groups.setdefault((q.supplier_id, q.material_id), []).append(q)
    for q in rows:
        sup = db.get(Supplier, q.supplier_id)
        mat = db.get(Material, q.material_id)
        sibs = groups[(q.supplier_id, q.material_id)]  # already id desc
        idx = sibs.index(q)
        expired = bool(q.valid_until and q.valid_until < today)
        prev = next((s for s in sibs[idx + 1:] if s.status != "Superseded"), None)
        prev_rate = float(prev.quoted_rate) if prev else None
        rate = float(q.quoted_rate)
        delta = round(rate - prev_rate, 2) if prev_rate is not None else None
        pct = round(delta / prev_rate * 100, 2) if delta is not None and prev_rate else None
        out.append(
            {
                "id": q.quotation_no,
                "db_id": q.id,
                "supplier": sup.name if sup else "",
                "material": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "rate": rate,
                "min_order_qty": float(q.min_order_qty),
                "lead_time_days": q.lead_time_days,
                "valid_until": q.valid_until.isoformat() if q.valid_until else "",
                "expired": expired,
                "status": "Expired" if (q.status == "Active" and expired) else q.status,
                "prev_rate": prev_rate,
                "delta": delta,
                "delta_pct": pct,
                "is_new": prev is None,
            }
        )
    return out


@router.post("/api/quotations")
def create_quotation(payload: QuotationIn, db: Session = Depends(get_db), _: User = Depends(require_any_permission(["quotation.create", "quotation.manage"]))):
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.supplier))
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not sup or not mat:
        raise HTTPException(status_code=400, detail="Valid supplier and material are required")
    q = SupplierQuotation(
        quotation_no=next_code(db, SupplierQuotation, SupplierQuotation.quotation_no, "QTN-", 4),
        supplier_id=sup.id,
        material_id=mat.id,
        quoted_rate=payload.quoted_rate,
        min_order_qty=payload.min_order_qty,
        lead_time_days=payload.lead_time_days,
        valid_until=payload.valid_until,
        status="Active",
    )
    db.add(q)
    db.commit()
    return {"id": q.quotation_no, "supplier": sup.name, "material": mat.sku, "rate": float(q.quoted_rate), "status": q.status}


@router.post("/api/quotations/{quotation_no}/supersede")
def supersede_quotation(quotation_no: str, db: Session = Depends(get_db), _: User = Depends(require_permission("quotation.manage"))):
    """Explicitly mark a quotation as replaced by a newer one. History is preserved."""
    q = db.scalar(select(SupplierQuotation).where(SupplierQuotation.quotation_no == quotation_no))
    if not q:
        raise HTTPException(status_code=404, detail="Quotation not found")
    q.status = "Superseded"
    db.commit()
    return {"id": q.quotation_no, "status": q.status}


# ---------- Supplier-specific agreed rates (separate from quotations) ----------

class AgreedRateIn(BaseModel):
    supplier: str
    material: str
    agreed_rate: float = Field(gt=0)
    lead_time_days: int = Field(default=7, ge=1)
    supplier_sku: str | None = None
    is_preferred: bool = False


@router.get("/api/material-suppliers")
def list_material_suppliers(db: Session = Depends(get_db), user: User = Depends(require_any_permission(["supplier.read", "quotation.read", "procurement.read"]))):
    rows = db.scalars(select(MaterialSupplier).order_by(MaterialSupplier.id)).all()
    out = []
    for r in rows:
        sup = db.get(Supplier, r.supplier_id)
        mat = db.get(Material, r.material_id)
        out.append({
            "id": r.id, "supplier": sup.name if sup else "", "material": mat.sku if mat else "",
            "supplier_sku": r.supplier_sku, "agreed_rate": float(r.agreed_rate),
            "lead_time_days": r.lead_time_days, "is_preferred": bool(r.is_preferred),
        })
    return out


@router.post("/api/material-suppliers")
def upsert_agreed_rate(payload: AgreedRateIn, db: Session = Depends(get_db), user: User = Depends(require_permission("supplier.manage"))):
    """Set the negotiated/agreed rate for a supplier+material pair. Distinct from quotations."""
    sup = db.scalar(select(Supplier).where(Supplier.name == payload.supplier))
    mat = db.scalar(select(Material).where(Material.sku == payload.material))
    if not sup or not mat:
        raise HTTPException(status_code=400, detail="Valid supplier and material are required")
    r = db.scalar(select(MaterialSupplier).where(MaterialSupplier.material_id == mat.id, MaterialSupplier.supplier_id == sup.id))
    prev = float(r.agreed_rate) if r else None
    if r:
        r.agreed_rate = payload.agreed_rate
        r.lead_time_days = payload.lead_time_days
        r.supplier_sku = payload.supplier_sku
        r.is_preferred = payload.is_preferred
    else:
        r = MaterialSupplier(material_id=mat.id, supplier_id=sup.id, agreed_rate=payload.agreed_rate,
                             lead_time_days=payload.lead_time_days, supplier_sku=payload.supplier_sku,
                             is_preferred=payload.is_preferred)
        db.add(r)
        db.flush()
    db.add(AgreedRateHistory(material_supplier_id=r.id, supplier_id=sup.id, material_id=mat.id,
                             prev_rate=prev, new_rate=payload.agreed_rate,
                             updated_by=user.name or user.email or "Manager"))
    db.commit()
    return {"supplier": sup.name, "material": mat.sku, "agreed_rate": float(payload.agreed_rate)}


# ---------- Quotation revision history ----------

class QuotationEditIn(BaseModel):
    quoted_rate: float = Field(gt=0)
    min_order_qty: float = Field(gt=0)
    lead_time_days: int = Field(ge=1)


@router.put("/api/quotations/{quotation_no}")
def edit_quotation(quotation_no: str, payload: QuotationEditIn, db: Session = Depends(get_db), user: User = Depends(require_any_permission(["quotation.edit", "quotation.manage"]))):
    """Edit a quotation's commercial terms. Previous values preserved in revision history."""
    q = db.scalar(select(SupplierQuotation).where(SupplierQuotation.quotation_no == quotation_no))
    if not q:
        raise HTTPException(status_code=404, detail="Quotation not found")
    if q.status == "Superseded":
        raise HTTPException(status_code=400, detail="Cannot edit a superseded quotation")
    db.add(QuotationRevision(
        quotation_id=q.id, quotation_no=q.quotation_no, supplier_id=q.supplier_id, material_id=q.material_id,
        prev_rate=float(q.quoted_rate), new_rate=payload.quoted_rate,
        prev_moq=float(q.min_order_qty), new_moq=payload.min_order_qty,
        prev_lead_time=q.lead_time_days, new_lead_time=payload.lead_time_days,
        edited_by=user.name or user.email or "Manager",
    ))
    q.quoted_rate = payload.quoted_rate
    q.min_order_qty = payload.min_order_qty
    q.lead_time_days = payload.lead_time_days
    db.commit()
    return {"id": q.quotation_no, "rate": float(q.quoted_rate), "status": q.status}


@router.get("/api/quotations/{quotation_no}/history")
def quotation_history(quotation_no: str, db: Session = Depends(get_db), user: User = Depends(require_permission("quotation.read"))):
    rows = db.scalars(select(QuotationRevision).where(QuotationRevision.quotation_no == quotation_no).order_by(QuotationRevision.id.desc())).all()
    return [{
        "id": r.id, "quotation_no": r.quotation_no,
        "prev_rate": float(r.prev_rate) if r.prev_rate is not None else None,
        "new_rate": float(r.new_rate) if r.new_rate is not None else None,
        "prev_moq": float(r.prev_moq) if r.prev_moq is not None else None,
        "new_moq": float(r.new_moq) if r.new_moq is not None else None,
        "prev_lead_time": r.prev_lead_time, "new_lead_time": r.new_lead_time,
        "edited_by": r.edited_by, "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]


# ---------- Agreed-rate history ----------

@router.get("/api/agreed-rate-history")
def agreed_rate_history(db: Session = Depends(get_db), user: User = Depends(require_any_permission(["supplier.read", "quotation.read", "procurement.read"]))):
    rows = db.scalars(select(AgreedRateHistory).order_by(AgreedRateHistory.id.desc())).all()
    sup_map = {s.id: s.name for s in db.scalars(select(Supplier)).all()}
    mat_map = {m.id: m.sku for m in db.scalars(select(Material)).all()}
    return [{
        "id": r.id, "supplier": sup_map.get(r.supplier_id, "?"), "material": mat_map.get(r.material_id, "?"),
        "prev_rate": float(r.prev_rate) if r.prev_rate is not None else None,
        "new_rate": float(r.new_rate), "updated_by": r.updated_by,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]
