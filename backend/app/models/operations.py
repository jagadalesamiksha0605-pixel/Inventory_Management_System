from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .auth import utcnow


class MaterialIssueRequest(Base):
    __tablename__ = "material_issue_requests"
    __table_args__ = (
        CheckConstraint("work_order_type IN ('PRODUCTION','MAINTENANCE','GENERAL')", name="ck_mir_wotype"),
        CheckConstraint("status IN ('Requested','Approved','Rejected','Partially Issued','Issued')", name="ck_mir_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    department: Mapped[str] = mapped_column(String(60), nullable=False)
    work_order_type: Mapped[str] = mapped_column(String(20), nullable=False, default="PRODUCTION")
    work_order_id: Mapped[str] = mapped_column(String(60), nullable=False)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Requested")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items: Mapped[list["MaterialIssueItem"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", lazy="selectin"
    )


class MaterialIssueItem(Base):
    __tablename__ = "material_issue_items"
    __table_args__ = (CheckConstraint("requested_qty > 0 AND issued_qty >= 0", name="ck_mir_item_qty"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("material_issue_requests.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    requested_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    issued_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)

    request: Mapped[MaterialIssueRequest] = relationship(back_populates="items")


class MaterialIssue(Base):
    __tablename__ = "material_issues"
    __table_args__ = (CheckConstraint("qty > 0", name="ck_issue_qty"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("material_issue_requests.id", ondelete="SET NULL"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    department: Mapped[str] = mapped_column(String(60), nullable=False)
    reference_no: Mapped[str] = mapped_column(String(80), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    issued_by_name: Mapped[str] = mapped_column(String(120), nullable=False)
    issued_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MaterialReturn(Base):
    __tablename__ = "material_returns"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_ret_qty"),
        CheckConstraint("return_condition IN ('Unused','Reusable','Damaged','Rejected')", name="ck_ret_cond"),
        CheckConstraint("status IN ('Pending QC','Restocked','Scrapped','Rejected')", name="ck_ret_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    return_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    original_issue_id: Mapped[int] = mapped_column(ForeignKey("material_issues.id", ondelete="RESTRICT"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    return_condition: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending QC")
    returned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BOM(Base):
    __tablename__ = "boms"

    id: Mapped[int] = mapped_column(primary_key=True)
    bom_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    finished_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    output_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["BOMItem"]] = relationship(back_populates="bom", cascade="all, delete-orphan", lazy="selectin")


class BOMItem(Base):
    __tablename__ = "bom_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    bom_id: Mapped[int] = mapped_column(ForeignKey("boms.id", ondelete="CASCADE"), nullable=False)
    component_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    qty_per_batch: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)

    bom: Mapped[BOM] = relationship(back_populates="items")


class ProductionOrder(Base):
    __tablename__ = "production_orders"
    __table_args__ = (
        CheckConstraint("planned_output_qty > 0 AND actual_output_qty >= 0", name="ck_prod_qty"),
        CheckConstraint("status IN ('Planned','In Progress','Completed','On Hold','Cancelled')", name="ck_prod_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    bom_id: Mapped[int | None] = mapped_column(ForeignKey("boms.id", ondelete="SET NULL"))
    finished_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    planned_output_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    actual_output_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Planned")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    consumptions: Mapped[list["ProductionConsumption"]] = relationship(
        back_populates="production_order", cascade="all, delete-orphan", lazy="selectin"
    )


class ProductionConsumption(Base):
    __tablename__ = "production_consumption"
    __table_args__ = (
        CheckConstraint(
            "planned_qty >= 0 AND issued_qty >= 0 AND consumed_qty >= 0 AND returned_qty >= 0 AND wastage_qty >= 0",
            name="ck_prod_cons_nonneg",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    production_order_id: Mapped[int] = mapped_column(ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    planned_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    issued_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    consumed_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    returned_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    wastage_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)

    production_order: Mapped[ProductionOrder] = relationship(back_populates="consumptions")


class FinishedGoodsReceipt(Base):
    __tablename__ = "finished_goods_receipts"
    __table_args__ = (
        CheckConstraint("produced_qty > 0 AND accepted_qty >= 0 AND rejected_qty >= 0", name="ck_fg_rec_qty"),
        CheckConstraint("status IN ('Pending QC','Accepted','Partially Accepted','Rejected')", name="ck_fg_rec_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    production_order_id: Mapped[int] = mapped_column(ForeignKey("production_orders.id", ondelete="RESTRICT"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    finished_material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    produced_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    accepted_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    rejected_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending QC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Machine(Base):
    __tablename__ = "machines"

    id: Mapped[int] = mapped_column(primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    location: Mapped[str | None] = mapped_column(String(120))
    criticality: Mapped[str] = mapped_column(String(20), nullable=False, default="Medium")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Operational")


class MaintenanceWorkOrder(Base):
    __tablename__ = "maintenance_work_orders"
    __table_args__ = (
        CheckConstraint("status IN ('Open','In Progress','Completed','Cancelled')", name="ck_mwo_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    mwo_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="RESTRICT"), nullable=False)
    maintenance_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Preventive")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="Medium")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Open")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
