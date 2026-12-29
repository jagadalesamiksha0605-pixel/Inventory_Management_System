from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .auth import utcnow


class Budget(Base):
    """Procurement budget for a branch and period. Tracks commitments, never cash."""

    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("branch_id", "period", name="uq_budget_branch_period"),
        CheckConstraint("total_amount >= 0", name="ck_budget_nonneg"),
        CheckConstraint("status IN ('Active','Closed')", name="ck_budget_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(20), nullable=False, default="Current")
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BudgetIncrease(Base):
    """Audit trail for procurement budget authorization/increases. Append-only."""

    __tablename__ = "budget_increases"
    __table_args__ = (
        CheckConstraint("previous_amount >= 0 AND additional_amount >= 0 AND revised_amount >= 0", name="ck_budget_inc_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    transaction_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    previous_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    additional_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    revised_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    updated_by: Mapped[str] = mapped_column(String(120), nullable=False, default="System")
    remarks: Mapped[str | None] = mapped_column(Text)


class BudgetReservation(Base):
    """Budget reserved on PR approval, converted to PO commitment, released on reject/cancel."""

    __tablename__ = "budget_reservations"
    __table_args__ = (
        CheckConstraint("status IN ('Active','Converted','Released')", name="ck_bres_status"),
        CheckConstraint("estimated_amount >= 0 AND committed_amount >= 0", name="ck_bres_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    pr_id: Mapped[int] = mapped_column(ForeignKey("purchase_requisitions.id", ondelete="RESTRICT"), nullable=False)
    po_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id", ondelete="SET NULL"))
    estimated_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    committed_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupplierInvoice(Base):
    """Payable recorded against actually received material (GRN qty x PO rate)."""

    __tablename__ = "supplier_invoices"
    __table_args__ = (
        CheckConstraint("status IN ('Recorded','Partially Paid','Paid','Cancelled')", name="ck_sinv_status"),
        CheckConstraint("qty >= 0 AND amount >= 0 AND total_amount >= 0", name="ck_sinv_nonneg"),
        CheckConstraint("paid_amount >= 0", name="ck_sinv_paid_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False)
    grn_id: Mapped[int | None] = mapped_column(ForeignKey("goods_receipts.id", ondelete="SET NULL"))
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    tax_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    paid_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Recorded")
    remarks: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    payments: Mapped[list["SupplierPayment"]] = relationship(back_populates="invoice", lazy="selectin")


class SupplierPayment(Base):
    """Manually recorded supplier payment. Never executed automatically by the system."""

    __tablename__ = "supplier_payments"
    __table_args__ = (
        CheckConstraint("payment_type IN ('Regular','Advance')", name="ck_spay_type"),
        CheckConstraint("mode IN ('Cash','Bank Transfer','UPI','Cheque')", name="ck_spay_mode"),
        CheckConstraint("status IN ('Recorded','Cancelled','Reversed')", name="ck_spay_status"),
        CheckConstraint("amount > 0", name="ck_spay_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    supplier_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_invoices.id", ondelete="SET NULL"))
    po_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id", ondelete="SET NULL"))
    payment_type: Mapped[str] = mapped_column(String(20), nullable=False, default="Regular")
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_no: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Recorded")
    remarks: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason: Mapped[str | None] = mapped_column(Text)

    invoice: Mapped[SupplierInvoice | None] = relationship(back_populates="payments")
    advance_applications: Mapped[list["SupplierAdvanceApplication"]] = relationship(back_populates="advance_payment", lazy="selectin")


class SupplierAdvanceApplication(Base):
    """Portion of an Advance SupplierPayment applied against a SupplierInvoice.

    Append-only audit rows: an application is marked 'Reversed' (never deleted)
    when the underlying advance payment is reversed.
    """

    __tablename__ = "supplier_advance_applications"
    __table_args__ = (
        CheckConstraint("status IN ('Applied','Reversed')", name="ck_saapp_status"),
        CheckConstraint("amount > 0", name="ck_saapp_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    advance_payment_id: Mapped[int] = mapped_column(ForeignKey("supplier_payments.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_invoice_id: Mapped[int] = mapped_column(ForeignKey("supplier_invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Applied")
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    applied_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason: Mapped[str | None] = mapped_column(Text)

    advance_payment: Mapped[SupplierPayment] = relationship(back_populates="advance_applications")
    invoice: Mapped[SupplierInvoice] = relationship()
