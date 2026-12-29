from datetime import datetime, timezone
from decimal import Decimal
import re
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.inventory import StockBalance, StockLedger, StockReservation
from ..models.master import Material
from ..models.org import Branch, StorageZone, Warehouse


def next_code(db: Session, model, column, prefix: str, pad: int = 4) -> str:
    """Generate the next sequential business code with the given prefix."""
    existing = db.scalars(select(column)).all()
    max_num = 0
    for val in existing:
        if isinstance(val, str) and val.startswith(prefix):
            digits = re.findall(r"\d+", val[len(prefix) :])
            if digits:
                max_num = max(max_num, int(digits[-1]))
    return f"{prefix}{str(max_num + 1).zfill(pad)}"


def resolve_branch_and_warehouse(
    db: Session, branch_id: int | None = None, warehouse_id: int | None = None, user=None
) -> tuple[Branch, Warehouse]:
    """Resolve branch and default warehouse cleanly for single-warehouse-first multi-branch operation.
    When ``user`` is provided, branch-level access is enforced on the resolved branch."""
    if warehouse_id is not None:
        wh = db.get(Warehouse, warehouse_id)
        if not wh or wh.status != "Active":
            raise HTTPException(status_code=400, detail="Selected warehouse is invalid or inactive")
        br = db.get(Branch, wh.branch_id)
        if not br or br.status != "Active":
            raise HTTPException(status_code=400, detail="Warehouse branch is inactive")
        if branch_id is not None and branch_id != br.id:
            raise HTTPException(status_code=400, detail="Warehouse does not belong to selected branch")
        if user is not None:
            from .security import assert_branch_access
            assert_branch_access(db, user, br.id)
        return br, wh

    if branch_id is not None:
        br = db.get(Branch, branch_id)
        if not br or br.status != "Active":
            raise HTTPException(status_code=400, detail="Selected branch is invalid or inactive")
    else:
        br = db.scalar(select(Branch).where(Branch.status == "Active").order_by(Branch.is_default.desc(), Branch.id.asc()))
        if not br:
            raise HTTPException(status_code=400, detail="No active branch found")

    wh = db.scalar(
        select(Warehouse)
        .where(Warehouse.branch_id == br.id, Warehouse.status == "Active")
        .order_by(Warehouse.is_default.desc(), Warehouse.id.asc())
    )
    if not wh:
        raise HTTPException(status_code=400, detail=f"No active warehouse configured for branch {br.name}")
    if user is not None:
        from .security import assert_branch_access
        assert_branch_access(db, user, br.id)
    return br, wh


def resolve_zone(db: Session, warehouse_id: int, material: Material, stock_bucket: str = "USABLE", zone_type: str | None = None) -> StorageZone:
    """Select the appropriate storage zone for the stock bucket or material category."""
    target = zone_type
    if not target:
        if stock_bucket == "QC_HOLD":
            target = "QC_HOLD"
        elif stock_bucket == "REJECTED":
            target = "REJECTED"
        else:
            cat_type = material.category.category_type if material.category else "Raw Material"
            target = {
                "Raw Material": "RAW_MATERIAL",
                "Spare Part": "SPARE_PARTS",
                "Finished Good": "FINISHED_GOODS",
            }.get(cat_type, "RAW_MATERIAL")

    zone = db.scalar(
        select(StorageZone).where(StorageZone.warehouse_id == warehouse_id, StorageZone.zone_type == target)
    )
    if not zone:
        zone = db.scalar(select(StorageZone).where(StorageZone.warehouse_id == warehouse_id).order_by(StorageZone.id.asc()))
    if not zone:
        raise HTTPException(status_code=400, detail="Warehouse has no storage zones configured")
    return zone


def get_usable_availability(db: Session, material_id: int, branch_id: int | None = None, warehouse_id: int | None = None) -> tuple[float, float, float]:
    """Return (on_hand_usable, reserved, unreserved_available) across matching USABLE stock balances."""
    stmt = select(
        func.coalesce(func.sum(StockBalance.on_hand_qty), 0),
        func.coalesce(func.sum(StockBalance.reserved_qty), 0),
    ).where(StockBalance.material_id == material_id, StockBalance.stock_bucket == "USABLE")
    if branch_id is not None:
        stmt = stmt.where(StockBalance.branch_id == branch_id)
    if warehouse_id is not None:
        stmt = stmt.where(StockBalance.warehouse_id == warehouse_id)
    on_hand, reserved = db.execute(stmt).one()
    oh = float(on_hand or 0)
    res = float(reserved or 0)
    return oh, res, max(0.0, oh - res)


def post_stock_movement(
    db: Session,
    *,
    branch_id: int,
    warehouse_id: int,
    zone_id: int,
    material_id: int,
    qty_delta: float,
    txn_type: str,
    stock_bucket: str = "USABLE",
    reference_type: str,
    reference_id: str,
    unit_rate: float = 0.0,
    batch_id: int | None = None,
    bin_id: int | None = None,
    user_id: int | None = None,
    remarks: str | None = None,
    reversal_of_id: int | None = None,
    ignore_reserved: bool = False,
) -> StockLedger:
    """Atomically record a stock_ledger row and update stock_balances with negative-stock & reservation protection."""
    delta = Decimal(str(round(float(qty_delta), 3)))
    if delta == 0:
        raise HTTPException(status_code=400, detail="Stock movement quantity cannot be zero")

    bal = db.scalar(
        select(StockBalance)
        .where(
            StockBalance.warehouse_id == warehouse_id,
            StockBalance.zone_id == zone_id,
            StockBalance.material_id == material_id,
            StockBalance.batch_id == batch_id if batch_id is not None else StockBalance.batch_id.is_(None),
            StockBalance.stock_bucket == stock_bucket,
        )
        .with_for_update()
    )

    if bal is None:
        if delta < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient {stock_bucket.lower()} stock (0 available)",
            )
        bal = StockBalance(
            branch_id=branch_id,
            warehouse_id=warehouse_id,
            zone_id=zone_id,
            bin_id=bin_id,
            material_id=material_id,
            batch_id=batch_id,
            stock_bucket=stock_bucket,
            on_hand_qty=float(delta),
            reserved_qty=0.0,
            updated_at=datetime.now(timezone.utc),
        )
        db.add(bal)
    else:
        current_on_hand = Decimal(str(bal.on_hand_qty))
        current_reserved = Decimal(str(bal.reserved_qty))
        new_on_hand = current_on_hand + delta
        if new_on_hand < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock: available {float(current_on_hand)}, requested {float(-delta)}",
            )
        if delta < 0 and not ignore_reserved and stock_bucket == "USABLE":
            unreserved = current_on_hand - current_reserved
            if -delta > unreserved:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient unreserved stock: available {float(unreserved)} (reserved {float(current_reserved)})",
                )
        bal.on_hand_qty = float(new_on_hand)
        bal.updated_at = datetime.now(timezone.utc)

    txn_no = next_code(db, StockLedger, StockLedger.txn_no, "TXN-", 6)
    ledger = StockLedger(
        txn_no=txn_no,
        branch_id=branch_id,
        warehouse_id=warehouse_id,
        zone_id=zone_id,
        bin_id=bin_id,
        material_id=material_id,
        batch_id=batch_id,
        txn_type=txn_type,
        stock_bucket=stock_bucket,
        qty_delta=float(delta),
        unit_rate=unit_rate,
        reference_type=reference_type,
        reference_id=reference_id,
        reversal_of_id=reversal_of_id,
        remarks=remarks,
        created_by=user_id,
    )
    db.add(ledger)
    db.flush()
    return ledger


def reserve_stock(
    db: Session,
    *,
    branch_id: int,
    warehouse_id: int,
    material: Material,
    qty: float,
    reference_type: str,
    reference_id: str,
) -> StockReservation:
    """Reserve USABLE stock in stock_balances without allowing over-reservation."""
    zone = resolve_zone(db, warehouse_id, material, stock_bucket="USABLE")
    bal = db.scalar(
        select(StockBalance)
        .where(
            StockBalance.warehouse_id == warehouse_id,
            StockBalance.zone_id == zone.id,
            StockBalance.material_id == material.id,
            StockBalance.stock_bucket == "USABLE",
        )
        .with_for_update()
    )
    if not bal or (float(bal.on_hand_qty) - float(bal.reserved_qty)) < qty:
        avail = (float(bal.on_hand_qty) - float(bal.reserved_qty)) if bal else 0.0
        raise HTTPException(status_code=400, detail=f"Cannot reserve {qty}: only {avail} unreserved available")

    bal.reserved_qty = float(bal.reserved_qty) + qty
    bal.updated_at = datetime.now(timezone.utc)
    res = StockReservation(
        reservation_no=next_code(db, StockReservation, StockReservation.reservation_no, "RES-", 4),
        branch_id=branch_id,
        warehouse_id=warehouse_id,
        material_id=material.id,
        reference_type=reference_type,
        reference_id=reference_id,
        reserved_qty=qty,
        consumed_qty=0.0,
        status="Active",
    )
    db.add(res)
    db.flush()
    return res
