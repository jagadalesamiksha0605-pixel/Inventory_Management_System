"""Idempotent migration: adds Payment & Budget Management tables/columns and sample data.

Safe to re-run. Never drops or overwrites existing records.
Run:  python migrate_finance.py   (from backend/ with venv active)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import inspect, text

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.database import Base, SessionLocal, engine
from app.seed import seed_finance
from app.models.org import Branch
from app.models.auth import User
from app.models.master import Supplier
from app.models.procurement import PurchaseOrder, GoodsReceipt
from sqlalchemy import select


def add_column_if_missing(table: str, column: str, ddl: str) -> None:
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns(table)}
    if column not in cols:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))
        print(f"  + column {table}.{column}")


def backfill_advance_applications(db) -> None:
    """Create SupplierAdvanceApplication rows for advances linked to invoices before
    the application-tracking table existed.

    The legacy code added `use = min(advance.amount, outstanding)` to invoice.paid_amount
    but only stored the invoice link. We reconstruct each application's amount by
    distributing each invoice's advance-funded paid_amount across its linked advances
    in FIFO order. Advances without application rows and without an invoice link are
    treated as fully unapplied (no rows needed).
    """
    from sqlalchemy import func
    from app.models.finance import SupplierAdvanceApplication, SupplierInvoice, SupplierPayment

    linked = db.scalars(
        select(SupplierPayment).where(
            SupplierPayment.payment_type == "Advance",
            SupplierPayment.supplier_invoice_id.isnot(None),
            SupplierPayment.status == "Recorded",
        ).order_by(SupplierPayment.payment_date.asc(), SupplierPayment.id.asc())
    ).all()
    if not linked:
        return

    existing = {
        pid for (pid,) in db.execute(
            select(SupplierAdvanceApplication.advance_payment_id).distinct()
        ).all()
    }
    pending = [a for a in linked if a.id not in existing]
    if not pending:
        return

    by_invoice: dict[int, list] = {}
    for a in pending:
        by_invoice.setdefault(a.supplier_invoice_id, []).append(a)

    created = 0
    for inv_id, advances in by_invoice.items():
        inv = db.get(SupplierInvoice, inv_id)
        if inv is None or inv.status == "Cancelled":
            continue
        regular_paid = float(
            db.scalar(
                select(func.coalesce(func.sum(SupplierPayment.amount), 0)).where(
                    SupplierPayment.supplier_invoice_id == inv_id,
                    SupplierPayment.payment_type == "Regular",
                    SupplierPayment.status == "Recorded",
                )
            ) or 0
        )
        adv_funded = max(0.0, round(float(inv.paid_amount) - regular_paid, 2))
        for adv in advances:
            if adv_funded <= 1e-9:
                break
            use = round(min(float(adv.amount), adv_funded), 2)
            if use <= 0:
                continue
            db.add(SupplierAdvanceApplication(
                advance_payment_id=adv.id,
                supplier_invoice_id=inv_id,
                amount=use,
                status="Applied",
                applied_by=adv.created_by,
            ))
            adv_funded -= use
            created += 1
    if created:
        print(f"  + backfilled {created} advance application row(s)")


def ensure_permissions(db) -> None:
    from app.models.auth import Permission
    for code, mod, act, desc in [
        ("payment.record", "Payment", "record", "Record supplier payments and advances"),
        ("budget.manage", "Budget", "manage", "Set procurement budgets and cash settings"),
    ]:
        if not db.scalar(select(Permission).where(Permission.code == code)):
            db.add(Permission(code=code, module=mod, action=act, description=desc))
            print(f"  + permission {code}")
    db.flush()


def main() -> None:
    print("Creating missing finance tables...")
    Base.metadata.create_all(bind=engine)

    print("Adding columns to existing tables...")
    add_column_if_missing("purchase_requisitions", "estimated_amount", "estimated_amount NUMERIC(14,2) NOT NULL DEFAULT 0")
    add_column_if_missing("purchase_orders", "payment_terms", "payment_terms VARCHAR(20) NOT NULL DEFAULT 'Credit'")
    add_column_if_missing("supplier_payments", "reversed_at", "reversed_at TIMESTAMP WITH TIME ZONE")
    add_column_if_missing("supplier_payments", "reversed_by", "reversed_by INTEGER REFERENCES users(id) ON DELETE SET NULL")
    add_column_if_missing("supplier_payments", "reversal_reason", "reversal_reason TEXT")

    # The status CHECK constraint predates the 'Reversed' status - widen it (Postgres only;
    # SQLite test DBs are rebuilt from metadata).
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE supplier_payments DROP CONSTRAINT IF EXISTS ck_spay_status"))
            conn.execute(text("ALTER TABLE supplier_payments ADD CONSTRAINT ck_spay_status CHECK (status IN ('Recorded','Cancelled','Reversed'))"))
        print("  ~ widened supplier_payments.ck_spay_status for 'Reversed'")

    with SessionLocal() as db:
        ensure_permissions(db)
        # Backfill estimated_amount on approved PRs that predate the feature
        from app.core.payments import estimate_pr_amount
        from app.models.procurement import PurchaseRequisition
        for pr in db.scalars(select(PurchaseRequisition).where(PurchaseRequisition.estimated_amount == 0)).all():
            try:
                pr.estimated_amount = estimate_pr_amount(db, pr)
            except Exception:
                pass

        # Idempotent sample finance data (only when finance tables are empty)
        b1 = db.scalar(select(Branch).where(Branch.is_default.is_(True))) or db.scalar(select(Branch).order_by(Branch.id))
        u1 = db.scalar(select(User).order_by(User.id))
        u2 = db.scalar(select(User).order_by(User.id.desc()))
        sup = {s.name: s for s in db.scalars(select(Supplier)).all()}
        s1 = sup.get("Northstar Metals Supply")
        s2 = sup.get("Meridian Alloy Supply")
        s3 = sup.get("Precision Motion Supply")
        po1 = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == "PO-4586"))
        po2 = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == "PO-4587"))
        po3 = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_no == "PO-4588"))
        g1 = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == "GRN-2001"))
        g2 = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_no == "GRN-2002"))
        if b1 and u1 and s1 and s2 and s3 and po1 and po2 and po3 and g1 and g2:
            # seed_finance signature needs mats dict but only uses it for nothing critical; pass minimal
            seed_finance(db, b1, u1, u2, s1, s2, s3, po1, po2, po3, g1, g2, {})

        backfill_advance_applications(db)
        db.commit()

    print("Migration complete.")


if __name__ == "__main__":
    main()
