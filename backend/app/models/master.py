from datetime import date, datetime
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .auth import utcnow


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(
            "category_type IN ('Raw Material','Spare Part','Finished Good','Consumable','Other')",
            name="ck_category_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    category_type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class UnitOfMeasure(Base):
    __tablename__ = "units_of_measure"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    contact_person: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    email: Mapped[str | None] = mapped_column(String(160))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(30))
    payment_terms: Mapped[str | None] = mapped_column(String(80))
    default_lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("min_stock >= 0 AND max_stock >= min_stock", name="ck_material_minmax"),
        CheckConstraint("reorder_point >= 0 AND safety_stock >= 0 AND unit_rate >= 0", name="ck_material_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(80))
    uom_id: Mapped[int] = mapped_column(ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False)
    hsn_code: Mapped[str | None] = mapped_column(String(20))
    min_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    max_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    reorder_point: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    safety_stock: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    unit_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    preferred_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"))
    default_bin_id: Mapped[int | None] = mapped_column(ForeignKey("bins.id", ondelete="SET NULL"))
    batch_tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    serial_tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shelf_life_days: Mapped[int | None] = mapped_column(Integer)
    is_critical_spare: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    category: Mapped[Category] = relationship(lazy="joined")
    uom: Mapped[UnitOfMeasure] = relationship(lazy="joined")
    preferred_supplier: Mapped[Supplier | None] = relationship(lazy="joined")


class MaterialSupplier(Base):
    __tablename__ = "material_suppliers"
    __table_args__ = (UniqueConstraint("material_id", "supplier_id", name="uq_mat_sup"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False)
    supplier_sku: Mapped[str | None] = mapped_column(String(60))
    agreed_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    is_preferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SupplierQuotation(Base):
    __tablename__ = "supplier_quotations"

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    quoted_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    min_order_qty: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False, default=1)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    valid_until: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (UniqueConstraint("material_id", "batch_no", name="uq_material_batch"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(60), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False, index=True)
    manufactured_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    grn_id: Mapped[int | None] = mapped_column(ForeignKey("goods_receipts.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SerialNumber(Base):
    __tablename__ = "serial_numbers"

    id: Mapped[int] = mapped_column(primary_key=True)
    serial_no: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Available")


class QuotationRevision(Base):
    """Append-only audit of quotation edits. Never overwritten."""

    __tablename__ = "quotation_revisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("supplier_quotations.id", ondelete="CASCADE"), nullable=False, index=True)
    quotation_no: Mapped[str] = mapped_column(String(40), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    prev_rate: Mapped[float | None] = mapped_column(Numeric(14, 2))
    new_rate: Mapped[float | None] = mapped_column(Numeric(14, 2))
    prev_moq: Mapped[float | None] = mapped_column(Numeric(14, 3))
    new_moq: Mapped[float | None] = mapped_column(Numeric(14, 3))
    prev_lead_time: Mapped[int | None] = mapped_column(Integer)
    new_lead_time: Mapped[int | None] = mapped_column(Integer)
    edited_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgreedRateHistory(Base):
    """Append-only audit of negotiated agreed-rate changes."""

    __tablename__ = "agreed_rate_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("material_suppliers.id", ondelete="SET NULL"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False, index=True)
    prev_rate: Mapped[float | None] = mapped_column(Numeric(14, 2))
    new_rate: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
