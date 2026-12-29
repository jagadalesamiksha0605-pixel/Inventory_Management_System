from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .auth import utcnow


class PurchaseRequisition(Base):
    __tablename__ = "purchase_requisitions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Draft','Submitted','Pending Approval','Approved','Rejected','Cancelled','Converted to PO')",
            name="ck_pr_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pr_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    department: Mapped[str] = mapped_column(String(60), nullable=False)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    required_by_date: Mapped[date] = mapped_column(Date, nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending Approval")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    estimated_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items: Mapped[list["PurchaseRequisitionItem"]] = relationship(
        back_populates="pr", cascade="all, delete-orphan", lazy="selectin"
    )


class PurchaseRequisitionItem(Base):
    __tablename__ = "purchase_requisition_items"
    __table_args__ = (CheckConstraint("requested_qty > 0 AND converted_qty >= 0", name="ck_pr_item_qty"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pr_id: Mapped[int] = mapped_column(ForeignKey("purchase_requisitions.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    requested_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    converted_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)

    pr: Mapped[PurchaseRequisition] = relationship(back_populates="items")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Draft','Pending Authorization','Open','Partially Received','Closed','Cancelled')",
            name="ck_po_status",
        ),
        Index("ix_po_branch_status_due", "branch_id", "status", "expected_delivery_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    po_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    pr_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_requisitions.id", ondelete="SET NULL"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    quotation_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_quotations.id", ondelete="SET NULL"))
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Open")
    status_reason: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str] = mapped_column(String(20), nullable=False, default="Credit")
    authorized_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="po", cascade="all, delete-orphan", lazy="selectin"
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        CheckConstraint("ordered_qty > 0 AND received_qty >= 0 AND unit_rate >= 0", name="ck_po_item_qty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    pr_item_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_requisition_items.id", ondelete="SET NULL"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    ordered_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    received_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    unit_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)

    po: Mapped[PurchaseOrder] = relationship(back_populates="items")


class GateEntry(Base):
    __tablename__ = "gate_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False)
    vehicle_no: Mapped[str] = mapped_column(String(40), nullable=False)
    driver_name: Mapped[str | None] = mapped_column(String(100))
    challan_no: Mapped[str] = mapped_column(String(60), nullable=False)
    challan_date: Mapped[date] = mapped_column(Date, nullable=False)
    arrived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("po_id", "challan_no", name="uq_grn_po_challan"),
        CheckConstraint("status IN ('Pending QC','Partially Inspected','Accepted','Rejected')", name="ck_grn_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    grn_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False)
    gate_entry_id: Mapped[int | None] = mapped_column(ForeignKey("gate_entries.id", ondelete="SET NULL"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    challan_no: Mapped[str] = mapped_column(String(60), nullable=False)
    challan_date: Mapped[date | None] = mapped_column(Date)
    invoice_no: Mapped[str | None] = mapped_column(String(60))
    vehicle_no: Mapped[str | None] = mapped_column(String(40))
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    document_path: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending QC")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items: Mapped[list["GoodsReceiptItem"]] = relationship(
        back_populates="grn", cascade="all, delete-orphan", lazy="selectin"
    )


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"
    __table_args__ = (CheckConstraint("received_qty > 0", name="ck_grn_item_qty"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    grn_id: Mapped[int] = mapped_column(ForeignKey("goods_receipts.id", ondelete="CASCADE"), nullable=False)
    po_item_id: Mapped[int] = mapped_column(ForeignKey("purchase_order_items.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    po_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    invoice_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    received_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    shortage_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    excess_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    accepted_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    rejected_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    quarantined_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)

    grn: Mapped[GoodsReceipt] = relationship(back_populates="items")


class QualityInspection(Base):
    __tablename__ = "quality_inspections"
    __table_args__ = (
        CheckConstraint("status IN ('Pending','Accepted','Rejected','On Hold')", name="ck_qc_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    inspection_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    grn_id: Mapped[int | None] = mapped_column(ForeignKey("goods_receipts.id", ondelete="SET NULL"))
    return_id: Mapped[int | None] = mapped_column(ForeignKey("material_returns.id", ondelete="SET NULL"))
    fg_receipt_id: Mapped[int | None] = mapped_column(ForeignKey("finished_goods_receipts.id", ondelete="SET NULL"))
    inspector_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    inspector_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Unassigned")
    inspection_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending")
    overall_remarks: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items: Mapped[list["QualityInspectionItem"]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan", lazy="selectin"
    )


class QualityInspectionItem(Base):
    __tablename__ = "quality_inspection_items"
    __table_args__ = (
        CheckConstraint(
            "inspected_qty > 0 AND accepted_qty >= 0 AND rejected_qty >= 0 AND quarantined_qty >= 0 "
            "AND (accepted_qty + rejected_qty + quarantined_qty) <= inspected_qty",
            name="ck_qc_item_qty",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("quality_inspections.id", ondelete="CASCADE"), nullable=False)
    grn_item_id: Mapped[int | None] = mapped_column(ForeignKey("goods_receipt_items.id", ondelete="SET NULL"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    inspected_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    accepted_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    rejected_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    quarantined_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    criteria: Mapped[str | None] = mapped_column(Text)
    measurements: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending")
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)

    inspection: Mapped[QualityInspection] = relationship(back_populates="items")


class PoDelegation(Base):
    """Plant Manager delegates Direct PO generation to one employee for a validity window."""

    __tablename__ = "po_delegations"

    id: Mapped[int] = mapped_column(primary_key=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    delegate_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PoAuditLog(Base):
    """Immutable audit trail for every generated Purchase Order."""

    __tablename__ = "po_audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    po_no: Mapped[str] = mapped_column(String(30), nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    authorized_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    delegated: Mapped[bool] = mapped_column(default=False, nullable=False)
    supplier: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    item_summary: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    budget_before: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    budget_after: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    manual_rate: Mapped[bool] = mapped_column(default=False, nullable=False)
    rate_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
