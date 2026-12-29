from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..analytics.pipeline import run_demand_analysis
from ..core.security import (
    get_current_user, require_any_permission, require_permission,
    resolve_scoped_branch,
)
from ..core.transactions import get_usable_availability
from ..database import get_db
from ..models.auth import User
from ..models.commercial import AIStockAlert, BillingTransaction, Customer, Dispatch, Invoice
from ..models.inventory import StockBalance, StockLedger
from ..models.master import Batch, Material, Supplier
from ..models.operations import FinishedGoodsReceipt, MaterialIssue, ProductionConsumption, ProductionOrder
from ..models.org import Branch
from ..models.procurement import GoodsReceipt, PurchaseOrder, PurchaseRequisition, QualityInspection

router = APIRouter(tags=["Dashboard, AI & Reports"])


def _branch_id(db: Session, code: str | None) -> int | None:
    if not code or code == "ALL":
        return None
    b = db.scalar(select(Branch).where(Branch.branch_code == code))
    return b.id if b else None


def _fmt_inr_compact(val: float) -> str:
    if val >= 1e7:
        return f"₹ {val / 1e7:.2f} Cr"
    if val >= 1e5:
        return f"₹ {val / 1e5:.2f} L"
    return f"₹ {val:,.0f}"


def _fmt_val_short(val: float) -> str:
    if val >= 1e7:
        return f"{val / 1e7:.2f} Cr"
    if val >= 1e5:
        return f"{val / 1e5:.1f} L"
    return f"{val:,.0f}"


def _rel_time(dt: datetime) -> str:
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    mins = max(1, int((now - dt).total_seconds() // 60))
    if mins < 60:
        return f"{mins} min ago"
    hrs = mins // 60
    if hrs < 24:
        return f"{hrs} hr ago"
    return "Yesterday" if hrs < 48 else f"{hrs // 24}d ago"


@router.get("/api/dashboard")
def get_dashboard(
    branch: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    mats = db.scalars(select(Material).where(Material.status == "Active")).all()

    cat_totals = {"Raw Material": 0.0, "Spare Part": 0.0, "Finished Good": 0.0}
    mat_values = []
    low_stock_count = 0

    for m in mats:
        oh, res, avail = get_usable_availability(db, m.id, branch_id=br_id)
        val = oh * float(m.unit_rate)
        ctype = m.category.category_type if m.category else "Raw Material"
        if ctype in cat_totals:
            cat_totals[ctype] += val
        else:
            cat_totals["Raw Material"] += val
        if avail < float(m.min_stock):
            low_stock_count += 1
        mat_values.append((m, oh, val))

    total_val = sum(cat_totals.values())
    pct = lambda x: round((x / total_val) * 100) if total_val > 0 else 0

    kpis = [
        {"to": "/reports?tab=valuation", "cls": "blue", "icon": "Layers", "label": "Total Inventory Value", "value": _fmt_inr_compact(total_val), "sub": "Live DB valuation", "subCls": "up", "arrow": "up"},
        {"to": "/materials?f=Raw%20Material", "cls": "blue2", "icon": "Box", "label": "Raw Materials", "value": _fmt_inr_compact(cat_totals["Raw Material"]), "sub": f"({pct(cat_totals['Raw Material'])}%)"},
        {"to": "/materials?f=Spare%20Part", "cls": "green", "icon": "Cog", "label": "Spare Parts", "value": _fmt_inr_compact(cat_totals["Spare Part"]), "sub": f"({pct(cat_totals['Spare Part'])}%)"},
        {"to": "/finished-goods", "cls": "orange", "icon": "Package", "label": "Finished Goods", "value": _fmt_inr_compact(cat_totals["Finished Good"]), "sub": f"({pct(cat_totals['Finished Good'])}%)"},
        {"to": "/ai?tab=lowstock", "cls": "red", "icon": "AlertTriangle", "label": "Low Stock Items", "value": str(low_stock_count), "sub": "Below min level", "subCls": "down" if low_stock_count else "up", "arrow": "up" if low_stock_count else None},
    ]

    pr_pending = db.scalar(select(func.count(PurchaseRequisition.id)).where(PurchaseRequisition.status.in_(["Pending Approval", "Submitted"]), *([PurchaseRequisition.branch_id == br_id] if br_id else []))) or 0
    po_pending = db.scalar(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.status.in_(["Open", "Partially Received", "Pending Authorization"]), *([PurchaseOrder.branch_id == br_id] if br_id else []))) or 0
    grn_count = db.scalar(select(func.count(GoodsReceipt.id)).where(GoodsReceipt.status == "Pending QC", *([GoodsReceipt.branch_id == br_id] if br_id else []))) or 0
    qc_pending = db.scalar(select(func.count(QualityInspection.id)).where(QualityInspection.status.in_(["Pending", "On Hold"]), *([QualityInspection.branch_id == br_id] if br_id else []))) or 0
    prod_count = db.scalar(select(func.count(ProductionOrder.id)).where(ProductionOrder.status.in_(["Planned", "In Progress"]), *([ProductionOrder.branch_id == br_id] if br_id else []))) or 0
    dsp_today = db.scalar(select(func.count(Dispatch.id)).where(Dispatch.status.in_(["Planned", "In Transit"]), *([Dispatch.branch_id == br_id] if br_id else []))) or 0

    stats = [
        ["ClipboardList", "Pending PRs", pr_pending, "/procurement?tab=pr"],
        ["ShoppingCart", "Pending POs", po_pending, "/procurement?tab=po"],
        ["Truck", "Inward / GRNs", grn_count, "/inward?tab=entries"],
        ["ShieldCheck", "QC Pending", qc_pending, "/quality?tab=pending"],
        ["Factory", "Production Orders", prod_count, "/production?tab=orders"],
        ["Truck", "Dispatch (Today)", dsp_today, "/dispatch?tab=orders"],
    ]

    donut = [
        {"name": "Raw Materials", "value": max(1, pct(cat_totals["Raw Material"])) if total_val else 34, "amt": _fmt_inr_compact(cat_totals["Raw Material"]), "pct": f"({pct(cat_totals['Raw Material'])}%)", "color": "#2f7bff"},
        {"name": "Spare Parts", "value": max(1, pct(cat_totals["Spare Part"])) if total_val else 33, "amt": _fmt_inr_compact(cat_totals["Spare Part"]), "pct": f"({pct(cat_totals['Spare Part'])}%)", "color": "#22b14c"},
        {"name": "Finished Goods", "value": max(1, pct(cat_totals["Finished Good"])) if total_val else 33, "amt": _fmt_inr_compact(cat_totals["Finished Good"]), "pct": f"({pct(cat_totals['Finished Good'])}%)", "color": "#f59a1f"},
    ]

    # Stock movement series from stock_ledger (last 23-30 days or selected range)
    end_dt = date_to or date.today()
    start_dt = date_from or (end_dt - timedelta(days=29))
    ledgers = db.scalars(
        select(StockLedger).where(*([StockLedger.branch_id == br_id] if br_id else []))
    ).all()
    daily_in = {}
    daily_out = {}
    for lg in ledgers:
        d_str = lg.created_at.date().isoformat()
        if start_dt.isoformat() <= d_str <= end_dt.isoformat():
            if lg.txn_type in ("GRN_INWARD", "QC_ACCEPT", "FG_RECEIPT", "RETURN_IN") and float(lg.qty_delta) > 0:
                daily_in[d_str] = daily_in.get(d_str, 0.0) + float(lg.qty_delta)
            elif lg.txn_type in ("ISSUE_OUT", "DISPATCH_OUT") and float(lg.qty_delta) < 0:
                daily_out[d_str] = daily_out.get(d_str, 0.0) + abs(float(lg.qty_delta))

    days_span = max(7, min(30, (end_dt - start_dt).days + 1))
    movement = []
    for idx in range(days_span):
        cur_d = start_dt + timedelta(days=idx)
        ds = cur_d.isoformat()
        movement.append(
            {
                "d": idx + 1,
                "label": cur_d.strftime("%b %d").replace(" 0", " "),
                "inward": round(daily_in.get(ds, 0.0), 1),
                "issue": round(daily_out.get(ds, 0.0), 1),
            }
        )

    top_sorted = sorted(mat_values, key=lambda x: x[2], reverse=True)[:5]
    top_materials = [
        [idx + 1, m.name, m.category.name, f"{oh:,.0f} {m.uom.code}", _fmt_val_short(val), m.sku]
        for idx, (m, oh, val) in enumerate(top_sorted)
    ]

    # Consumption vs Plan from ProductionConsumption
    cons_rows = db.scalars(select(ProductionConsumption)).all()
    cons_agg = {}
    for pc in cons_rows:
        m = db.get(Material, pc.material_id)
        if not m:
            continue
        k = m.name.split()[0] if len(m.name.split()) > 1 else m.name
        entry = cons_agg.setdefault(m.id, {"name": k, "unit": m.uom.code, "planned": 0.0, "actual": 0.0})
        entry["planned"] += float(pc.planned_qty)
        entry["actual"] += float(pc.consumed_qty)

    consumption = []
    for entry in list(cons_agg.values())[:3]:
        p_val = entry["planned"]
        a_val = entry["actual"]
        pct_diff = ((a_val - p_val) / p_val * 100.0) if p_val > 0 else 0.0
        sign = "+" if pct_diff > 0 else ""
        consumption.append(
            {
                "name": entry["name"],
                "planned": p_val,
                "actual": a_val,
                "pl": f"{p_val:,.0f} {entry['unit']}",
                "al": f"{a_val:,.0f} {entry['unit']}",
                "delta": f"{sign}{pct_diff:.1f}%",
                "cls": "pos" if pct_diff > 0 else "neg",
            }
        )

    # Live AI alerts + operational alerts
    ai_alerts = db.scalars(
        select(AIStockAlert)
        .where(AIStockAlert.status == "Open", *([AIStockAlert.branch_id == br_id] if br_id else []))
        .order_by(AIStockAlert.generated_at.desc())
        .limit(8)
    ).all()

    icon_map = {
        "SUSTAINED_DEMAND_INCREASE": ("TrendingUp", "#f59a1f", "/ai?tab=demand"),
        "BULK_PURCHASE_ISOLATED": ("Info", "#3b8bff", "/ai?tab=insights"),
        "INCOMING_COVERED": ("CheckCircle2", "#22c55e", "/procurement?tab=po"),
        "LEAD_TIME_RISK": ("Clock", "#ef4444", "/ai?tab=lowstock"),
        "SEASONAL_PATTERN": ("TrendingUp", "#3b8bff", "/ai?tab=demand"),
        "BRANCH_REDISTRIBUTION": ("Box", "#22b14c", "/warehouse?tab=transfers"),
        "WASTE_PREVENTION": ("Layers", "#8ea2c6", "/ai?tab=excess"),
        "LOW_STOCK": ("AlertTriangle", "#ef4444", "/ai?tab=lowstock"),
    }

    insights = []
    alerts_out = []
    for al in ai_alerts:
        ic, col, to = icon_map.get(al.alert_category, ("Info", "#3b8bff", "/ai"))
        mat = db.get(Material, al.material_id)
        if len(insights) < 4:
            insights.append([ic, f"{mat.name if mat else 'Material'}: {al.triggering_reason[:78]}", col, to, al.recommendation])
        alerts_out.append([ic, col, f"{mat.sku if mat else ''}: {al.triggering_reason[:72]}", _rel_time(al.generated_at), to, al.alert_code])

    return {
        "total_value": total_val,
        "total_value_label": _fmt_inr_compact(total_val),
        "kpis": kpis,
        "stats": stats,
        "donut": donut,
        "movement": movement,
        "insights": insights,
        "topMaterials": top_materials,
        "consumption": consumption,
        "alerts": alerts_out,
    }


@router.post("/api/ai/analyze")
def trigger_ai_analysis(db: Session = Depends(get_db), user: User = Depends(require_permission("ai.analyze"))):
    res = run_demand_analysis(db)
    db.commit()
    return res


@router.get("/api/ai/alerts")
def list_ai_alerts(branch: str | None = None, status: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("ai.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    stmt = select(AIStockAlert).order_by(AIStockAlert.generated_at.desc())
    if br_id:
        stmt = stmt.where(AIStockAlert.branch_id == br_id)
    if status:
        stmt = stmt.where(AIStockAlert.status == status)
    out = []
    for a in db.scalars(stmt).all():
        mat = db.get(Material, a.material_id)
        br = db.get(Branch, a.branch_id)
        out.append(
            {
                "id": a.alert_code,
                "material_code": mat.sku if mat else "",
                "material_name": mat.name if mat else "",
                "branch": br.name if br else "",
                "branch_code": br.branch_code if br else "",
                "category": a.alert_category,
                "reason": a.triggering_reason,
                "historical_demand": float(a.historical_demand),
                "current_demand": float(a.current_demand),
                "available_stock": float(a.available_stock),
                "reserved_stock": float(a.reserved_stock),
                "incoming_stock": float(a.incoming_stock),
                "expected_demand": float(a.expected_demand),
                "lead_time_days": a.supplier_lead_time_days,
                "risk_level": a.risk_level,
                "recommendation": a.recommendation,
                "metadata": a.analysis_metadata,
                "generated_at": a.generated_at.isoformat(),
                "status": a.status,
            }
        )
    return out


@router.post("/api/ai/alerts/{alert_code}/status")
def update_alert_status(alert_code: str, status: str, db: Session = Depends(get_db), user: User = Depends(require_permission("ai.analyze"))):
    a = db.scalar(select(AIStockAlert).where(AIStockAlert.alert_code == alert_code))
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found")
    if status not in ("Open", "Acknowledged", "Resolved", "Dismissed"):
        raise HTTPException(status_code=400, detail="Invalid alert status")
    a.status = status
    if status == "Acknowledged":
        a.acknowledged_by = user.id
    db.commit()
    return {"id": a.alert_code, "status": a.status}


@router.get("/api/ai/overview")
def ai_overview(branch: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("ai.read"))):
    branch = resolve_scoped_branch(db, user, branch)
    """Provide structured demand trends, low-stock, excess/waste, and branch comparison tables."""
    alerts = list_ai_alerts(branch=branch, db=db, user=user)
    br_id = _branch_id(db, branch)
    bills = db.scalars(
        select(BillingTransaction)
        .join(Invoice, BillingTransaction.invoice_id == Invoice.id)
        .where(Invoice.status != "Cancelled", BillingTransaction.status != "Cancelled", BillingTransaction.txn_type == "SALE", *([BillingTransaction.branch_id == br_id] if br_id else []))
    ).all()

    today_dt = date.today()
    d15 = today_dt - timedelta(days=14)
    d30 = today_dt - timedelta(days=29)
    mat_dem = {}
    for b in bills:
        ent = mat_dem.setdefault(b.material_id, {"cur15": 0.0, "prev15": 0.0, "total": 0.0, "n": 0, "last": 0.0, "last_dt": date.min})
        q = float(b.qty)
        ent["total"] += q
        ent["n"] += 1
        if b.txn_date >= d15:
            ent["cur15"] += q
        elif b.txn_date >= d30:
            ent["prev15"] += q
        if b.txn_date >= ent["last_dt"]:
            ent["last_dt"] = b.txn_date
            ent["last"] = q

    demand_rows = []
    low_rows = []
    excess_rows = []
    for m in db.scalars(select(Material)).all():
        oh, res, avail = get_usable_availability(db, m.id, branch_id=br_id)
        d = mat_dem.get(m.id, {"cur15": 0.0, "prev15": 0.0, "total": 0.0, "n": 0, "last": 0.0})
        daily = d["cur15"] / 15.0 if d["cur15"] > 0 else d["total"] / 30.0
        trend = "Rising" if d["prev15"] > 0 and d["cur15"] > d["prev15"] * 1.25 else ("Falling" if d["prev15"] > 0 and d["cur15"] < d["prev15"] * 0.75 else "Stable")
        if d["total"] > 0:
            demand_rows.append(
                {
                    "code": m.sku,
                    "name": m.name,
                    "total": round(d["total"], 1),
                    "avg": round(d["total"] / max(1, d["n"]), 1),
                    "last": round(d["last"], 1),
                    "forecast": round(daily * 30.0),
                    "trend": trend,
                }
            )
        cover = round(avail / daily) if daily > 0 else None
        if avail < float(m.min_stock) or (cover is not None and cover < 7):
            low_rows.append(
                {
                    "code": m.sku,
                    "name": m.name,
                    "stock": avail,
                    "min": float(m.min_stock),
                    "cover": cover if cover is not None else "—",
                    "status": "Below Min" if avail < float(m.min_stock) else "At Risk",
                }
            )
        if float(m.max_stock) > 0 and avail > float(m.max_stock) + 1e-6:
            mx = float(m.max_stock)
            ex_qty = round(avail - mx, 1)
            excess_rows.append(
                {
                    "code": m.sku,
                    "name": m.name,
                    "stock": avail,
                    "max": mx,
                    "excess": ex_qty,
                    "value": round(ex_qty * float(m.unit_rate), 2),
                    "status": "Excess",
                }
            )
    return {"alerts": alerts, "demand": demand_rows, "lowstock": low_rows, "excess": excess_rows}


@router.get("/api/reports/summary")
def get_reports(
    branch: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("reports.read")),
):
    branch = resolve_scoped_branch(db, user, branch)
    br_id = _branch_id(db, branch)
    mats = db.scalars(select(Material)).all()

    wastage = []
    for pc in db.scalars(select(ProductionConsumption)).all():
        wo = db.get(ProductionOrder, pc.production_order_id)
        if br_id and wo and wo.branch_id != br_id:
            continue
        m = db.get(Material, pc.material_id)
        wastage.append(
            {
                "id": wo.order_no if wo else "",
                "material": m.sku if m else "",
                "name": m.name if m else "",
                "planned": float(pc.planned_qty),
                "issued": float(pc.issued_qty),
                "consumed": float(pc.consumed_qty),
                "returned": float(pc.returned_qty),
                "wastage": float(pc.wastage_qty),
                "status": wo.status if wo else "",
            }
        )

    ageing = []
    today_dt = date.today()
    for m in mats:
        if category and m.category.name != category:
            continue
        _, _, avail = get_usable_availability(db, m.id, branch_id=br_id)
        last_iss = db.scalar(select(func.max(MaterialIssue.issue_date)).where(MaterialIssue.material_id == m.id))
        last_sale = db.scalar(select(func.max(BillingTransaction.txn_date)).where(BillingTransaction.material_id == m.id, BillingTransaction.status == "Valid"))
        last_activity = max([d for d in (last_iss, last_sale) if d is not None], default=None)
        idle_days = (today_dt - last_activity).days if last_activity else 999
        cls = "Dead Stock" if idle_days >= 120 and avail > 0 else ("Slow-Moving" if idle_days >= 45 and avail > 0 else "Active")
        ageing.append(
            {
                "code": m.sku,
                "name": m.name,
                "category": m.category.name,
                "stock": avail,
                "value": round(avail * float(m.unit_rate), 2),
                "idle_days": idle_days if last_activity else "No movement",
                "status": cls,
            }
        )

    # Branch comparison report
    branches = db.scalars(select(Branch).where(Branch.status == "Active")).all()
    branch_comp = []
    for b in branches:
        for m in mats:
            _, _, avail = get_usable_availability(db, m.id, branch_id=b.id)
            dem = float(
                db.scalar(
                    select(func.coalesce(func.sum(BillingTransaction.qty), 0)).where(
                        BillingTransaction.branch_id == b.id,
                        BillingTransaction.material_id == m.id,
                        BillingTransaction.status == "Valid",
                        BillingTransaction.txn_type == "SALE",
                    )
                )
                or 0
            )
            if avail > 0 or dem > 0:
                branch_comp.append(
                    {
                        "key": f"{b.branch_code}-{m.sku}",
                        "branch": b.name,
                        "code": m.sku,
                        "name": m.name,
                        "stock": avail,
                        "demand": dem,
                    }
                )

    return {"wastage": wastage, "ageing": ageing, "branchComparison": branch_comp}
