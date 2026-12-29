from datetime import date, datetime
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .auth import utcnow


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(160))
    city: Mapped[str | None] = mapped_column(String(80))
    gstin: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("status IN ('Posted','Cancelled','Returned','Partially Returned')", name="ck_inv_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Posted")
    source_system: Mapped[str] = mapped_column(String(40), nullable=False, default="Inventory Management System")
    external_ref: Mapped[str | None] = mapped_column(String(80))
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BillingTransaction(Base):
    __tablename__ = "billing_transactions"
    __table_args__ = (
        CheckConstraint("txn_type IN ('SALE','RETURN','CANCELLATION')", name="ck_bill_type"),
        CheckConstraint("status IN ('Valid','Cancelled','Returned')", name="ck_bill_status"),
        Index("ix_bill_branch_mat_dt", "branch_id", "material_id", "txn_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False)
    txn_type: Mapped[str] = mapped_column(String(20), nullable=False, default="SALE")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Valid")
    is_bulk_outlier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Dispatch(Base):
    __tablename__ = "dispatches"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_dispatch_qty"),
        CheckConstraint("status IN ('Planned','In Transit','Delivered','Cancelled')", name="ck_dispatch_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    vehicle_no: Mapped[str] = mapped_column(String(40), nullable=False)
    dispatch_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Planned")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIStockAlert(Base):
    __tablename__ = "ai_stock_alerts"
    __table_args__ = (
        CheckConstraint(
            "alert_category IN ('SUSTAINED_DEMAND_INCREASE','BULK_PURCHASE_ISOLATED','INCOMING_COVERED',"
            "'LEAD_TIME_RISK','SEASONAL_PATTERN','BRANCH_REDISTRIBUTION','WASTE_PREVENTION','LOW_STOCK')",
            name="ck_alert_cat",
        ),
        CheckConstraint("risk_level IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="ck_alert_risk"),
        CheckConstraint("status IN ('Open','Acknowledged','Resolved','Dismissed')", name="ck_alert_status"),
        Index("ix_alerts_status_risk", "status", "risk_level", "generated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    alert_category: Mapped[str] = mapped_column(String(40), nullable=False)
    triggering_reason: Mapped[str] = mapped_column(Text, nullable=False)
    historical_demand: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    current_demand: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    available_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    reserved_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    incoming_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    expected_demand: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    supplier_lead_time_days: Mapped[int | None] = mapped_column(Integer)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    analysis_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    dedup_key: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Open")
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
