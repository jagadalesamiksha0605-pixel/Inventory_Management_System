"""Payment & Budget helpers.

Budget reservations track commitments only - they never move cash.
Cash balance is derived solely from manually recorded SupplierPayment rows.
Supplier outstanding is derived from SupplierInvoice rows minus applied payments.
"""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.auth import utcnow
from ..models.commercial import SystemSetting
from ..models.finance import Budget, BudgetReservation, SupplierAdvanceApplication, SupplierInvoice, SupplierPayment
from ..models.master import Material, Supplier
from ..models.procurement import PurchaseOrder, PurchaseOrderItem, PurchaseRequisition
from ..models.procurement import GoodsReceipt
from ..core.transactions import next_code

PAYMENT_MODES = ("Cash", "Bank Transfer", "UPI", "Cheque")
PAYMENT_TYPES = ("Regular", "Advance")

OPENING_CASH_KEY = "opening_cash_balance"
LOW_BUDGET_PCT = 10.0  # alert when available budget drops below 10% of total


def get_setting(db: Session, key: str, default: str = "0") -> str:
    row = db.get(SystemSetting, key)
    return row.value if row else default


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(SystemSetting, key)
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=key, value=value))


def suggested_rate(db: Session, material_id: int) -> float:
    """Latest purchase rate for a material: last PO line -> latest quotation -> material rate."""
    rate = db.scalar(
        select(PurchaseOrderItem.unit_rate)
        .join(PurchaseOrder, PurchaseOrderItem.po_id == PurchaseOrder.id)
        .where(PurchaseOrderItem.material_id == material_id, PurchaseOrder.status != "Cancelled")
        .order_by(PurchaseOrder.id.desc())
        .limit(1)
    )
    if rate is not None:
        return float(rate)
    mat = db.get(Material, material_id)
    return float(mat.unit_rate) if mat else 0.0


def estimate_pr_amount(db: Session, pr: PurchaseRequisition) -> float:
    """Estimated PR value = sum(requested_qty * suggested latest rate)."""
    total = Decimal("0")
    for it in pr.items:
        total += Decimal(str(float(it.requested_qty))) * Decimal(str(suggested_rate(db, it.material_id)))
    return float(total.quantize(Decimal("0.01")))


def po_total(po: PurchaseOrder) -> float:
    return round(sum(float(i.ordered_qty) * float(i.unit_rate) for i in po.items), 2)


def po_received_value(po: PurchaseOrder) -> float:
    return round(sum(float(i.received_qty) * float(i.unit_rate) for i in po.items), 2)


def active_budget(db: Session, branch_id: int) -> Budget | None:
    return db.scalar(
        select(Budget).where(Budget.branch_id == branch_id, Budget.status == "Active").order_by(Budget.id.desc())
    )


def commitment_split(db: Session, branch_id: int) -> tuple[float, float]:
    """Returns (pr_reservation_total, po_commitment_total)."""
    res_total = float(
        db.scalar(
            select(func.coalesce(func.sum(BudgetReservation.estimated_amount), 0)).where(
                BudgetReservation.branch_id == branch_id, BudgetReservation.status == "Active"
            )
        ) or 0
    )
    po_total_val = 0.0
    paid_map = po_paid_map(db, branch_id)
    for po in db.scalars(
        select(PurchaseOrder).where(PurchaseOrder.branch_id == branch_id, PurchaseOrder.status.notin_(["Draft"]))
    ).all():
        if po.status in ("Open", "Partially Received", "Pending Authorization"):
            po_total_val += po_total(po)
        elif po.status == "Closed":
            po_total_val += po_received_value(po)
        elif po.status == "Cancelled":
            # Released commitment, but money already paid stays consumed (financially obligated)
            po_total_val += min(paid_map.get(po.id, 0.0), po_total(po))
    return round(res_total, 2), round(po_total_val, 2)


def committed_amount(db: Session, branch_id: int) -> float:
    """Committed = Active PR reservations (estimated) + open PO commitments.

    Converted reservations are represented by their PO (counted there) so nothing double-counts.
    Closed POs commit only their received value; cancelled POs commit nothing.
    """
    res_total, po_total_val = commitment_split(db, branch_id)
    return round(res_total + po_total_val, 2)


def paid_total(db: Session, branch_id: int | None = None) -> float:
    """All recorded (non-cancelled) supplier payments - advances included, never double-counted."""
    stmt = select(func.coalesce(func.sum(SupplierPayment.amount), 0)).where(SupplierPayment.status == "Recorded")
    if branch_id is not None:
        stmt = stmt.where(SupplierPayment.branch_id == branch_id)
    return round(float(db.scalar(stmt) or 0), 2)


def po_paid_map(db: Session, branch_id: int | None = None) -> dict[int, float]:
    stmt = select(SupplierPayment.po_id, func.sum(SupplierPayment.amount)).where(
        SupplierPayment.status == "Recorded", SupplierPayment.po_id.isnot(None)
    ).group_by(SupplierPayment.po_id)
    if branch_id is not None:
        stmt = stmt.where(SupplierPayment.branch_id == branch_id)
    return {pid: round(float(amt), 2) for pid, amt in db.execute(stmt).all()}


def cash_balance(db: Session) -> float:
    """Opening balance minus all recorded (non-cancelled) supplier payments."""
    opening = float(get_setting(db, OPENING_CASH_KEY, "0") or 0)
    paid = float(
        db.scalar(
            select(func.coalesce(func.sum(SupplierPayment.amount), 0)).where(SupplierPayment.status == "Recorded")
        ) or 0
    )
    return round(opening - paid, 2)


def supplier_outstanding(db: Session, branch_id: int | None = None) -> float:
    stmt = select(func.coalesce(func.sum(SupplierInvoice.total_amount - SupplierInvoice.paid_amount), 0)).where(
        SupplierInvoice.status.in_(["Recorded", "Partially Paid"])
    )
    if branch_id is not None:
        stmt = stmt.where(SupplierInvoice.branch_id == branch_id)
    return round(float(db.scalar(stmt) or 0), 2)


def advance_applied_map(db: Session, advance_ids: list[int] | None = None) -> dict[int, float]:
    """Sum of 'Applied' advance-application amounts per advance payment id."""
    stmt = (
        select(SupplierAdvanceApplication.advance_payment_id, func.sum(SupplierAdvanceApplication.amount))
        .where(SupplierAdvanceApplication.status == "Applied")
        .group_by(SupplierAdvanceApplication.advance_payment_id)
    )
    if advance_ids is not None:
        if not advance_ids:
            return {}
        stmt = stmt.where(SupplierAdvanceApplication.advance_payment_id.in_(advance_ids))
    return {pid: round(float(amt), 2) for pid, amt in db.execute(stmt).all()}


def advance_remaining(db: Session, advance: SupplierPayment) -> float:
    """Unapplied portion of an advance payment."""
    applied = float(
        db.scalar(
            select(func.coalesce(func.sum(SupplierAdvanceApplication.amount), 0)).where(
                SupplierAdvanceApplication.advance_payment_id == advance.id,
                SupplierAdvanceApplication.status == "Applied",
            )
        ) or 0
    )
    return round(float(advance.amount) - applied, 2)


def advances_balance(db: Session, branch_id: int | None = None) -> float:
    """Unapplied advance payments (not yet consumed by any supplier invoice)."""
    stmt = select(SupplierPayment).where(
        SupplierPayment.status == "Recorded",
        SupplierPayment.payment_type == "Advance",
    )
    if branch_id is not None:
        stmt = stmt.where(SupplierPayment.branch_id == branch_id)
    advances = db.scalars(stmt).all()
    if not advances:
        return 0.0
    applied_map = advance_applied_map(db, [a.id for a in advances])
    total = sum(float(a.amount) - applied_map.get(a.id, 0.0) for a in advances)
    return round(max(0.0, total), 2)


def po_billable(db: Session, po: PurchaseOrder) -> dict:
    """Payment eligibility = received qty only, minus qty already invoiced."""
    received_qty = sum(float(i.received_qty) for i in po.items)
    received_value = po_received_value(po)
    invoiced_qty = float(
        db.scalar(
            select(func.coalesce(func.sum(SupplierInvoice.qty), 0)).where(
                SupplierInvoice.po_id == po.id, SupplierInvoice.status != "Cancelled"
            )
        )
        or 0
    )
    invoiced_amount = float(
        db.scalar(
            select(func.coalesce(func.sum(SupplierInvoice.total_amount), 0)).where(
                SupplierInvoice.po_id == po.id, SupplierInvoice.status != "Cancelled"
            )
        )
        or 0
    )
    pending_qty = round(max(0.0, received_qty - invoiced_qty), 3)
    avg_rate = received_value / received_qty if received_qty else 0.0
    first_mat = db.get(Material, po.items[0].material_id) if po.items else None
    return {
        "po_no": po.po_no,
        "material": first_mat.sku if first_mat else "",
        "received_qty": round(received_qty, 3),
        "received_value": round(received_value, 2),
        "invoiced_qty": round(invoiced_qty, 3),
        "invoiced_amount": round(invoiced_amount, 2),
        "pending_qty": pending_qty,
        "suggested_amount": round(pending_qty * avg_rate, 2),
        "fully_received": all(float(i.received_qty) >= float(i.ordered_qty) for i in po.items),
    }


def po_billable_map(db: Session, branch_id: int | None = None) -> dict[str, dict]:
    stmt = select(PurchaseOrder).where(PurchaseOrder.status.notin_(["Draft", "Cancelled"]))
    if branch_id is not None:
        stmt = stmt.where(PurchaseOrder.branch_id == branch_id)
    return {po.po_no: po_billable(db, po) for po in db.scalars(stmt).all()}


def due_days_from_terms(terms: str | None) -> int:
    """Parse 'Net 30' -> 30; default 30."""
    if terms:
        digits = "".join(ch for ch in terms if ch.isdigit())
        if digits:
            return int(digits)
    return 30


def payment_alerts(db: Session, branch_id: int | None = None, today: date | None = None) -> list[dict]:
    """Computed alerts: upcoming due, overdue, pending payments, low budget."""
    today = today or date.today()
    alerts: list[dict] = []

    inv_stmt = select(SupplierInvoice).where(SupplierInvoice.status.in_(["Recorded", "Partially Paid"]))
    if branch_id is not None:
        inv_stmt = inv_stmt.where(SupplierInvoice.branch_id == branch_id)
    for inv in db.scalars(inv_stmt.order_by(SupplierInvoice.due_date.asc())).all():
        outstanding = float(inv.total_amount) - float(inv.paid_amount)
        if outstanding <= 0:
            continue
        sup = db.get(Supplier, inv.supplier_id)
        if inv.due_date < today:
            alerts.append({
                "type": "OVERDUE", "severity": "HIGH",
                "message": f"{inv.invoice_no} ({sup.name if sup else ''}) overdue by {(today - inv.due_date).days} day(s) - {outstanding:,.2f} pending",
                "ref": inv.invoice_no,
            })
        elif (inv.due_date - today).days <= 7:
            alerts.append({
                "type": "UPCOMING_DUE", "severity": "MEDIUM",
                "message": f"{inv.invoice_no} ({sup.name if sup else ''}) due in {(inv.due_date - today).days} day(s) - {outstanding:,.2f}",
                "ref": inv.invoice_no,
            })

    pending = supplier_outstanding(db, branch_id)
    if pending > 0:
        alerts.append({"type": "PENDING_PAYMENTS", "severity": "LOW",
                       "message": f"Total pending supplier payments: {pending:,.2f}", "ref": ""})

    if branch_id is not None:
        bud = active_budget(db, branch_id)
        if bud:
            total = float(bud.total_amount)
            committed = committed_amount(db, branch_id)
            available = round(total - committed, 2)
            if total > 0 and available < total * LOW_BUDGET_PCT / 100:
                alerts.append({"type": "LOW_AVAILABLE_BUDGET", "severity": "HIGH",
                               "message": f"Available procurement budget low: {available:,.2f} of {total:,.2f}", "ref": bud.period})
            elif total > 0 and committed > total * 0.8:
                alerts.append({"type": "LOW_BUDGET", "severity": "MEDIUM",
                               "message": f"Procurement budget {committed / total * 100:.0f}% committed ({committed:,.2f} of {total:,.2f})", "ref": bud.period})
    return alerts


def finance_summary(db: Session, branch_id: int | None) -> dict:
    bud = active_budget(db, branch_id) if branch_id is not None else None
    total = float(bud.total_amount) if bud else 0.0
    pr_res, po_com = commitment_split(db, branch_id) if branch_id is not None else (0.0, 0.0)
    committed = round(pr_res + po_com, 2)
    outstanding = supplier_outstanding(db, branch_id)
    advances = advances_balance(db, branch_id)
    paid = paid_total(db, branch_id)
    return {
        "branch_id": branch_id,
        "budget_total": round(total, 2),
        "budget_committed": committed,
        "budget_available": round(total - committed, 2),
        "pr_commitment": pr_res,
        "po_commitment": po_com,
        "total_paid": paid,
        "pending_payment": round(max(0.0, committed - paid), 2),
        "supplier_outstanding": outstanding,
        "supplier_advances": advances,
        "alerts": payment_alerts(db, branch_id),
        "billable": po_billable_map(db, branch_id),
    }


# ---------- Budget reservation lifecycle (commitments only, never cash) ----------

def reserve_for_pr(db: Session, pr: PurchaseRequisition, user_id: int | None = None) -> BudgetReservation | None:
    existing = db.scalar(select(BudgetReservation).where(BudgetReservation.pr_id == pr.id))
    if existing:
        if existing.status == "Released":
            existing.status = "Active"
            existing.estimated_amount = estimate_pr_amount(db, pr)
            db.flush()
        return existing
    res = BudgetReservation(
        reservation_no=next_code(db, BudgetReservation, BudgetReservation.reservation_no, "BRS-", 4),
        branch_id=pr.branch_id,
        pr_id=pr.id,
        estimated_amount=estimate_pr_amount(db, pr),
        status="Active",
    )
    db.add(res)
    db.flush()
    return res


def release_reservation(db: Session, pr_id: int) -> None:
    res = db.scalar(select(BudgetReservation).where(BudgetReservation.pr_id == pr_id, BudgetReservation.status != "Released"))
    if res and res.status == "Active":
        res.status = "Released"
        db.flush()


def convert_reservation(db: Session, pr: PurchaseRequisition, po: PurchaseOrder) -> None:
    res = db.scalar(select(BudgetReservation).where(BudgetReservation.pr_id == pr.id))
    if res:
        res.status = "Converted"
        res.po_id = po.id
        res.committed_amount = po_total(po)
        db.flush()


def release_for_po_cancel(db: Session, po: PurchaseOrder) -> None:
    res = db.scalar(select(BudgetReservation).where(BudgetReservation.po_id == po.id, BudgetReservation.status == "Converted"))
    if res:
        res.status = "Released"
        db.flush()


# ---------- Payments (manual records only - system never moves money) ----------

def post_payment(
    db: Session,
    *,
    supplier: Supplier,
    branch_id: int,
    amount: float,
    payment_date: date,
    mode: str,
    payment_type: str = "Regular",
    invoice: SupplierInvoice | None = None,
    po: PurchaseOrder | None = None,
    reference_no: str | None = None,
    remarks: str | None = None,
    user_id: int | None = None,
) -> SupplierPayment:
    """Record a manual supplier payment. Validates cash & invoice outstanding; updates invoice paid/status."""
    amt = Decimal(str(round(float(amount), 2)))
    if amt <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero")
    if payment_type not in PAYMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"payment_type must be one of {PAYMENT_TYPES}")
    if mode not in PAYMENT_MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {PAYMENT_MODES}")

    if payment_type == "Advance":
        if invoice is not None:
            raise HTTPException(status_code=400, detail="Advance payments cannot be linked to an invoice")
        if po is None:
            raise HTTPException(status_code=400, detail="Advance payment requires a PO reference")
    else:
        if invoice is None:
            raise HTTPException(status_code=400, detail="Regular payment requires a supplier invoice")

    if invoice is not None:
        outstanding = float(invoice.total_amount) - float(invoice.paid_amount)
        if float(amt) > outstanding + 1e-9:
            raise HTTPException(
                status_code=400,
                detail=f"Payment {float(amt):,.2f} exceeds invoice outstanding {outstanding:,.2f}",
            )
        # Validate payment date is not before invoice date for regular payments
        if payment_type == "Regular" and payment_date < invoice.invoice_date:
            raise HTTPException(
                status_code=400,
                detail=f"Payment date {payment_date} cannot be before invoice date {invoice.invoice_date}",
            )

    # Idempotency: same supplier + reference cannot be recorded twice
    if reference_no:
        dup = db.scalar(
            select(SupplierPayment).where(
                SupplierPayment.reference_no == reference_no,
                SupplierPayment.supplier_id == supplier.id,
                SupplierPayment.status == "Recorded",
            )
        )
        if dup:
            raise HTTPException(status_code=400, detail=f"Duplicate payment reference {reference_no} already recorded as {dup.payment_no}")

    pay = SupplierPayment(
        payment_no=next_code(db, SupplierPayment, SupplierPayment.payment_no, "PAY-", 4),
        branch_id=branch_id,
        supplier_id=supplier.id,
        supplier_invoice_id=invoice.id if invoice else None,
        po_id=(po.id if po else (invoice.po_id if invoice else None)),
        payment_type=payment_type,
        amount=float(amt),
        payment_date=payment_date,
        mode=mode,
        reference_no=reference_no,
        remarks=remarks,
        created_by=user_id,
    )
    db.add(pay)
    db.flush()

    if invoice is not None:
        invoice.paid_amount = float(Decimal(str(float(invoice.paid_amount))) + amt)
        if float(invoice.paid_amount) >= float(invoice.total_amount) - 1e-9:
            invoice.status = "Paid"
            invoice.paid_amount = float(invoice.total_amount)
        else:
            invoice.status = "Partially Paid"

    # If an advance exists for this PO/supplier, auto-apply oldest advances to this invoice
    if invoice is not None:
        apply_advances_to_invoice(db, invoice, user_id=user_id)

    return pay


def _refresh_invoice_status(invoice: SupplierInvoice) -> None:
    """Recompute invoice status/paid_amount caps from current paid_amount."""
    paid = float(invoice.paid_amount)
    total = float(invoice.total_amount)
    if paid <= 0:
        invoice.status = "Recorded"
        invoice.paid_amount = 0.0
    elif paid >= total - 1e-9:
        invoice.status = "Paid"
        invoice.paid_amount = total
    else:
        invoice.status = "Partially Paid"


def apply_advances_to_invoice(
    db: Session,
    invoice: SupplierInvoice,
    amount: float | None = None,
    user_id: int | None = None,
) -> float:
    """Consume unapplied advance payments (FIFO) against an invoice's outstanding.

    `amount=None` applies advances up to the full outstanding (legacy behaviour).
    A positive `amount` applies at most that much, enabling partial applications.
    Every consumption is recorded as a SupplierAdvanceApplication audit row.
    """
    outstanding = float(invoice.total_amount) - float(invoice.paid_amount)
    if outstanding <= 1e-9:
        return 0.0

    advances = db.scalars(
        select(SupplierPayment)
        .where(
            SupplierPayment.supplier_id == invoice.supplier_id,
            SupplierPayment.status == "Recorded",
            SupplierPayment.payment_type == "Advance",
        )
        .order_by(SupplierPayment.payment_date.asc(), SupplierPayment.id.asc())
        .with_for_update()
    ).all()

    applied_map = advance_applied_map(db, [a.id for a in advances])
    available = {a.id: round(float(a.amount) - applied_map.get(a.id, 0.0), 2) for a in advances}
    total_available = round(sum(v for v in available.values() if v > 0), 2)

    if amount is not None:
        req = round(float(amount), 2)
        if req <= 0:
            raise HTTPException(status_code=400, detail="Advance application amount must be greater than zero")
        if req > outstanding + 1e-9:
            raise HTTPException(
                status_code=400,
                detail=f"Advance application {req:,.2f} exceeds invoice outstanding {outstanding:,.2f}",
            )
        if req > total_available + 1e-9:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient unapplied advance balance: {total_available:,.2f} available, {req:,.2f} requested",
            )
        target = req
    else:
        # Legacy behaviour: consume advances FIFO up to the full outstanding,
        # bounded by whatever unapplied advance balance actually exists.
        target = round(min(outstanding, total_available), 2)

    applied = 0.0
    for adv in advances:
        if outstanding <= 1e-9 or applied >= target - 1e-9:
            break
        remaining = available.get(adv.id, 0.0)
        if remaining <= 1e-9:
            continue
        use = round(min(remaining, outstanding, target - applied), 2)
        if use <= 0:
            continue
        db.add(SupplierAdvanceApplication(
            advance_payment_id=adv.id,
            supplier_invoice_id=invoice.id,
            amount=use,
            status="Applied",
            applied_by=user_id,
        ))
        # Keep legacy link fields pointing at the most recent invoice for display compatibility
        adv.supplier_invoice_id = invoice.id
        adv.po_id = invoice.po_id
        invoice.paid_amount = float(Decimal(str(float(invoice.paid_amount))) + Decimal(str(use)))
        outstanding -= use
        applied += use

    if applied > 0:
        _refresh_invoice_status(invoice)
    return round(applied, 2)


def _naive(dt) -> object:
    """Normalize datetimes for comparison (SQLite returns naive, Postgres aware)."""
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt


def supplier_outstanding_events(db: Session, supplier_id: int) -> list[tuple]:
    """Chronological (timestamp, seq, delta) events affecting a supplier's total
    invoice outstanding balance. Rebuilt from source records - never stored,
    so reversals and applications are always reflected correctly.

    + invoice.total_amount            when a non-cancelled invoice is created
    - regular payment.amount          when recorded against an invoice
    + payment.amount                  when that payment is reversed
    - advance application.amount      when an advance is applied to an invoice
    + application.amount              when that application is reversed
    """
    events: list[tuple] = []
    for inv in db.scalars(
        select(SupplierInvoice).where(
            SupplierInvoice.supplier_id == supplier_id,
            SupplierInvoice.status != "Cancelled",
        )
    ).all():
        events.append((_naive(inv.created_at), 0, float(inv.total_amount)))

    for p in db.scalars(select(SupplierPayment).where(SupplierPayment.supplier_id == supplier_id)).all():
        if p.payment_type == "Regular" and p.supplier_invoice_id is not None:
            events.append((_naive(p.created_at), 1, -float(p.amount)))
            if p.reversed_at:
                events.append((_naive(p.reversed_at), 2, float(p.amount)))

    apps = db.scalars(
        select(SupplierAdvanceApplication)
        .join(SupplierInvoice, SupplierAdvanceApplication.supplier_invoice_id == SupplierInvoice.id)
        .where(SupplierInvoice.supplier_id == supplier_id)
    ).all()
    for a in apps:
        events.append((_naive(a.applied_at), 1, -float(a.amount)))
        if a.status == "Reversed" and a.reversed_at:
            events.append((_naive(a.reversed_at), 2, float(a.amount)))

    events.sort(key=lambda e: (e[0], e[1]))
    return events


def payment_remaining_map(db: Session, payments: list[SupplierPayment]) -> dict[int, float]:
    """For each payment, the supplier's total invoice outstanding immediately
    AFTER that payment's effect (or after its reversal for reversed payments).

    This is a historical snapshot per row - earlier rows keep their own
    remaining balances and never display the latest outstanding.
    """
    by_supplier: dict[int, list[SupplierPayment]] = {}
    for p in payments:
        by_supplier.setdefault(p.supplier_id, []).append(p)

    out: dict[int, float] = {}
    for supplier_id, pays in by_supplier.items():
        events = supplier_outstanding_events(db, supplier_id)
        for p in pays:
            # Reversed payments show the balance after the reversal was posted.
            ts = _naive(p.reversed_at) if p.status == "Reversed" and p.reversed_at else _naive(p.created_at)
            remaining = sum(d for t, _seq, d in events if t is not None and ts is not None and t <= ts)
            out[p.id] = round(max(0.0, remaining), 2)
    return out


# ---------- Payment reversal (append-only; records are never deleted) ----------

def reverse_payment(
    db: Session,
    payment: SupplierPayment,
    reason: str,
    user_id: int | None = None,
) -> SupplierPayment:
    """Reverse a recorded supplier payment and all of its downstream effects.

    - Regular payment: subtracts its amount from the linked invoice.
    - Advance payment: reverses every 'Applied' advance application (each is
      marked Reversed with audit fields, never deleted) and subtracts those
      amounts from the affected invoices.
    - The payment row itself is kept with status 'Reversed' plus reversal audit
      fields. Reversing an already-reversed/cancelled payment is rejected.
    """
    if payment.status != "Recorded":
        raise HTTPException(status_code=400, detail=f"Payment {payment.payment_no} is already {payment.status.lower()} and cannot be reversed again")
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(status_code=400, detail="A reversal reason is required")

    now = utcnow()

    if payment.payment_type == "Advance":
        apps = db.scalars(
            select(SupplierAdvanceApplication).where(
                SupplierAdvanceApplication.advance_payment_id == payment.id,
                SupplierAdvanceApplication.status == "Applied",
            ).with_for_update()
        ).all()
        for app in apps:
            inv = db.get(SupplierInvoice, app.supplier_invoice_id)
            if inv is not None and inv.status != "Cancelled":
                inv.paid_amount = max(0.0, round(float(inv.paid_amount) - float(app.amount), 2))
                _refresh_invoice_status(inv)
            app.status = "Reversed"
            app.reversed_at = now
            app.reversed_by = user_id
            app.reversal_reason = reason
        payment.supplier_invoice_id = None
    elif payment.supplier_invoice_id is not None:
        inv = db.get(SupplierInvoice, payment.supplier_invoice_id)
        if inv is not None and inv.status != "Cancelled":
            inv.paid_amount = max(0.0, round(float(inv.paid_amount) - float(payment.amount), 2))
            _refresh_invoice_status(inv)

    payment.status = "Reversed"
    payment.reversed_at = now
    payment.reversed_by = user_id
    payment.reversal_reason = reason
    db.flush()
    return payment
