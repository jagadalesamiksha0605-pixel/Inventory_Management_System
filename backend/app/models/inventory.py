from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .auth import utcnow


class StockLedger(Base):
    __tablename__ = "stock_ledger"
    __table_args__ = (
        CheckConstraint(
            "txn_type IN ('GRN_INWARD','QC_ACCEPT','QC_REJECT','QC_HOLD','ISSUE_OUT','RETURN_IN',"
            "'PROD_CONSUME','PROD_WASTAGE','FG_RECEIPT','DISPATCH_OUT','TRANSFER_OUT','TRANSFER_IN',"
            "'AUDIT_ADJUSTMENT','REVERSAL','OPENING_BALANCE')",
            name="ck_ledger_txn_type",
        ),
        Index("ix_ledger_branch_mat_dt", "branch_id", "material_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    txn_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("storage_zones.id", ondelete="RESTRICT"), nullable=False)
    bin_id: Mapped[int | None] = mapped_column(ForeignKey("bins.id", ondelete="SET NULL"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    txn_type: Mapped[str] = mapped_column(String(30), nullable=False)
    stock_bucket: Mapped[str] = mapped_column(String(20), nullable=False, default="USABLE")
    qty_delta: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(60), nullable=False)
    reversal_of_id: Mapped[int | None] = mapped_column(ForeignKey("stock_ledger.id", ondelete="RESTRICT"))
    remarks: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockBalance(Base):
    __tablename__ = "stock_balances"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "zone_id", "material_id", "batch_id", "stock_bucket", name="uq_bal_key"),
        CheckConstraint("stock_bucket IN ('USABLE','QC_HOLD','REJECTED')", name="ck_bal_bucket"),
        CheckConstraint("on_hand_qty >= 0 AND reserved_qty >= 0", name="ck_bal_nonneg"),
        Index("ix_bal_branch_mat_bucket", "branch_id", "material_id", "stock_bucket"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("storage_zones.id", ondelete="RESTRICT"), nullable=False)
    bin_id: Mapped[int | None] = mapped_column(ForeignKey("bins.id", ondelete="SET NULL"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    stock_bucket: Mapped[str] = mapped_column(String(20), nullable=False, default="USABLE")
    on_hand_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    reserved_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockReservation(Base):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        CheckConstraint("reserved_qty > 0 AND consumed_qty >= 0", name="ck_res_qty"),
        CheckConstraint("status IN ('Active','Fulfilled','Released')", name="ck_res_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(60), nullable=False)
    reserved_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    consumed_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockTransfer(Base):
    __tablename__ = "stock_transfers"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_transfer_qty"),
        CheckConstraint("status IN ('Requested','Approved','In Transit','Received','Cancelled')", name="ck_transfer_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transfer_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    from_branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    from_warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    to_branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    to_warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Requested")
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockAudit(Base):
    __tablename__ = "stock_audits"
    __table_args__ = (CheckConstraint("status IN ('Draft','In Progress','Completed')", name="ck_audit_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    audit_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    audit_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="In Progress")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockAuditLine(Base):
    __tablename__ = "stock_audit_lines"
    __table_args__ = (CheckConstraint("physical_qty >= 0", name="ck_audit_line_nonneg"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    line_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    audit_id: Mapped[int] = mapped_column(ForeignKey("stock_audits.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    system_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    physical_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    variance_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    adjusted_ledger_id: Mapped[int | None] = mapped_column(ForeignKey("stock_ledger.id", ondelete="SET NULL"))
