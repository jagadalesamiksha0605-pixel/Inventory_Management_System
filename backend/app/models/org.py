from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from .auth import utcnow


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    manager_name: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    warehouses: Mapped[list["Warehouse"]] = relationship(back_populates="branch")


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    manager_name: Mapped[str | None] = mapped_column(String(120))
    capacity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    branch: Mapped[Branch] = relationship(back_populates="warehouses")
    zones: Mapped[list["StorageZone"]] = relationship(back_populates="warehouse")


class StorageZone(Base):
    __tablename__ = "storage_zones"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "zone_code", name="uq_zone_wh_code"),
        CheckConstraint(
            "zone_type IN ('RAW_MATERIAL','SPARE_PARTS','FINISHED_GOODS','QC_HOLD','REJECTED','DISPATCH')",
            name="ck_zone_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(30), nullable=False)

    warehouse: Mapped[Warehouse] = relationship(back_populates="zones")
    racks: Mapped[list["Rack"]] = relationship(back_populates="zone")


class Rack(Base):
    __tablename__ = "racks"
    __table_args__ = (UniqueConstraint("zone_id", "rack_code", name="uq_rack_zone_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("storage_zones.id", ondelete="CASCADE"), nullable=False, index=True)
    rack_code: Mapped[str] = mapped_column(String(30), nullable=False)
    rack_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Rack")

    zone: Mapped[StorageZone] = relationship(back_populates="racks")
    bins: Mapped[list["Bin"]] = relationship(back_populates="rack")


class Bin(Base):
    __tablename__ = "bins"
    __table_args__ = (
        UniqueConstraint("rack_id", "bin_code", name="uq_bin_rack_code"),
        CheckConstraint("status IN ('Available','Occupied','Blocked')", name="ck_bin_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    rack_id: Mapped[int] = mapped_column(ForeignKey("racks.id", ondelete="CASCADE"), nullable=False, index=True)
    bin_code: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Available")

    rack: Mapped[Rack] = relationship(back_populates="bins")
