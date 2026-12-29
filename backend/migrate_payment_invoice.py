"""Grant Finance Officer (ROLE-05) the granular payment.invoice permission."""
from sqlalchemy import select

from app.database import SessionLocal
from app.models.auth import Permission, Role, RolePermission

with SessionLocal() as db:
    perm = db.scalar(select(Permission).where(Permission.code == "payment.invoice"))
    if not perm:
        perm = Permission(code="payment.invoice", module="Payment", action="invoice",
                          description="Create supplier invoices")
        db.add(perm)
        db.flush()
        print("created permission payment.invoice")
    else:
        print("permission payment.invoice already exists")

    role = db.scalar(select(Role).where(Role.role_code == "ROLE-05"))
    existing = db.scalar(select(RolePermission).where(
        RolePermission.role_id == role.id, RolePermission.permission_id == perm.id))
    if not existing:
        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        print("granted payment.invoice -> ROLE-05 (Finance Officer)")
    else:
        print("grant already exists")
    db.commit()

    # verify
    from app.core.security import user_permissions
    from app.models.auth import User
    u = db.scalar(select(User).where(User.email == "nisha.kapoor@inventory.example"))
    print("FO has payment.invoice:", "payment.invoice" in user_permissions(u))
    print("FO has procurement.write:", "procurement.write" in user_permissions(u))
