"""Direct PO authorization: Plant Manager primary, or one active delegate within validity."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.auth import User
from ..models.procurement import PoDelegation


def is_plant_manager(user: User) -> bool:
    return any(r.name == "Plant Manager" for r in (user.roles or []))


def direct_po_authority(db: Session, user: User) -> dict:
    """Returns {allowed, mode, manager_name, valid_to} for Direct PO creation."""
    if is_plant_manager(user):
        return {"allowed": True, "mode": "primary", "manager_name": user.name, "valid_to": None}
    today = date.today()
    d = db.scalar(
        select(PoDelegation).where(
            PoDelegation.delegate_user_id == user.id,
            PoDelegation.active.is_(True),
            PoDelegation.valid_from <= today,
            PoDelegation.valid_to >= today,
        ).order_by(PoDelegation.id.desc())
    )
    if d:
        mgr = db.get(User, d.manager_id)
        return {
            "allowed": True,
            "mode": "delegated",
            "manager_name": mgr.name if mgr else "Plant Manager",
            "valid_to": d.valid_to.isoformat(),
        }
    return {"allowed": False, "mode": None, "manager_name": None, "valid_to": None}
